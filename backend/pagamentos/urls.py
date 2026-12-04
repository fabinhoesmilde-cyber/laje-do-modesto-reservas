from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import PagamentoViewSet, webhook_mercadopago

router = DefaultRouter()
router.register(r'pagamentos', PagamentoViewSet)

urlpatterns = [
    # Vem antes do router para "webhook" não ser lido como id de pagamento.
    path(
        'pagamentos/webhook/',
        webhook_mercadopago,
        name='webhook_mercadopago'
    ),
] + router.urls
