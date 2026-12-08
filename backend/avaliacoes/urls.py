from django.urls import path

from . import views

urlpatterns = [
    path("avaliacao/consultar/", views.consultar_avaliacao, name="avaliacao-consultar"),
    path("avaliacao/responder/", views.responder_avaliacao, name="avaliacao-responder"),
    path("painel/avaliacoes/", views.painel_avaliacoes, name="painel-avaliacoes"),
]
