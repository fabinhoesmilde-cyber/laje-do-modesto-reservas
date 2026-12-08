"""
Confere a configuração do Mercado Pago sem mostrar o token.

    python manage.py conferir_mercadopago

Mostra de qual conta é o Access Token do .env (para onde o dinheiro vai),
se é token de produção ou de teste e se a assinatura do webhook está
preenchida.
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from pagamentos.mercadopago import MercadoPagoErro, conta_do_token


def eh_conta_de_teste(conta):
    texto = f"{conta.get('apelido', '')} {conta.get('email', '')}".lower()
    return "testuser" in texto or "test_user" in texto


class Command(BaseCommand):
    help = "Mostra de qual conta é o token do Mercado Pago e confere o .env."

    def handle(self, *args, **opcoes):
        token = getattr(settings, "MERCADOPAGO_ACCESS_TOKEN", "") or ""
        segredo = getattr(settings, "MERCADOPAGO_WEBHOOK_SECRET", "") or ""
        ligado = getattr(settings, "PAGAMENTO_ONLINE_ATIVO", False)
        problemas = []

        self.stdout.write(f"Pagamento online: {'LIGADO' if ligado else 'desligado'}")

        if not token:
            raise CommandError("MERCADOPAGO_ACCESS_TOKEN está vazio no .env.")

        if token.startswith("TEST-"):
            problemas.append("O token começa com TEST- (credencial de teste).")
            self.stdout.write("Tipo de token: TESTE")
        else:
            self.stdout.write("Tipo de token: produção (APP_USR)")

        if segredo:
            self.stdout.write("Assinatura do webhook: preenchida")
        else:
            problemas.append(
                "MERCADOPAGO_WEBHOOK_SECRET está vazio: os avisos de pagamento "
                "do Mercado Pago serão recusados."
            )
            self.stdout.write("Assinatura do webhook: VAZIA")

        try:
            conta = conta_do_token()
        except MercadoPagoErro as erro:
            raise CommandError(f"Não foi possível consultar a conta: {erro}")

        self.stdout.write("")
        self.stdout.write("Conta que vai receber os pagamentos:")
        self.stdout.write(f"  ID:       {conta['id']}")
        self.stdout.write(f"  Apelido:  {conta['apelido'] or '-'}")
        self.stdout.write(f"  E-mail:   {conta['email'] or '-'}")
        self.stdout.write(f"  País:     {conta['pais'] or '-'}")

        if eh_conta_de_teste(conta):
            problemas.append("Essa é uma conta de TESTE do Mercado Pago, não a do vendedor.")

        self.stdout.write("")
        if problemas:
            for texto in problemas:
                self.stdout.write(self.style.WARNING(f"Atenção: {texto}"))
        else:
            self.stdout.write(self.style.SUCCESS(
                "Tudo certo. Confira se o e-mail acima é o da conta do vendedor."
            ))
