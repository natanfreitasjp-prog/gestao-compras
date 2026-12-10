from django.contrib import admin

from .models import Auditoria


@admin.register(Auditoria)
class AuditoriaAdmin(admin.ModelAdmin):
    list_display = ["registrado_em", "usuario", "ator_sistema", "modulo", "entidade", "registro_id", "acao", "campo"]
    list_filter = ["modulo", "acao"]
    search_fields = ["registro_id", "registro_descricao"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
