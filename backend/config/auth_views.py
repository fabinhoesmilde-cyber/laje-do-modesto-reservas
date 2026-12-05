
from django.contrib.auth import authenticate
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from config.autenticacao import TokenComValidade, novo_token
from config.permissions import IsAdminUser
from rest_framework import status
from rest_framework.decorators import throttle_classes
from rest_framework.throttling import AnonRateThrottle


class AdminLoginThrottle(AnonRateThrottle):
    scope = 'admin_login'
    rate = '10/hour'


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([AdminLoginThrottle])
def admin_login(request):
    username = request.data.get('username')
    password = request.data.get('password')

    user = authenticate(
        username=username,
        password=password
    )

    if not user:
        return Response(
            {'erro': 'Usuário ou senha inválidos'},
            status=status.HTTP_401_UNAUTHORIZED
        )

    # Permite somente contas autorizadas como administradoras.
    if not (user.is_staff or user.is_superuser):
        return Response(
            {'erro': 'Acesso permitido apenas para administradores.'},
            status=status.HTTP_403_FORBIDDEN
        )

    # Cada login gera um token novo (o anterior deixa de valer).
    token = novo_token(user)

    return Response({
        'token': token.key,
        'username': user.username
    })


@api_view(['POST'])
@authentication_classes([TokenComValidade])
@permission_classes([IsAdminUser])
def admin_logout(request):
    """Sair do painel: o token é apagado no servidor."""
    request.auth.delete()
    return Response({'mensagem': 'Você saiu do painel.'})
