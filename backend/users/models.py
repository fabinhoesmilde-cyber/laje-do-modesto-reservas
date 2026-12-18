from django.conf import settings
from django.db import models


class CadastroPendente(models.Model):
    """Pedido de cadastro aguardando o cliente confirmar o e-mail."""

    email = models.EmailField()
    nome = models.CharField(max_length=150)
    cpf = models.CharField(max_length=14)
    telefone = models.CharField(max_length=20)

    # Guardamos só o hash do token enviado por e-mail, nunca o token
    token_hash = models.CharField(max_length=64, unique=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()
    usado_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.email} ({self.criado_em:%d/%m/%Y %H:%M})"


class ReinicioSenha(models.Model):
    """Pedido de "esqueci minha senha" aguardando o cliente abrir o link."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reinicios_de_senha",
    )

    # Só o hash do token fica no banco; o token vai apenas por e-mail
    token_hash = models.CharField(max_length=64, unique=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()
    usado_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user} ({self.criado_em:%d/%m/%Y %H:%M})"

class CodigoAcessoAdmin(models.Model):
    """
    Segunda etapa da entrada no painel: depois da senha certa, um código de
    6 dígitos vai para o e-mail do administrador. O navegador recebe um
    "desafio" (texto aleatório) que precisa voltar junto com o código.
    Só os hashes ficam no banco.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="codigos_de_acesso",
    )
    desafio_hash = models.CharField(max_length=64, unique=True)
    codigo_hash = models.CharField(max_length=64)
    # True: o código vem do aplicativo autenticador (nada vai por e-mail).
    por_aplicativo = models.BooleanField(default=False)

    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()
    tentativas = models.PositiveSmallIntegerField(default=0)
    usado_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user} ({self.criado_em:%d/%m/%Y %H:%M})"


class AparelhoConfiavel(models.Model):
    """
    "Confiar neste dispositivo": depois do código por e-mail, o aparelho
    recebe um cookie (HttpOnly) e, até expira_em (30 dias contados do
    código, sem renovar), entra no painel só com a senha. Só o hash da
    chave fica no banco.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="aparelhos_confiaveis",
    )
    chave_hash = models.CharField(max_length=64, unique=True)
    nome = models.CharField(max_length=120, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    criado_em = models.DateTimeField(auto_now_add=True)
    expira_em = models.DateTimeField()
    ultimo_uso_em = models.DateTimeField(null=True, blank=True)
    revogado_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.user} - {self.nome or 'aparelho'}"


class SessaoAdmin(models.Model):
    """
    Sessão do painel guardada em cookie HttpOnly (o JavaScript não lê).
    A chave muda a cada 24 horas de uso; a anterior ainda vale por 2
    minutos para pedidos que já estavam a caminho. Só hashes no banco.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="sessoes_do_painel",
    )
    aparelho = models.ForeignKey(
        AparelhoConfiavel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sessoes",
    )
    chave_hash = models.CharField(max_length=64, unique=True)
    chave_anterior_hash = models.CharField(max_length=64, blank=True, db_index=True)
    csrf_hash = models.CharField(max_length=64)
    nome = models.CharField(max_length=120, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    criada_em = models.DateTimeField(auto_now_add=True)
    rotacionada_em = models.DateTimeField()
    ultimo_uso_em = models.DateTimeField()
    expira_em = models.DateTimeField()
    encerrada_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criada_em"]

    def __str__(self):
        return f"{self.user} - {self.nome or 'sessão'}"


class AutenticadorAdmin(models.Model):
    """
    Aplicativo autenticador do administrador (código de 6 números que muda
    a cada 30 segundos). Ativo, ele substitui o código por e-mail na entrada
    do painel: quem tomar o e-mail não entra só com isso.

    Enquanto ativado_em estiver vazio, o administrador ainda está ativando
    (leu o QR Code mas não confirmou com um código).
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="autenticador",
    )
    segredo = models.CharField(max_length=64)
    ativado_em = models.DateTimeField(null=True, blank=True)
    # Último passo de 30 s já usado: o mesmo código não entra duas vezes.
    ultimo_passo = models.BigIntegerField(default=0)
    criado_em = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user} ({'ativo' if self.ativado_em else 'ativando'})"


class CodigoRecuperacaoAdmin(models.Model):
    """Código de uso único para entrar sem o celular. Só o hash fica aqui."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="codigos_de_recuperacao",
    )
    codigo_hash = models.CharField(max_length=64, unique=True)
    criado_em = models.DateTimeField(auto_now_add=True)
    usado_em = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user} ({'usado' if self.usado_em else 'disponível'})"
