"""
Conversa com o Mercado Pago (Checkout Pro via Orders API).

Este módulo só FALA com o Mercado Pago: cria o link de pagamento, consulta
uma order e faz reembolso. Ele não mexe em reservas nem no banco de dados;
quem decide o que fazer com a resposta são as views (etapas seguintes).

Segurança:
- o Access Token vem do .env (settings.MERCADOPAGO_ACCESS_TOKEN) e nunca é
  escrito em log, em mensagem de erro ou na resposta da API do site;
- o valor cobrado sempre vem do banco (valor_total da reserva), nunca do
  navegador do cliente;
- toda criação e todo reembolso levam uma chave de idempotência, para que
  repetir a chamada (por falha de rede, por exemplo) não cobre duas vezes.

Usa apenas a biblioteca padrão do Python (urllib): nenhuma dependência nova.
"""
import json
import urllib.error
import urllib.request
import uuid
from decimal import Decimal, InvalidOperation

from django.conf import settings

# Namespace fixo: gera sempre a mesma chave para a mesma reserva.
_NAMESPACE_IDEMPOTENCIA = uuid.UUID("6f1d3c52-9a54-4b0e-8d57-1c2a7be0a4f1")

# Prazo enviado ao Mercado Pago (duração ISO 8601, igual ao prazo da reserva).
EXPIRACAO_ORDER = "PT30M"


class MercadoPagoErro(Exception):
    """Falha ao falar com o Mercado Pago. A mensagem é segura para logar."""

    def __init__(self, mensagem, status_http=None, codigo=None):
        super().__init__(mensagem)
        self.status_http = status_http
        self.codigo = codigo


class MercadoPagoNaoConfigurado(MercadoPagoErro):
    """Falta o MERCADOPAGO_ACCESS_TOKEN no .env."""


def _chave_idempotencia(finalidade, referencia, valor=""):
    """Chave estável: a mesma operação repetida gera a mesma chave."""
    return str(
        uuid.uuid5(_NAMESPACE_IDEMPOTENCIA, f"{finalidade}:{referencia}:{valor}")
    )


def _dinheiro(valor):
    """Valor em texto com duas casas, como o Mercado Pago espera: '700.00'."""
    return f"{Decimal(valor).quantize(Decimal('0.01'))}"


def _enviar(metodo, caminho, corpo=None, idempotency_key=None):
    token = getattr(settings, "MERCADOPAGO_ACCESS_TOKEN", "")

    if not token:
        raise MercadoPagoNaoConfigurado(
            "MERCADOPAGO_ACCESS_TOKEN não está configurado no .env."
        )

    url = settings.MERCADOPAGO_API_URL.rstrip("/") + caminho

    cabecalhos = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }

    dados = None

    if corpo is not None:
        dados = json.dumps(corpo).encode("utf-8")
        cabecalhos["Content-Type"] = "application/json"

    if idempotency_key:
        cabecalhos["X-Idempotency-Key"] = idempotency_key

    requisicao = urllib.request.Request(
        url, data=dados, headers=cabecalhos, method=metodo
    )

    try:
        with urllib.request.urlopen(
            requisicao, timeout=settings.MERCADOPAGO_TIMEOUT
        ) as resposta:
            texto = resposta.read().decode("utf-8") or "{}"
            return json.loads(texto)

    except urllib.error.HTTPError as erro:
        codigo = None

        try:
            detalhe = json.loads(erro.read().decode("utf-8") or "{}")
            erros = detalhe.get("errors") or []
            if erros and isinstance(erros[0], dict):
                codigo = erros[0].get("code")
            codigo = codigo or detalhe.get("code")
        except (ValueError, AttributeError):
            pass

        raise MercadoPagoErro(
            f"O Mercado Pago recusou a chamada (HTTP {erro.code}"
            f"{', ' + str(codigo) if codigo else ''}).",
            status_http=erro.code,
            codigo=codigo,
        ) from None

    except (urllib.error.URLError, TimeoutError, OSError):
        raise MercadoPagoErro(
            "Não foi possível falar com o Mercado Pago agora."
        ) from None

    except ValueError:
        raise MercadoPagoErro(
            "Resposta inválida do Mercado Pago."
        ) from None


def _urls_de_retorno():
    """Páginas do site para onde o cliente volta depois de pagar."""
    base = settings.FRONTEND_URL.rstrip("/")
    pagina = f"{base}/pagamento-retorno.html"

    online = {
        "success_url": f"{pagina}?resultado=aprovado",
        "pending_url": f"{pagina}?resultado=pendente",
        "failure_url": f"{pagina}?resultado=recusado",
    }

    # Retorno automático só com endereço seguro (https). Em desenvolvimento
    # (http://127.0.0.1) o cliente volta pelo botão da tela do Mercado Pago.
    if base.startswith("https://"):
        online["auto_return"] = "approved"

    return {"online": online}


