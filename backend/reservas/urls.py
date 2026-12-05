from django.urls import path
from rest_framework.routers import DefaultRouter
from .disponibilidade_publica import disponibilidade
from .situacao_pagamento import situacao_pagamento
from . import painel

from .views import (
    StatusReservaViewSet,
    ReservaViewSet,
    consultar_reserva,
    aprovar_alteracao,
    rejeitar_alteracao,
    aprovar_cancelamento,
    rejeitar_cancelamento,
    criar_reserva,
    validar_cupom
)


router = DefaultRouter()
router.register(r'status-reserva', StatusReservaViewSet)
router.register(r'reservas', ReservaViewSet)

urlpatterns = router.urls + [
        path(
        'disponibilidade/',
        disponibilidade,
        name='disponibilidade'
    ),
    
    path(
        'consultar-reserva/',
        consultar_reserva,
        name='consultar-reserva'
    ),

    path(
        'aprovar-alteracao/',
        aprovar_alteracao,
        name='aprovar-alteracao'
    ),

    path(
        'rejeitar-alteracao/',
        rejeitar_alteracao,
        name='rejeitar-alteracao'
    ),
    path(
        'aprovar-cancelamento/',
        aprovar_cancelamento,
        name='aprovar-cancelamento'
    ),
    path(
        'rejeitar-cancelamento/',
        rejeitar_cancelamento,
        name='rejeitar-cancelamento'
    ),
    path(
        'criar-reserva/',
        criar_reserva,
        name='criar-reserva'
    ),
    path(
        'situacao-pagamento/',
        situacao_pagamento,
        name='situacao-pagamento'
    ),
    path('painel/pagamentos/', painel.pagamentos, name='painel-pagamentos'),
    path('painel/relatorio/', painel.relatorio, name='painel-relatorio'),
    path('painel/nova-reserva/', painel.nova_reserva, name='painel-nova-reserva'),
        path(
        'validar-cupom/',
        validar_cupom,
        name='validar-cupom'
    ),
]