from django.urls import path
from rest_framework.routers import DefaultRouter
from .disponibilidade_publica import disponibilidade
from .situacao_pagamento import situacao_pagamento
from . import painel, painel_acoes, painel_consultas

from .views import (
    StatusReservaViewSet,
    ReservaViewSet,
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
    path('painel/reservas/<str:codigo>/cancelar/', painel_acoes.cancelar, name='painel-cancelar'),
    path('painel/reservas/<str:codigo>/editar/', painel_acoes.editar, name='painel-editar'),
    path('painel/reservas/<str:codigo>/devolucao-manual-feita/', painel_acoes.devolucao_manual_feita, name='painel-devolucao-feita'),
    path('painel/historico/', painel_consultas.historico, name='painel-historico'),
    path('painel/indicadores/', painel_consultas.indicadores, name='painel-indicadores'),
    path('painel/devolucoes-pendentes/', painel_consultas.devolucoes_pendentes, name='painel-devolucoes'),
    path('painel/clientes/<int:pk>/', painel_consultas.ficha_cliente, name='painel-ficha-cliente'),
    path('painel/exportar/<str:tipo>/', painel_consultas.exportar, name='painel-exportar'),
        path(
        'validar-cupom/',
        validar_cupom,
        name='validar-cupom'
    ),
]