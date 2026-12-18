"""
Alteração de uma reserva confirmada pelo cliente: data, horário, horas
extras e adicionais.

Regras de valor (calculadas sempre no servidor):
- horas extras a mais custam o preço ATUAL da hora extra; horas extras a
  menos devolvem o preço que o cliente PAGOU por hora;
- adicionais novos custam o preço ATUAL; adicionais retirados devolvem o
  que o cliente PAGOU por eles;
- o desconto do cupom continua o mesmo valor em reais.

Fluxo:
- diferença a pagar (com pagamento online ligado): o cliente paga pelo
  Mercado Pago em até 30 minutos; só depois o pedido vai ao administrador;
- sem diferença a pagar: o pedido vai direto ao administrador;
- aprovado com diferença a devolver: devolve pelo Mercado Pago;
- rejeitado depois de pagar a diferença: devolve a diferença.

Enquanto o pedido está em andamento, a NOVA data fica segura na agenda.
"""
import logging
from datetime import datetime, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from adicionais.inclusoes import erro_de_inclusao
from adicionais.models import Adicional
from configuracao_laje.models import ConfiguracaoReserva
from historico.models import Registro
from historico.registro import data_e_hora, dinheiro, registrar
from pagamentos import mercadopago, reembolso
from pagamentos.models import Pagamento

from .acoes import ErroDeRegra, devolver_ao_cliente
from .disponibilidade import existe_conflito, existe_dia_bloqueado, travar_agenda
from .models import PedidoAlteracao, ReservaAdicional, StatusReserva
from .pagamento_reserva import pagamento_online_ativo
from .regras import (
    DURACAO_BASE_HORAS,
    calcular_expiracao,
    erro_da_data_da_festa,
    horario_inicio_valido,
    horas_extras_maximas,
    texto_faixa_de_inicio,
)

logger = logging.getLogger(__name__)

CENTAVOS = Decimal("0.01")
ZERO = Decimal("0.00")


def _dinheiro(valor):
    return str(Decimal(valor).quantize(CENTAVOS))


def _status(nome):
    status = StatusReserva.objects.filter(nome=nome).first()

    if status is None:
        raise ErroDeRegra(f"Status {nome} não encontrado.", 500)

    return status


# --------------------------------------------------------------------------
# Preços
# --------------------------------------------------------------------------

def _preco_hora_extra_atual():
    configuracao = ConfiguracaoReserva.objects.filter(pk=1).first()

    if configuracao is None:
        raise ErroDeRegra(
            "A configuração de preços da laje não foi encontrada.", 500
        )

    return Decimal(configuracao.valor_hora_extra)


def _preco_hora_extra_paga(reserva):
    """Quanto o cliente pagou por hora extra nesta reserva."""
    horas = reserva.horas_extras or 0

    if horas > 0:
        pago = (
            Decimal(reserva.valor_total)
            + Decimal(reserva.valor_desconto or 0)
            - Decimal(reserva.valor_base or 0)
            - Decimal(reserva.valor_adicionais or 0)
            - Decimal(reserva.valor_taxa_servico or 0)
        )
        preco = (pago / horas).quantize(CENTAVOS)

        if preco > 0:
            return preco

    return _preco_hora_extra_atual()


# --------------------------------------------------------------------------
# Leitura e validação do pedido
# --------------------------------------------------------------------------

def _ler_data_e_horario(reserva, nova_data, novo_inicio):
    nova_data = nova_data or reserva.data_reserva.isoformat()
    novo_inicio = novo_inicio or reserva.hora_inicio.strftime("%H:%M")

    try:
        data = datetime.strptime(str(nova_data), "%Y-%m-%d").date()
        inicio = datetime.strptime(str(novo_inicio), "%H:%M").time()
    except ValueError:
        raise ErroDeRegra(
            "Data ou horário inválido. "
            "Use AAAA-MM-DD para a data e HH:MM para o horário."
        )

    if data < timezone.localdate():
        raise ErroDeRegra("A nova data não pode ser no passado.")

    erro_data = erro_da_data_da_festa(data)
    if erro_data:
        raise ErroDeRegra(erro_data)

    # O horário que a reserva já tem continua valendo mesmo que a faixa
    # de horários do painel tenha mudado depois.
    if inicio != reserva.hora_inicio and not horario_inicio_valido(inicio):
        raise ErroDeRegra(
            "Horário de início inválido. " + texto_faixa_de_inicio()
        )

    return data, inicio


