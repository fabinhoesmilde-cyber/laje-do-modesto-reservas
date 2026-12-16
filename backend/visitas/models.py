"""
Contador de visitantes do site (ver visitas/contagem.py).

Nada aqui identifica uma pessoa: não há IP, navegador, conta nem página
visitada. As marcas e o segredo valem só para o dia e são apagados depois;
ficam os totais.
"""
from django.db import models


class SegredoDoDia(models.Model):
    """Texto sorteado a cada dia, usado para embaralhar as marcas."""
    dia = models.DateField(unique=True)
    segredo = models.CharField(max_length=64)

    class Meta:
        verbose_name = "Segredo do dia (visitas)"
        verbose_name_plural = "Segredos do dia (visitas)"


class MarcaDoDia(models.Model):
    """Diz que alguém já foi contado hoje. Não dá para saber quem."""
    dia = models.DateField()
    marca = models.CharField(max_length=64)

    class Meta:
        verbose_name = "Marca de visita do dia"
        verbose_name_plural = "Marcas de visita do dia"
        constraints = [
            models.UniqueConstraint(
                fields=["dia", "marca"], name="visita_unica_no_dia"
            ),
        ]


class VisitantesDoDia(models.Model):
    """O total de cada dia: é só isto que fica guardado."""
    dia = models.DateField(unique=True)
    quantidade = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "Visitantes do dia"
        verbose_name_plural = "Visitantes por dia"
        ordering = ["-dia"]

    def __str__(self):
        return f"{self.dia}: {self.quantidade}"
