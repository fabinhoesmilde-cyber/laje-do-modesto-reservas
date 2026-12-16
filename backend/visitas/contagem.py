"""
Contagem própria de visitantes: sem cookie, sem serviço de terceiros e sem
guardar o endereço IP.

Como funciona: o IP e a identificação do navegador viram uma "marca"
embaralhada (HMAC-SHA256) com um segredo sorteado no dia e a chave do
servidor. A marca só serve para não contar a mesma pessoa duas vezes no
mesmo dia. No dia seguinte a marca e o segredo são apagados e fica só o
total, então não dá para ligar a visita de um dia à de outro.

É uma ESTIMATIVA: celular e computador da mesma pessoa contam dois; duas
pessoas na mesma internet com aparelhos iguais contam um.
"""
import hashlib
import hmac
import ipaddress
import re
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import F, Min, Sum
from django.utils import timezone

from .models import MarcaDoDia, SegredoDoDia, VisitantesDoDia

# Robôs conhecidos (buscadores, prévias de link, monitores, programas).
# "(?<!cu)bot": a Cubot é uma marca de celular, não um robô.
ROBOS = re.compile(
    r"(?<!cu)bot\b|crawl|spider|slurp|bingpreview|inspectiontool"
    r"|facebookexternalhit|facebookcatalog|meta-external|^whatsapp/"
    r"|headless|lighthouse|pagespeed|phantomjs|selenium|playwright|puppeteer"
    r"|uptime|pingdom|statuscake|monitor/"
    r"|^curl|^wget|python-|aiohttp|httpx|^java/|okhttp|go-http-client"
    r"|^node|axios|scrapy|libwww|postman",
    re.IGNORECASE,
)


def eh_robo(navegador):
    return not navegador.strip() or bool(ROBOS.search(navegador))


def _rede(ip):
    """
    No IPv6 o aparelho troca o final do endereço várias vezes ao dia: só o
    começo (/64) é estável.
    """
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return ip

    if endereco.version == 6:
        return str(ipaddress.ip_network((endereco, 64), strict=False))

    return str(endereco)


def embaralhar(texto, segredo=""):
    chave = f"{settings.SECRET_KEY}:visitas:{segredo}".encode()
    return hmac.new(chave, texto.encode(), hashlib.sha256).hexdigest()


def apagar_dias_anteriores(hoje=None):
    """Marcas e segredos só valem no dia. Os totais ficam."""
    hoje = hoje or timezone.localdate()
    MarcaDoDia.objects.filter(dia__lt=hoje).delete()
    SegredoDoDia.objects.filter(dia__lt=hoje).delete()


def contar(ip, navegador):
    """Conta o visitante, se ainda não foi contado hoje. Devolve se contou."""
    hoje = timezone.localdate()

    with transaction.atomic():
        segredo, primeiro_do_dia = SegredoDoDia.objects.get_or_create(
            dia=hoje, defaults={"segredo": secrets.token_hex(32)}
        )

        if primeiro_do_dia:
            apagar_dias_anteriores(hoje)

        _, nova = MarcaDoDia.objects.get_or_create(
            dia=hoje,
            marca=embaralhar(f"{_rede(ip)}|{navegador}", segredo.segredo),
        )

        if nova:
            VisitantesDoDia.objects.get_or_create(dia=hoje)
            VisitantesDoDia.objects.filter(dia=hoje).update(
                quantidade=F("quantidade") + 1
            )

    return nova


def resumo():
    """
    Números do painel. Períodos somam os visitantes de cada dia: quem volta
    em outro dia conta de novo.
    """
    hoje = timezone.localdate()
    dias = VisitantesDoDia.objects.all()

    def somar(consulta):
        return consulta.aggregate(total=Sum("quantidade"))["total"] or 0

    return {
        "hoje": somar(dias.filter(dia=hoje)),
        "ultimos_7_dias": somar(
            dias.filter(dia__gt=hoje - timedelta(days=7), dia__lte=hoje)
        ),
        "mes": somar(dias.filter(dia__gte=hoje.replace(day=1), dia__lte=hoje)),
        "total": somar(dias),
        "desde": dias.aggregate(inicio=Min("dia"))["inicio"],
    }