def _ler_horas_extras(reserva, valor, data, inicio):
    if valor is None or valor == "":
        horas = reserva.horas_extras or 0
    else:
        if isinstance(valor, bool):
            raise ErroDeRegra("Quantidade de horas extras inválida.")

        try:
            horas = int(valor)
        except (TypeError, ValueError, OverflowError):
            raise ErroDeRegra("Quantidade de horas extras inválida.")

        if horas < 0:
            raise ErroDeRegra(
                "A quantidade de horas extras não pode ser negativa."
            )

    if horas > horas_extras_maximas(data, inicio):
        raise ErroDeRegra(
            "Com esse horário de início e essas horas extras, a festa "
            "passaria do horário limite. Escolha um início mais cedo ou "
            "menos horas extras."
        )

    return horas


def _ler_adicionais(reserva, ids):
    """
    Devolve (incluidos, removidos) como listas de {"id", "nome", "valor"}.
    Adicionais que a reserva já tem podem ser mantidos mesmo que tenham
    sido desativados depois; os novos precisam estar ativos.
    """
    atuais = {
        item.adicional_id: item
        for item in ReservaAdicional.objects.filter(
            reserva=reserva
        ).select_related("adicional")
    }

    if ids is None:
        return [], []

    if not isinstance(ids, list):
        raise ErroDeRegra("A lista de adicionais é inválida.")

    escolhidos = set()

    for item in ids:
        if isinstance(item, dict):
            item = item.get("id")

        if isinstance(item, bool):
            raise ErroDeRegra("Um dos adicionais enviados é inválido.")

        try:
            escolhidos.add(int(item))
        except (TypeError, ValueError, OverflowError):
            raise ErroDeRegra("Um dos adicionais enviados é inválido.")

    novos_ids = escolhidos - set(atuais)

    novos = list(Adicional.objects.filter(id__in=novos_ids, ativo=True))

    if len(novos) != len(novos_ids):
        raise ErroDeRegra(
            "Um ou mais adicionais não existem ou estão indisponíveis."
        )

    # Um par que a reserva já tinha continua como está.
    erro_inclusao = erro_de_inclusao(escolhidos, ja_contratados=atuais)

    if erro_inclusao:
        raise ErroDeRegra(erro_inclusao)

    incluidos = [
        {"id": a.id, "nome": a.nome, "valor": _dinheiro(a.valor)}
        for a in sorted(novos, key=lambda a: a.nome)
    ]

    removidos = [
        {
            "id": adicional_id,
            "nome": item.adicional.nome,
            "valor": _dinheiro(item.valor_total),
        }
        for adicional_id, item in sorted(
            atuais.items(), key=lambda par: par[1].adicional.nome
        )
        if adicional_id not in escolhidos
    ]

    return incluidos, removidos


def _desconto_que_continua(reserva, retirado, acrescimo):
    """
    Desconto do cupom depois da alteração.

    O cupom vale para a reserva inteira: é aplicado de novo, pela regra
    dele, sobre o que a reserva passa a ter. Assim o total é sempre "itens
    menos o cupom", em qualquer ordem de pedidos, e tirar um item devolve
    só o que o cliente pagou por ele.
    """
    desconto = Decimal(reserva.valor_desconto or 0)

    if desconto <= 0 or (retirado <= 0 and acrescimo <= 0):
        return desconto

    bruto = (
        Decimal(reserva.valor_total) + desconto
        - Decimal(reserva.valor_taxa_servico or 0)
    )
    bruto_novo = max(bruto - retirado + acrescimo, ZERO)

    if reserva.cupom_id:
        return reserva.cupom.calcular_desconto(bruto_novo)

    # Cupom apagado: mantém a mesma proporção de desconto.
    if bruto <= 0:
        return ZERO

    return min(desconto * bruto_novo / bruto, bruto_novo).quantize(CENTAVOS)


