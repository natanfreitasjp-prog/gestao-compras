from django.db.models import Count, Q
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from contas.drf import PermissaoPorAcao, requer
from contas.models import Usuario
from core import contexto

from . import servicos
from .models import ABERTAS, Requisicao, RequisicaoItem, SituacaoRequisicao


class ItemSerializer(serializers.ModelSerializer):
    produto_codigo = serializers.CharField(source="produto.codigo_sankhya", default=None, read_only=True)
    pedidos = serializers.SerializerMethodField()

    class Meta:
        model = RequisicaoItem
        fields = ["id", "sequencia", "produto", "produto_codigo", "descricao", "unidade", "quantidade", "cancelado",
                  "pedidos"]

    def get_pedidos(self, obj):
        return [{"pedido": pi.pedido_id, "numero": pi.pedido.numero, "sequencia": pi.sequencia,
                 "quantidade": pi.quantidade_pedida, "status_entrega": pi.pedido.status_entrega}
                for pi in obj.itens_pedido.all()]


class RequisicaoListaSerializer(serializers.ModelSerializer):
    projeto_nome = serializers.StringRelatedField(source="projeto", default=None)
    centro_custo_nome = serializers.StringRelatedField(source="centro_custo", default=None)
    comprador_nome = serializers.StringRelatedField(source="comprador", default=None)
    situacao_nome = serializers.CharField(source="get_situacao_display", read_only=True)
    qtd_itens = serializers.IntegerField(read_only=True, default=None)

    class Meta:
        model = Requisicao
        fields = ["id", "numero", "codigo_sankhya", "top_codigo", "projeto", "projeto_nome", "centro_custo_nome",
                  "solicitante_sankhya", "data_emissao", "data_necessidade", "valor_total", "status_aprovacao",
                  "data_aprovacao", "situacao", "situacao_nome", "data_primeiro_pedido", "data_comprada",
                  "data_entregue", "comprador", "comprador_nome", "exemplo", "qtd_itens", "origem"]


class RequisicaoDetalheSerializer(RequisicaoListaSerializer):
    itens = ItemSerializer(many=True, read_only=True)
    etapas = serializers.SerializerMethodField()
    pedidos = serializers.SerializerMethodField()

    class Meta(RequisicaoListaSerializer.Meta):
        fields = RequisicaoListaSerializer.Meta.fields + ["itens", "etapas", "pedidos", "observacoes_erp",
                                                          "observacoes_internas"]

    def get_etapas(self, obj):
        return servicos.etapas(obj)

    def get_pedidos(self, obj):
        vistos = {}
        for i in obj.itens.all():
            for pi in i.itens_pedido.all():
                p = pi.pedido
                vistos[p.pk] = {"id": p.pk, "numero": p.numero, "fornecedor": str(p.fornecedor or ""),
                                "data_emissao": p.data_emissao, "status_aprovacao": p.status_aprovacao,
                                "status_entrega": p.status_entrega, "previsao_vigente": p.previsao_vigente,
                                "comprador_nome": str(p.comprador or "")}
        return sorted(vistos.values(), key=lambda x: x["numero"])


class RequisicaoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "requisicoes.ver", "retrieve": "requisicoes.ver", "atribuir": "requisicoes.atribuir",
        "observacoes": "requisicoes.ver",
    }

    def get_queryset(self):
        u, p = self.request.user, self.request.query_params
        qs = servicos.visiveis_para(u, Requisicao.objects.select_related("projeto", "centro_custo", "comprador"))
        if self.action == "retrieve":
            qs = qs.prefetch_related("itens__produto", "itens__itens_pedido__pedido__fornecedor",
                                     "itens__itens_pedido__pedido__comprador")
        else:
            qs = qs.annotate(qtd_itens=Count("itens", filter=Q(itens__cancelado=False))).order_by("-data_emissao", "-numero")
        situacao = p.get("situacao", "abertas")
        if situacao == "abertas":
            qs = qs.filter(situacao__in=ABERTAS)
        elif situacao in SituacaoRequisicao.values:
            qs = qs.filter(situacao=situacao)
        if p.get("projeto"):
            qs = qs.filter(projeto_id=p["projeto"])
        if p.get("comprador") == "meus":
            qs = qs.filter(comprador=u)
        elif p.get("comprador") == "sem":
            qs = qs.filter(comprador__isnull=True)
        elif p.get("comprador"):
            qs = qs.filter(comprador_id=p["comprador"])
        if p.get("busca"):
            b = p["busca"]
            qs = qs.filter(Q(numero__icontains=b) | Q(solicitante_sankhya__icontains=b) | Q(itens__descricao__icontains=b)
                           | Q(projeto__nome__icontains=b)).distinct()
        return qs

    def get_serializer_class(self):
        return RequisicaoDetalheSerializer if self.action == "retrieve" else RequisicaoListaSerializer

    @action(detail=True, methods=["post"])
    def atribuir(self, request, pk=None):
        r = self.get_object()
        novo = Usuario.objects.filter(pk=request.data.get("comprador"), is_active=True).first() \
            if request.data.get("comprador") else None
        if request.data.get("comprador") and novo is None:
            raise ValidationError({"comprador": "Comprador inválido."})
        with contexto.motivo(request.data.get("motivo", "")):
            r.comprador = novo
            r.save()
        if novo and novo.pk != request.user.pk:
            from acompanhamento import alertas

            alertas.notificar(novo.pk, f"Requisição {r.numero} atribuída a você",
                              f"Obra: {r.projeto or 'não informada'}.", f"/requisicoes/{r.pk}", "AZUL", imediata=True)
        return Response(RequisicaoDetalheSerializer(self.get_queryset().get(pk=r.pk)).data)

    @action(detail=True, methods=["post"])
    def observacoes(self, request, pk=None):
        r = self.get_object()
        u = request.user
        if r.comprador_id != u.pk and not u.tem_permissao("requisicoes.ver_todos"):
            raise ValidationError("Somente o comprador da requisição ou o coordenador pode anotar.")
        r.observacoes_internas = request.data.get("observacoes_internas", "")
        r.save()
        return Response(RequisicaoDetalheSerializer(self.get_queryset().get(pk=r.pk)).data)


@api_view(["GET"])
@permission_classes([requer("requisicoes.ver")])
def painel_requisicoes(request):
    """Totais por situação e tempo médio por etapa (últimos 180 dias)."""
    from datetime import timedelta

    from django.utils import timezone

    qs = servicos.visiveis_para(request.user)
    if request.query_params.get("projeto"):
        qs = qs.filter(projeto_id=request.query_params["projeto"])
    desde = timezone.localdate() - timedelta(days=180)
    por_situacao = dict(qs.values_list("situacao").annotate(n=Count("id")).order_by())
    recentes = qs.filter(data_emissao__gte=desde)
    return Response({
        "por_situacao": [{"situacao": s, "nome": n, "quantidade": por_situacao.get(s, 0)}
                         for s, n in SituacaoRequisicao.choices],
        "sem_comprador": qs.filter(situacao__in=ABERTAS, comprador__isnull=True).count(),
        "necessidade_vencida": qs.filter(situacao__in=ABERTAS,
                                         data_necessidade__lt=timezone.localdate()).count(),
        "etapas": servicos.resumo_etapas(recentes.exclude(situacao__in=[SituacaoRequisicao.CANCELADA,
                                                                       SituacaoRequisicao.REPROVADA])),
    })
