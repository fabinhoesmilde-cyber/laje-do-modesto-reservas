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

    # Taxa de serviço: valor fixo somado a cada reserva, mostrado em linha
    # própria desde o resumo do preço (CDC, arts. 6º, III, e 31). O cupom
    # não desconta a taxa. Ela volta inteira no arrependimento (art. 49) e
    # no cancelamento dentro do prazo grátis; com multa, fica retida.
    taxa_servico = models.DecimalField(
        "taxa de serviço",
        max_digits=10,
        decimal_places=2,
        default=20.00
    )

    # Parte do valor da festa que cobre os materiais de limpeza e higiene
    # (papel higiênico, detergente etc.). Já está dentro de valor_base: não
    # é somada. Na política de cancelamento v2 volta sempre ao cliente.
    valor_materiais = models.DecimalField(
        "materiais de limpeza e higiene",
        max_digits=10,
        decimal_places=2,
        default=60.00
    )

    # Horários da festa (configurados no painel, em "Horários").
    # O início é sempre em hora cheia; o fim máximo é no dia seguinte.
    hora_inicio_minima = models.TimeField(default="08:00")

    hora_inicio_maxima = models.TimeField(default="21:00")

    hora_limite_fim = models.TimeField(default="05:00")

    # Informações da laje (painel > Configurações > Informações da Laje).
    # Aparecem no rodapé dos e-mails enviados ao cliente.
    nome_laje = models.CharField(
        "nome", max_length=100, default="Laje do Modesto"
    )
    telefone = models.CharField(
        "telefone / WhatsApp", max_length=20, blank=True, default=""
    )
    email_contato = models.EmailField(
        "e-mail de contato", blank=True, default=""
    )
    endereco = models.CharField(
        "endereço", max_length=255, blank=True, default=""
    )

    atualizado_em = models.DateTimeField(
        auto_now=True
    )

    def save(self, *args, **kwargs):

        # Sempre será utilizada a configuração de ID 1
        self.pk = 1

        super().save(*args, **kwargs)

    def __str__(self):
        return "Configuração da laje"