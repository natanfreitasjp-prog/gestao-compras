from datetime import timedelta

from django.db.models import Count, F, Q
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from acompanhamento import alertas
from contas.drf import PermissaoPorAcao

from . import servicos
from .models import Contrato, ContratoEvento, LocacaoItem


class ItemSerializer(serializers.ModelSerializer):
    projeto_nome = serializers.StringRelatedField(source="projeto", default=None)
    em_uso = serializers.BooleanField(read_only=True)
    devolucao_atrasada = serializers.BooleanField(read_only=True)
    contrato_numero = serializers.CharField(source="contrato.numero", read_only=True)
    contrato_objeto = serializers.CharField(source="contrato.objeto", read_only=True)
    fornecedor_nome = serializers.CharField(source="contrato.fornecedor.__str__", read_only=True)
    responsavel_nome = serializers.CharField(source="contrato.responsavel.__str__", read_only=True)

    class Meta:
        model = LocacaoItem
        fields = ["id", "contrato", "contrato_numero", "contrato_objeto", "fornecedor_nome", "responsavel_nome",
                  "descricao", "identificacao", "quantidade", "valor_unitario", "periodicidade", "projeto",
                  "projeto_nome", "entrada", "devolucao_prevista", "devolucao", "em_uso", "devolucao_atrasada"]
        read_only_fields = ["contrato", "devolucao"]


class EventoSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)
    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = ContratoEvento
        fields = ["id", "tipo", "tipo_nome", "data", "valor", "descricao", "item", "usuario_nome", "registrado_em"]


class ContratoSerializer(serializers.ModelSerializer):
    fornecedor_nome = serializers.CharField(source="fornecedor.__str__", read_only=True)
    projeto_nome = serializers.StringRelatedField(source="projeto", default=None)
    responsavel_nome = serializers.CharField(source="responsavel.__str__", read_only=True)
    pedido_numero = serializers.CharField(source="pedido.numero", default=None, read_only=True)
    tipo_nome = serializers.CharField(source="get_tipo_display", read_only=True)
    vencido = serializers.BooleanField(read_only=True)
    dias_para_fim = serializers.SerializerMethodField()
    itens_em_uso = serializers.IntegerField(read_only=True, default=None)
    devolucoes_atrasadas = serializers.IntegerField(read_only=True, default=None)

    class Meta:
        model = Contrato
        fields = ["id", "tipo", "tipo_nome", "numero", "objeto", "fornecedor", "fornecedor_nome", "projeto",
                  "projeto_nome", "responsavel", "responsavel_nome", "pedido", "pedido_numero", "inicio", "fim",
                  "valor_mensal", "valor_total", "indice_reajuste", "data_reajuste", "renovacao_automatica",
                  "dias_aviso", "status", "observacoes", "exemplo", "vencido", "dias_para_fim", "itens_em_uso",
                  "devolucoes_atrasadas", "criado_em"]
        read_only_fields = ["status", "exemplo"]
        extra_kwargs = {"responsavel": {"required": False}}

    def get_dias_para_fim(self, obj):
        return (obj.fim - timezone.localdate()).days if obj.fim else None


class ContratoDetalheSerializer(ContratoSerializer):
    itens = ItemSerializer(many=True, read_only=True)
    eventos = EventoSerializer(many=True, read_only=True)
    custo = serializers.SerializerMethodField()
    pode_editar = serializers.SerializerMethodField()

    class Meta(ContratoSerializer.Meta):
        fields = ContratoSerializer.Meta.fields + ["itens", "eventos", "custo", "pode_editar"]

    def get_custo(self, obj):
        return servicos.custo_mensal_locacao(obj)

    def get_pode_editar(self, obj):
        req = self.context.get("request")
        return bool(req and req.user.tem_permissao("contratos.editar") and servicos.pode_editar(obj, req.user))


def _data(valor, campo):
    if not valor:
        return None
    try:
        return serializers.DateField().to_internal_value(valor)
    except serializers.ValidationError:
        raise ValidationError({campo: "Data inválida."})


def _decimal(valor, campo):
    if valor in (None, ""):
        return None
    try:
        return serializers.DecimalField(max_digits=16, decimal_places=2).to_internal_value(valor)
    except serializers.ValidationError:
        raise ValidationError({campo: "Valor inválido."})


class ContratoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                      viewsets.GenericViewSet):
    """Todos com contratos.ver enxergam os contratos; o comprador altera os
    seus, o coordenador altera todos."""

    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "contratos.ver", "retrieve": "contratos.ver", "create": "contratos.criar",
        "editar": "contratos.editar", "itens": "contratos.editar", "eventos": "contratos.editar",
        "renovar": "contratos.editar", "reajustar": "contratos.editar", "encerrar": "contratos.editar",
        "resumo": "contratos.ver",
    }

    def get_queryset(self):
        u, p = self.request.user, self.request.query_params
        hoje = timezone.localdate()
        qs = Contrato.objects.select_related("fornecedor", "projeto", "responsavel", "pedido").annotate(
            itens_em_uso=Count("itens", filter=Q(itens__devolucao__isnull=True)),
            devolucoes_atrasadas=Count("itens", filter=Q(itens__devolucao__isnull=True,
                                                         itens__devolucao_prevista__lt=hoje)),
        ).order_by(F("fim").asc(nulls_last=True), "objeto")
        if self.action == "retrieve":
            qs = qs.prefetch_related("itens__projeto", "eventos__usuario")
        status = p.get("status", "ATIVO")
        if status in Contrato.Status.values:
            qs = qs.filter(status=status)
        if p.get("tipo"):
            qs = qs.filter(tipo=p["tipo"])
        if p.get("projeto"):
            qs = qs.filter(Q(projeto_id=p["projeto"]) | Q(itens__projeto_id=p["projeto"])).distinct()
        if p.get("responsavel") == "meus":
            qs = qs.filter(responsavel=u)
        elif p.get("responsavel"):
            qs = qs.filter(responsavel_id=p["responsavel"])
        if p.get("fornecedor"):
            qs = qs.filter(fornecedor_id=p["fornecedor"])
        alerta = p.get("alerta")
        if alerta == "vencendo":
            qs = qs.filter(fim__gte=hoje, fim__lte=hoje + timedelta(days=60))
        elif alerta == "vencidos":
            qs = qs.filter(fim__lt=hoje)
        elif alerta == "reajuste":
            qs = qs.filter(data_reajuste__lte=hoje + timedelta(days=60))
        elif alerta == "devolucao":
            qs = qs.filter(devolucoes_atrasadas__gt=0)
        if p.get("busca"):
            b = p["busca"]
            qs = qs.filter(Q(numero__icontains=b) | Q(objeto__icontains=b) | Q(fornecedor__nome__icontains=b)
                           | Q(itens__descricao__icontains=b) | Q(itens__identificacao__icontains=b)).distinct()
        return qs

    def get_serializer_class(self):
        return ContratoDetalheSerializer if self.action == "retrieve" else ContratoSerializer

    def _resposta(self, c, status=200):
        alertas.resolver_alertas_do_contrato(c)
        c = Contrato.objects.select_related("fornecedor", "projeto", "responsavel", "pedido").prefetch_related(
            "itens__projeto", "eventos__usuario").get(pk=c.pk)
        return Response(ContratoDetalheSerializer(c, context={"request": self.request}).data, status=status)

    def create(self, request):
        s = ContratoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        c = servicos.criar(request.user, **s.validated_data)
        return self._resposta(c, status=201)

    @action(detail=True, methods=["patch"])
    def editar(self, request, pk=None):
        c = self.get_object()
        dados = dict(request.data)
        motivo = dados.pop("motivo", "")
        s = ContratoSerializer(c, data=dados, partial=True)
        s.is_valid(raise_exception=True)
        servicos.editar(c, request.user, motivo=motivo, **s.validated_data)
        return self._resposta(c)

    @action(detail=True, methods=["post"])
    def itens(self, request, pk=None):
        c = self.get_object()
        s = ItemSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        servicos.adicionar_item(c, request.user, **s.validated_data)
        return self._resposta(c, status=201)

    @action(detail=True, methods=["post"])
    def eventos(self, request, pk=None):
        c = self.get_object()
        d = request.data
        item = c.itens.filter(pk=d.get("item")).first() if d.get("item") else None
        servicos.registrar_evento(c, request.user, d.get("tipo", ""), d.get("descricao", ""),
                                  _decimal(d.get("valor"), "valor"), _data(d.get("data"), "data"), item)
        return self._resposta(c, status=201)

    @action(detail=True, methods=["post"])
    def renovar(self, request, pk=None):
        c = self.get_object()
        fim = _data(request.data.get("fim"), "fim")
        if not fim:
            raise ValidationError({"fim": "Informe o novo fim da vigência."})
        servicos.renovar(c, request.user, fim, _decimal(request.data.get("valor_mensal"), "valor_mensal"),
                         request.data.get("descricao", ""))
        return self._resposta(c)

    @action(detail=True, methods=["post"])
    def reajustar(self, request, pk=None):
        c = self.get_object()
        servicos.reajustar(c, request.user, _decimal(request.data.get("valor_mensal"), "valor_mensal"),
                           _data(request.data.get("proximo_reajuste"), "proximo_reajuste"),
                           request.data.get("descricao", ""))
        return self._resposta(c)

    @action(detail=True, methods=["post"])
    def encerrar(self, request, pk=None):
        c = self.get_object()
        servicos.encerrar(c, request.user, request.data.get("motivo", ""), bool(request.data.get("cancelar")))
        return self._resposta(c)

    @action(detail=False, methods=["get"])
    def resumo(self, request):
        hoje = timezone.localdate()
        ativos = Contrato.objects.filter(status=Contrato.Status.ATIVO)
        itens = LocacaoItem.objects.filter(contrato__status=Contrato.Status.ATIVO, devolucao__isnull=True)
        return Response({
            "ativos": ativos.count(),
            "vencendo_60": ativos.filter(fim__gte=hoje, fim__lte=hoje + timedelta(days=60)).count(),
            "vencidos": ativos.filter(fim__lt=hoje).count(),
            "reajuste_60": ativos.filter(data_reajuste__lte=hoje + timedelta(days=60)).count(),
            "itens_locados": itens.count(),
            "devolucoes_atrasadas": itens.filter(devolucao_prevista__lt=hoje).count(),
            "devolucoes_7_dias": itens.filter(devolucao_prevista__gte=hoje,
                                              devolucao_prevista__lte=hoje + timedelta(days=7)).count(),
        })


class LocacaoViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Equipamentos locados por obra (visão de campo do coordenador)."""

    serializer_class = ItemSerializer
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "contratos.ver", "editar": "contratos.editar", "devolver": "contratos.editar"}

    def get_queryset(self):
        p = self.request.query_params
        qs = LocacaoItem.objects.select_related("contrato__fornecedor", "contrato__responsavel", "projeto")
        if self.action == "list":
            qs = qs.filter(contrato__status=Contrato.Status.ATIVO)
            situacao = p.get("situacao", "em_uso")
            if situacao == "em_uso":
                qs = qs.filter(devolucao__isnull=True)
            elif situacao == "atrasadas":
                qs = qs.filter(devolucao__isnull=True, devolucao_prevista__lt=timezone.localdate())
            elif situacao == "devolvidos":
                qs = qs.filter(devolucao__isnull=False)
            if p.get("projeto"):
                qs = qs.filter(projeto_id=p["projeto"])
            if p.get("responsavel") == "meus":
                qs = qs.filter(contrato__responsavel=self.request.user)
        return qs

    @action(detail=True, methods=["patch"])
    def editar(self, request, pk=None):
        i = self.get_object()
        dados = dict(request.data)
        motivo = dados.pop("motivo", "")
        s = ItemSerializer(i, data=dados, partial=True)
        s.is_valid(raise_exception=True)
        servicos.editar_item(i, request.user, motivo=motivo, **s.validated_data)
        alertas.resolver_alertas_do_contrato(i.contrato)
        return Response(ItemSerializer(i).data)

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        i = self.get_object()
        servicos.devolver_item(i, request.user, _data(request.data.get("data"), "data"),
                               request.data.get("observacao", ""))
        alertas.resolver_alertas_do_contrato(i.contrato)
        return Response(ItemSerializer(i).data)