def calcular(reserva, dados):
    """
    Confere o pedido e calcula o novo valor. Não grava nada.
    `dados` pode trazer nova_data, novo_horario_inicio, horas_extras e
    adicionais (lista de ids); o que não vier continua como está.
    """
    if not isinstance(dados, dict):
        raise ErroDeRegra("Dados inválidos.")

    if reserva.status.nome != "CONFIRMADA":
        raise ErroDeRegra(
            "Não é possível solicitar a alteração. "
            "Somente reservas confirmadas podem ser alteradas."
        )

    if reserva.data_reserva < timezone.localdate():
        raise ErroDeRegra(
            "Não é possível alterar uma reserva de data passada."
        )

    data, inicio = _ler_data_e_horario(
        reserva, dados.get("nova_data"), dados.get("novo_horario_inicio")
    )
    horas = _ler_horas_extras(reserva, dados.get("horas_extras"), data, inicio)
    incluidos, removidos = _ler_adicionais(reserva, dados.get("adicionais"))

    horas_atuais = reserva.horas_extras or 0

    mudou = (
        data != reserva.data_reserva
        or inicio != reserva.hora_inicio
        or horas != horas_atuais
        or incluidos
        or removidos
    )

    if not mudou:
        raise ErroDeRegra("Nenhuma mudança foi escolhida.")

    # Preço cheio do que entra (o de hoje) e do que sai (o que foi cobrado,
    # antes do cupom). O cupom é recalculado logo abaixo.
    acrescimo = sum((Decimal(a["valor"]) for a in incluidos), ZERO)
    retirado = sum((Decimal(a["valor"]) for a in removidos), ZERO)

    if horas > horas_atuais:
        acrescimo += (horas - horas_atuais) * _preco_hora_extra_atual()
    elif horas < horas_atuais:
        retirado += (horas_atuais - horas) * _preco_hora_extra_paga(reserva)

    valor_atual = Decimal(reserva.valor_total)
    desconto_atual = Decimal(reserva.valor_desconto or 0)
    taxa = Decimal(reserva.valor_taxa_servico or 0)
    desconto_novo = _desconto_que_continua(reserva, retirado, acrescimo)

    # Devolver o preço cheio de um item que teve desconto, sem recalcular
    # o cupom, deixaria a reserva mais barata do que deveria (até de graça).
    valor_novo = (
        valor_atual + acrescimo - retirado + (desconto_atual - desconto_novo)
    )
    valor_novo = max(valor_novo, taxa, ZERO).quantize(CENTAVOS)

    inicio_dt = datetime.combine(data, inicio)
    fim_dt = inicio_dt + timedelta(hours=DURACAO_BASE_HORAS + horas)

    return {
        "nova_data": data,
        "novo_inicio": inicio,
        "novo_fim": fim_dt.time(),
        "inicio_dt": inicio_dt,
        "fim_dt": fim_dt,
        "horas_extras": horas,
        "incluidos": incluidos,
        "removidos": removidos,
        "valor_atual": valor_atual,
        "valor_novo": valor_novo,
        "diferenca": valor_novo - valor_atual,
        "desconto_novo": desconto_novo,
    }


def _conferir_agenda(reserva, inicio_dt, fim_dt):
    if existe_dia_bloqueado(inicio_dt, fim_dt):
        raise ErroDeRegra(
            "A nova data escolhida está bloqueada. Escolha outra data."
        )

    if existe_conflito(inicio_dt, fim_dt, excluir_id=reserva.id):
        raise ErroDeRegra(
            "A nova data escolhida já está reservada. Escolha outra data."
        )


def resumo_do_calculo(calculo):
    return {
        "nova_data": calculo["nova_data"].isoformat(),
        "novo_horario_inicio": calculo["novo_inicio"].strftime("%H:%M"),
        "novo_horario_fim": calculo["novo_fim"].strftime("%H:%M"),
        "horas_extras": calculo["horas_extras"],
        "adicionais_incluidos": calculo["incluidos"],
        "adicionais_removidos": calculo["removidos"],
        "valor_atual": _dinheiro(calculo["valor_atual"]),
        "valor_novo": _dinheiro(calculo["valor_novo"]),
        "diferenca": _dinheiro(calculo["diferenca"]),
    }


