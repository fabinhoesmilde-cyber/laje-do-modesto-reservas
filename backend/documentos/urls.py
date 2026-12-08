from django.urls import path

from . import views

urlpatterns = [
    path("documentos/", views.vigentes, name="documentos-vigentes"),
    path("documentos/<str:tipo>/", views.vigente, name="documento-vigente"),
    path("documentos/<str:tipo>/versoes/", views.versoes, name="documento-versoes"),
    path("documentos/<str:tipo>/versoes/<int:numero>/", views.versao, name="documento-versao"),

    path("painel/documentos/", views.painel_documentos, name="painel-documentos"),
    path("painel/documentos/<int:pk>/", views.painel_documento, name="painel-documento"),
    path("painel/documentos/<int:pk>/publicar/", views.painel_publicar, name="painel-documento-publicar"),
    path("painel/aceites/", views.painel_aceites, name="painel-aceites"),
]
