"""
Rotas do painel do administrador:
- pagamentos: tudo o que entrou e saiu (Mercado Pago e pago por fora);
- relatório: números de um período;
- nova reserva: o administrador cria uma reserva para um cliente
  (por telefone, no balcão), sem cobrança online.
"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from config.autenticacao import TokenComValidade
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.response import Response

from adicionais.inclusoes import erro_de_inclusao
from adicionais.models import Adicional
from clientes.models import Cliente
from clientes.utils import cpf_valido, formatar_cpf
from config.permissions import IsAdminUser
from configuracao_laje.models import ConfiguracaoReserva
from historico.models import Registro
from historico.registro import data_e_hora, dinheiro, registrar
from pagamentos.models import Pagamento

from .disponibilidade import existe_conflito, existe_dia_bloqueado, travar_agenda
from .emails import agendar_aviso_admins_nova_reserva, agendar_reserva_confirmada
from .models import Reserva, ReservaAdicional, StatusReserva
from .regras import (
    DURACAO_BASE_HORAS,
    MAX_CONVIDADOS,
    convidados_validos,
    erro_da_data_da_festa,
    horario_inicio_valido,
    horas_extras_maximas,
    texto_faixa_de_inicio,
)

ZERO = Decimal("0.00")

# Reservas que contam como "fechadas" (vão acontecer ou aconteceram).
STATUS_ATIVOS = ("CONFIRMADA", "ALTERACAO_SOLICITADA", "CANCELAMENTO_SOLICITADO")

# Pagamento registrado pelo administrador (dinheiro, Pix direto etc.):
# não passa pelo Mercado Pago e por isso nunca é devolvido automaticamente.
STATUS_PAGO_POR_FORA = "PAGO_POR_FORA"
FORMAS_POR_FORA = {
    "PIX": "PIX (direto)",
    "DINHEIRO": "Dinheiro",
    "CARTAO": "Cartão (maquininha)",
    "TRANSFERENCIA": "Transferência",
}


def _dinheiro(valor):
    return str(Decimal(valor or 0).quantize(Decimal("0.01")))


def _periodo(request):
    """?inicio=AAAA-MM-DD&fim=AAAA-MM-DD; padrão: o mês atual."""
    hoje = timezone.localdate()
    inicio_padrao = hoje.replace(day=1)
    proximo_mes = (inicio_padrao + timedelta(days=32)).replace(day=1)
    fim_padrao = proximo_mes - timedelta(days=1)

    try:
        inicio = request.query_params.get("inicio")
        fim = request.query_params.get("fim")
        inicio = date.fromisoformat(inicio) if inicio else inicio_padrao
        fim = date.fromisoformat(fim) if fim else fim_padrao
    except ValueError:
        return None

    if fim < inicio or (fim - inicio).days > 366 * 3:
        return None

    return inicio, fim


def _periodo_invalido():
    return Response(
        {"erro": "Período inválido. Use datas AAAA-MM-DD (no máximo 3 anos)."},
        status=status.HTTP_400_BAD_REQUEST,
    )


# --------------------------------------------------------------------------
# Pagamentos
# --------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def pagamentos(request):
    periodo = _periodo(request)

    if periodo is None:
        return _periodo_invalido()

    inicio, fim = periodo
    fuso = timezone.get_current_timezone()
    desde = timezone.make_aware(datetime.combine(inicio, datetime.min.time()), fuso)
    ate = timezone.make_aware(
        datetime.combine(fim + timedelta(days=1), datetime.min.time()), fuso
    )

    consulta = (
        Pagamento.objects.select_related("reserva", "reserva__cliente")
        .filter(data_pagamento__gte=desde, data_pagamento__lt=ate)
        .order_by("-data_pagamento", "-id")
    )

    situacao = request.query_params.get("status")
    if situacao:
        consulta = consulta.filter(status_pagamento=situacao)

    busca = (request.query_params.get("busca") or "").strip()
    if busca:
        consulta = consulta.filter(
            Q(reserva__codigo_reserva__icontains=busca)
            | Q(reserva__cliente__nome__icontains=busca)
            | Q(codigo_transacao__icontains=busca)
        )

    itens = list(consulta[:500])

    recebido = sum((Decimal(p.valor_pago) for p in itens), ZERO)
    devolvido = sum((Decimal(p.valor_reembolsado) for p in itens), ZERO)
    online = sum(
        (Decimal(p.valor_pago) for p in itens if p.codigo_transacao), ZERO
    )

    return Response({
        "inicio": inicio,
        "fim": fim,
        "totais": {
            "recebido": _dinheiro(recebido),
            "devolvido": _dinheiro(devolvido),
            "liquido": _dinheiro(recebido - devolvido),
            "pelo_mercado_pago": _dinheiro(online),
            "por_fora": _dinheiro(recebido - online),
            "quantidade": len(itens),
        },
        "pagamentos": [
            {
                "id": p.id,
                "data": p.data_pagamento,
                "codigo_reserva": p.reserva.codigo_reserva,
                "cliente": p.reserva.cliente.nome,
                "forma": p.forma_pagamento,
                "status": p.status_pagamento,
                "valor_pago": _dinheiro(p.valor_pago),
                "valor_reembolsado": _dinheiro(p.valor_reembolsado),
                "codigo_transacao": p.codigo_transacao or "",
                "pelo_mercado_pago": bool(p.codigo_transacao),
            }
            for p in itens
        ],
    })


# --------------------------------------------------------------------------
# Relatório
# --------------------------------------------------------------------------

@api_view(["GET"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def relatorio(request):
    """Números das reservas com data de evento dentro do período."""
    periodo = _periodo(request)

    if periodo is None:
        return _periodo_invalido()

    inicio, fim = periodo

    reservas = list(
        Reserva.objects.select_related("status", "cupom")
        .filter(data_reserva__gte=inicio, data_reserva__lte=fim)
    )

    por_status = defaultdict(int)
    for r in reservas:
        por_status[r.status.nome] += 1

    ativas = [r for r in reservas if r.status.nome in STATUS_ATIVOS]
    canceladas = [r for r in reservas if r.status.nome == "CANCELADA"]

    faturamento = sum((Decimal(r.valor_total) for r in ativas), ZERO)
    taxas = sum((Decimal(r.taxa_cancelamento or 0) for r in canceladas), ZERO)
    descontos = sum((Decimal(r.valor_desconto or 0) for r in ativas), ZERO)
    taxas_servico = sum((Decimal(r.valor_taxa_servico or 0) for r in ativas), ZERO)

    por_mes = defaultdict(lambda: {"reservas": 0, "valor": ZERO})
    for r in ativas:
        chave = r.data_reserva.strftime("%Y-%m")
        por_mes[chave]["reservas"] += 1
        por_mes[chave]["valor"] += Decimal(r.valor_total)

    por_dia_semana = [0] * 7
    for r in ativas:
        por_dia_semana[r.data_reserva.weekday()] += 1

    adicionais = defaultdict(lambda: {"quantidade": 0, "valor": ZERO})
    for item in ReservaAdicional.objects.select_related("adicional").filter(
        reserva__in=ativas
    ):
        adicionais[item.adicional.nome]["quantidade"] += item.quantidade
        adicionais[item.adicional.nome]["valor"] += Decimal(item.valor_total)

    cupons = defaultdict(lambda: {"usos": 0, "desconto": ZERO})
    for r in ativas:
        if r.cupom_id:
            cupons[r.cupom.codigo]["usos"] += 1
            cupons[r.cupom.codigo]["desconto"] += Decimal(r.valor_desconto or 0)

    horarios = defaultdict(int)
    for r in ativas:
        horarios[r.hora_inicio.strftime("%H:%M")] += 1

    return Response({
        "inicio": inicio,
        "fim": fim,
        "resumo": {
            "reservas": len(ativas),
            "canceladas": len(canceladas),
            "faturamento": _dinheiro(faturamento),
            "ticket_medio": _dinheiro(
                faturamento / len(ativas) if ativas else ZERO
            ),
            "taxas_de_cancelamento": _dinheiro(taxas),
            "descontos": _dinheiro(descontos),
            "taxas_de_servico": _dinheiro(taxas_servico),
            "horas_extras": sum(r.horas_extras or 0 for r in ativas),
            "convidados": sum(r.quantidade_convidados or 0 for r in ativas),
        },
        "por_status": dict(por_status),
        "por_mes": [
            {"mes": mes, "reservas": d["reservas"], "valor": _dinheiro(d["valor"])}
            for mes, d in sorted(por_mes.items())
        ],
        "por_dia_semana": por_dia_semana,
        "horarios": [
            {"horario": h, "reservas": n} for h, n in sorted(horarios.items())
        ],
        "adicionais": sorted(
            (
                {"nome": nome, "quantidade": d["quantidade"],
                 "valor": _dinheiro(d["valor"])}
                for nome, d in adicionais.items()
            ),
            key=lambda a: (-a["quantidade"], a["nome"]),
        ),
        "cupons": sorted(
            (
                {"codigo": c, "usos": d["usos"], "desconto": _dinheiro(d["desconto"])}
                for c, d in cupons.items()
            ),
            key=lambda c: (-c["usos"], c["codigo"]),
        ),
    })


# --------------------------------------------------------------------------
# Nova reserva pelo administrador
# --------------------------------------------------------------------------

class _Recusa(Exception):
    def __init__(self, mensagem):
        super().__init__(mensagem)
        self.mensagem = mensagem


def _texto(dados, campo, limite):
    valor = dados.get(campo)
    if not isinstance(valor, str) or not valor.strip():
        return ""
    return valor.strip()[:limite]


def _cliente_da_reserva(dados):
    """Acha o cliente pelo CPF ou cadastra um novo (sem conta no site)."""
    bruto = dados.get("cliente")
    if not isinstance(bruto, dict):
        raise _Recusa("Informe os dados do cliente.")

    nome = _texto(bruto, "nome", 150)
    cpf = _texto(bruto, "cpf", 20)
    telefone = _texto(bruto, "telefone", 20)
    email = _texto(bruto, "email", 254).lower()

    if not cpf_valido(cpf):
        raise _Recusa("CPF inválido.")

    cpf = formatar_cpf(cpf)
    cliente = Cliente.objects.filter(cpf=cpf).first()

    if cliente is not None:
        return cliente

    if not nome or not telefone or not email or "@" not in email:
        raise _Recusa(
            "Cliente novo: informe nome, telefone e e-mail."
        )

    if Cliente.objects.filter(email__iexact=email).exists():
        raise _Recusa(
            "Este e-mail já pertence a outro cliente (com outro CPF)."
        )

    return Cliente.objects.create(
        nome=nome, cpf=cpf, telefone=telefone, email=email
    )


def _ler_reserva(dados):
    try:
        data = date.fromisoformat(str(dados.get("data")))
        inicio = datetime.strptime(str(dados.get("hora_inicio")), "%H:%M").time()
    except ValueError:
        raise _Recusa("Informe a data (AAAA-MM-DD) e o horário (HH:MM).")

    erro_data = erro_da_data_da_festa(data)
    if erro_data:
        raise _Recusa(erro_data)

    if not horario_inicio_valido(inicio):
        raise _Recusa("Horário de início inválido. " + texto_faixa_de_inicio())

    horas = dados.get("horas_extras", 0)
    if isinstance(horas, bool):
        raise _Recusa("Quantidade de horas extras inválida.")
    try:
        horas = int(horas or 0)
    except (TypeError, ValueError, OverflowError):
        raise _Recusa("Quantidade de horas extras inválida.")

    if horas < 0 or horas > horas_extras_maximas(data, inicio):
        raise _Recusa(
            "Essa quantidade de horas extras passa do horário limite."
        )

    convidados = convidados_validos(dados.get("convidados"))
    if convidados is None:
        raise _Recusa(f"Informe os convidados (de 1 a {MAX_CONVIDADOS}).")

    ids = dados.get("adicionais") or []
    if not isinstance(ids, list):
        raise _Recusa("A lista de adicionais é inválida.")
    try:
        ids = {int(i) for i in ids if not isinstance(i, bool)}
    except (TypeError, ValueError, OverflowError):
        raise _Recusa("Um dos adicionais é inválido.")

    adicionais = list(Adicional.objects.filter(id__in=ids, ativo=True))
    if len(adicionais) != len(ids):
        raise _Recusa("Um ou mais adicionais não existem ou estão inativos.")

    erro_inclusao = erro_de_inclusao(ids)
    if erro_inclusao:
        raise _Recusa(erro_inclusao)

    desconto = dados.get("desconto") or 0
    try:
        desconto = Decimal(str(desconto)).quantize(Decimal("0.01"))
    except Exception:
        raise _Recusa("Desconto inválido.")
    if desconto < 0:
        raise _Recusa("O desconto não pode ser negativo.")

    cobranca = dados.get("cobranca") or "SEM_COBRANCA"
    if cobranca not in ("SEM_COBRANCA", "PAGO_POR_FORA"):
        raise _Recusa("Forma de cobrança inválida.")

    forma = dados.get("forma_pagamento") or ""
    if cobranca == "PAGO_POR_FORA" and forma not in FORMAS_POR_FORA:
        raise _Recusa("Escolha como o cliente pagou.")

    return {
        "data": data,
        "inicio": inicio,
        "horas": horas,
        "convidados": convidados,
        "adicionais": adicionais,
        "desconto": desconto,
        "cobranca": cobranca,
        "forma": forma,
        "observacao": _texto(dados, "observacao", 1000),
    }


@api_view(["POST"])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
@transaction.atomic
def nova_reserva(request):
    """
    Cria uma reserva já CONFIRMADA, sem cobrança pelo Mercado Pago.
    O valor é calculado pelos preços atuais; o administrador pode dar um
    desconto em reais e registrar que o cliente pagou por fora.
    """
    dados = request.data if isinstance(request.data, dict) else {}

    try:
        pedido = _ler_reserva(dados)

        configuracao = ConfiguracaoReserva.objects.filter(pk=1).first()
        if configuracao is None:
            raise _Recusa("A configuração de preços não foi encontrada.")

        inicio_dt = datetime.combine(pedido["data"], pedido["inicio"])
        fim_dt = inicio_dt + timedelta(hours=DURACAO_BASE_HORAS + pedido["horas"])

        travar_agenda()

        if existe_dia_bloqueado(inicio_dt, fim_dt):
            raise _Recusa("Esta data está bloqueada. Libere o dia antes.")

        if existe_conflito(inicio_dt, fim_dt):
            raise _Recusa("Já existe uma reserva nesta data.")

        valor_base = Decimal(configuracao.valor_base)
        valor_extras = Decimal(configuracao.valor_hora_extra) * pedido["horas"]
        valor_adicionais = sum(
            (Decimal(a.valor) for a in pedido["adicionais"]), ZERO
        )
        subtotal = valor_base + valor_extras + valor_adicionais
        desconto = min(pedido["desconto"], subtotal)
        # Taxa de serviço: vem marcada; o administrador pode tirar numa
        # reserva combinada por fora. O desconto não a reduz.
        cobrar_taxa = dados.get("cobrar_taxa_servico", True) is not False
        taxa_servico = Decimal(configuracao.taxa_servico) if cobrar_taxa else ZERO
        total = subtotal - desconto + taxa_servico

        if dados.get("simular") is True:
            # Só a prévia do valor, para o formulário do painel.
            transaction.set_rollback(True)
            return Response({
                "valor_base": _dinheiro(valor_base),
                "valor_horas_extras": _dinheiro(valor_extras),
                "valor_adicionais": _dinheiro(valor_adicionais),
                "desconto": _dinheiro(desconto),
                "valor_taxa_servico": _dinheiro(taxa_servico),
                "valor_total": _dinheiro(total),
                "horario_fim": fim_dt.strftime("%H:%M"),
            })

        cliente = _cliente_da_reserva(dados)

        confirmada = StatusReserva.objects.filter(nome="CONFIRMADA").first()
        if confirmada is None:
            raise _Recusa("Status CONFIRMADA não encontrado.")
    except _Recusa as recusa:
        transaction.set_rollback(True)
        return Response(
            {"erro": recusa.mensagem}, status=status.HTTP_400_BAD_REQUEST
        )

    autor = request.user.get_username()
    nota = f"Reserva criada pelo administrador ({autor})."
    if pedido["cobranca"] == "SEM_COBRANCA":
        nota += " Sem cobrança registrada."
    if pedido["observacao"]:
        nota += f"\n{pedido['observacao']}"

    # Fica na política v1 (padrão): quem reserva por fora não viu nem aceitou
    # a tabela de multas da v2 no site (RN-206).
    reserva = Reserva.objects.create(
        cliente=cliente,
        status=confirmada,
        data_reserva=pedido["data"],
        hora_inicio=pedido["inicio"],
        hora_fim=fim_dt.time(),
        valor_base=valor_base,
        valor_desconto=desconto,
        valor_adicionais=valor_adicionais,
        valor_taxa_servico=taxa_servico,
        valor_total=total,
        horas_extras=pedido["horas"],
        quantidade_convidados=pedido["convidados"],
        observacao=nota,
    )

    for adicional in pedido["adicionais"]:
        ReservaAdicional.objects.create(
            reserva=reserva,
            adicional=adicional,
            quantidade=1,
            valor_unitario_momento=adicional.valor,
            valor_total=adicional.valor,
        )

    if pedido["cobranca"] == "PAGO_POR_FORA" and total > 0:
        Pagamento.objects.create(
            reserva=reserva,
            forma_pagamento=FORMAS_POR_FORA[pedido["forma"]],
            status_pagamento=STATUS_PAGO_POR_FORA,
            valor_pago=total,
            data_pagamento=timezone.now(),
        )

    if pedido["cobranca"] == "PAGO_POR_FORA":
        cobranca = f"Pago por fora ({FORMAS_POR_FORA[pedido['forma']]})."
    else:
        cobranca = "Sem cobrança registrada."

    registrar(
        Registro.RESERVA_CRIADA,
        "Reserva criada pelo administrador para "
        f"{data_e_hora(pedido['data'], pedido['inicio'])}, no valor de "
        f"{dinheiro(total)}. {cobranca}",
        reserva=reserva,
        usuario=request.user,
    )

    agendar_reserva_confirmada(reserva)
    agendar_aviso_admins_nova_reserva(reserva, exceto=request.user)

    return Response(
        {
            "mensagem": f"Reserva {reserva.codigo_reserva} criada e confirmada.",
            "codigo_reserva": reserva.codigo_reserva,
            "valor_total": _dinheiro(total),
        },
        status=status.HTTP_201_CREATED,
    )