def previa(reserva, dados):
    """O que o cliente vê antes de confirmar o pedido."""
    calculo = calcular(reserva, dados)
    _conferir_agenda(reserva, calculo["inicio_dt"], calculo["fim_dt"])

    resposta = resumo_do_calculo(calculo)
    resposta["paga_diferenca_agora"] = bool(
        calculo["diferenca"] > 0 and pagamento_online_ativo()
    )
    return resposta


# --------------------------------------------------------------------------
# Pedido
# --------------------------------------------------------------------------

def pedido_ativo(reserva, pedidos=None):
    """
    Pedido em andamento (vencidos sem pagamento não contam).

    `pedidos`: lista já carregada dos pedidos da reserva (do mais novo ao
    mais antigo), para listas de reservas não consultarem uma a uma.
    """
    agora = timezone.now()

    if pedidos is None:
        candidatos = reserva.pedidos_alteracao.filter(
            situacao__in=PedidoAlteracao.ATIVOS
        )
    else:
        candidatos = [
            p for p in pedidos if p.situacao in PedidoAlteracao.ATIVOS
        ]

    for pedido in candidatos:
        if pedido.pagamento_vencido(agora):
            pedido.situacao = PedidoAlteracao.EXPIRADO
            pedido.save(update_fields=["situacao"])
            continue

        return pedido

    return None


def _marcar_reserva_em_analise(reserva, pedido):
    """A reserva fica ALTERACAO_SOLICITADA enquanto o adm decide."""
    reserva.status = _status("ALTERACAO_SOLICITADA")
    reserva.nova_data_solicitada = pedido.nova_data
    reserva.novo_horario_inicio_solicitado = pedido.novo_inicio
    reserva.novo_horario_fim_solicitado = pedido.novo_fim
    reserva.save(update_fields=[
        "status",
        "nova_data_solicitada",
        "novo_horario_inicio_solicitado",
        "novo_horario_fim_solicitado",
    ])


def _limpar_pedido_da_reserva(reserva):
    reserva.nova_data_solicitada = None
    reserva.novo_horario_inicio_solicitado = None
    reserva.novo_horario_fim_solicitado = None


