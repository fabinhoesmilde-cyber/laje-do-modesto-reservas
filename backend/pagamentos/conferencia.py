"""
Conferência periódica das cobranças pendentes.

O normal é o Mercado Pago avisar pelo webhook quando um pagamento muda.
Se esse aviso se perder (site fora do ar, erro de rede), esta conferência
pergunta direto ao Mercado Pago e aplica o resultado com o mesmo
processar_order do webhook: confirma, expira ou devolve o dinheiro se o
dia foi ocupado.

Roda pelo comando "python manage.py tarefas_periodicas".
"""
import logging
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from reservas.models import PedidoAlteracao, Reserva
from reservas.regras import STATUS_AGUARDANDO_PAGAMENTO, STATUS_EXPIRADA

from .confirmacao import processar_order
from .mercadopago import MercadoPagoErro, MercadoPagoNaoConfigurado

logger = logging.getLogger(__name__)

# Cobrança recém-criada: o cliente ainda está pagando, não precisa conferir.
ESPERA_MINIMA = timedelta(minutes=5)

# Reserva expirada ainda pode receber um pagamento atrasado (Pix pago no
# último minuto). Confere as que expiraram neste intervalo.
JANELA_EXPIRADAS = timedelta(hours=24)

LIMITE_POR_RODADA = 50


def orders_para_conferir(agora=None):
    """IDs das orders que ainda podem mudar, das mais antigas para as novas."""
    agora = agora or timezone.now()
    criada_ate = agora - ESPERA_MINIMA

    reservas = Reserva.objects.filter(
        pagamento_order_id__isnull=False,
        criado_em__lte=criada_ate,
    ).exclude(pagamento_order_id="")

    aguardando = reservas.filter(status__nome=STATUS_AGUARDANDO_PAGAMENTO)
    expiradas_agora = reservas.filter(
        status__nome=STATUS_EXPIRADA,
        expira_em__gte=agora - JANELA_EXPIRADAS,
    )

    pedidos = PedidoAlteracao.objects.filter(
        situacao=PedidoAlteracao.AGUARDANDO_PAGAMENTO,
        pagamento_order_id__isnull=False,
        criado_em__lte=criada_ate,
    ).exclude(pagamento_order_id="")

    ids = []
    for consulta in (aguardando, expiradas_agora, pedidos):
        ids.extend(
            consulta.order_by("criado_em").values_list("pagamento_order_id", flat=True)
        )

    # Sem repetir e sem passar do limite da rodada.
    return list(dict.fromkeys(ids))[:LIMITE_POR_RODADA]


def conferir_pendentes(agora=None):
    """
    Confere as cobranças pendentes. Devolve {resultado: quantidade}.

    Sem pagamento online ou sem Access Token não faz nada. Falha numa
    order não impede as outras (fica para a próxima rodada).
    """
    if not getattr(settings, "PAGAMENTO_ONLINE_ATIVO", False):
        return {}
    if not getattr(settings, "MERCADOPAGO_ACCESS_TOKEN", ""):
        logger.warning("Conferência de pagamentos sem MERCADOPAGO_ACCESS_TOKEN.")
        return {}

    contagem = {}
    for order_id in orders_para_conferir(agora):
        try:
            resultado = processar_order(order_id)
        except MercadoPagoNaoConfigurado:
            logger.error("Mercado Pago não configurado; conferência parada.")
            break
        except MercadoPagoErro as erro:
            logger.warning("Não deu para conferir a order %s: %s", order_id, erro)
            resultado = "erro"
        except Exception:  # noqa: BLE001 - uma order ruim não para as outras
            logger.exception("Erro inesperado ao conferir a order %s.", order_id)
            resultado = "erro"

        contagem[resultado] = contagem.get(resultado, 0) + 1

    if contagem:
        logger.info("Conferência de pagamentos: %s", contagem)
    return contagem
