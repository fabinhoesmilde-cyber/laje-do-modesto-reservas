"""
Conferência da assinatura dos avisos (webhooks) do Mercado Pago.

O Mercado Pago assina cada aviso com a "assinatura secreta" cadastrada no
painel dele (Suas integrações > Webhooks). Ela chega no cabeçalho
x-signature, no formato "ts=1704908010,v1=<hash>". O hash é um
HMAC-SHA256 do texto:

    id:<data.id>;request-id:<x-request-id>;ts:<ts>;

Se alguma parte não vier, ela é deixada de fora do texto, como manda a
documentação do Mercado Pago.

Mesmo com a assinatura válida, o sistema NUNCA confia no conteúdo do
aviso: ele só usa o número da order para perguntar ao próprio Mercado Pago
qual é a situação do pagamento. Por isso um aviso repetido não causa dano
e não é preciso limitar a idade do "ts".
"""
import hashlib
import hmac


def _partes_da_assinatura(cabecalho):
    partes = {}

    for pedaco in (cabecalho or "").split(","):
        chave, separador, valor = pedaco.partition("=")
        if separador:
            partes[chave.strip()] = valor.strip()

    return partes


def montar_texto_assinado(data_id, request_id, ts):
    texto = ""

    if data_id:
        # Identificadores com letras são assinados em minúsculas.
        texto += f"id:{str(data_id).lower()};"

    if request_id:
        texto += f"request-id:{request_id};"

    if ts:
        texto += f"ts:{ts};"

    return texto


def calcular_assinatura(segredo, data_id, request_id, ts):
    texto = montar_texto_assinado(data_id, request_id, ts)

    return hmac.new(
        segredo.encode("utf-8"),
        texto.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def assinatura_valida(segredo, cabecalho_assinatura, request_id, data_id):
    """True somente se o aviso foi assinado com a nossa assinatura secreta."""
    if not segredo or not cabecalho_assinatura or not data_id:
        return False

    partes = _partes_da_assinatura(cabecalho_assinatura)
    ts = partes.get("ts")
    recebida = partes.get("v1")

    if not ts or not recebida:
        return False

    esperada = calcular_assinatura(segredo, data_id, request_id, ts)

    # compare_digest evita descobrir a assinatura pelo tempo de resposta.
    return hmac.compare_digest(esperada, recebida.lower())