def pedir(reserva, dados, usuario=None):
    """
    Cria o pedido. Deve rodar numa transação, com a reserva travada.
    Se o Mercado Pago falhar ao gerar a cobrança, nada fica gravado.
    """
    ativo = pedido_ativo(reserva)

    if ativo is not None and ativo.situacao == PedidoAlteracao.PENDENTE:
        raise ErroDeRegra(
            "Esta reserva já tem um pedido de alteração aguardando o "
            "administrador."
        )

    calculo = calcular(reserva, dados)

    if ativo is not None:
        # Pedido anterior ainda sem pagamento: o cliente mudou de ideia.
        # Se ele pagar o link antigo mesmo assim, o valor é devolvido.
        ativo.situacao = PedidoAlteracao.CANCELADO
        ativo.decidido_em = timezone.now()
        ativo.save(update_fields=["situacao", "decidido_em"])

    travar_agenda()
    _conferir_agenda(reserva, calculo["inicio_dt"], calculo["fim_dt"])

    paga_agora = calculo["diferenca"] > 0 and pagamento_online_ativo()

    with transaction.atomic():
        pedido = PedidoAlteracao.objects.create(
            reserva=reserva,
            situacao=(
                PedidoAlteracao.AGUARDANDO_PAGAMENTO
                if paga_agora else PedidoAlteracao.PENDENTE
            ),
            data_anterior=reserva.data_reserva,
            inicio_anterior=reserva.hora_inicio,
            fim_anterior=reserva.hora_fim,
            horas_extras_anteriores=reserva.horas_extras or 0,
            nova_data=calculo["nova_data"],
            novo_inicio=calculo["novo_inicio"],
            novo_fim=calculo["novo_fim"],
            novas_horas_extras=calculo["horas_extras"],
            adicionais_incluidos=calculo["incluidos"],
            adicionais_removidos=calculo["removidos"],
            valor_anterior=calculo["valor_atual"],
            valor_novo=calculo["valor_novo"],
            diferenca=calculo["diferenca"],
            novo_valor_desconto=calculo["desconto_novo"],
            expira_em=calcular_expiracao() if paga_agora else None,
        )

        if paga_agora:
            try:
                cobranca = mercadopago.criar_order(
                    reserva,
                    valor=calculo["diferenca"],
                    referencia=pedido.codigo_cobranca,
                    titulo=(
                        f"Alteração da reserva {reserva.codigo_reserva} "
                        "- Laje do Modesto"
                    ),
                )
            except mercadopago.MercadoPagoNaoConfigurado:
                logger.error("Mercado Pago sem Access Token configurado.")
                raise ErroDeRegra(
                    "O pagamento online está indisponível no momento. "
                    "Tente novamente mais tarde.",
                    503,
                )
            except mercadopago.MercadoPagoErro as erro:
                logger.error("Falha ao cobrar a diferença: %s", erro)
                raise ErroDeRegra(
                    "Não foi possível gerar o pagamento da diferença agora. "
                    "Tente novamente em instantes.",
                    502,
                )

            pedido.pagamento_order_id = cobranca["order_id"]
            pedido.pagamento_link = cobranca["checkout_url"]
            pedido.save(
                update_fields=["pagamento_order_id", "pagamento_link"]
            )

    if not paga_agora:
        _marcar_reserva_em_analise(reserva, pedido)

    registrar(
        Registro.ALTERACAO_PEDIDA,
        f"Cliente pediu alteração. {resumo_do_pedido(pedido)} "
        + (
            "Aguardando o pagamento da diferença."
            if paga_agora else "Enviado ao administrador."
        ),
        reserva=reserva, usuario=usuario,
    )

    resposta = {
        "codigo_reserva": reserva.codigo_reserva,
        "status": reserva.status.nome,
        "alteracao": dados_do_pedido(pedido),
    }

    if paga_agora:
        from .pagamento_reserva import chave_de_acompanhamento

        resposta["mensagem"] = (
            "Pague a diferença para enviar o pedido ao administrador."
        )
        resposta["acompanhamento"] = chave_de_acompanhamento(reserva)
    else:
        resposta["mensagem"] = "Solicitação de alteração enviada com sucesso."

    return resposta


def dados_do_pedido(pedido, pagamentos=None):
    """Antes e depois do pedido, para o cliente e para o administrador."""
    dados = {
        "id": pedido.id,
        "situacao": pedido.situacao,
        "antes": {
            "data": pedido.data_anterior.isoformat(),
            "horario_inicio": pedido.inicio_anterior.strftime("%H:%M"),
            "horario_fim": pedido.fim_anterior.strftime("%H:%M"),
            "horas_extras": pedido.horas_extras_anteriores,
            "valor": _dinheiro(pedido.valor_anterior),
        },
        "depois": {
            "data": pedido.nova_data.isoformat(),
            "horario_inicio": pedido.novo_inicio.strftime("%H:%M"),
            "horario_fim": pedido.novo_fim.strftime("%H:%M"),
            "horas_extras": pedido.novas_horas_extras,
            "valor": _dinheiro(pedido.valor_novo),
        },
        "adicionais_incluidos": pedido.adicionais_incluidos,
        "adicionais_removidos": pedido.adicionais_removidos,
        "diferenca": _dinheiro(pedido.diferenca),
        "diferenca_paga": diferenca_ja_paga(pedido, pagamentos),
        "criado_em": pedido.criado_em,
    }

    if (
        pedido.situacao == PedidoAlteracao.AGUARDANDO_PAGAMENTO
        and not pedido.pagamento_vencido()
    ):
        dados["pagamento"] = {
            "link": pedido.pagamento_link,
            "expira_em": pedido.expira_em,
        }

    return dados


