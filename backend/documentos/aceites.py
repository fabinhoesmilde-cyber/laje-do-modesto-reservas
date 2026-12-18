"""
Regras do aceite dos documentos.

Na reserva pelo site o cliente precisa:
- ACEITAR os Termos de Locação e as Condições e Regulamento de Reservas;
- declarar CIÊNCIA da Política de Privacidade (os dados da reserva são
  tratados para cumprir o contrato, LGPD art. 7º, V; não é consentimento).

Só é exigido o documento que já tem versão publicada. O cliente informa a
versão que leu; se ela não for a vigente (o texto mudou enquanto ele
reservava), o pedido é recusado e ele precisa ler de novo.
"""
import ipaddress

from django.conf import settings

from reservas.regras import POLITICA_V1

from .models import Aceite, Documento

NATUREZA_NA_RESERVA = {
    Documento.LOCACAO: Aceite.ACEITE,
    Documento.REGULAMENTO: Aceite.ACEITE,
    Documento.PRIVACIDADE: Aceite.CIENCIA,
}


class AceiteInvalido(Exception):
    def __init__(self, mensagem, faltando=None, desatualizados=None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.faltando = faltando or []
        self.desatualizados = desatualizados or []


def exigidos_na_reserva():
    """[(documento vigente, natureza)] dos tipos exigidos que já têm versão publicada."""
    exigidos = []
    for tipo, natureza in NATUREZA_NA_RESERVA.items():
        documento = Documento.vigente(tipo)
        if documento is not None:
            exigidos.append((documento, natureza))
    return exigidos


def _versao(valor):
    try:
        return int(valor)
    except (TypeError, ValueError, OverflowError):
        return None


def conferir_aceites(enviados):
    """
    `enviados`: {"locacao": 2, "regulamento": 1, "privacidade": 3}
    (tipo -> versão lida). Devolve [(documento, natureza)] para registrar.
    """
    if enviados is None:
        enviados = {}
    if not isinstance(enviados, dict):
        raise AceiteInvalido("Formato inválido dos aceites.")

    faltando, desatualizados, itens = [], [], []
    for documento, natureza in exigidos_na_reserva():
        versao = _versao(enviados.get(documento.tipo))
        if versao is None:
            faltando.append(documento.tipo)
        elif versao != documento.versao:
            desatualizados.append(documento.tipo)
        else:
            itens.append((documento, natureza))

    if desatualizados:
        raise AceiteInvalido(
            "Um ou mais documentos foram atualizados. Leia a versão atual e aceite de novo.",
            faltando=faltando,
            desatualizados=desatualizados,
        )
    if faltando:
        raise AceiteInvalido(
            "Para reservar, é preciso aceitar os Termos de Locação e o "
            "Regulamento de Reservas e declarar ciência da Política de Privacidade.",
            faltando=faltando,
        )
    return itens


def politica_dos_aceites(itens):
    """
    Regra de cancelamento da reserva: a do Regulamento que o cliente acabou
    de aceitar (e não a vigente no instante seguinte). Sem Regulamento
    publicado, a v1.
    """
    for documento, _ in itens:
        if documento.tipo == Documento.REGULAMENTO:
            return documento.politica_cancelamento
    return POLITICA_V1


def ip_do_pedido(request):
    """IP do cliente. Atrás do proxy, vale o último endereço do X-Forwarded-For
    (o que o nosso proxy acrescentou); os anteriores o cliente pode forjar."""
    ip = request.META.get("REMOTE_ADDR", "")
    if getattr(settings, "ATRAS_DE_PROXY", False):
        encaminhado = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if encaminhado:
            ip = encaminhado.split(",")[-1].strip()
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def registrar_aceites(itens, *, cliente, reserva=None, request=None,
                      origem=Aceite.RESERVA_ONLINE, registrado_por=None):
    """Grava um Aceite por documento. Chame dentro da transação da reserva."""
    ip = ip_do_pedido(request) if request is not None else None
    navegador = (request.META.get("HTTP_USER_AGENT", "") if request is not None else "")[:300]
    if registrado_por is None and request is not None:
        usuario = getattr(request, "user", None)
        if usuario is not None and usuario.is_authenticated:
            registrado_por = usuario

    return [
        Aceite.objects.create(
            documento=documento,
            natureza=natureza,
            cliente=cliente,
            reserva=reserva,
            origem=origem,
            registrado_por=registrado_por,
            ip=ip,
            navegador=navegador,
        )
        for documento, natureza in itens
    ]


def pendentes_de_novo_aceite(cliente):
    """
    Documentos exigidos na reserva cuja versão vigente o cliente ainda não
    aceitou e que, depois da última versão aceita por ele, tiveram alguma
    versão marcada como "exige novo aceite". Quem nunca aceitou nada não
    entra (não há o que renovar).
    """
    pendentes = []
    for documento, natureza in exigidos_na_reserva():
        ultimo = (
            Aceite.objects.filter(cliente=cliente, documento__tipo=documento.tipo)
            .order_by("-documento__versao")
            .values_list("documento__versao", flat=True)
            .first()
        )
        if ultimo is None or ultimo >= documento.versao:
            continue
        relevante = Documento.objects.filter(
            tipo=documento.tipo,
            situacao=Documento.PUBLICADO,
            versao__gt=ultimo,
            exige_novo_aceite=True,
        ).exists()
        if relevante:
            pendentes.append((documento, natureza))
    return pendentes


def conferir_novo_aceite(cliente, enviados):
    """
    No pedido de alteração: se algum documento mudou de forma relevante
    desde o último aceite do cliente, ele precisa aceitar a versão nova.
    Devolve [(documento, natureza)] para registrar (vazio se nada mudou).
    """
    pendentes = pendentes_de_novo_aceite(cliente)
    if not pendentes:
        return []
    if not isinstance(enviados, dict):
        enviados = {}

    faltando = [
        documento.tipo
        for documento, _ in pendentes
        if _versao(enviados.get(documento.tipo)) != documento.versao
    ]
    if faltando:
        raise AceiteInvalido(
            "Um ou mais documentos foram atualizados desde a sua reserva. "
            "Leia a versão atual e aceite para continuar.",
            faltando=faltando,
        )
    return pendentes


def resumo_do_documento(documento, natureza):
    return {
        "tipo": documento.tipo,
        "nome": documento.get_tipo_display(),
        "titulo": documento.titulo,
        "versao": documento.versao,
        "natureza": natureza,
        "resumo_alteracoes": documento.resumo_alteracoes,
    }


def aceites_da_reserva(reserva):
    """Para o cliente ver em Minha conta o que aceitou nesta reserva."""
    return [
        {
            "documento": aceite.documento.get_tipo_display(),
            "tipo": aceite.documento.tipo,
            "versao": aceite.documento.versao,
            "natureza": aceite.natureza,
            "origem": aceite.get_origem_display(),
            "aceito_em": aceite.aceito_em,
        }
        for aceite in reserva.aceites.select_related("documento").order_by("aceito_em", "id")
    ]
