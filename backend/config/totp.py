"""
Códigos de 6 números dos aplicativos autenticadores (Google Authenticator,
Microsoft Authenticator, Authy...), pelo padrão TOTP (RFC 6238): o celular
e o servidor guardam o mesmo segredo e, a cada 30 segundos, os dois
calculam o mesmo código a partir dele e do relógio.
"""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

PASSO_SEGUNDOS = 30
DIGITOS = 6
# Aceita o código do passo anterior e do seguinte: o relógio do celular
# pode estar alguns segundos adiantado ou atrasado.
TOLERANCIA_PASSOS = 1


def novo_segredo():
    """160 bits aleatórios em base32, o formato que os aplicativos leem."""
    return base64.b32encode(secrets.token_bytes(20)).decode()


def passo_atual(agora=None):
    return int((time.time() if agora is None else agora) // PASSO_SEGUNDOS)


def codigo(segredo, passo):
    chave = base64.b32decode(segredo)
    resumo = hmac.new(chave, struct.pack(">Q", passo), hashlib.sha1).digest()
    inicio = resumo[-1] & 0x0F
    numero = struct.unpack(">I", resumo[inicio:inicio + 4])[0] & 0x7FFFFFFF
    return f"{numero % 10 ** DIGITOS:0{DIGITOS}d}"


def passo_do_codigo(segredo, digitado, agora=None):
    """O passo de tempo em que o código digitado vale, ou None."""
    if len(digitado) != DIGITOS or not digitado.isdigit():
        return None

    atual = passo_atual(agora)

    for desvio in range(-TOLERANCIA_PASSOS, TOLERANCIA_PASSOS + 1):
        passo = atual + desvio
        if hmac.compare_digest(codigo(segredo, passo), digitado):
            return passo

    return None


def endereco_para_o_aplicativo(segredo, conta, emissor="Laje do Modesto"):
    """otpauth://... — o QR Code que o aplicativo lê."""
    rotulo = quote(f"{emissor}:{conta}")
    parametros = urlencode({
        "secret": segredo,
        "issuer": emissor,
        "digits": DIGITOS,
        "period": PASSO_SEGUNDOS,
    })
    return f"otpauth://totp/{rotulo}?{parametros}"
