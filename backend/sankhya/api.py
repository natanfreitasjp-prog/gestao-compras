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
