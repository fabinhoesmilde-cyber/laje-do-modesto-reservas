
from rest_framework import viewsets
from config.autenticacao import TokenComValidade
from historico.registro import RegistraCadastro
from rest_framework.permissions import SAFE_METHODS, BasePermission

from config.permissions import IsAdminUser
from .models import Adicional
from .serializers import AdicionalSerializer


class AdicionalPermission(BasePermission):

    def has_permission(self, request, view):

        if request.method in SAFE_METHODS:
            return True

        return IsAdminUser().has_permission(request, view)


class AdicionalViewSet(RegistraCadastro, viewsets.ModelViewSet):
    serializer_class = AdicionalSerializer
    authentication_classes = [TokenComValidade]
    permission_classes = [AdicionalPermission]

    def get_queryset(self):
        user = self.request.user

        if user.is_authenticated and (user.is_staff or user.is_superuser):
            return Adicional.objects.prefetch_related("ja_inclui")

        return Adicional.objects.filter(ativo=True).prefetch_related(
            "ja_inclui"
        )
