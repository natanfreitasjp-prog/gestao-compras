from django.db.models import Count, Q
from rest_framework import mixins, serializers, viewsets

from contas.drf import PermissaoPorAcao

from .models import Fornecedor, ProdutoServico


class ProdutoSerializer(serializers.ModelSerializer):
    pedidos_abertos = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = ProdutoServico
        fields = [
            "id", "codigo_sankhya", "descricao", "unidade", "grupo", "marca", "ncm", "referencia", "ativo",
            "essencial_obra", "observacoes_compras", "origem", "sincronizado_em", "pedidos_abertos",
        ]
        read_only_fields = [
            "codigo_sankhya", "descricao", "unidade", "grupo", "marca", "ncm", "referencia", "ativo",
            "origem", "sincronizado_em",
        ]


class ProdutoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Catálogo. Dados do ERP são somente leitura; só os campos internos
    (essencial_obra, observacoes_compras) podem ser editados."""

    serializer_class = ProdutoSerializer
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "pedidos.ver", "retrieve": "pedidos.ver",
        "update": "pedidos.editar", "partial_update": "pedidos.editar",
    }

    def get_queryset(self):
        qs = ProdutoServico.objects.annotate(
            pedidos_abertos=Count(
                "itens_pedido__pedido", distinct=True,
                filter=~Q(itens_pedido__pedido__status_entrega="ENTREGUE"),
            )
        )
        p = self.request.query_params
        if p.get("busca"):
            b = p["busca"].strip()
            qs = qs.filter(Q(descricao__icontains=b) | Q(codigo_sankhya=b) | Q(referencia__icontains=b))
        if p.get("grupo"):
            qs = qs.filter(grupo__startswith=p["grupo"])
        if p.get("ativo") in ("true", "false"):
            qs = qs.filter(ativo=p["ativo"] == "true")
        return qs


class FornecedorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fornecedor
        fields = [
            "id", "codigo_sankhya", "razao_social", "nome_fantasia", "cnpj", "inscricao_estadual", "email",
            "telefone", "cidade", "uf", "ativo", "origem", "sincronizado_em",
        ]


class FornecedorViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = FornecedorSerializer
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "fornecedores.ver", "retrieve": "fornecedores.ver"}

    def get_queryset(self):
        qs = Fornecedor.objects.all()
        b = self.request.query_params.get("busca")
        if b:
            qs = qs.filter(Q(razao_social__icontains=b) | Q(nome_fantasia__icontains=b) | Q(cnpj__icontains=b))
        return qs