def diferenca_ja_paga(pedido, pagamentos=None):
    """`pagamentos`: lista já carregada dos pagamentos da reserva."""
    if not pedido.pagamento_order_id:
        return False

    if pagamentos is not None:
        return any(
            p.codigo_transacao == pedido.pagamento_order_id
            and p.status_pagamento in ("APROVADO", "REEMBOLSADO_PARCIAL")
            for p in pagamentos
        )

    return Pagamento.objects.filter(
        codigo_transacao=pedido.pagamento_order_id,
        status_pagamento__in=("APROVADO", "REEMBOLSADO_PARCIAL"),
    ).exists()


# --------------------------------------------------------------------------
# Pagamento da diferença (chamado pelo aviso do Mercado Pago)
# --------------------------------------------------------------------------

def resumo_do_pedido(pedido):
    """Antes → depois do pedido, em uma linha, para o histórico."""
    partes = []

    antes = data_e_hora(pedido.data_anterior, pedido.inicio_anterior)
    depois = data_e_hora(pedido.nova_data, pedido.novo_inicio)
    if antes != depois:
        partes.append(f"Data: {antes} → {depois}")

    if pedido.horas_extras_anteriores != pedido.novas_horas_extras:
        partes.append(
            f"Horas extras: {pedido.horas_extras_anteriores} → "
            f"{pedido.novas_horas_extras}"
        )

    if pedido.adicionais_incluidos:
        nomes = ", ".join(a["nome"] for a in pedido.adicionais_incluidos)
        partes.append(f"Inclui: {nomes}")

    if pedido.adicionais_removidos:
        nomes = ", ".join(a["nome"] for a in pedido.adicionais_removidos)
        partes.append(f"Remove: {nomes}")

    partes.append(
        f"Valor: {dinheiro(pedido.valor_anterior)} → "
        f"{dinheiro(pedido.valor_novo)}"
    )

    return "; ".join(partes) + "."


def processar_pagamento_do_pedido(pedido, info, registrar_pagamento):
    """
    `registrar_pagamento(reserva, info, situacao, valor, reembolsado)`
    vem de pagamentos.confirmacao. Devolve um texto com o resultado.
    Deve rodar numa transação com a agenda travada.
    """
    reserva = pedido.reserva

    if info["external_reference"] != pedido.codigo_cobranca:
        logger.error("Order %s não pertence ao pedido %s.", info["order_id"], pedido.id)
        return "divergente"

    if info["pago"]:
        # Aviso repetido: o pagamento desta cobrança já foi registrado.
        if Pagamento.objects.filter(
            codigo_transacao=info["order_id"]
        ).exists():
            return "ja_processada"

        if pedido.situacao in (
            PedidoAlteracao.PENDENTE,
            PedidoAlteracao.APROVADO,
            PedidoAlteracao.REJEITADO,
        ):
            return "ja_processada"

        if info["valor_pago"] < Decimal(pedido.diferenca):
            logger.error("Valor pago menor que a diferença do pedido %s.", pedido.id)
            return "divergente"

        inicio_dt = datetime.combine(pedido.nova_data, pedido.novo_inicio)
        fim_dt = datetime.combine(pedido.nova_data, pedido.novo_fim)
        if fim_dt <= inicio_dt:
            fim_dt += timedelta(days=1)

        ainda_da = (
            pedido.situacao != PedidoAlteracao.CANCELADO
            and reserva.status.nome == "CONFIRMADA"
            and outro_pedido_aguardando(reserva, pedido) is None
            and pedido_ativo_de_outro(reserva, pedido) is None
            and not existe_dia_bloqueado(inicio_dt, fim_dt)
            and not existe_conflito(inicio_dt, fim_dt, excluir_id=reserva.id)
        )

        if not ainda_da:
            # Pagou depois do prazo e a data já foi ocupada (ou a reserva
            # mudou): devolve a diferença inteira.
            mercadopago.reembolsar_order(
                info["order_id"], referencia=f"alteracao-invalida:{pedido.id}"
            )
            registrar_pagamento(
                reserva, info, "REEMBOLSADO",
                info["valor_pago"], info["valor_pago"],
            )
            pedido.situacao = PedidoAlteracao.CANCELADO
            pedido.decidido_em = timezone.now()
            pedido.save(update_fields=["situacao", "decidido_em"])
            registrar(
                Registro.ALTERACAO_DEVOLVIDA,
                f"Diferença de {dinheiro(info['valor_pago'])} paga quando o "
                "pedido já não valia (data ocupada ou pedido trocado). "
                "Valor devolvido pelo Mercado Pago.",
                reserva=reserva, origem=Registro.MERCADO_PAGO,
            )
            return "reembolsada"

        registrar_pagamento(reserva, info, "APROVADO", info["valor_pago"], 0)
        pedido.situacao = PedidoAlteracao.PENDENTE
        pedido.expira_em = None
        pedido.save(update_fields=["situacao", "expira_em"])
        _marcar_reserva_em_analise(reserva, pedido)
        registrar(
            Registro.ALTERACAO_PAGA,
            f"Diferença de {dinheiro(info['valor_pago'])} paga pelo Mercado "
            "Pago. Pedido enviado ao administrador.",
            reserva=reserva, origem=Registro.MERCADO_PAGO,
        )
        return "alteracao_paga"

    if (
        info["status"] in ("canceled", "expired")
        and pedido.situacao == PedidoAlteracao.AGUARDANDO_PAGAMENTO
    ):
        pedido.situacao = PedidoAlteracao.EXPIRADO
        pedido.save(update_fields=["situacao"])
        registrar(
            Registro.ALTERACAO_EXPIRADA,
            "Pagamento da diferença não concluído no Mercado Pago. "
            "O pedido de alteração deixou de valer.",
            reserva=reserva, origem=Registro.MERCADO_PAGO,
        )
        return "expirada"

    return "sem_mudanca"


