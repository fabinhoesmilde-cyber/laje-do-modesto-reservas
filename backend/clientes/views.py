
from rest_framework import viewsets
from config.autenticacao import TokenComValidade
from historico.registro import RegistraCadastro

from config.permissions import IsAdminUser
from .models import Cliente
from .serializers import ClienteSerializer


class ClienteViewSet(RegistraCadastro, viewsets.ModelViewSet):
    queryset = Cliente.objects.all()
    serializer_class = ClienteSerializer

    authentication_classes = [TokenComValidade]
    permission_classes = [IsAdminUser]
