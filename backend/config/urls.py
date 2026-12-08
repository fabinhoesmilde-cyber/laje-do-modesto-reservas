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

from .auth_views import admin_login, admin_login_codigo, admin_logout
from .senha_admin import admin_esqueci_senha, admin_redefinir_senha

urlpatterns = [
    path('api/admin-login/', admin_login, name='admin_login'),
    path('api/admin-login/codigo/', admin_login_codigo, name='admin_login_codigo'),
    path('api/admin-esqueci-senha/', admin_esqueci_senha, name='admin_esqueci_senha'),
    path('api/admin-redefinir-senha/', admin_redefinir_senha, name='admin_redefinir_senha'),
    path('api/admin-logout/', admin_logout, name='admin_logout'),

    path('api/', include('clientes.urls')),
    path('api/', include('reservas.urls')),
    path('api/', include('cupons.urls')),
    path('api/', include('adicionais.urls')),
    path('api/', include('pagamentos.urls')),
    path('api/', include('users.urls')),
    path('api/', include('documentos.urls')),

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
