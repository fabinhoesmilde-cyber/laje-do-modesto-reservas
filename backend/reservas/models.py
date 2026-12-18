import uuid
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from clientes.models import Cliente
from cupons.models import Cupom
from adicionais.models import Adicional
from .regras import MAX_CONVIDADOS, POLITICA_V1, POLITICAS_CANCELAMENTO


class StatusReserva(models.Model):
    nome = models.CharField(max_length=50, unique=True)

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Status da Reserva"
        verbose_name_plural = "Status das Reservas"

    def __str__(self):
        return self.nome


class PoliticaImutavel(Exception):
    """Tentativa de trocar a política de cancelamento de uma reserva vendida."""


# Gravados na venda e nunca mais alterados (RN-206).
CAMPOS_DA_POLITICA = (
    "politica_cancelamento", "politica_aceita_em", "valor_materiais",
)


class ReservaQuerySet(models.QuerySet):
    def update(self, **kwargs):
        if set(kwargs) & set(CAMPOS_DA_POLITICA):
            raise PoliticaImutavel(
                "A política de cancelamento da reserva não pode ser alterada."
            )
        return super().update(**kwargs)


class Reserva(models.Model):
    objects = ReservaQuerySet.as_manager()

    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT
    )

    status = models.ForeignKey(
        StatusReserva,
        on_delete=models.PROTECT
    )

    cupom = models.ForeignKey(
        Cupom,
        on_delete=models.PROTECT,
        blank=True,
        null=True
    )

    data_reserva = models.DateField()

    hora_inicio = models.TimeField()

    hora_fim = models.TimeField()

    nova_data_solicitada = models.DateField(
        null=True,
        blank=True
    )

    novo_horario_inicio_solicitado = models.TimeField(
        null=True,
        blank=True
    )

    novo_horario_fim_solicitado = models.TimeField(
        null=True,
        blank=True
    )

    valor_base = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    valor_desconto = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    valor_adicionais = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    # Taxa de serviço cobrada nesta reserva (guardada: mudar a configuração
    # não muda reservas já feitas). Já está somada em valor_total.
    valor_taxa_servico = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    valor_total = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    # Parte do valor_base que cobre os materiais de limpeza e higiene. Já
    # está dentro de valor_base (não é somada) e nunca é retida. Só existe
    # na política v2; é o valor antes do cupom.
    valor_materiais = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    # Regra de cancelamento com que a reserva foi vendida e quando o cliente
    # aceitou a tabela de multas. O aceite do Regulamento (versão, data, IP)
    # fica em documentos.Aceite.
    politica_cancelamento = models.CharField(
        max_length=10,
        choices=POLITICAS_CANCELAMENTO,
        default=POLITICA_V1
    )

    politica_aceita_em = models.DateTimeField(
        null=True,
        blank=True
    )

    horas_extras = models.PositiveIntegerField(
        default=0
    )

    # Reservas antigas (feitas antes deste campo existir) ficam sem valor.
    quantidade_convidados = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(MAX_CONVIDADOS),
        ],
    )

    taxa_cancelamento = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    # Percentual da multa no dia do pedido de cancelamento.
    percentual_multa = models.PositiveSmallIntegerField(
        null=True,
        blank=True
    )

    valor_reembolso = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    cancelado_em = models.DateTimeField(
        null=True,
        blank=True
    )

    # Valor que não pôde voltar pelo Mercado Pago (pago por fora, por
    # exemplo) e que o administrador ainda precisa devolver à mão.
    # Volta a zero quando ele marca a devolução como feita.
    devolucao_manual_pendente = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
    )

    # Só preenchido enquanto a reserva aguarda pagamento: até quando o
    # cliente pode pagar. Depois disso a reserva deixa de ocupar o dia.
    expira_em = models.DateTimeField(
        null=True,
        blank=True
    )

    # Dados da cobrança no Mercado Pago (preenchidos ao gerar o link).
    # O número da order é único: um aviso repetido do Mercado Pago nunca
    # confirma duas reservas.
    pagamento_order_id = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True
    )

    pagamento_link = models.URLField(
        max_length=500,
        blank=True,
        default=""
    )

    observacao = models.TextField(
        blank=True,
        null=True
    )

    # Quando saíram o e-mail de confirmação (com o comprovante em PDF) e o
    # de cancelamento. Preenchidos antes do envio, para o mesmo e-mail
    # nunca sair duas vezes (ver reservas/emails.py).
    comprovante_enviado_em = models.DateTimeField(
        null=True,
        blank=True,
        editable=False
    )

    email_cancelamento_enviado_em = models.DateTimeField(
        null=True,
        blank=True,
        editable=False
    )

    criado_em = models.DateTimeField(
        auto_now_add=True
    )

    codigo_reserva = models.CharField(
    max_length=20,
    unique=True,
    blank=True,
    null=True
    )
    @classmethod
    def from_db(cls, db, field_names, values):
        reserva = super().from_db(db, field_names, values)
        reserva._guardar_politica_gravada()
        return reserva

    def _guardar_politica_gravada(self):
        # __dict__: não busca no banco um campo deixado de fora por only().
        self._politica_gravada = {
            campo: self.__dict__[campo]
            for campo in CAMPOS_DA_POLITICA if campo in self.__dict__
        }

    def refresh_from_db(self, *args, **kwargs):
        super().refresh_from_db(*args, **kwargs)
        self._guardar_politica_gravada()

    def save(self, *args, **kwargs):
        if not self.codigo_reserva:
            self.codigo_reserva = f"LDM-{uuid.uuid4().hex[:8].upper()}"

        for campo, gravado in getattr(self, "_politica_gravada", {}).items():
            if self.__dict__.get(campo, gravado) != gravado:
                raise PoliticaImutavel(
                    "A política de cancelamento da reserva não pode ser alterada."
                )

        super().save(*args, **kwargs)
        self._guardar_politica_gravada()

    def pagamento_vencido(self, agora=None):
        """True se aguarda pagamento e o prazo para pagar já passou."""
        if self.status.nome != "AGUARDANDO_PAGAMENTO":
            return False

        if self.expira_em is None:
            return False

        return self.expira_em <= (agora or timezone.now())

    def __str__(self):
        return f"{self.cliente.nome} - {self.data_reserva}"

