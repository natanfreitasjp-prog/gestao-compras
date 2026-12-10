from rest_framework import serializers

from .models import Perfil, Usuario


class PerfilSerializer(serializers.ModelSerializer):
    class Meta:
        model = Perfil
        fields = ["id", "codigo", "nome", "descricao", "permissoes", "padrao"]
        read_only_fields = ["padrao"]

    def validate_permissoes(self, valor):
        from . import permissoes

        try:
            permissoes.validar(valor)
        except ValueError as e:
            raise serializers.ValidationError(str(e)) from e
        return sorted(set(valor))


class UsuarioSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="get_full_name", read_only=True)
    perfil_nome = serializers.CharField(source="perfil.nome", read_only=True, default=None)

    class Meta:
        model = Usuario
        fields = [
            "id", "email", "first_name", "last_name", "nome", "perfil", "perfil_nome",
            "codigo_sankhya", "is_active", "last_login",
        ]
        read_only_fields = ["last_login"]

    def validate_email(self, valor):
        return valor.strip().lower()


class EuSerializer(serializers.ModelSerializer):
    nome = serializers.CharField(source="get_full_name", read_only=True)
    perfil = serializers.CharField(source="codigo_perfil", read_only=True)
    perfil_nome = serializers.CharField(source="perfil.nome", read_only=True, default=None)
    permissoes = serializers.ListField(source="lista_permissoes", read_only=True)

    class Meta:
        model = Usuario
        fields = ["id", "email", "nome", "foto_url", "perfil", "perfil_nome", "permissoes"]
