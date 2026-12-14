from django.urls import path

from . import views

urlpatterns = [
    path("painel/notificacoes/", views.lista_de_notificacoes, name="painel_notificacoes"),
    path("painel/notificacoes/contagem/", views.contagem_de_notificacoes, name="painel_notificacoes_contagem"),
    path("painel/notificacoes/todas-lidas/", views.marcar_todas_lidas, name="painel_notificacoes_todas_lidas"),
    path("painel/notificacoes/<int:notificacao_id>/lida/", views.marcar_lida, name="painel_notificacao_lida"),
    path("painel/push/", views.push_do_painel, name="painel_push"),
    path("painel/push/inscrever/", views.inscrever_push, name="painel_push_inscrever"),
    path("painel/push/cancelar/", views.cancelar_push, name="painel_push_cancelar"),
    path("painel/push/teste/", views.testar_push, name="painel_push_teste"),
    path("painel/push/<int:inscricao_id>/remover/", views.remover_push, name="painel_push_remover"),
]
