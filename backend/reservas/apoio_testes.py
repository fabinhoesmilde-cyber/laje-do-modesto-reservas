from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token


def criar_login_do_cliente(cliente):
    """
    Cria uma conta para o cliente e devolve o cabeçalho de login, pronto
    para usar nas chamadas de teste: self.client.post(..., **cabecalho).
    """
    usuario = get_user_model().objects.create_user(
        username=cliente.email,
        email=cliente.email,
        password="Senha-De-Teste-2026!",
    )
    cliente.user = usuario
    cliente.save(update_fields=["user"])

    token = Token.objects.create(user=usuario)

    return {"HTTP_AUTHORIZATION": f"Token {token.key}"}

def postar_reserva(client, dados, content_type="application/json", **cabecalho):
    """
    Envia /api/criar-reserva/ como cliente logado (só quem tem conta pode
    reservar). Se o teste não mandar login, usa a conta do cliente descrito
    em `dados` (nome, cpf, telefone, email), criando-a se preciso.
    """
    from clientes.models import Cliente

    if "HTTP_AUTHORIZATION" not in cabecalho and dados.get("cpf"):
        cliente = Cliente.objects.filter(cpf=dados["cpf"]).first()

        if cliente is None:
            cliente = Cliente.objects.create(
                nome=dados.get("nome") or "Cliente Teste",
                cpf=dados["cpf"],
                telefone=dados.get("telefone") or "21999999999",
                email=dados.get("email") or f"{dados['cpf']}@example.com",
            )

        if cliente.user_id:
            token, _ = Token.objects.get_or_create(user=cliente.user)
            cabecalho["HTTP_AUTHORIZATION"] = f"Token {token.key}"
        else:
            cabecalho.update(criar_login_do_cliente(cliente))

    return client.post(
        "/api/criar-reserva/",
        dados,
        content_type=content_type,
        **cabecalho,
    )


def contratada_ha(reserva, dias=30):
    """
    Faz a reserva parecer contratada há `dias` dias (criação e pagamentos),
    para testar a taxa de cancelamento fora do prazo de arrependimento
    (art. 49 do CDC: 7 dias da contratação).
    """
    from datetime import timedelta

    from django.utils import timezone

    from pagamentos.models import Pagamento
    from reservas.models import Reserva

    antes = timezone.now() - timedelta(days=dias)
    Reserva.objects.filter(pk=reserva.pk).update(criado_em=antes)
    Pagamento.objects.filter(reserva=reserva).update(data_pagamento=antes)
    reserva.refresh_from_db()
    return reserva
