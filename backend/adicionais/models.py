from django.db import models

class Adicional(models.Model):
    nome = models.CharField(max_length=100, unique=True)

    descricao = models.TextField(blank=True, null=True)

    valor = models.DecimalField(max_digits=10, decimal_places=2)

    ativo = models.BooleanField(default=True)

    # Adicionais que já vêm dentro deste: quem contrata este não pode
    # contratar os outros à parte (regras em adicionais/inclusoes.py).
    ja_inclui = models.ManyToManyField(
        "self",
        symmetrical=False,
        blank=True,
        related_name="incluido_em",
        verbose_name="Já inclui",
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Adicional"
        verbose_name_plural = "Adicionais"

    def __str__(self):
        return self.nome