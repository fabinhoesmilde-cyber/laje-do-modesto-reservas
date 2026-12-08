from django.contrib import admin

from .models import Aceite, Documento


@admin.register(Documento)
class DocumentoAdmin(admin.ModelAdmin):
    list_display = ("tipo", "versao", "titulo", "situacao", "publicado_em")
    list_filter = ("tipo", "situacao")
    readonly_fields = ("hash_conteudo", "publicado_em", "publicado_por", "criado_em", "atualizado_em")

    # Versões são criadas e publicadas pelo painel (com histórico).
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Aceite)
class AceiteAdmin(admin.ModelAdmin):
    list_display = ("aceito_em", "cliente", "documento", "natureza", "origem", "reserva")
    list_filter = ("natureza", "origem", "documento__tipo")
    search_fields = ("cliente__nome", "cliente__email", "reserva__codigo_reserva")
    date_hierarchy = "aceito_em"

    # Aceite só se lê.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
