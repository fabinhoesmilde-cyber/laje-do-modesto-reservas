"""
Documentos jurídicos (políticas, termos e regulamentos) e os aceites.

Documento
    Cada documento tem versões. A versão nasce como RASCUNHO, que o
    administrador pode editar. Ao ser PUBLICADA, ela não muda nunca mais:
    o texto ganha uma "impressão digital" (hash SHA-256) e qualquer
    mudança vira uma nova versão. A versão vigente de um tipo é a
    publicada de número mais alto.

Aceite
    Prova de que um cliente aceitou (ou declarou ciência de) uma versão
    publicada, quando, em qual reserva, de qual IP e navegador, com o hash
    do texto daquele momento. Aceite não se edita nem se apaga pelo
    sistema; a única exceção é o comando zerar_dados_de_teste, antes de o
    sistema entrar no ar.
"""
import contextvars
import hashlib
from contextlib import contextmanager

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from reservas.regras import POLITICA_V1, POLITICAS_CANCELAMENTO


class DocumentoQuerySet(models.QuerySet):
    """Atualização ou exclusão em massa também não mexe em publicado."""

    def update(self, **kwargs):
        if self.filter(situacao=Documento.PUBLICADO).exists():
            raise ValidationError("Documento publicado não pode ser alterado.")
        return super().update(**kwargs)

    def delete(self):
        if self.filter(situacao=Documento.PUBLICADO).exists():
            raise ValidationError("Documento publicado não pode ser excluído.")
        return super().delete()