class ReservaAdicional(models.Model):

    reserva = models.ForeignKey(
    Reserva,
    on_delete=models.CASCADE
    )

    adicional = models.ForeignKey(
        Adicional,
        on_delete=models.PROTECT
    )

    quantidade = models.PositiveIntegerField(default=1)

    valor_unitario_momento = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    valor_total = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Adicional da Reserva"
        verbose_name_plural = "Adicionais da Reserva"


    def __str__(self):
        return f"{self.reserva} - {self.adicional}"

class PedidoAlteracao(models.Model):
    """
    Pedido do cliente para mudar uma reserva confirmada: data, horário,
    horas extras e adicionais. Guarda o antes e o depois para o
    administrador decidir, e a diferença de valor:
    - diferença a pagar: o cliente paga pelo Mercado Pago ao pedir, e só
      então o pedido vai para o administrador;
    - diferença a devolver: volta pelo Mercado Pago quando o administrador
      aprovar.
    """

    AGUARDANDO_PAGAMENTO = "AGUARDANDO_PAGAMENTO"
    PENDENTE = "PENDENTE"
    APROVADO = "APROVADO"
    REJEITADO = "REJEITADO"
    EXPIRADO = "EXPIRADO"
    CANCELADO = "CANCELADO"

    SITUACOES = [
        (AGUARDANDO_PAGAMENTO, "Aguardando pagamento da diferença"),
        (PENDENTE, "Aguardando o administrador"),
        (APROVADO, "Aprovado"),
        (REJEITADO, "Rejeitado"),
        (EXPIRADO, "Prazo de pagamento encerrado"),
        (CANCELADO, "Cancelado"),
    ]

    # Pedidos que ainda seguram a nova data na agenda.
    ATIVOS = (AGUARDANDO_PAGAMENTO, PENDENTE)

    reserva = models.ForeignKey(
        Reserva,
        on_delete=models.CASCADE,
        related_name="pedidos_alteracao"
    )

    situacao = models.CharField(max_length=30, choices=SITUACOES)

    # Antes
    data_anterior = models.DateField()
    inicio_anterior = models.TimeField()
    fim_anterior = models.TimeField()
    horas_extras_anteriores = models.PositiveIntegerField(default=0)

    # Depois
    nova_data = models.DateField()
    novo_inicio = models.TimeField()
    novo_fim = models.TimeField()
    novas_horas_extras = models.PositiveIntegerField(default=0)

    # Adicionais que entram e que saem: [{"id", "nome", "valor"}]
    adicionais_incluidos = models.JSONField(default=list, blank=True)
    adicionais_removidos = models.JSONField(default=list, blank=True)

    valor_anterior = models.DecimalField(max_digits=10, decimal_places=2)
    valor_novo = models.DecimalField(max_digits=10, decimal_places=2)
    # valor_novo - valor_anterior (negativo = devolver ao cliente)
    diferenca = models.DecimalField(max_digits=10, decimal_places=2)
    # Desconto do cupom que a reserva passa a ter se o pedido for aprovado
    # (vazio nos pedidos antigos: o desconto não muda).
    novo_valor_desconto = models.DecimalField(
        max_digits=10, decimal_places=2, null=True, blank=True
    )

    pagamento_order_id = models.CharField(
        max_length=64,
        unique=True,
        null=True,
        blank=True
    )
    pagamento_link = models.URLField(max_length=500, blank=True, default="")
    expira_em = models.DateTimeField(null=True, blank=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    decidido_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em"]
        verbose_name = "Pedido de alteração"
        verbose_name_plural = "Pedidos de alteração"

    @property
    def codigo_cobranca(self):
        """external_reference da cobrança da diferença no Mercado Pago."""
        return f"{self.reserva.codigo_reserva}-ALT{self.pk}"

    def pagamento_vencido(self, agora=None):
        return (
            self.situacao == self.AGUARDANDO_PAGAMENTO
            and self.expira_em is not None
            and self.expira_em <= (agora or timezone.now())
        )

    def __str__(self):
        return f"Alteração {self.pk} - {self.reserva.codigo_reserva}"
