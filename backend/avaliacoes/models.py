from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Avaliacao(models.Model):
    """
    Uma por reserva: o convite enviado depois da festa e, se o cliente
    responder, a nota e os comentários. O link é de uso único; guardamos só
    o hash do token.
    """

    reserva = models.OneToOneField(
        "reservas.Reserva",
        on_delete=models.CASCADE,
        related_name="avaliacao",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    enviada_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()

    nota = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    o_que_nao_foi_bom = models.TextField(blank=True, default="")
    sugestao = models.TextField(blank=True, default="")
    respondida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-respondida_em", "-enviada_em"]
        verbose_name = "avaliação"
        verbose_name_plural = "avaliações"

    def __str__(self):
        return f"{self.reserva.codigo_reserva} - {self.nota or 'sem resposta'}"
