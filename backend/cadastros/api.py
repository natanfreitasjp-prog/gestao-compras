from django.db.models import Count, Q
from rest_framework import mixins, serializers, viewsets

from contas.drf import PermissaoPorAcao
from core.models import OrigemDado

from .models import CentroCusto, CondicaoPagamento, Empresa, Fornecedor, ProdutoServico, ProjetoObra


class ProtegeErpMixin:
    """No cadastro manual tudo é editável; num registro que veio do Sankhya os
    campos do ERP continuam bloqueados (só a sincronização muda)."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        inst = getattr(self, "instance", None)
        if inst is not None and inst.origem == OrigemDado.ERP:
            bloqueados = [c for c in inst.campos_erp if c in attrs and attrs[c] != getattr(inst, c)]
            if bloqueados:
                raise serializers.ValidationError(
                    {"detail": "Estes dados vêm do Sankhya e não podem ser alterados aqui: " + ", ".join(bloqueados)}
                )
        return attrs


class ProdutoSerializer(ProtegeErpMixin, serializers.ModelSerializer):
    pedidos_abertos = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = ProdutoServico
        fields = [
            "id", "codigo_sankhya", "descricao", "unidade", "grupo", "marca", "ncm", "referencia", "ativo",
            "essencial_obra", "observacoes_compras", "origem", "sincronizado_em", "pedidos_abertos",
        ]
        read_only_fields = ["codigo_sankhya", "origem", "sincronizado_em"]

    def validate_descricao(self, v):
        if not (v or "").strip():
            raise serializers.ValidationError("Informe a descrição.")
        return v.strip()


class ProdutoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                     mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Catálogo. Produto cadastrado à mão é todo editável; num produto vindo do
    Sankhya só os campos internos (essencial_obra, observacoes_compras) mudam."""

    serializer_class = ProdutoSerializer
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "pedidos.ver", "retrieve": "pedidos.ver", "create": "cadastros.criar",
        "update": "pedidos.editar", "partial_update": "pedidos.editar",
    }

    def perform_create(self, serializer):
        serializer.save(origem=OrigemDado.MANUAL)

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


# ---------- cadastros simples (empresa, obra, centro de custo, condição de pagamento) ----------

def _serializer(modelo, campos):
    class S(ProtegeErpMixin, serializers.ModelSerializer):
        class Meta:
            model = modelo
            fields = ["id", "codigo_sankhya", *campos, "origem", "sincronizado_em"]
            read_only_fields = ["codigo_sankhya", "origem", "sincronizado_em"]

        def validate_nome(self, v):
            if not (v or "").strip():
                raise serializers.ValidationError("Informe o nome.")
            return v.strip()

    S.__name__ = f"{modelo.__name__}Serializer"
    return S


class CadastroSimplesViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                             mixins.UpdateModelMixin, viewsets.GenericViewSet):
    """Lista, cria e edita. Não apaga: desative (ativo = falso)."""

    modelo = None
    busca_em: tuple[str, ...] = ("nome",)
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "cadastros.ver", "retrieve": "cadastros.ver", "create": "cadastros.criar",
        "update": "cadastros.editar", "partial_update": "cadastros.editar",
    }
    pagination_class = None

    def get_queryset(self):
        qs = self.modelo.objects.all()
        p = self.request.query_params
        if p.get("busca"):
            b = p["busca"].strip()
            filtro = Q(codigo_sankhya=b)
            for c in self.busca_em:
                filtro |= Q(**{f"{c}__icontains": b})
            qs = qs.filter(filtro)
        if p.get("ativo") in ("true", "false"):
            qs = qs.filter(ativo=p["ativo"] == "true")
        return qs

    def perform_create(self, serializer):
        serializer.save(origem=OrigemDado.MANUAL)


class EmpresaViewSet(CadastroSimplesViewSet):
    modelo = Empresa
    busca_em = ("nome", "razao_social", "cnpj")
    serializer_class = _serializer(Empresa, ["nome", "razao_social", "cnpj", "ativo"])


class ProjetoViewSet(CadastroSimplesViewSet):
    modelo = ProjetoObra
    busca_em = ("nome", "abreviatura")
    serializer_class = _serializer(ProjetoObra, ["nome", "abreviatura", "ativo"])


class CentroCustoViewSet(CadastroSimplesViewSet):
    modelo = CentroCusto
    serializer_class = _serializer(CentroCusto, ["nome", "ativo"])


class CondicaoPagamentoViewSet(CadastroSimplesViewSet):
    modelo = CondicaoPagamento
    serializer_class = _serializer(CondicaoPagamento, ["nome", "ativo"])