def criar_order(reserva, valor=None, referencia=None, titulo=None):
    """
    Cria o link de pagamento da reserva e devolve:
    {"order_id": ..., "checkout_url": ..., "status": ...}

    `reserva` precisa ter codigo_reserva, valor_total, data_reserva e
    cliente.email. Sem `valor`, cobra o valor_total salvo no banco. Para a
    diferença de uma alteração, passe `valor` (calculado no servidor),
    `referencia` (ex.: "LDM-XXXX-ALT3") e `titulo`.
    """
    valor = Decimal(reserva.valor_total if valor is None else valor)
    referencia = referencia or reserva.codigo_reserva

    if valor <= 0:
        raise MercadoPagoErro(
            "Reserva sem valor a pagar não passa pelo Mercado Pago."
        )

    total = _dinheiro(valor)
    data_texto = reserva.data_reserva.strftime("%d/%m/%Y")
    titulo = titulo or f"Reserva Laje do Modesto - {data_texto}"

    corpo = {
        "type": "online",
        "processing_mode": "manual",
        "total_amount": total,
        "external_reference": referencia,
        "description": titulo,
        "expiration_time": EXPIRACAO_ORDER,
        "payer": {"email": reserva.cliente.email},
        "items": [
            {
                "title": titulo,
                "unit_price": total,
                "quantity": 1,
            }
        ],
        "config": _urls_de_retorno(),
    }

    resposta = _enviar(
        "POST",
        "/v1/orders",
        corpo,
        idempotency_key=_chave_idempotencia("criar", referencia, total),
    )

    order_id = resposta.get("id")
    checkout_url = resposta.get("checkout_url")

    if not order_id or not checkout_url:
        raise MercadoPagoErro("O Mercado Pago não devolveu o link de pagamento.")

    return {
        "order_id": order_id,
        "checkout_url": checkout_url,
        "status": resposta.get("status"),
    }


def _decimal_ou_zero(texto):
    try:
        return Decimal(str(texto))
    except (InvalidOperation, ValueError, TypeError):
        return Decimal("0.00")


def interpretar_order(dados):
    """
    Transforma a resposta do Mercado Pago num resumo simples.

    Só considera PAGO quando o Mercado Pago diz que a order foi processada
    e creditada (processed/accredited) ou que parte já foi devolvida
    (processed/partially_refunded). Qualquer outra coisa NÃO é pagamento.
    """
    status = dados.get("status")
    detalhe = dados.get("status_detail")

    pagamentos = (dados.get("transactions") or {}).get("payments") or []
    pagamento = pagamentos[0] if pagamentos else {}
    metodo = pagamento.get("payment_method") or {}

    pago = status == "processed" and detalhe in (
        "accredited",
        "partially_refunded",
    )

    return {
        "order_id": dados.get("id"),
        "external_reference": dados.get("external_reference"),
        "status": status,
        "status_detail": detalhe,
        "pago": pago,
        "reembolsado": status == "refunded",
        "cancelado": status == "canceled",
        "recusado": status == "failed",
        "valor_total": _decimal_ou_zero(dados.get("total_amount")),
        "valor_pago": _decimal_ou_zero(dados.get("total_paid_amount")),
        "payment_id": pagamento.get("id"),
        "forma_pagamento": metodo.get("type"),
    }


def consultar_order(order_id):
    """Consulta uma order no Mercado Pago e devolve o resumo interpretado."""
    if not order_id or "/" in str(order_id) or "?" in str(order_id):
        raise MercadoPagoErro("Identificador de order inválido.")

    return interpretar_order(_enviar("GET", f"/v1/orders/{order_id}"))


def reembolsar_order(order_id, payment_id=None, valor=None, referencia=""):
    """
    Devolve o dinheiro ao cliente.

    - sem `valor`: reembolso total da order;
    - com `valor` (ex.: 80% depois do prazo de cancelamento): reembolso
      parcial; nesse caso `payment_id` é obrigatório (vem de
      consultar_order()["payment_id"]).

    `referencia` diferencia devoluções diferentes da mesma order com o
    mesmo valor (ex.: "cancelamento:12"); repetir a MESMA devolução usa a
    mesma chave e o Mercado Pago não devolve duas vezes.

    Devolve {"order_id", "status", "status_detail"}.
    """
    if not order_id or "/" in str(order_id) or "?" in str(order_id):
        raise MercadoPagoErro("Identificador de order inválido.")

    corpo = None
    texto_valor = ""

    if valor is not None:
        if not payment_id:
            raise MercadoPagoErro(
                "Reembolso parcial exige o identificador do pagamento."
            )

        if Decimal(valor) <= 0:
            raise MercadoPagoErro("Valor de reembolso inválido.")

        texto_valor = _dinheiro(valor)
        corpo = {
            "transactions": [{"id": payment_id, "amount": texto_valor}]
        }

    resposta = _enviar(
        "POST",
        f"/v1/orders/{order_id}/refund",
        corpo,
        idempotency_key=_chave_idempotencia(
            "reembolso",
            f"{order_id}:{referencia}" if referencia else order_id,
            texto_valor or "total",
        ),
    )

    return {
        "order_id": resposta.get("id", order_id),
        "status": resposta.get("status"),
        "status_detail": resposta.get("status_detail"),
    }


def conta_do_token():
    """
    De quem é o Access Token do .env (id, apelido, e-mail e país).

    Serve para conferir, depois de trocar o token, se os pagamentos vão
    mesmo para a conta do vendedor.
    """
    dados = _enviar("GET", "/users/me")
    return {
        "id": dados.get("id"),
        "apelido": dados.get("nickname") or "",
        "email": dados.get("email") or "",
        "pais": dados.get("site_id") or "",
    }
