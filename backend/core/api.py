from rest_framework import generics, serializers
from rest_framework.exceptions import PermissionDenied

from .models import Auditoria


class AuditoriaSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.SerializerMethodField()

    class Meta:
        model = Auditoria
        fields = [
            "id", "registrado_em", "usuario_nome", "ip", "modulo", "entidade", "registro_id",
            "registro_descricao", "acao", "campo", "valor_anterior", "valor_novo", "motivo",
        ]

    def get_usuario_nome(self, obj):
        if obj.usuario_id:
            return str(obj.usuario)
        return obj.ator_sistema or "Sistema"


class AuditoriaLista(generics.ListAPIView):
    """Histórico. O coordenador (auditoria.ver_todos) consulta tudo; os demais
    consultam o histórico de um registro específico (entidade + registro_id)."""

    serializer_class = AuditoriaSerializer

    def get_queryset(self):
        u = self.request.user
        p = self.request.query_params
        qs = Auditoria.objects.select_related("usuario")
        if not u.tem_permissao("auditoria.ver"):
            raise PermissionDenied("Você não tem permissão para consultar o histórico.")
        if not u.tem_permissao("auditoria.ver_todos") and not (p.get("entidade") and p.get("registro_id")):
            raise PermissionDenied("Informe o registro para consultar o histórico.")
        for campo in ("modulo", "entidade", "registro_id", "acao"):
            if p.get(campo):
                qs = qs.filter(**{campo: p[campo]})
        if p.get("usuario"):
            qs = qs.filter(usuario_id=p["usuario"])
        if p.get("de"):
            qs = qs.filter(registrado_em__date__gte=p["de"])
        if p.get("ate"):
            qs = qs.filter(registrado_em__date__lte=p["ate"])
        return qs
