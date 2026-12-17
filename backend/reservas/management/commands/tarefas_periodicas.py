"""
Tarefas que precisam rodar sozinhas, de tempos em tempos.

Agende para rodar a cada 5 minutos (ver docs/08-Deploy.md):
    python manage.py tarefas_periodicas

1. Confere no Mercado Pago as cobranças pendentes (caso o aviso do
   webhook tenha se perdido). Vem primeiro: um pagamento aprovado no
   último minuto confirma a reserva em vez de ela expirar.
2. Expira reservas e pedidos de alteração que passaram do prazo de
   pagamento, liberando a data.
3. Envia o convite de avaliação das festas que já acabaram (no dia
   seguinte, a partir das 10h).
4. Apaga as notificações do painel lidas há mais de 12 meses.
5. Apaga as marcas de visita dos dias anteriores (ficam só os totais).
6. Apaga cadastros não confirmados, links de senha e códigos do painel
   vencidos há mais de 7 dias (com nome, CPF e telefone de quem não
   concluiu o cadastro).
"""
import logging

from django.core.management.base import BaseCommand

from avaliacoes.envio import enviar_convites_pendentes
from notificacoes.gerar import apagar_lidas_antigas
from pagamentos.conferencia import conferir_pendentes
from reservas.pagamento_reserva import expirar_vencidas
from users.limpeza import apagar_pedidos_vencidos
from visitas.contagem import apagar_dias_anteriores

logger = logging.getLogger("reservas.tarefas")


class Command(BaseCommand):
    help = (
        "Confere pagamentos pendentes no Mercado Pago e expira reservas "
        "vencidas. Agende para rodar a cada 5 minutos."
    )

    def handle(self, *args, **options):
        conferidos = conferir_pendentes()
        expiradas = expirar_vencidas()
        convites = enviar_convites_pendentes()
        apagar_lidas_antigas()
        apagar_dias_anteriores()
        apagar_pedidos_vencidos()

        texto = f"Pagamentos conferidos: {sum(conferidos.values())}"
        if conferidos:
            detalhe = ", ".join(f"{k}: {v}" for k, v in sorted(conferidos.items()))
            texto += f" ({detalhe})"
        texto += f". Reservas expiradas agora: {expiradas}."
        texto += f" Convites de avaliação enviados: {convites}."

        if expiradas or conferidos or convites:
            logger.info(texto)
        self.stdout.write(texto)
