from django.contrib import admin

from .models import Perfil, Usuario


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ["email", "first_name", "last_name", "perfil", "is_active", "last_login"]
    list_filter = ["perfil", "is_active"]
    search_fields = ["email", "first_name", "last_name"]
    fields = ["email", "first_name", "last_name", "perfil", "codigo_sankhya", "is_active", "is_staff"]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Perfil)
class PerfilAdmin(admin.ModelAdmin):
    list_display = ["nome", "codigo", "padrao"]

    def has_delete_permission(self, request, obj=None):
        return False
