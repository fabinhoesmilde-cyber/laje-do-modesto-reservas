"""
Central de notificações do painel e inscrições de Web Push.

- Notificacao: uma por administrador (cada um tem o próprio "lido").
- InscricaoPush: um aparelho/navegador que aceitou receber notificações
  no celular ou no computador (Web Push). Guarda só o endereço de entrega
  do navegador e as chaves públicas dele; nada de senha nem token.
"""
from django.conf import settings
from django.db import models
from django.utils import timezone


class Notificacao(models.Model):
    NOVA_RESERVA = "NOVA_RESERVA"
    CANCELAMENTO = "CANCELAMENTO"
    ALTERACAO_PEDIDA = "ALTERACAO_PEDIDA"
    RESERVA_ALTERADA = "RESERVA_ALTERADA"
    PAGAMENTO = "PAGAMENTO"

    TIPOS = [
        (NOVA_RESERVA, "Nova reserva"),
        (CANCELAMENTO, "Cancelamento"),
        (ALTERACAO_PEDIDA, "Pedido de alteração"),
        (RESERVA_ALTERADA, "Reserva alterada"),
        (PAGAMENTO, "Pagamento"),
    ]

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notificacoes",
    )
    tipo = models.CharField(max_length=20, choices=TIPOS)
    titulo = models.CharField(max_length=120)
    texto = models.CharField(max_length=400, blank=True, default="")
    reserva = models.ForeignKey(
        "reservas.Reserva",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    codigo_reserva = models.CharField(max_length=20, blank=True, default="")
    criada_em = models.DateTimeField(default=timezone.now, db_index=True)
    lida_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criada_em", "-id"]
        indexes = [models.Index(fields=["usuario", "lida_em"])]
        verbose_name = "notificação"
        verbose_name_plural = "notificações"

    def __str__(self):
        return f"{self.get_tipo_display()} para {self.usuario}"


class InscricaoPush(models.Model):
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="inscricoes_push",
    )
    endpoint = models.CharField(max_length=1000, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)
    nome = models.CharField(max_length=80, blank=True, default="")
    criada_em = models.DateTimeField(default=timezone.now)
    ultimo_envio_em = models.DateTimeField(null=True, blank=True)
    falhas_seguidas = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["-criada_em"]
        verbose_name = "inscrição de notificação no aparelho"
        verbose_name_plural = "inscrições de notificação nos aparelhos"

    def __str__(self):
        return f"{self.nome or 'Aparelho'} de {self.usuario}"
