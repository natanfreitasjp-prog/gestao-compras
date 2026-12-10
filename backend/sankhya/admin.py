from django.contrib import admin

from .models import SyncErro, SyncExecucao


@admin.register(SyncExecucao)
class SyncExecucaoAdmin(admin.ModelAdmin):
    list_display = ["iniciado_em", "entidade", "gatilho", "ambiente", "situacao", "lidos", "novos", "alterados", "erros"]
    list_filter = ["entidade", "situacao", "ambiente"]


admin.site.register(SyncErro)
