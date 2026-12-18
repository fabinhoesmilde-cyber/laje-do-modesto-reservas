"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings

from .auth_views import admin_login, admin_login_codigo, admin_logout, admin_sessao
from .autenticador import (
    confirmar_autenticador,
    desativar_autenticador,
    iniciar_autenticador,
    novos_codigos_de_recuperacao,
    situacao_autenticador,
)
from .sessoes_views import (
    encerrar_outras_sessoes,
    encerrar_sessao,
    revogar_aparelho_do_painel,
    sessoes_do_painel,
)
from .senha_admin import admin_esqueci_senha, admin_redefinir_senha
from .acesso_admin import (
    acesso_ao_painel,
    adicionar_administrador,
    desativar_administrador,
    reativar_administrador,
    reenviar_convite,
    trocar_minha_senha,
)

urlpatterns = [
    path('api/admin-login/', admin_login, name='admin_login'),
    path('api/admin-login/codigo/', admin_login_codigo, name='admin_login_codigo'),
    path('api/admin-esqueci-senha/', admin_esqueci_senha, name='admin_esqueci_senha'),
    path('api/admin-redefinir-senha/', admin_redefinir_senha, name='admin_redefinir_senha'),
    path('api/admin-logout/', admin_logout, name='admin_logout'),
    path('api/admin-sessao/', admin_sessao, name='admin_sessao'),

    # Acesso ao painel: a própria senha e os administradores
    path('api/painel/acesso/', acesso_ao_painel, name='painel_acesso'),
    path('api/painel/minha-senha/', trocar_minha_senha, name='painel_minha_senha'),
    path('api/painel/autenticador/', situacao_autenticador, name='painel_autenticador'),
    path('api/painel/autenticador/iniciar/', iniciar_autenticador, name='painel_autenticador_iniciar'),
    path('api/painel/autenticador/confirmar/', confirmar_autenticador, name='painel_autenticador_confirmar'),
    path('api/painel/autenticador/novos-codigos/', novos_codigos_de_recuperacao, name='painel_autenticador_codigos'),
    path('api/painel/autenticador/desativar/', desativar_autenticador, name='painel_autenticador_desativar'),
    path('api/painel/sessoes/', sessoes_do_painel, name='painel_sessoes'),
    path('api/painel/sessoes/encerrar-outras/', encerrar_outras_sessoes, name='painel_encerrar_outras'),
    path('api/painel/sessoes/<int:sessao_id>/encerrar/', encerrar_sessao, name='painel_encerrar_sessao'),
    path('api/painel/aparelhos/<int:aparelho_id>/revogar/', revogar_aparelho_do_painel, name='painel_revogar_aparelho'),
    path('api/painel/administradores/', adicionar_administrador, name='painel_adicionar_admin'),
    path('api/painel/administradores/<int:admin_id>/convite/', reenviar_convite, name='painel_reenviar_convite'),
    path('api/painel/administradores/<int:admin_id>/desativar/', desativar_administrador, name='painel_desativar_admin'),
    path('api/painel/administradores/<int:admin_id>/reativar/', reativar_administrador, name='painel_reativar_admin'),

    path('api/', include('clientes.urls')),
    path('api/', include('reservas.urls')),
    path('api/', include('cupons.urls')),
    path('api/', include('adicionais.urls')),
    path('api/', include('pagamentos.urls')),
    path('api/', include('users.urls')),
    path('api/', include('documentos.urls')),
    path('api/', include('avaliacoes.urls')),
    path('api/', include('notificacoes.urls')),
    path('api/', include('visitas.urls')),

    # Valores da reserva
    path(
        "api/configuracao-laje/",
        include("configuracao_laje.urls")
    ),
    # Dias bloqueados
    path(
        "api/dias-bloqueados/",
        include("dias_bloqueados.urls")
    ),

]

# Admin do Django (/admin/): entra só com usuário e senha, sem o código por
# e-mail do painel. Em produção, desligue com ADMIN_DJANGO_ATIVO=False.
if settings.ADMIN_DJANGO_ATIVO:
    urlpatterns.insert(0, path('admin/', admin.site.urls))
