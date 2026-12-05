from django.db import models


class ConfiguracaoReserva(models.Model):

    valor_base = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=700.00
    )

    valor_hora_extra = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=60.00
    )

    # Horários da festa (configurados no painel, em "Horários").
    # O início é sempre em hora cheia; o fim máximo é no dia seguinte.
    hora_inicio_minima = models.TimeField(default="08:00")

    hora_inicio_maxima = models.TimeField(default="21:00")

    hora_limite_fim = models.TimeField(default="05:00")

    atualizado_em = models.DateTimeField(
        auto_now=True
    )

    def save(self, *args, **kwargs):

        # Sempre será utilizada a configuração de ID 1
        self.pk = 1

        super().save(*args, **kwargs)

    def __str__(self):
        return "Configuração de Valores da Reserva"