"""
Gera um exemplo de cada e-mail que o sistema manda ao cliente.

Usa as mesmas funções do sistema, com uma reserva e um cliente de mentira
(nada é gravado no banco).

    python manage.py testar_emails                       # mostra no terminal
    python manage.py testar_emails --html previa.html    # prévia para abrir no navegador
    python manage.py testar_emails --para voce@exemplo.com
        # envia de verdade, pelo SMTP do .env, um de cada para esse endereço
"""
import datetime
import html
from decimal import Decimal
from types import SimpleNamespace

from django.conf import settings
from django.core import mail
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.test.utils import override_settings

from reservas import emails
from users.senha import enviar_email_reinicio
from users.servicos import enviar_email_confirmacao

PREFIXO = "[TESTE] "


def _reserva_de_exemplo():
    cliente = SimpleNamespace(nome="Maria Exemplo da Silva", email="cliente@exemplo.com")
    return SimpleNamespace(
        cliente=cliente,
        codigo_reserva="LM-EXEMPLO",
        data_reserva=datetime.date(2027, 1, 16),
        hora_inicio=datetime.time(14, 0),
        hora_fim=datetime.time(22, 0),
        valor_total=Decimal("1140.00"),
        valor_taxa_servico=Decimal("20.00"),
        valor_reembolso=Decimal("1140.00"),
        taxa_cancelamento=Decimal("0"),
        valor_pago_exemplo=Decimal("1140.00"),
    )


def _reserva_cancelada_com_taxa():
    r = _reserva_de_exemplo()
    r.taxa_cancelamento = Decimal("244.00")
    r.valor_reembolso = Decimal("896.00")
    return r


def _reserva_da_regra_v2(cancelada=False):
    r = _reserva_de_exemplo()
    r.politica_cancelamento = "v2"
    r.valor_base = Decimal("700.00")
    r.valor_desconto = Decimal("0")
    r.valor_materiais = Decimal("60.00")
    if cancelada:
        # 30% de 1.140 - 20 (taxa de serviço) - 60 (materiais) = 318
        r.percentual_multa = 30
        r.taxa_cancelamento = Decimal("338.00")
        r.valor_reembolso = Decimal("802.00")
    return r


def _comprovante_de_exemplo(r):
    """Dados do PDF de exemplo (os mesmos campos de dados_do_comprovante)."""
    from django.utils import timezone
    from reservas.comprovante import _contato

    return {
        "cliente": r.cliente.nome,
        "codigo": r.codigo_reserva,
        "data": r.data_reserva,
        "inicio": r.hora_inicio,
        "fim": r.hora_fim,
        "situacao": "Confirmada",
        "pagamento": "Pago (Pix)",
        "itens": [
            ("Locação do espaço (8 horas)", Decimal("700.00")),
            ("2 horas extras", Decimal("120.00")),
            ("Som Ambiente", Decimal("300.00")),
            ("Taxa de serviço", Decimal("20.00")),
        ],
        "total": r.valor_total,
        "contato": _contato(),
        "emitido_em": timezone.localtime(),
    }


# (nome na lista, função que envia)
def _exemplos():
    r = _reserva_de_exemplo()
    usuario = SimpleNamespace(first_name="Maria", email="cliente@exemplo.com")
    return [
        ("Cadastro: confirmar e-mail",
         lambda: enviar_email_confirmacao("cliente@exemplo.com", "Maria", "TOKEN-DE-EXEMPLO")),
        ("Esqueci a senha",
         lambda: enviar_email_reinicio(usuario, "TOKEN-DE-EXEMPLO")),
        ("Reserva confirmada (pagamento aprovado), com o comprovante em PDF",
         lambda: emails.enviar_reserva_confirmada(r, _comprovante_de_exemplo(r))),
        ("Reserva confirmada pela regra de cancelamento v2, com a tabela de multas",
         lambda: emails.enviar_reserva_confirmada(
             _reserva_da_regra_v2(), _comprovante_de_exemplo(r))),
        ("Cancelamento com multa (regra v2) aprovado pelo administrador",
         lambda: emails.enviar_reserva_cancelada_pelo_cliente(
             _reserva_da_regra_v2(cancelada=True),
             {"automatico": Decimal("802.00"), "manual": Decimal("0")}, "aprovado")),
        ("Cancelada pelo cliente no prazo de arrependimento",
         lambda: emails.enviar_reserva_cancelada_pelo_cliente(
             r, {"automatico": Decimal("1140.00"), "manual": Decimal("0")}, "arrependimento")),
        ("Cancelada pelo cliente com mais de 7 dias de antecedência",
         lambda: emails.enviar_reserva_cancelada_pelo_cliente(
             r, {"automatico": Decimal("1140.00"), "manual": Decimal("0")}, "prazo")),
        ("Cancelamento com taxa aprovado pelo administrador",
         lambda: emails.enviar_reserva_cancelada_pelo_cliente(
             _reserva_cancelada_com_taxa(),
             {"automatico": Decimal("896.00"), "manual": Decimal("0")}, "aprovado")),
        ("Pagamento devolvido (pagou depois do prazo e a data foi ocupada)",
         lambda: emails.enviar_pagamento_devolvido(r)),
        ("Alteração aprovada",
         lambda: emails.enviar_alteracao_decidida(r, True, Decimal("0"))),
        ("Alteração aprovada, com diferença a devolver",
         lambda: emails.enviar_alteracao_decidida(r, True, Decimal("-60.00"))),
        ("Alteração não aprovada",
         lambda: emails.enviar_alteracao_decidida(r, False, Decimal("0"))),
        ("Alteração não aprovada, devolvendo a diferença paga",
         lambda: emails.enviar_alteracao_decidida(r, False, Decimal("120.00"))),
        ("Cancelada pelo administrador (devolução pelo Mercado Pago)",
         lambda: emails.enviar_reserva_cancelada_pelo_admin(r, Decimal("1140.00"), Decimal("0"))),
        ("Cancelada pelo administrador (pago por fora, devolução manual)",
         lambda: emails.enviar_reserva_cancelada_pelo_admin(r, Decimal("0"), Decimal("1140.00"))),
        ("Data ou horário alterado pelo administrador",
         lambda: emails.enviar_reserva_alterada_pelo_admin(r)),
    ]