class Documento(models.Model):
    PRIVACIDADE = "privacidade"
    COOKIES = "cookies"
    LOCACAO = "locacao"
    REGULAMENTO = "regulamento"
    TIPOS = [
        (PRIVACIDADE, "Política de Privacidade"),
        (COOKIES, "Política de Cookies"),
        (LOCACAO, "Termos de Locação do Espaço"),
        (REGULAMENTO, "Condições e Regulamento de Reservas"),
    ]

    RASCUNHO = "RASCUNHO"
    PUBLICADO = "PUBLICADO"
    SITUACOES = [(RASCUNHO, "Rascunho"), (PUBLICADO, "Publicado")]

    tipo = models.CharField(max_length=20, choices=TIPOS)
    versao = models.PositiveIntegerField("versão")
    titulo = models.CharField("título", max_length=150)
    conteudo = models.TextField("conteúdo")
    resumo_alteracoes = models.CharField(
        "o que mudou", max_length=500, blank=True, default=""
    )
    # Mudança relevante: quem aceitou a versão anterior precisa aceitar de
    # novo na próxima ação (ex.: pedido de alteração da reserva).
    exige_novo_aceite = models.BooleanField("exige novo aceite", default=True)

    # Só no Regulamento: a regra de cancelamento que este texto descreve. As
    # reservas feitas com o aceite desta versão seguem esta regra. Publicar
    # um Regulamento v2 é o que liga a regra nova, no mesmo instante em que
    # o texto novo passa a valer.
    politica_cancelamento = models.CharField(
        "regra de cancelamento",
        max_length=10,
        choices=POLITICAS_CANCELAMENTO,
        default=POLITICA_V1,
    )

    situacao = models.CharField(
        "situação", max_length=10, choices=SITUACOES, default=RASCUNHO
    )
    hash_conteudo = models.CharField(max_length=64, blank=True, default="")

    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)
    publicado_em = models.DateTimeField(null=True, blank=True)
    publicado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    objects = DocumentoQuerySet.as_manager()

    class Meta:
        verbose_name = "documento"
        ordering = ["tipo", "-versao"]
        constraints = [
            models.UniqueConstraint(
                fields=["tipo", "versao"], name="documento_tipo_versao_unica"
            ),
            # Um rascunho por vez para cada tipo.
            models.UniqueConstraint(
                fields=["tipo"],
                condition=Q(situacao="RASCUNHO"),
                name="documento_um_rascunho_por_tipo",
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} v{self.versao}"

    @property
    def publicado(self):
        return self.situacao == self.PUBLICADO

    # Marca usada nos rascunhos sugeridos pelo sistema para o que depende
    # de decisão do dono. Texto com a marca não pode ser publicado.
    MARCA_A_CONFIRMAR = "[A CONFIRMAR"

    def pontos_a_confirmar(self):
        texto = f"{self.titulo}\n{self.conteudo}".upper()
        return texto.count(self.MARCA_A_CONFIRMAR)

    def calcular_hash(self):
        texto = f"{self.tipo}\n{self.versao}\n{self.titulo}\n{self.conteudo}"
        return hashlib.sha256(texto.encode("utf-8")).hexdigest()

    @classmethod
    def vigente(cls, tipo):
        return (
            cls.objects.filter(tipo=tipo, situacao=cls.PUBLICADO)
            .order_by("-versao")
            .first()
        )

    @classmethod
    def proxima_versao(cls, tipo):
        ultima = cls.objects.filter(tipo=tipo).aggregate(m=models.Max("versao"))["m"]
        return (ultima or 0) + 1

    def save(self, *args, **kwargs):
        if self.pk:
            antes = (
                Documento.objects.filter(pk=self.pk)
                .values_list("situacao", flat=True)
                .first()
            )
            if antes == self.PUBLICADO:
                raise ValidationError(
                    "Documento publicado não pode ser alterado. Crie uma nova versão."
                )
        super().save(*args, **kwargs)

    def publicar(self, usuario=None):
        """Torna esta versão a vigente do tipo. Só para rascunho."""
        if self.publicado:
            raise ValidationError("Esta versão já foi publicada.")
        if not self.titulo.strip() or not self.conteudo.strip():
            raise ValidationError("Título e conteúdo são obrigatórios para publicar.")
        pendentes = self.pontos_a_confirmar()
        if pendentes:
            raise ValidationError(
                f"O texto ainda tem {pendentes} ponto(s) marcado(s) com "
                f"\"{self.MARCA_A_CONFIRMAR}\". Resolva e apague as marcas antes de publicar."
            )
        vigente = Documento.vigente(self.tipo)
        if vigente and vigente.versao > self.versao:
            raise ValidationError("Já existe uma versão publicada mais nova.")
        if self.tipo != self.REGULAMENTO and self.politica_cancelamento != POLITICA_V1:
            raise ValidationError(
                "Só o Regulamento de Reservas define a regra de cancelamento."
            )

        # Grava direto (save() recusa mexer em publicado, e aqui ainda é
        # rascunho até este update).
        agora = timezone.now()
        hash_conteudo = self.calcular_hash()
        Documento.objects.filter(pk=self.pk, situacao=self.RASCUNHO).update(
            situacao=self.PUBLICADO,
            hash_conteudo=hash_conteudo,
            publicado_em=agora,
            publicado_por=usuario,
            atualizado_em=agora,
        )
        self.refresh_from_db()
        return self

    def delete(self, *args, **kwargs):
        if self.publicado:
            raise ValidationError("Documento publicado não pode ser excluído.")
        return super().delete(*args, **kwargs)


def politica_de_cancelamento_vigente():
    """Regra das reservas novas: a do Regulamento vigente (sem ele, a v1)."""
    regulamento = Documento.vigente(Documento.REGULAMENTO)
    return regulamento.politica_cancelamento if regulamento else POLITICA_V1


# ---------- aceite ----------

class AceiteImutavel(Exception):
    """Tentativa de alterar ou apagar um aceite."""


_exclusao_liberada = contextvars.ContextVar("exclusao_de_aceite", default=False)


@contextmanager
def liberar_exclusao_de_aceites():
    """Só para zerar_dados_de_teste (antes de o sistema entrar no ar)."""
    marca = _exclusao_liberada.set(True)
    try:
        yield
    finally:
        _exclusao_liberada.reset(marca)


class AceiteQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise AceiteImutavel("Aceites não podem ser alterados.")

    def delete(self):
        if not _exclusao_liberada.get():
            raise AceiteImutavel("Aceites não podem ser apagados.")
        return super().delete()


class Aceite(models.Model):
    ACEITE = "ACEITE"
    CIENCIA = "CIENCIA"
    NATUREZAS = [(ACEITE, "Aceite"), (CIENCIA, "Ciência")]

    RESERVA_ONLINE = "RESERVA_ONLINE"
    ALTERACAO = "ALTERACAO"
    PRESENCIAL = "PRESENCIAL"
    ORIGENS = [
        (RESERVA_ONLINE, "Reserva pelo site"),
        (ALTERACAO, "Pedido de alteração"),
        (PRESENCIAL, "Registrado pelo administrador"),
    ]

    documento = models.ForeignKey(
        Documento, on_delete=models.PROTECT, related_name="aceites"
    )
    cliente = models.ForeignKey(
        "clientes.Cliente", on_delete=models.PROTECT, related_name="aceites"
    )
    reserva = models.ForeignKey(
        "reservas.Reserva",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="aceites",
    )
    natureza = models.CharField(max_length=10, choices=NATUREZAS)
    origem = models.CharField(max_length=20, choices=ORIGENS)
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    aceito_em = models.DateTimeField(default=timezone.now, editable=False)
    ip = models.GenericIPAddressField(null=True, blank=True)
    navegador = models.CharField(max_length=300, blank=True, default="")
    # Cópia do hash do documento no momento do aceite.
    hash_conteudo = models.CharField(max_length=64)

    objects = AceiteQuerySet.as_manager()

    class Meta:
        verbose_name = "aceite"
        ordering = ["-aceito_em", "-id"]
        indexes = [models.Index(fields=["cliente", "documento"])]

    def __str__(self):
        return f"{self.get_natureza_display()} de {self.documento} por {self.cliente_id}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise AceiteImutavel("Aceites não podem ser alterados.")
        if not self.documento.publicado:
            raise ValidationError("Só se aceita versão publicada.")
        self.hash_conteudo = self.documento.hash_conteudo
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if not _exclusao_liberada.get():
            raise AceiteImutavel("Aceites não podem ser apagados.")
        return super().delete(*args, **kwargs)