def outro_pedido_aguardando(reserva, pedido):
    """Outro pedido em andamento, ainda dentro do prazo de pagamento."""
    agora = timezone.now()

    for outro in reserva.pedidos_alteracao.filter(
        situacao=PedidoAlteracao.AGUARDANDO_PAGAMENTO
    ).exclude(pk=pedido.pk):
        if not outro.pagamento_vencido(agora):
            return outro

    return None


def pedido_ativo_de_outro(reserva, pedido):
    """Outro pedido em andamento na mesma reserva (não deveria existir)."""
    return reserva.pedidos_alteracao.filter(
        situacao=PedidoAlteracao.PENDENTE
    ).exclude(pk=pedido.pk).first()


# --------------------------------------------------------------------------
# Decisão do administrador
# --------------------------------------------------------------------------

def pedido_pendente(reserva):
    return reserva.pedidos_alteracao.filter(
        situacao=PedidoAlteracao.PENDENTE
    ).first()


def aprovar(reserva, pedido):
    """Aplica o pedido. Deve rodar numa transação com a reserva travada."""
    inicio_dt = datetime.combine(pedido.nova_data, pedido.novo_inicio)
    fim_dt = inicio_dt + timedelta(
        hours=DURACAO_BASE_HORAS + pedido.novas_horas_extras
    )

    if pedido.nova_data < timezone.localdate():
        raise ErroDeRegra("A data solicitada já passou. Rejeite a alteração.")

    travar_agenda()

    if existe_dia_bloqueado(inicio_dt, fim_dt):
        raise ErroDeRegra(
            "A data solicitada foi bloqueada. Rejeite a alteração."
        )

    if existe_conflito(inicio_dt, fim_dt, excluir_id=reserva.id):
        raise ErroDeRegra(
            "O novo horário não está mais disponível. Rejeite a alteração."
        )

    devolucao = None

    if pedido.diferenca < 0:
        # Devolve antes de gravar: se o Mercado Pago falhar, nada muda.
        devolucao = devolver_ao_cliente(
            reserva, -Decimal(pedido.diferenca), f"alteracao:{pedido.id}"
        )

    removidos = [item["id"] for item in pedido.adicionais_removidos]
    ReservaAdicional.objects.filter(
        reserva=reserva, adicional_id__in=removidos
    ).delete()

    for item in pedido.adicionais_incluidos:
        adicional = Adicional.objects.filter(pk=item["id"]).first()

        if adicional is None:
            continue

        ReservaAdicional.objects.create(
            reserva=reserva,
            adicional=adicional,
            quantidade=1,
            valor_unitario_momento=Decimal(item["valor"]),
            valor_total=Decimal(item["valor"]),
        )

    delta_adicionais = sum(
        (Decimal(a["valor"]) for a in pedido.adicionais_incluidos), ZERO
    ) - sum((Decimal(a["valor"]) for a in pedido.adicionais_removidos), ZERO)

    reserva.data_reserva = pedido.nova_data
    reserva.hora_inicio = pedido.novo_inicio
    reserva.hora_fim = fim_dt.time()
    reserva.horas_extras = pedido.novas_horas_extras
    reserva.valor_adicionais = max(
        Decimal(reserva.valor_adicionais or 0) + delta_adicionais, ZERO
    )
    reserva.valor_total = pedido.valor_novo

    if pedido.novo_valor_desconto is not None:
        reserva.valor_desconto = pedido.novo_valor_desconto

    _limpar_pedido_da_reserva(reserva)
    reserva.status = _status("CONFIRMADA")
    reserva.save()

    pedido.situacao = PedidoAlteracao.APROVADO
    pedido.decidido_em = timezone.now()
    pedido.save(update_fields=["situacao", "decidido_em"])

    return devolucao


