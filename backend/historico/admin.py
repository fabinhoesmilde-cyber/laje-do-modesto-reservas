from django.contrib import admin

from .models import Registro


@admin.register(Registro)
class RegistroAdmin(admin.ModelAdmin):
    list_display = ("criado_em", "origem", "usuario_nome", "acao", "codigo_reserva", "objeto")
    list_filter = ("origem", "acao")
    search_fields = ("codigo_reserva", "objeto", "descricao", "usuario_nome")
    date_hierarchy = "criado_em"

    # O histórico só se lê.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