def gerar_exemplos():
    """Devolve [(nome, EmailMessage)], sem enviar nada."""
    gerados = []
    with override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend"):
        guardados = getattr(mail, "outbox", None)
        mail.outbox = []
        try:
            for nome, enviar in _exemplos():
                antes = len(mail.outbox)
                enviar()
                if len(mail.outbox) != antes + 1:
                    raise CommandError(f"O e-mail '{nome}' não foi gerado.")
                gerados.append((nome, mail.outbox[-1]))
        finally:
            if guardados is None:
                del mail.outbox
            else:
                mail.outbox = guardados
    return gerados


def _html(gerados):
    blocos = []
    for i, (nome, msg) in enumerate(gerados, 1):
        blocos.append(
            "<section>"
            f"<h2>{i}. {html.escape(nome)}</h2>"
            f"<p><b>Assunto:</b> {html.escape(msg.subject)}<br>"
            f"<b>De:</b> {html.escape(msg.from_email)}"
            + "".join(f"<br><b>Anexo:</b> {html.escape(anexo[0])}" for anexo in msg.attachments)
            + "</p>"
            f"<pre>{html.escape(msg.body)}</pre>"
            "</section>"
        )
    return (
        "<!DOCTYPE html><html lang='pt-BR'><head><meta charset='utf-8'>"
        "<title>Prévia dos e-mails - Laje do Modesto</title>"
        "<style>body{font-family:Arial,sans-serif;background:#f5f7fb;margin:0;padding:24px;color:#1f2937}"
        "h1{margin:0 0 6px}main{max-width:760px;margin:auto}"
        "section{background:#fff;border:1px solid #e5e7eb;border-radius:14px;padding:18px 22px;margin:16px 0}"
        "h2{font-size:17px;margin:0 0 8px}p{color:#4b5563;font-size:14px}"
        "pre{white-space:pre-wrap;font-family:Consolas,monospace;font-size:13.5px;line-height:1.55;"
        "background:#f9fafb;border-radius:10px;padding:14px;margin:0}</style></head><body><main>"
        f"<h1>Prévia dos e-mails</h1><p>{len(gerados)} e-mails, com uma reserva de exemplo. "
        "O rodapé vem de Configurações &gt; Informações da Laje.</p>"
        + "".join(blocos) + "</main></body></html>"
    )


class Command(BaseCommand):
    help = "Mostra (ou envia para um endereço de teste) um exemplo de cada e-mail."

    def add_arguments(self, parser):
        parser.add_argument("--para", help="Envia de verdade, um de cada, para este e-mail.")
        parser.add_argument("--html", help="Grava a prévia neste arquivo HTML.")

    def handle(self, *args, **opcoes):
        para = (opcoes.get("para") or "").strip()
        if para:
            try:
                validate_email(para)
            except ValidationError:
                raise CommandError("Endereço de e-mail inválido.")

        gerados = gerar_exemplos()

        if opcoes.get("html"):
            with open(opcoes["html"], "w", encoding="utf-8") as arquivo:
                arquivo.write(_html(gerados))
            self.stdout.write(f"Prévia gravada em {opcoes['html']}")
        elif not para:
            for i, (nome, msg) in enumerate(gerados, 1):
                self.stdout.write(f"\n===== {i}. {nome} =====")
                self.stdout.write(f"Assunto: {msg.subject}")
                self.stdout.write(msg.body)

        if not para:
            return

        self.stdout.write(
            f"Enviando {len(gerados)} e-mails para {para} "
            f"(servidor: {getattr(settings, 'EMAIL_HOST', '?')})..."
        )
        conexao = mail.get_connection(fail_silently=False)
        falhas = 0
        for i, (nome, msg) in enumerate(gerados, 1):
            msg.to = [para]
            msg.subject = PREFIXO + msg.subject
            msg.connection = conexao
            try:
                msg.send(fail_silently=False)
                self.stdout.write(self.style.SUCCESS(f"  {i:2}. enviado: {nome}"))
            except Exception as erro:  # mostra o motivo e segue para o próximo
                falhas += 1
                self.stdout.write(self.style.ERROR(f"  {i:2}. FALHOU: {nome} ({erro.__class__.__name__}: {erro})"))

        if falhas:
            raise CommandError(f"{falhas} e-mail(s) não foram enviados.")
        self.stdout.write(self.style.SUCCESS("Pronto. Confira a caixa de entrada (e o spam)."))
