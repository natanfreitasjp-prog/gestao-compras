from django.conf import settings
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from contas.drf import requer

from . import servicos
from .models import SyncExecucao


class SyncExecucaoSerializer(serializers.ModelSerializer):
    disparado_por_nome = serializers.CharField(source="disparado_por.__str__", default=None, read_only=True)
    duracao_ms = serializers.IntegerField(read_only=True)

    class Meta:
        model = SyncExecucao
        fields = [
            "id", "entidade", "gatilho", "disparado_por_nome", "ambiente", "iniciado_em",
            "finalizado_em", "duracao_ms", "situacao", "lidos", "novos", "alterados", "erros", "mensagem",
        ]


@api_view(["GET"])
@permission_classes([requer("sankhya.ver")])
def status_integracao(request):
    ultimas = SyncExecucao.objects.all()[:20]
    configurado = all(
        [settings.SANKHYA_CLIENT_ID, settings.SANKHYA_CLIENT_SECRET, settings.SANKHYA_X_TOKEN]
    )
    return Response(
        {
            "ambiente": settings.SANKHYA_ENV,
            "configurado": configurado,
            "execucoes": SyncExecucaoSerializer(ultimas, many=True).data,
        }
    )


@api_view(["POST"])
@permission_classes([requer("sankhya.sincronizar")])
def testar_conexao(request):
    ex = servicos.testar_conexao(usuario=request.user)
    return Response(SyncExecucaoSerializer(ex).data)


# ---------------- Fase 1: importação e TOPs ----------------
from rest_framework import mixins, viewsets  # noqa: E402

from cadastros.models import TopSankhya  # noqa: E402
from contas.drf import PermissaoPorAcao  # noqa: E402

from . import importacao  # noqa: E402
from .models import SyncErro  # noqa: E402


@api_view(["POST"])
@permission_classes([requer("sankhya.sincronizar")])
def sincronizar(request):
    """Sincronização manual. Corpo: {"entidades": ["pedidos"], "completo": false}.
    Sem entidades, importa tudo na ordem (cadastros e depois pedidos)."""
    from .tasks import importar_manual

    nomes = request.data.get("entidades") or importacao.ORDEM
    invalidas = [n for n in nomes if n not in importacao.IMPORTADORES]
    if invalidas:
        return Response({"detail": f"Entidades inválidas: {', '.join(invalidas)}"}, status=400)
    nomes = [n for n in importacao.ORDEM if n in nomes]
    importar_manual.delay(nomes, request.user.pk, bool(request.data.get("completo")))
    return Response({"detail": "Sincronização iniciada.", "entidades": nomes}, status=202)


class SyncErroSerializer(serializers.ModelSerializer):
    class Meta:
        model = SyncErro
        fields = ["id", "registrado_em", "entidade", "codigo_sankhya", "mensagem", "execucao"]


@api_view(["GET"])
@permission_classes([requer("sankhya.ver")])
def erros(request):
    qs = SyncErro.objects.all()
    if request.query_params.get("execucao"):
        qs = qs.filter(execucao_id=request.query_params["execucao"])
    return Response(SyncErroSerializer(qs[:200], many=True).data)


class TopSerializer(serializers.ModelSerializer):
    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)
    fluxo_nome = serializers.CharField(source="get_fluxo_display", read_only=True)

    class Meta:
        model = TopSankhya
        fields = ["id", "codigo", "descricao", "tipo", "tipo_nome", "fluxo", "fluxo_nome", "ativo"]


class TopViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    queryset = TopSankhya.objects.all()
    serializer_class = TopSerializer
    pagination_class = None
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "sankhya.ver",
        "create": "sankhya.configurar",
        "update": "sankhya.configurar",
        "partial_update": "sankhya.configurar",
    }
