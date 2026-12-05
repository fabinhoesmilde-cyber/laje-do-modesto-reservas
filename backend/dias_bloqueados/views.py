from rest_framework import viewsets
from config.autenticacao import TokenComValidade
from historico.registro import RegistraCadastro

from config.permissions import IsAdminOrReadOnly

from .models import DiaBloqueado
from .serializers import DiaBloqueadoSerializer


class DiaBloqueadoViewSet(RegistraCadastro, viewsets.ModelViewSet):

    queryset = DiaBloqueado.objects.all().order_by("data")
    serializer_class = DiaBloqueadoSerializer

    authentication_classes = [TokenComValidade]
    permission_classes = [IsAdminOrReadOnly]