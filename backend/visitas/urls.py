from django.urls import path

from .views import registrar_visita, visitas_do_painel

urlpatterns = [
    path("visita/", registrar_visita, name="registrar-visita"),
    path("painel/visitas/", visitas_do_painel, name="painel-visitas"),
]
