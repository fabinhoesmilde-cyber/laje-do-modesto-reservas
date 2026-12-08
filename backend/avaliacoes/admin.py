from django.contrib import admin

from .models import Avaliacao


@admin.register(Avaliacao)
class AvaliacaoAdmin(admin.ModelAdmin):
    list_display = ("reserva", "nota", "enviada_em", "respondida_em")
    list_filter = ("nota",)
    readonly_fields = ("token_hash",)
