from django.core.management.base import BaseCommand

from reservas.pagamento_reserva import expirar_vencidas


class Command(BaseCommand):
    help = (
        "Marca como EXPIRADA as reservas que passaram do prazo de "
        "pagamento. Pode rodar a cada poucos minutos (agendador de tarefas)."
    )

    def handle(self, *args, **options):
        quantidade = expirar_vencidas()
        self.stdout.write(f"Reservas expiradas agora: {quantidade}")