def rejeitar(reserva, pedido):
    """
    Recusa o pedido. Se o cliente já pagou a diferença, ela volta inteira.
    Deve rodar numa transação com a reserva travada.
    """
    devolvido = ZERO

    if pedido is not None and pedido.pagamento_order_id:
        pagamento = Pagamento.objects.select_for_update().filter(
            codigo_transacao=pedido.pagamento_order_id,
            status_pagamento="APROVADO",
        ).first()

        if pagamento is not None:
            try:
                devolvido = reembolso.devolver_pagamento(
                    pagamento, f"alteracao-rejeitada:{pedido.id}"
                )
            except mercadopago.MercadoPagoErro:
                raise ErroDeRegra(
                    "Não foi possível devolver a diferença pelo Mercado Pago "
                    "agora. Nada foi alterado; tente novamente em instantes.",
                    502,
                )

    _limpar_pedido_da_reserva(reserva)
    reserva.status = _status("CONFIRMADA")
    reserva.save()

    if pedido is not None:
        pedido.situacao = PedidoAlteracao.REJEITADO
        pedido.decidido_em = timezone.now()
        pedido.save(update_fields=["situacao", "decidido_em"])

    return devolvido


def cancelar_pedidos_da_reserva(reserva):
    """A reserva foi cancelada: pedidos em andamento deixam de valer."""
    reserva.pedidos_alteracao.filter(
        situacao__in=PedidoAlteracao.ATIVOS
    ).update(situacao=PedidoAlteracao.CANCELADO, decidido_em=timezone.now())


def expirar_pedidos_vencidos(agora=None):
    agora = agora or timezone.now()

    with transaction.atomic():
        vencidos = list(
            PedidoAlteracao.objects.select_for_update()
            .select_related("reserva")
            .filter(
                situacao=PedidoAlteracao.AGUARDANDO_PAGAMENTO,
                expira_em__lte=agora,
            )
        )

        for pedido in vencidos:
            pedido.situacao = PedidoAlteracao.EXPIRADO
            pedido.save(update_fields=["situacao"])
            registrar(
                Registro.ALTERACAO_EXPIRADA,
                "Prazo para pagar a diferença terminou. O pedido de "
                "alteração deixou de valer.",
                reserva=pedido.reserva,
            )

    return len(vencidos)


def agendar_email_decisao(reserva, pedido):
    from .emails import agendar_alteracao_decidida

    aprovada = pedido.situacao == PedidoAlteracao.APROVADO
    diferenca = pedido.diferenca

    # Na rejeição, só fala em devolução se o cliente tinha pago a diferença.
    if not aprovada and not (
        pedido.pagamento_order_id
        and Pagamento.objects.filter(
            codigo_transacao=pedido.pagamento_order_id
        ).exists()
    ):
        diferenca = ZERO

    agendar_alteracao_decidida(reserva, aprovada, diferenca)
