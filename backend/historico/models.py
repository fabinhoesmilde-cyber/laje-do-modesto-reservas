"""
Histórico: quem fez o quê, e quando.

Cada linha é gravada na mesma transação da ação. Se a ação for desfeita
(erro, Mercado Pago recusou etc.), a linha some junto: o histórico só
mostra o que de fato aconteceu. Ninguém edita nem apaga linhas pelo
sistema; o admin do Django só lê.
"""
from django.conf import settings
from django.db import models


class Registro(models.Model):
    # Quem fez
    ADMIN = "ADMIN"
    CLIENTE = "CLIENTE"
    SISTEMA = "SISTEMA"
    MERCADO_PAGO = "MERCADO_PAGO"
    ORIGENS = [
        (ADMIN, "Administrador"),
        (CLIENTE, "Cliente"),
        (SISTEMA, "Sistema"),
        (MERCADO_PAGO, "Mercado Pago"),
    ]

    # Reservas
    RESERVA_CRIADA = "RESERVA_CRIADA"
    PAGAMENTO_APROVADO = "PAGAMENTO_APROVADO"
    PAGAMENTO_DEVOLVIDO = "PAGAMENTO_DEVOLVIDO"
    RESERVA_EXPIRADA = "RESERVA_EXPIRADA"
    RESERVA_CANCELADA = "RESERVA_CANCELADA"
    CANCELAMENTO_PEDIDO = "CANCELAMENTO_PEDIDO"
    CANCELAMENTO_APROVADO = "CANCELAMENTO_APROVADO"
    CANCELAMENTO_REJEITADO = "CANCELAMENTO_REJEITADO"
    ALTERACAO_PEDIDA = "ALTERACAO_PEDIDA"
    ALTERACAO_PAGA = "ALTERACAO_PAGA"
    ALTERACAO_APROVADA = "ALTERACAO_APROVADA"
    ALTERACAO_REJEITADA = "ALTERACAO_REJEITADA"
    ALTERACAO_EXPIRADA = "ALTERACAO_EXPIRADA"
    ALTERACAO_DEVOLVIDA = "ALTERACAO_DEVOLVIDA"
    RESERVA_EDITADA = "RESERVA_EDITADA"
    DEVOLUCAO_MANUAL_FEITA = "DEVOLUCAO_MANUAL_FEITA"
    DADOS_CORRIGIDOS = "DADOS_CORRIGIDOS"

    # Cadastros do painel (cupons, adicionais, dias bloqueados, clientes,
    # valores e horários)
    CRIADO = "CRIADO"
    ALTERADO = "ALTERADO"
    EXCLUIDO = "EXCLUIDO"

    # Acesso ao painel
    LOGIN_ADMIN = "LOGIN_ADMIN"
    LOGIN_ADMIN_FALHOU = "LOGIN_ADMIN_FALHOU"
    SENHA_ADMIN_REDEFINIDA = "SENHA_ADMIN_REDEFINIDA"
    SENHA_ADMIN_TROCADA = "SENHA_ADMIN_TROCADA"
    ADMIN_CRIADO = "ADMIN_CRIADO"
    ADMIN_DESATIVADO = "ADMIN_DESATIVADO"
    ADMIN_REATIVADO = "ADMIN_REATIVADO"
    SESSAO_ADMIN_ENCERRADA = "SESSAO_ADMIN_ENCERRADA"
    AUTENTICADOR_ATIVADO = "AUTENTICADOR_ATIVADO"
    AUTENTICADOR_DESATIVADO = "AUTENTICADOR_DESATIVADO"

    ACOES = [
        (RESERVA_CRIADA, "Reserva criada"),
        (PAGAMENTO_APROVADO, "Pagamento aprovado"),
        (PAGAMENTO_DEVOLVIDO, "Pagamento devolvido"),
        (RESERVA_EXPIRADA, "Prazo de pagamento vencido"),
        (RESERVA_CANCELADA, "Reserva cancelada"),
        (CANCELAMENTO_PEDIDO, "Cancelamento pedido"),
        (CANCELAMENTO_APROVADO, "Cancelamento aprovado"),
        (CANCELAMENTO_REJEITADO, "Cancelamento rejeitado"),
        (ALTERACAO_PEDIDA, "Alteração pedida"),
        (ALTERACAO_PAGA, "Diferença da alteração paga"),
        (ALTERACAO_APROVADA, "Alteração aprovada"),
        (ALTERACAO_REJEITADA, "Alteração rejeitada"),
        (ALTERACAO_EXPIRADA, "Alteração não paga a tempo"),
        (ALTERACAO_DEVOLVIDA, "Diferença da alteração devolvida"),
        (RESERVA_EDITADA, "Reserva editada pelo administrador"),
        (DEVOLUCAO_MANUAL_FEITA, "Devolução manual feita"),
        (DADOS_CORRIGIDOS, "Dados antigos corrigidos"),
        (CRIADO, "Cadastro criado"),
        (ALTERADO, "Cadastro alterado"),
        (EXCLUIDO, "Cadastro excluído"),
        (LOGIN_ADMIN, "Entrada no painel"),
        (LOGIN_ADMIN_FALHOU, "Tentativa de entrada recusada"),
        (SESSAO_ADMIN_ENCERRADA, "Sessão ou aparelho do painel encerrado"),
        (SENHA_ADMIN_REDEFINIDA, "Senha do administrador redefinida"),
        (SENHA_ADMIN_TROCADA, "Senha do administrador trocada no painel"),
        (ADMIN_CRIADO, "Administrador adicionado"),
        (ADMIN_DESATIVADO, "Administrador desativado"),
        (ADMIN_REATIVADO, "Administrador reativado"),
        (AUTENTICADOR_ATIVADO, "Aplicativo autenticador ativado"),
        (AUTENTICADOR_DESATIVADO, "Aplicativo autenticador desativado"),
    ]

    criado_em = models.DateTimeField(auto_now_add=True, db_index=True)
    origem = models.CharField(max_length=20, choices=ORIGENS)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # Cópias em texto: continuam legíveis mesmo se o usuário ou a reserva
    # forem apagados um dia.
    usuario_nome = models.CharField(max_length=150, blank=True, default="")
    acao = models.CharField(max_length=30, choices=ACOES, db_index=True)
    descricao = models.TextField()
    reserva = models.ForeignKey(
        "reservas.Reserva",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="historico",
    )
    codigo_reserva = models.CharField(max_length=20, blank=True, default="")
    objeto = models.CharField(max_length=150, blank=True, default="")
    dados = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-criado_em", "-id"]
        verbose_name = "registro do histórico"
        verbose_name_plural = "histórico"

    def __str__(self):
        alvo = self.codigo_reserva or self.objeto
        return f"{self.criado_em:%d/%m/%Y %H:%M} - {self.get_acao_display()} - {alvo}"
