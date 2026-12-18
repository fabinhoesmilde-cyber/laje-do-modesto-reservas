from django.contrib.auth import authenticate
from rest_framework import status
from config.autenticacao import TokenComValidade, token_valido
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from clientes.models import Cliente
from config import sessao_cliente, tentativas
from documentos.aceites import ip_do_pedido
from clientes.utils import formatar_cpf, somente_digitos, telefone_valido

from .cadastro import erro
from .permissoes import IsCliente

MENSAGEM_LOGIN_BLOQUEADO = (
    f"Muitas tentativas erradas. Aguarde {tentativas.BLOQUEIO_MINUTOS} "
    "minutos e tente de novo, ou use \"Esqueci a senha\"."
)

# Igual para e-mail inexistente, senha errada, conta inativa ou da equipe:
# assim a resposta não revela quem é cliente.
MENSAGEM_LOGIN_INVALIDO = "E-mail ou senha incorretos."


class LoginThrottle(AnonRateThrottle):
    """Limita tentativas de login por endereço (IP), contra adivinhação."""
    scope = "login"
    rate = "20/hour"


def dados_do_cliente(cliente):
    cpf = formatar_cpf(cliente.cpf)

    return {
        "nome": cliente.nome,
        "email": cliente.email,
        "telefone": cliente.telefone,
        # CPF parcialmente escondido: o cliente se reconhece, mas quem
        # roubar o acesso não leva o número inteiro.
        "cpf": "***.***." + cpf[8:],
    }


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([LoginThrottle])
def login_cliente(request):
    dados = request.data

    if not isinstance(dados, dict):
        return erro("Dados inválidos.")

    email = str(dados.get("email") or "").strip().lower()
    senha = str(dados.get("senha") or "")

    if not email or not senha:
        return erro("Informe o e-mail e a senha.")

    ip = ip_do_pedido(request)

    # Limite por conta, além do por IP do LoginThrottle: sem ele, quem troca
    # de IP a cada tentativa pode chutar senhas à vontade.
    if tentativas.bloqueado("cliente", email, ip):
        return erro(MENSAGEM_LOGIN_BLOQUEADO, status.HTTP_429_TOO_MANY_REQUESTS)

    # authenticate já recusa contas desativadas
    usuario = authenticate(request=request, username=email, password=senha)
    cliente = None

    if usuario is not None and not usuario.is_staff:
        cliente = Cliente.objects.filter(user=usuario).first()

    if cliente is None:
        tentativas.contar_falha("cliente", email, ip)
        return erro(MENSAGEM_LOGIN_INVALIDO, status.HTTP_401_UNAUTHORIZED)

    tentativas.limpar("cliente", email, ip)

    # Reaproveita o token ainda válido (outros aparelhos continuam
    # logados); vencido, gera outro.
    token = token_valido(usuario)

    # O token vai só no cookie HttpOnly: nenhum JavaScript da página o lê.
    return sessao_cliente.gravar_cookies(
        Response({"cliente": dados_do_cliente(cliente)}), token
    )


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
def logout_cliente(request):
    """
    Apaga o token (o acesso deste login deixa de valer nos aparelhos do
    cliente) e os cookies deste navegador. Funciona mesmo com o login já
    vencido: aí só limpa os cookies.
    """
    try:
        autenticado = TokenComValidade().authenticate(request)
    except (AuthenticationFailed, PermissionDenied):
        autenticado = None

    usuario = autenticado[0] if autenticado else None
    if usuario is not None and not (usuario.is_staff or usuario.is_superuser):
        Token.objects.filter(user=usuario).delete()

    return sessao_cliente.apagar_cookies(
        Response({"mensagem": "Você saiu da sua conta."})
    )


@api_view(["GET", "PATCH"])
@authentication_classes([TokenComValidade])
@permission_classes([IsCliente])
def meus_dados(request):
    cliente = Cliente.objects.get(user=request.user)

    if request.method == "PATCH":
        dados = request.data

        if not isinstance(dados, dict):
            return erro("Dados inválidos.")

        # Só nome e telefone podem mudar por aqui. E-mail e CPF identificam
        # o cliente (e as reservas dele), então não são alterados.
        if "nome" in dados:
            nome = str(dados.get("nome") or "").strip()

            if not nome:
                return erro("O nome não pode ficar vazio.")

            if len(nome) > 150:
                return erro("O nome é muito longo.")

            cliente.nome = nome

        if "telefone" in dados:
            telefone = str(dados.get("telefone") or "").strip()

            if not telefone_valido(telefone):
                return erro("Telefone inválido. Informe o DDD e o número.")

            cliente.telefone = telefone

        cliente.save()

        request.user.first_name = cliente.nome[:150]
        request.user.save(update_fields=["first_name"])

    return Response(dados_do_cliente(cliente))