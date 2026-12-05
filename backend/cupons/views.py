
from rest_framework import viewsets
from config.autenticacao import TokenComValidade

from config.permissions import IsAdminUser
from .models import Cupom
from .serializers import CupomSerializer


class CupomViewSet(viewsets.ModelViewSet):
    queryset = Cupom.objects.all()
    serializer_class = CupomSerializer

    authentication_classes = [TokenComValidade]
    permission_classes = [IsAdminUser]
