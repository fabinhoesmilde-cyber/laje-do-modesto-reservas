import logging
from decimal import Decimal
from django.db import transaction
from django.db.models import F, Prefetch
from config.permissions import IsAdminUser
from documentos.aceites import (
    AceiteInvalido,
    conferir_aceites,
    politica_dos_aceites,
    registrar_aceites,
)

from rest_framework import viewsets, status
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from rest_framework.decorators import (
    permission_classes,
    authentication_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from config.autenticacao import TokenComValidade
from rest_framework.throttling import AnonRateThrottle, SimpleRateThrottle

from datetime import datetime, timedelta

from django.utils import timezone

from cupons.models import Cupom
from pagamentos import mercadopago
from pagamentos.mercadopago import MercadoPagoNaoConfigurado
from clientes.models import Cliente
from adicionais.inclusoes import erro_de_inclusao
from adicionais.models import Adicional
from .models import ReservaAdicional
from configuracao_laje.models import ConfiguracaoReserva

from .models import StatusReserva, Reserva
from .emails import (
    agendar_aviso_admins_nova_reserva,
    agendar_reserva_cancelada_pelo_cliente,
    agendar_reserva_confirmada,
)
from .acoes import (
    ErroDeRegra,
    devolver_ao_cliente,
    resumo_devolucao,
    texto_da_devolucao,
)
from . import alteracao
from historico.models import Registro
from historico.registro import data_e_hora, dinheiro, registrar
from .serializers import StatusReservaSerializer, ReservaSerializer
from .disponibilidade import (
    existe_conflito,
    existe_dia_bloqueado,
    travar_agenda,
)
from .pagamento_reserva import (
    dados_de_pagamento,
    pagamento_online_ativo,
    erro_de_uso_do_cupom,
    pendente_valida_do_cliente,
)
from .regras import (
    DURACAO_BASE_HORAS,
    MAX_CONVIDADOS,
    POLITICA_V1,
    STATUS_AGUARDANDO_PAGAMENTO,
    calcular_cancelamento_da_reserva,
    calcular_expiracao,
    convidados_validos,
    erro_da_data_da_festa,
    horario_inicio_valido,
    horas_extras_maximas,
    texto_faixa_de_inicio,
)

logger = logging.getLogger(__name__)


class CriarReservaThrottle(SimpleRateThrottle):
    """
    Limita quantas reservas por hora um mesmo endereço pode iniciar, para
    ninguém prender várias datas sem pagar. Só vale com o pagamento online
    ligado (sem ele, a reserva já nasce confirmada e o limite não é preciso).
    """
    scope = "criar_reserva"
    rate = "20/hour"

    def allow_request(self, request, view):
        if not pagamento_online_ativo():
            return True

        return super().allow_request(request, view)

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self.get_ident(request),
        }


# Reservas, pagamentos e status só se leem pela API. Toda mudança passa
# pelas ações (aprovar, rejeitar, cancelar, nova reserva...), que conferem
# as regras e gravam o histórico.
class StatusReservaViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StatusReserva.objects.all()
    serializer_class = StatusReservaSerializer
    authentication_classes = [TokenComValidade]
    permission_classes = [IsAdminUser]


class ReservaViewSet(viewsets.ReadOnlyModelViewSet):
    # Tudo o que o serializer mostra vem em poucas consultas, não importa
    # quantas reservas existam.
    queryset = Reserva.objects.select_related(
        "cliente", "status", "cupom"
    ).prefetch_related(
        Prefetch(
            "reservaadicional_set",
            queryset=ReservaAdicional.objects.select_related("adicional"),
        ),
        "pedidos_alteracao",
        "pagamento_set",
    )
    serializer_class = ReservaSerializer
    authentication_classes = [TokenComValidade]
    permission_classes = [IsAdminUser]

    @action(detail=True, methods=["get"])
    def historico(self, request, pk=None):
        reserva = self.get_object()
        registros = reserva.historico.order_by("-criado_em", "-id")

        return Response([
            {
                "quando": registro.criado_em,
                "acao": registro.acao,
                "titulo": registro.get_acao_display(),
                "origem": registro.origem,
                "quem": registro.usuario_nome or registro.get_origem_display(),
                "descricao": registro.descricao,
            }
            for registro in registros
        ])


@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def aprovar_alteracao(request):
    codigo_reserva = request.data.get('codigo_reserva')

    if not codigo_reserva:
        return Response(
            {'erro': 'Código da reserva é obrigatório.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva = Reserva.objects.select_for_update().filter(
        codigo_reserva=codigo_reserva
    ).first()

    if not reserva:
        return Response(
            {'erro': 'Reserva não encontrada.'},
            status=status.HTTP_404_NOT_FOUND
        )

    pedido = alteracao.pedido_pendente(reserva)

    if pedido is not None and reserva.status.nome == 'ALTERACAO_SOLICITADA':
        try:
            devolucao = alteracao.aprovar(reserva, pedido)
        except ErroDeRegra as erro:
            transaction.set_rollback(True)
            return Response({'erro': erro.mensagem}, status=erro.codigo)

        resposta = {
            'mensagem': 'Alteração aprovada com sucesso.',
            'codigo_reserva': reserva.codigo_reserva,
            'status': reserva.status.nome,
            'valor_total': str(reserva.valor_total),
        }

        if devolucao is not None:
            resposta['devolucao'] = resumo_devolucao(devolucao)

            if devolucao['manual'] > 0:
                resposta['mensagem'] += (
                    f" Devolva manualmente R$ {devolucao['manual']} "
                    'ao cliente.'
                )

        texto = f"Alteração aprovada. {alteracao.resumo_do_pedido(pedido)}"
        if devolucao is not None:
            texto += " " + texto_da_devolucao(devolucao)
        registrar(
            Registro.ALTERACAO_APROVADA, texto,
            reserva=reserva, usuario=request.user,
        )

        alteracao.agendar_email_decisao(reserva, pedido)
        return Response(resposta)

    # Só dá para aprovar uma alteração que foi solicitada
    if (
        reserva.status.nome != 'ALTERACAO_SOLICITADA'
        or not reserva.nova_data_solicitada
    ):
        return Response(
            {'erro': 'Esta reserva não possui alteração solicitada.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    status_confirmada = StatusReserva.objects.filter(
        nome='CONFIRMADA'
    ).first()

    if not status_confirmada:
        return Response(
            {'erro': 'Status CONFIRMADA não encontrado.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    nova_data = reserva.nova_data_solicitada
    novo_inicio = reserva.novo_horario_inicio_solicitado

    # A data pedida pode ter passado enquanto o pedido esperava
    if nova_data < timezone.localdate():
        return Response(
            {'erro': 'A data solicitada já passou. Rejeite a alteração.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    # O fim é recalculado: a duração contratada não muda
    horas_extras = reserva.horas_extras or 0
    inicio_dt = datetime.combine(nova_data, novo_inicio)
    fim_dt = inicio_dt + timedelta(hours=DURACAO_BASE_HORAS + horas_extras)

    # Confere de novo: desde o pedido, outra reserva pode ter ocupado
    # o horário novo.
    travar_agenda()

    if existe_dia_bloqueado(inicio_dt, fim_dt):
        return Response(
            {'erro': 'A data solicitada foi bloqueada. Rejeite a alteração.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    if existe_conflito(inicio_dt, fim_dt, excluir_id=reserva.id):
        return Response(
            {'erro': 'O novo horário não está mais disponível. Rejeite a alteração.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva.data_reserva = nova_data
    reserva.hora_inicio = novo_inicio
    reserva.hora_fim = fim_dt.time()

    reserva.nova_data_solicitada = None
    reserva.novo_horario_inicio_solicitado = None
    reserva.novo_horario_fim_solicitado = None

    reserva.status = status_confirmada
    reserva.save()

    registrar(
        Registro.ALTERACAO_APROVADA,
        f"Alteração aprovada. Nova data: {data_e_hora(nova_data, novo_inicio)}.",
        reserva=reserva, usuario=request.user,
    )

    return Response({
        'mensagem': 'Alteração aprovada com sucesso.',
        'codigo_reserva': reserva.codigo_reserva,
        'status': reserva.status.nome
    })

@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def rejeitar_alteracao(request):
    codigo_reserva = request.data.get('codigo_reserva')

    if not codigo_reserva:
        return Response(
            {'erro': 'Código da reserva é obrigatório.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva = Reserva.objects.select_for_update().filter(
        codigo_reserva=codigo_reserva
    ).first()

    if not reserva:
        return Response(
            {'erro': 'Reserva não encontrada.'},
            status=status.HTTP_404_NOT_FOUND
        )

    # Só dá para rejeitar uma alteração que foi solicitada
    if reserva.status.nome != 'ALTERACAO_SOLICITADA':
        return Response(
            {'erro': 'Esta reserva não possui alteração solicitada.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    pedido = alteracao.pedido_pendente(reserva)

    if pedido is not None:
        try:
            devolvido = alteracao.rejeitar(reserva, pedido)
        except ErroDeRegra as erro:
            transaction.set_rollback(True)
            return Response({'erro': erro.mensagem}, status=erro.codigo)

        mensagem = 'Alteração rejeitada com sucesso.'

        if devolvido > 0:
            mensagem += (
                f' A diferença de R$ {devolvido} foi devolvida ao cliente '
                'pelo Mercado Pago.'
            )

        texto = f"Alteração rejeitada. {alteracao.resumo_do_pedido(pedido)}"
        if devolvido > 0:
            texto += f" Diferença de {dinheiro(devolvido)} devolvida pelo Mercado Pago."
        registrar(
            Registro.ALTERACAO_REJEITADA, texto,
            reserva=reserva, usuario=request.user,
        )

        alteracao.agendar_email_decisao(reserva, pedido)
        return Response({
            'mensagem': mensagem,
            'codigo_reserva': reserva.codigo_reserva,
            'status': reserva.status.nome,
            'diferenca_devolvida': str(devolvido),
        })

    status_confirmada = StatusReserva.objects.filter(
        nome='CONFIRMADA'
    ).first()

    if not status_confirmada:
        return Response(
            {'erro': 'Status CONFIRMADA não encontrado.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    reserva.nova_data_solicitada = None
    reserva.novo_horario_inicio_solicitado = None
    reserva.novo_horario_fim_solicitado = None

    reserva.status = status_confirmada
    reserva.save()

    registrar(
        Registro.ALTERACAO_REJEITADA, "Alteração rejeitada.",
        reserva=reserva, usuario=request.user,
    )

    return Response({
        'mensagem': 'Alteração rejeitada com sucesso.',
        'codigo_reserva': reserva.codigo_reserva,
        'status': reserva.status.nome
    })

@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def aprovar_cancelamento(request):
    codigo_reserva = request.data.get('codigo_reserva')

    if not codigo_reserva:
        return Response(
            {'erro': 'Código da reserva é obrigatório.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva = Reserva.objects.filter(
        codigo_reserva=codigo_reserva
    ).first()

    if not reserva:
        return Response(
            {'erro': 'Reserva não encontrada.'},
            status=status.HTTP_404_NOT_FOUND
        )

    # Só dá para aprovar um cancelamento que foi solicitado
    if reserva.status.nome != 'CANCELAMENTO_SOLICITADO':
        return Response(
            {'erro': 'Esta reserva não possui cancelamento solicitado.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    status_cancelada = StatusReserva.objects.filter(
        nome='CANCELADA'
    ).first()

    if not status_cancelada:
        return Response(
            {'erro': 'Status CANCELADA não encontrado.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    # Pedidos feitos antes desta regra existir não têm taxa gravada.
    # Nesse caso, calculamos agora.
    if reserva.taxa_cancelamento is None:
        calculo = calcular_cancelamento_da_reserva(reserva)
        reserva.taxa_cancelamento = calculo['taxa']
        reserva.valor_reembolso = calculo['reembolso']
        reserva.percentual_multa = calculo['percentual']

    # Devolve pelo Mercado Pago antes de gravar: se falhar, nada muda.
    try:
        devolucao = devolver_ao_cliente(
            reserva, reserva.valor_reembolso, f'cancelamento:{reserva.id}'
        )
    except ErroDeRegra as erro:
        return Response({'erro': erro.mensagem}, status=erro.codigo)

    alteracao.cancelar_pedidos_da_reserva(reserva)
    reserva.status = status_cancelada
    reserva.cancelado_em = timezone.now()
    reserva.save()

    registrar(
        Registro.CANCELAMENTO_APROVADO,
        f"Cancelamento aprovado. Taxa de {dinheiro(reserva.taxa_cancelamento)}. "
        + texto_da_devolucao(devolucao),
        reserva=reserva, usuario=request.user,
    )

    agendar_reserva_cancelada_pelo_cliente(reserva, devolucao, 'aprovado')

    mensagem = 'Cancelamento aprovado com sucesso.'

    if devolucao['manual'] > 0:
        mensagem += (
            f' Atenção: R$ {devolucao["manual"]} não foram pagos pelo '
            'Mercado Pago e precisam ser devolvidos manualmente.'
        )

    return Response({
        'mensagem': mensagem,
        'codigo_reserva': reserva.codigo_reserva,
        'status': reserva.status.nome,
        'taxa_cancelamento': str(reserva.taxa_cancelamento),
        'valor_reembolso': str(reserva.valor_reembolso),
        'devolucao': resumo_devolucao(devolucao),
    })

@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def rejeitar_cancelamento(request):
    codigo_reserva = request.data.get('codigo_reserva')

    if not codigo_reserva:
        return Response(
            {'erro': 'Código da reserva é obrigatório.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    reserva = Reserva.objects.filter(
        codigo_reserva=codigo_reserva
    ).first()

    if not reserva:
        return Response(
            {'erro': 'Reserva não encontrada.'},
            status=status.HTTP_404_NOT_FOUND
        )

    # Só dá para rejeitar um cancelamento que foi solicitado
    if reserva.status.nome != 'CANCELAMENTO_SOLICITADO':
        return Response(
            {'erro': 'Esta reserva não possui cancelamento solicitado.'},
            status=status.HTTP_400_BAD_REQUEST
        )

    status_confirmada = StatusReserva.objects.filter(
        nome='CONFIRMADA'
    ).first()

    if not status_confirmada:
        return Response(
            {'erro': 'Status CONFIRMADA não encontrado.'},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR
        )

    # A reserva continua valendo: apagamos a taxa e o reembolso
    # que tinham sido calculados para o pedido rejeitado.
    reserva.taxa_cancelamento = None
    reserva.valor_reembolso = None
    reserva.percentual_multa = None
    reserva.cancelado_em = None

    reserva.status = status_confirmada
    reserva.save()

    registrar(
        Registro.CANCELAMENTO_REJEITADO,
        "Cancelamento rejeitado. A reserva continua confirmada.",
        reserva=reserva, usuario=request.user,
    )

    return Response({
        'mensagem': 'Cancelamento rejeitado com sucesso.',
        'codigo_reserva': reserva.codigo_reserva,
        'status': reserva.status.nome
    })


class ValidarCupomThrottle(AnonRateThrottle):
    """Sem limite, daria para descobrir cupons testando códigos."""
    scope = 'validar_cupom'
    rate = '30/hour'


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([ValidarCupomThrottle])
def validar_cupom(request):
    if not isinstance(request.data, dict):
        return Response(
            {"erro": "Dados inválidos."},
            status=status.HTTP_400_BAD_REQUEST
        )

    codigo_cupom = request.data.get("cupom_codigo")
    subtotal_recebido = request.data.get("subtotal")

    if not codigo_cupom:
        return Response(
            {"erro": "Digite o código do cupom."},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        subtotal = Decimal(str(subtotal_recebido))

        if not subtotal.is_finite() or subtotal < 0:
            raise ValueError

    except (ValueError, TypeError, ArithmeticError):
        return Response(
            {"erro": "O valor da reserva é inválido."},
            status=status.HTTP_400_BAD_REQUEST
        )

    codigo_cupom = str(codigo_cupom).strip().upper()

    cupom = Cupom.objects.filter(codigo=codigo_cupom).first()

    if not cupom:
        return Response(
            {"erro": "Cupom não encontrado."},
            status=status.HTTP_400_BAD_REQUEST
        )

    erro_cupom = erro_de_uso_do_cupom(cupom)

    if erro_cupom:
        return Response(
            {"erro": erro_cupom},
            status=status.HTTP_400_BAD_REQUEST
        )

    desconto = cupom.calcular_desconto(subtotal)

    return Response({
        "valido": True,
        "cupom_codigo": cupom.codigo,
        "tipo_desconto": cupom.tipo_desconto,
        "valor_desconto": str(desconto),
        "subtotal": str(subtotal),
        "valor_total": str(max(Decimal("0.00"), subtotal - desconto))
    })


@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([AllowAny])
@throttle_classes([CriarReservaThrottle])
@transaction.atomic
def criar_reserva(request):
    dados = request.data

    if not isinstance(dados, dict):
        return Response(
            {"erro": "Dados inválidos."},
            status=status.HTTP_400_BAD_REQUEST
        )

    # Só quem tem conta pode reservar. A conta só existe depois que o
    # cliente confirma o e-mail pelo link do cadastro, então toda reserva
    # fica ligada a um e-mail verificado. Nome, CPF, telefone e e-mail vêm
    # da conta, nunca do corpo da requisição. Admin (equipe) não reserva
    # por aqui.
    cliente_logado = None
    usuario = request.user

    if (
        usuario
        and usuario.is_authenticated
        and usuario.is_active
        and not usuario.is_staff
    ):
        cliente_logado = Cliente.objects.filter(user=usuario).first()

    if cliente_logado is None:
        return Response(
            {
                "erro": "Entre na sua conta para fazer uma reserva.",
                "login_necessario": True,
            },
            status=status.HTTP_401_UNAUTHORIZED
        )

    # Aceite dos termos: sem ele (ou com versão desatualizada) não há reserva.
    try:
        aceites_da_reserva = conferir_aceites(dados.get("aceites"))
    except AceiteInvalido as erro:
        return Response(
            {
                "erro": erro.mensagem,
                "aceites_faltando": erro.faltando,
                "aceites_desatualizados": erro.desatualizados,
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    # Regra de cancelamento desta reserva. A partir da v2 o cliente também
    # marca, à parte, que viu a tabela de multas (cláusula que limita
    # direito pede destaque: CDC, art. 54, § 4º).
    politica = politica_dos_aceites(aceites_da_reserva)

    if politica != POLITICA_V1 and dados.get("politica_aceita") != politica:
        return Response(
            {
                "erro": (
                    "Para reservar, é preciso ler e aceitar a tabela de "
                    "multas de cancelamento."
                ),
                "aceites_faltando": ["politica_cancelamento"],
                "aceites_desatualizados": [],
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        # 1. Validar os dados básicos
        campos_obrigatorios = ["data", "hora_inicio"]

        for campo in campos_obrigatorios:
            if not dados.get(campo):
                return Response(
                    {"erro": f"O campo {campo} é obrigatório."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        convidados = convidados_validos(dados.get("convidados"))

        if convidados is None:
            return Response(
                {"erro": f"Informe a quantidade de convidados (de 1 a {MAX_CONVIDADOS})."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 2. Buscar os preços oficiais
        configuracao = ConfiguracaoReserva.objects.filter(
            pk=1
        ).first()

        if not configuracao:
            return Response(
                {"erro": "A configuração de preços da laje não foi encontrada."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        valor_base = configuracao.valor_base
        valor_hora_extra = configuracao.valor_hora_extra
        taxa_servico = configuracao.taxa_servico

        # Parte dos materiais: já está dentro do valor da festa.
        valor_materiais = (
            Decimal("0.00") if politica == POLITICA_V1
            else min(configuracao.valor_materiais, valor_base)
        )

        # 3. Validar data, horário e horas extras
        data = datetime.strptime(
            dados["data"], "%Y-%m-%d"
        ).date()

        hora_inicio = datetime.strptime(
            dados["hora_inicio"], "%H:%M"
        ).time()

        erro_data = erro_da_data_da_festa(data)

        if erro_data:
            return Response(
                {"erro": erro_data},
                status=status.HTTP_400_BAD_REQUEST
            )

        # O início precisa ser um dos horários oferecidos pelo site
        if not horario_inicio_valido(hora_inicio):
            return Response(
                {"erro": "Horário de início inválido. " + texto_faixa_de_inicio()},
                status=status.HTTP_400_BAD_REQUEST
            )

        horas_extras = int(dados.get("horas_extras", 0))

        if horas_extras < 0:
            return Response(
                {"erro": "A quantidade de horas extras não pode ser negativa."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Reserva padrão de 8 horas, com limite até 05:00
        max_horas_extras = horas_extras_maximas(data, hora_inicio)

        # Se nem as 8 horas base cabem, o horário de início é inválido
        if max_horas_extras < 0:
            return Response(
                {"erro": "Horário de início inválido: a festa passaria do horário limite."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if horas_extras > max_horas_extras:
            return Response(
                {"erro": "A quantidade de horas extras ultrapassa o limite permitido para esse horário."},
                status=status.HTTP_400_BAD_REQUEST
            )

        duracao = DURACAO_BASE_HORAS + horas_extras

        inicio_dt = datetime.combine(data, hora_inicio)
        fim_dt = inicio_dt + timedelta(hours=duracao)
        hora_fim = fim_dt.time()

        # 4. Validar os adicionais
        adicionais_enviados = dados.get("adicionais", [])

        if not isinstance(adicionais_enviados, list):
            return Response(
                {"erro": "A lista de adicionais é inválida."},
                status=status.HTTP_400_BAD_REQUEST
            )

        ids_adicionais = []

        for item in adicionais_enviados:
            if not isinstance(item, dict) or not item.get("id"):
                return Response(
                    {"erro": "Um dos adicionais enviados é inválido."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            ids_adicionais.append(item["id"])

        if len(ids_adicionais) != len(set(ids_adicionais)):
            return Response(
                {"erro": "Existem adicionais duplicados na solicitação."},
                status=status.HTTP_400_BAD_REQUEST
            )

        adicionais = list(
            Adicional.objects.filter(
                id__in=ids_adicionais,
                ativo=True
            )
        )

        if len(adicionais) != len(ids_adicionais):
            return Response(
                {"erro": "Um ou mais adicionais não existem ou estão inativos."},
                status=status.HTTP_400_BAD_REQUEST
            )

        erro_inclusao = erro_de_inclusao(a.id for a in adicionais)

        if erro_inclusao:
            return Response(
                {"erro": erro_inclusao},
                status=status.HTTP_400_BAD_REQUEST
            )

        valor_adicionais = sum(
            (adicional.valor for adicional in adicionais),
            Decimal("0.00")
        )

        # 5. Calcular os valores e validar o cupom
        valor_extras = valor_hora_extra * horas_extras
        valor_desconto = Decimal("0.00")
        cupom = None

        codigo_cupom = dados.get("cupom_codigo")
        codigo_cupom = (
            str(codigo_cupom).strip().upper()
            if codigo_cupom is not None
            else ""
        )

        subtotal = valor_base + valor_extras + valor_adicionais

        if codigo_cupom:
            cupom = Cupom.objects.filter(
                codigo=codigo_cupom
            ).first()

            if not cupom:
                return Response(
                    {"erro": "Cupom não encontrado."},
                    status=status.HTTP_400_BAD_REQUEST
                )

            valor_desconto = cupom.calcular_desconto(subtotal)

        # A taxa de serviço entra depois do desconto: o cupom não a desconta
        valor_total = subtotal - valor_desconto + taxa_servico

        # Só passa pelo Mercado Pago quando há valor a cobrar
        online = pagamento_online_ativo()
        exige_pagamento = online and valor_total > 0

        # 6. Trava a agenda e verifica conflitos de horário
        # (reservas canceladas, expiradas ou com pagamento vencido
        # não bloqueiam o horário)
        travar_agenda()

        # 6.1 Pagamento online: cada pessoa só pode ter UMA reserva
        # aguardando pagamento por vez. Conferido depois da trava: antes
        # dela, pedidos simultâneos passavam todos.
        if online:
            pendente = pendente_valida_do_cliente(cliente_logado)

            if pendente:
                # Devolve a reserva pendente do próprio cliente, com o
                # mesmo link, em vez de criar outra.
                return Response({
                    "sucesso": True,
                    "reaproveitada": True,
                    "codigo_reserva": pendente.codigo_reserva,
                    "status": pendente.status.nome,
                    "pagamento": dados_de_pagamento(pendente),
                    "valores": {
                        "valor_base": str(pendente.valor_base),
                        "valor_adicionais": str(pendente.valor_adicionais),
                        "valor_desconto": str(pendente.valor_desconto),
                        "valor_taxa_servico": str(pendente.valor_taxa_servico),
                        "valor_materiais": str(pendente.valor_materiais),
                        "valor_total": str(pendente.valor_total),
                    },
                }, status=status.HTTP_200_OK)

        # 6.2 O cupom também é conferido depois da trava, pelo mesmo motivo.
        if cupom:
            cupom = Cupom.objects.select_for_update().get(pk=cupom.pk)
            erro_cupom = erro_de_uso_do_cupom(cupom, cliente_logado)

            if erro_cupom:
                return Response(
                    {"erro": erro_cupom},
                    status=status.HTTP_400_BAD_REQUEST
                )

        if existe_dia_bloqueado(inicio_dt, fim_dt):
            return Response(
                {"erro": "Esta data não está disponível para reservas."},
                status=status.HTTP_400_BAD_REQUEST
            )

        if existe_conflito(inicio_dt, fim_dt):
            return Response(
                {"erro": "Já existe uma reserva nesta data."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # 7. Buscar o status ANTES de cadastrar o cliente.
        # Assim, se o status não existir, nenhum cliente fica salvo à toa.
        nome_status = (
            STATUS_AGUARDANDO_PAGAMENTO if exige_pagamento else "CONFIRMADA"
        )

        status_inicial = StatusReserva.objects.filter(
            nome=nome_status
        ).first()

        if not status_inicial:
            return Response(
                {"erro": f"Status {nome_status} não encontrado."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )

        cliente = cliente_logado

        # 8. Criar a reserva com os valores calculados no servidor
        reserva = Reserva.objects.create(
            cliente=cliente,
            status=status_inicial,
            cupom=cupom,
            data_reserva=data,
            hora_inicio=hora_inicio,
            hora_fim=hora_fim,
            valor_base=valor_base,
            valor_desconto=valor_desconto,
            valor_adicionais=valor_adicionais,
            valor_taxa_servico=taxa_servico,
            valor_total=valor_total,
            valor_materiais=valor_materiais,
            politica_cancelamento=politica,
            politica_aceita_em=None if politica == POLITICA_V1 else timezone.now(),
            horas_extras=horas_extras,
            quantidade_convidados=convidados,
            expira_em=calcular_expiracao() if exige_pagamento else None
        )

        # 8.1 Prova do aceite: versão, data, IP e navegador, ligados à reserva.
        registrar_aceites(
            aceites_da_reserva, cliente=cliente, reserva=reserva, request=request
        )

        # 9. Atualizar o contador do cupom com segurança.
        # Com pagamento online o uso só é contado quando o pagamento for
        # aprovado; assim, uma reserva que expira não gasta o cupom.
        if cupom and not exige_pagamento:
            atualizado = Cupom.objects.filter(
                pk=cupom.pk,
                ativo=True,
                uso_atual__lt=F("uso_maximo")
            ).update(
                uso_atual=F("uso_atual") + 1
            )

            if atualizado == 0:
                # Garante o rollback da reserva e de todas
                # as alterações desta transação.
                transaction.set_rollback(True)

                return Response(
                    {"erro": "Este cupom atingiu o limite de utilizações ou foi desativado. Tente novamente."},
                    status=status.HTTP_400_BAD_REQUEST
                )

        # 10. Registrar os adicionais e seus preços
        for adicional in adicionais:
            ReservaAdicional.objects.create(
                reserva=reserva,
                adicional=adicional,
                quantidade=1,
                valor_unitario_momento=adicional.valor,
                valor_total=adicional.valor
            )

        # 11. Gerar o link de pagamento. O valor cobrado é o valor_total
        # que acabou de ser calculado no servidor. Se o Mercado Pago falhar,
        # tudo é desfeito e nenhuma reserva fica no sistema.
        if exige_pagamento:
            try:
                cobranca = mercadopago.criar_order(reserva)
            except MercadoPagoNaoConfigurado:
                logger.error("Mercado Pago sem Access Token configurado.")
                transaction.set_rollback(True)

                return Response(
                    {"erro": "O pagamento online está indisponível no momento. Tente novamente mais tarde."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE
                )
            except mercadopago.MercadoPagoErro as erro:
                logger.error("Falha ao criar a cobrança no Mercado Pago: %s", erro)
                transaction.set_rollback(True)

                return Response(
                    {"erro": "Não foi possível gerar o link de pagamento agora. Tente novamente em instantes."},
                    status=status.HTTP_502_BAD_GATEWAY
                )

            reserva.pagamento_order_id = cobranca["order_id"]
            reserva.pagamento_link = cobranca["checkout_url"]
            reserva.save(
                update_fields=["pagamento_order_id", "pagamento_link"]
            )

        # Sem pagamento online (ou valor zero) a reserva já nasce
        # confirmada: o e-mail de confirmação sai agora.
        if not exige_pagamento:
            agendar_reserva_confirmada(reserva)
            agendar_aviso_admins_nova_reserva(reserva)

        registrar(
            Registro.RESERVA_CRIADA,
            f"Reserva criada pelo cliente para {data_e_hora(data, hora_inicio)}, "
            f"no valor de {dinheiro(valor_total)}. "
            + ("Aguardando pagamento." if exige_pagamento else "Confirmada."),
            reserva=reserva,
            usuario=request.user,
        )

        # 12. Retornar os valores calculados
        return Response({
            "sucesso": True,
            "codigo_reserva": reserva.codigo_reserva,
            "status": reserva.status.nome,
            "pagamento": dados_de_pagamento(reserva),
            "valores": {
                "valor_base": str(valor_base),
                "valor_horas_extras": str(valor_extras),
                "valor_adicionais": str(valor_adicionais),
                "valor_desconto": str(valor_desconto),
                "valor_taxa_servico": str(taxa_servico),
                "valor_materiais": str(valor_materiais),
                "valor_total": str(valor_total)
            },
            "politica_cancelamento": politica
        }, status=status.HTTP_201_CREATED)

    except (KeyError, ValueError, TypeError, OverflowError):
        return Response(
            {
                "erro": (
                    "Os dados enviados são inválidos. "
                    "Confira a data, o horário e as horas extras."
                )
            },
            status=status.HTTP_400_BAD_REQUEST
        )