from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from contas.drf import PermissaoPorAcao, requer
from cadastros.models import CentroCusto, CondicaoPagamento, Empresa, Fornecedor, ProdutoServico, ProjetoObra
from contas.models import Usuario
from core import contexto

from . import filtros
from .models import NotaFiscalEntrada, PedidoCompra, PedidoItem, StatusAprovacao, StatusEntrega, StatusNF


class ItemSerializer(serializers.ModelSerializer):
    saldo = serializers.DecimalField(max_digits=16, decimal_places=4, read_only=True)
    quantidade_atendida = serializers.DecimalField(max_digits=16, decimal_places=4, read_only=True)
    status_item = serializers.CharField(read_only=True)
    produto_codigo = serializers.CharField(source="produto.codigo_sankhya", default=None, read_only=True)

    class Meta:
        model = PedidoItem
        fields = [
            "id", "sequencia", "produto", "produto_codigo", "descricao", "unidade", "quantidade_pedida",
            "quantidade_entregue", "saldo", "valor_unitario", "valor_total", "status_item", "cancelado",
            "quantidade_recebida_fisica", "quantidade_atendida", "previsao_interna",
        ]


class PedidoListaSerializer(serializers.ModelSerializer):
    fornecedor_nome = serializers.StringRelatedField(source="fornecedor", default=None)
    fornecedor_cnpj = serializers.CharField(source="fornecedor.cnpj", default=None, read_only=True)
    projeto_nome = serializers.StringRelatedField(source="projeto", default=None)
    comprador_nome = serializers.StringRelatedField(source="comprador", default=None)
    previsao_vigente = serializers.DateField(read_only=True)
    atrasado = serializers.BooleanField(read_only=True)
    dias_atraso = serializers.IntegerField(read_only=True)
    criticidade_vigente = serializers.CharField(read_only=True)

    class Meta:
        model = PedidoCompra
        fields = [
            "id", "numero", "codigo_sankhya", "top_codigo", "data_emissao", "fornecedor", "fornecedor_nome",
            "fornecedor_cnpj", "projeto", "projeto_nome", "comprador", "comprador_nome", "valor_total",
            "status_aprovacao", "status_entrega", "status_nf", "data_prevista_erp", "previsao_interna",
            "previsao_vigente", "atrasado", "dias_atraso", "origem", "sincronizado_em", "atualizado_em", "exemplo",
            "fluxo", "criticidade_vigente", "proximo_followup", "ultimo_followup_em",
        ]


class PedidoDetalheSerializer(PedidoListaSerializer):
    itens = ItemSerializer(many=True, read_only=True)
    empresa_nome = serializers.StringRelatedField(source="empresa", default=None)
    centro_custo_nome = serializers.StringRelatedField(source="centro_custo", default=None)
    condicao_pagamento_nome = serializers.StringRelatedField(source="condicao_pagamento", default=None)
    atualizado_por_nome = serializers.StringRelatedField(source="atualizado_por", default=None)

    class Meta(PedidoListaSerializer.Meta):
        fields = PedidoListaSerializer.Meta.fields + [
            "itens", "empresa_nome", "centro_custo_nome", "condicao_pagamento_nome", "observacoes_erp",
            "observacoes_internas", "data_aprovacao", "data_entrega_efetiva", "data_lancamento_nf",
            "codigo_comprador_sankhya", "comprador_definido_manualmente", "atualizado_por_nome",
            "criticidade", "criticidade_manual", "empresa", "centro_custo", "condicao_pagamento",
        ]


class AtualizacaoInternaSerializer(serializers.Serializer):
    observacoes_internas = serializers.CharField(required=False, allow_blank=True)
    previsao_interna = serializers.DateField(required=False, allow_null=True)
    justificativa = serializers.CharField(required=False, allow_blank=True)


class ItemManualSerializer(serializers.Serializer):
    id = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    produto = serializers.PrimaryKeyRelatedField(queryset=ProdutoServico.objects.all(), required=False, allow_null=True)
    descricao = serializers.CharField(required=False, allow_blank=True, max_length=250)
    unidade = serializers.CharField(required=False, allow_blank=True, max_length=10)
    quantidade_pedida = serializers.DecimalField(max_digits=16, decimal_places=4)
    valor_unitario = serializers.DecimalField(max_digits=16, decimal_places=4, required=False, default=Decimal("0"))
    previsao_interna = serializers.DateField(required=False, allow_null=True)


class PedidoManualSerializer(serializers.Serializer):
    """Cabeçalho e itens de um pedido digitado à mão."""

    numero = serializers.CharField(required=False, allow_blank=True, max_length=30)
    empresa = serializers.PrimaryKeyRelatedField(queryset=Empresa.objects.all(), required=False, allow_null=True)
    fornecedor = serializers.PrimaryKeyRelatedField(queryset=Fornecedor.objects.all(), allow_null=True)
    projeto = serializers.PrimaryKeyRelatedField(queryset=ProjetoObra.objects.all(), required=False, allow_null=True)
    centro_custo = serializers.PrimaryKeyRelatedField(queryset=CentroCusto.objects.all(), required=False, allow_null=True)
    condicao_pagamento = serializers.PrimaryKeyRelatedField(queryset=CondicaoPagamento.objects.all(), required=False,
                                                            allow_null=True)
    comprador = serializers.PrimaryKeyRelatedField(queryset=Usuario.objects.filter(is_active=True), required=False,
                                                   allow_null=True)
    data_emissao = serializers.DateField(required=False, allow_null=True)
    data_prevista_erp = serializers.DateField(required=False, allow_null=True)
    observacoes_erp = serializers.CharField(required=False, allow_blank=True)
    itens = ItemManualSerializer(many=True)


class NotaManualItemSerializer(serializers.Serializer):
    item = serializers.CharField()
    quantidade = serializers.DecimalField(max_digits=16, decimal_places=4)
    valor_unitario = serializers.DecimalField(max_digits=16, decimal_places=4, required=False, allow_null=True)


class NotaManualSerializer(serializers.Serializer):
    numero = serializers.CharField(max_length=30)
    data_entrada = serializers.DateField()
    itens = NotaManualItemSerializer(many=True)


class PedidoViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "pedidos.ver", "retrieve": "pedidos.ver",
        "create": "pedidos.criar", "editar_manual": "pedidos.editar", "situacao": "pedidos.aprovar",
        "lancar_nota": "entregas.editar",
        "atualizar_interno": "pedidos.editar", "reatribuir": "pedidos.atribuir",
        "followups": "followup.ver", "registrar_followup": "followup.criar",
        "recebimentos": "pedidos.ver", "registrar_recebimento": "entregas.editar",
        "conferencia": "pedidos.ver", "criticidade_manual": "followup.configurar",
        "sankhya": "pedidos.ver", "reimportar": "sankhya.sincronizar",
    }

    def get_queryset(self):
        qs = PedidoCompra.objects.select_related(
            "fornecedor", "projeto", "comprador", "empresa", "centro_custo", "condicao_pagamento", "atualizado_por"
        )
        if self.action == "retrieve":
            qs = qs.prefetch_related("itens__produto")
        return filtros.aplicar(qs, self.request.query_params, self.request.user)

    def get_serializer_class(self):
        return PedidoDetalheSerializer if self.action != "list" else PedidoListaSerializer

    # ---------- pedido manual (sem o Sankhya) ----------
    def _dados_manuais(self, request, parcial=False):
        s = PedidoManualSerializer(data=request.data, partial=parcial)
        s.is_valid(raise_exception=True)
        dados = dict(s.validated_data)
        itens = dados.pop("itens", None)
        if not request.user.tem_permissao("pedidos.atribuir"):
            dados.pop("comprador", None)  # só quem distribui escolhe outro comprador
        return dados, itens

    def create(self, request):
        """Pedido digitado à mão (origem manual). Começa aguardando aprovação."""
        from . import manual

        dados, itens = self._dados_manuais(request)
        pedido = manual.salvar_pedido(dados, itens or [], request.user)
        return Response(PedidoDetalheSerializer(self.get_queryset().get(pk=pedido.pk)).data, status=201)

    @action(detail=True, methods=["put"], url_path="manual")
    def editar_manual(self, request, pk=None):
        """Edita cabeçalho e itens de um pedido manual que ainda aguarda aprovação."""
        from . import manual

        pedido = self.get_object()
        self._garantir_responsavel(pedido)
        dados, itens = self._dados_manuais(request)
        pedido = manual.salvar_pedido(dados, itens or [], request.user, pedido=pedido)
        return Response(PedidoDetalheSerializer(self.get_queryset().get(pk=pedido.pk)).data)

    @action(detail=True, methods=["post"])
    def situacao(self, request, pk=None):
        """Aprovação no próprio sistema: acao = aprovar | reprovar | cancelar | reabrir."""
        from . import manual

        pedido = manual.mudar_situacao(self.get_object(), request.data.get("acao", ""), request.data.get("motivo", ""))
        return Response(PedidoDetalheSerializer(self.get_queryset().get(pk=pedido.pk)).data)

    @action(detail=True, methods=["post"], url_path="notas")
    def lancar_nota(self, request, pk=None):
        """Nota fiscal de entrada digitada à mão, com a quantidade recebida em cada item."""
        from . import manual

        pedido = self.get_object()
        s = NotaManualSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        manual.lancar_nota(pedido, v["numero"], v["data_entrada"], v["itens"], request.user)
        return Response(PedidoDetalheSerializer(self.get_queryset().get(pk=pedido.pk)).data, status=201)

    @action(detail=True, methods=["patch"], url_path="interno")
    def atualizar_interno(self, request, pk=None):
        """Campos internos (nunca os do ERP): observações e previsão interna.
        Mudar a previsão exige justificativa, que vai para o histórico."""
        pedido = self.get_object()
        u = request.user
        if pedido.comprador_id != u.pk and not u.tem_permissao("pedidos.ver_todos"):
            raise PermissionDenied("Você só pode atualizar pedidos sob sua responsabilidade.")
        dados = request.data
        permitidos = {"observacoes_internas", "previsao_interna"}
        extras = set(dados) - permitidos - {"justificativa"}
        if extras:
            raise ValidationError({"detail": f"Campos não editáveis aqui: {', '.join(sorted(extras))}"})
        s = AtualizacaoInternaSerializer(data=dados)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        justificativa = (v.get("justificativa") or "").strip()
        if "previsao_interna" in v and v["previsao_interna"] != pedido.previsao_interna and not justificativa:
            raise ValidationError({"justificativa": "Informe a justificativa da mudança de previsão."})
        with transaction.atomic(), contexto.motivo(justificativa):
            for campo in permitidos & set(v):
                setattr(pedido, campo, v[campo])
            pedido.save()
        return Response(PedidoDetalheSerializer(pedido).data)

    @action(detail=True, methods=["post"])
    def reatribuir(self, request, pk=None):
        pedido = self.get_object()
        motivo = (request.data.get("motivo") or "").strip()
        if not motivo:
            raise ValidationError({"motivo": "Informe o motivo da troca de responsável."})
        novo = Usuario.objects.filter(pk=request.data.get("comprador"), is_active=True).first()
        if novo is None:
            raise ValidationError({"comprador": "Comprador inválido ou inativo."})
        with transaction.atomic(), contexto.motivo(motivo):
            pedido.comprador = novo
            pedido.comprador_definido_manualmente = True
            pedido.save()
        return Response(PedidoDetalheSerializer(pedido).data)

    # ---------- acompanhamento (Fase 2) ----------
    def _garantir_responsavel(self, pedido):
        u = self.request.user
        if pedido.comprador_id != u.pk and not u.tem_permissao("pedidos.ver_todos"):
            raise PermissionDenied("Você só pode registrar acompanhamento nos seus pedidos.")

    @action(detail=True, methods=["get"])
    def followups(self, request, pk=None):
        from acompanhamento.serializers import FollowupSerializer

        pedido = self.get_object()
        qs = pedido.followups.select_related("usuario").prefetch_related("itens")
        return Response(FollowupSerializer(qs, many=True).data)

    @followups.mapping.post
    def registrar_followup(self, request, pk=None):
        from acompanhamento import servicos
        from acompanhamento.serializers import FollowupSerializer, NovoFollowupSerializer

        pedido = self.get_object()
        self._garantir_responsavel(pedido)
        s = NovoFollowupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        f = servicos.registrar_followup(pedido, request.user, **s.validated_data)
        return Response(FollowupSerializer(f).data, status=201)

    @action(detail=True, methods=["get"])
    def recebimentos(self, request, pk=None):
        from acompanhamento.models import RecebimentoFisico
        from acompanhamento.serializers import RecebimentoSerializer

        pedido = self.get_object()
        qs = RecebimentoFisico.objects.filter(item__pedido=pedido).select_related("usuario", "item")
        return Response(RecebimentoSerializer(qs, many=True).data)

    @recebimentos.mapping.post
    def registrar_recebimento(self, request, pk=None):
        from acompanhamento import servicos
        from acompanhamento.serializers import NovoRecebimentoSerializer, RecebimentoSerializer

        pedido = self.get_object()
        s = NovoRecebimentoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        v = s.validated_data
        item = pedido.itens.filter(pk=v["item"]).first()
        if item is None:
            raise ValidationError({"item": "Item não pertence a este pedido."})
        r = servicos.registrar_recebimento(item, request.user, v["quantidade"], v["data_recebimento"],
                                           v.get("observacao", ""))
        return Response(RecebimentoSerializer(r).data, status=201)

    @action(detail=True, methods=["get"])
    def conferencia(self, request, pk=None):
        """Pedido × recebimento × NF, item a item, com as divergências."""
        from acompanhamento.serializers import DivergenciaSerializer

        pedido = self.get_object()
        linhas = []
        for item in pedido.itens.prefetch_related("itens_nf__nota").select_related("produto"):
            nfs = [
                {"nota": n.nota.numero, "top": n.nota.top_codigo, "data": n.nota.data_entrada,
                 "confirmada": n.nota.confirmada, "quantidade": n.quantidade_atendida or n.quantidade,
                 "valor_unitario": n.valor_unitario, "unidade": n.unidade}
                for n in item.itens_nf.all()
            ]
            linhas.append({
                "item": item.pk, "sequencia": item.sequencia, "descricao": item.descricao, "unidade": item.unidade,
                "pedido": item.quantidade_pedida, "valor_unitario": item.valor_unitario,
                "recebido_fisico": item.quantidade_recebida_fisica, "atendido_erp": item.quantidade_entregue,
                "em_nf": sum((n["quantidade"] for n in nfs if n["confirmada"]), 0), "saldo": item.saldo,
                "status_item": item.status_item, "notas": nfs,
            })
        return Response({
            "itens": linhas,
            "divergencias": DivergenciaSerializer(pedido.divergencias.select_related("item", "nota"), many=True).data,
        })

    @action(detail=True, methods=["get"])
    def sankhya(self, request, pk=None):
        """Liberações (TSILIB) e financeiro (TGFFIN) do pedido e das notas ligadas a ele, como estão no Sankhya."""
        from django.conf import settings

        from pedidos.models import ParcelaFinanceira

        pedido = self.get_object()
        hoje = timezone.localdate()
        libs = [{
            "id": str(l.pk), "evento": l.evento, "sequencia": l.sequencia, "solicitada_em": l.solicitada_em,
            "liberada_em": l.liberada_em, "situacao": l.situacao,
            "liberador": l.liberador_nome or (f"Usuário {l.liberador_codigo}" if l.liberador_codigo else ""),
            "valor": l.valor, "observacao": l.observacao,
            "dias_esperando": (hoje - timezone.localtime(l.solicitada_em).date()).days
            if l.solicitada_em and l.situacao == "PENDENTE" else None,
        } for l in pedido.liberacoes.all()]
        notas = NotaFiscalEntrada.objects.filter(itens__pedido=pedido).distinct()
        parcelas = ParcelaFinanceira.objects.filter(Q(pedido=pedido) | Q(nota__in=notas)).select_related("nota")
        lista = [{
            "id": str(f.pk), "origem": f"NF {f.nota.numero}" if f.nota_id else "Pedido", "desdobramento": f.desdobramento,
            "vencimento": f.vencimento, "valor": f.valor, "data_baixa": f.data_baixa, "valor_baixa": f.valor_baixa,
            "provisao": f.provisao, "situacao": f.situacao(hoje), "historico": f.historico,
        } for f in parcelas]
        def soma(sit):
            return sum((f.valor for f in parcelas if f.situacao(hoje) == sit), Decimal("0"))
        return Response({
            "liberacoes": libs,
            "financeiro_ligado": settings.SANKHYA_LER_FINANCEIRO,
            "parcelas": lista,
            "resumo_financeiro": {"pago": soma("PAGA"), "a_vencer": soma("A_VENCER"), "vencido": soma("VENCIDA")},
        })

    @action(detail=True, methods=["post"])
    def reimportar(self, request, pk=None):
        """Busca de novo no Sankhya este pedido, as notas ligadas e o financeiro (somente leitura)."""
        from sankhya import importacao
        from sankhya.api import SyncExecucaoSerializer

        pedido = self.get_object()
        if not (pedido.codigo_sankhya or "").isdigit():
            return Response({"detail": "Este pedido não veio do Sankhya."}, status=400)
        ex = importacao.importar_pedido(int(pedido.codigo_sankhya), usuario=request.user)
        return Response(SyncExecucaoSerializer(ex).data)

    @action(detail=True, methods=["post"], url_path="criticidade")
    def criticidade_manual(self, request, pk=None):
        from acompanhamento import alertas, servicos

        pedido = self.get_object()
        servicos.definir_criticidade_manual(pedido, request.data.get("nivel", ""), request.data.get("motivo", ""))
        alertas.resolver_alertas_do_pedido(pedido)
        pedido.refresh_from_db()
        return Response(PedidoDetalheSerializer(pedido).data)


@api_view(["GET"])
@permission_classes([requer("dashboard.ver")])
def dashboard_pedidos(request):
    base = filtros.aplicar(PedidoCompra.objects.all(), request.query_params, request.user)
    abertos = base.exclude(status_entrega=StatusEntrega.ENTREGUE).exclude(status_aprovacao__in=filtros.ENCERRADOS)
    contagem = base.aggregate(
        total=Count("id"),
        valor_total=Sum("valor_total"),
        aguardando_aprovacao=Count("id", filter=Q(status_aprovacao=StatusAprovacao.AGUARDANDO)),
        aprovados=Count("id", filter=Q(status_aprovacao=StatusAprovacao.APROVADO)),
        reprovados=Count("id", filter=Q(status_aprovacao=StatusAprovacao.REPROVADO)),
        cancelados=Count("id", filter=Q(status_aprovacao=StatusAprovacao.CANCELADO)),
        nao_entregues=Count("id", filter=Q(status_entrega=StatusEntrega.NAO_ENTREGUE)),
        parciais=Count("id", filter=Q(status_entrega=StatusEntrega.PARCIAL)),
        entregues=Count("id", filter=Q(status_entrega=StatusEntrega.ENTREGUE)),
        nf_lancada=Count("id", filter=Q(status_nf=StatusNF.LANCADA)),
        nf_nao_lancada=Count("id", filter=Q(status_nf=StatusNF.NAO_LANCADA)),
        aguardando_nf=Count("id", filter=Q(status_entrega=StatusEntrega.ENTREGUE, status_nf=StatusNF.NAO_LANCADA)),
        em_andamento=Count("id", filter=Q(status_aprovacao=StatusAprovacao.APROVADO) & ~Q(status_entrega=StatusEntrega.ENTREGUE)),
    )
    contagem["abertos"] = abertos.count()
    contagem["atrasados"] = filtros.atrasados(base).count()
    contagem["vencendo_3_dias"] = filtros.vencendo(base).count()

    por_comprador = list(
        base.values("comprador", "comprador__first_name", "comprador__last_name", "comprador__email")
        .annotate(
            total=Count("id"),
            abertos=Count("id", filter=~Q(status_entrega=StatusEntrega.ENTREGUE) & ~Q(status_aprovacao__in=filtros.ENCERRADOS)),
            aguardando_aprovacao=Count("id", filter=Q(status_aprovacao=StatusAprovacao.AGUARDANDO)),
        )
        .order_by("-abertos")
    )
    atrasos = dict(
        filtros.atrasados(base).values("comprador").annotate(n=Count("id")).values_list("comprador", "n")
    )
    for linha in por_comprador:
        nome = f"{linha.pop('comprador__first_name') or ''} {linha.pop('comprador__last_name') or ''}".strip()
        email = linha.pop("comprador__email")
        linha["nome"] = nome or email or "Sem comprador vinculado"
        linha["atrasados"] = atrasos.get(linha["comprador"], 0)

    por_fluxo = list(
        base.values("fluxo").annotate(
            total=Count("id"),
            abertos=Count("id", filter=~Q(status_entrega=StatusEntrega.ENTREGUE) & ~Q(status_aprovacao__in=filtros.ENCERRADOS)),
        ).order_by("fluxo")
    )
    mais_atrasados = filtros.atrasados(base).select_related("fornecedor", "comprador", "projeto").order_by("previsao")[:10]
    return Response({
        "indicadores": contagem,
        "por_comprador": por_comprador,
        "por_fluxo": por_fluxo,
        "mais_atrasados": PedidoListaSerializer(mais_atrasados, many=True).data,
    })


@api_view(["GET"])
@permission_classes([requer("entregas.ver")])
def entregas(request):
    """Itens com saldo a receber (pedidos aprovados), pela previsão vigente do
    item (follow-up do item > follow-up do pedido > previsão do ERP), com total
    por obra. Filtros: janela (atrasadas|hoje|7|30|todas), projeto, comprador
    (meus|id), fornecedor, busca."""
    from datetime import timedelta

    from django.db.models import F
    from django.db.models.functions import Coalesce
    from django.utils import timezone

    p, u = request.query_params, request.user
    hoje = timezone.localdate()
    qs = (
        PedidoItem.objects.filter(cancelado=False, pedido__status_aprovacao=StatusAprovacao.APROVADO)
        .exclude(pedido__status_entrega=StatusEntrega.ENTREGUE)
        .filter(quantidade_pedida__gt=F("quantidade_entregue"))
        .filter(quantidade_pedida__gt=F("quantidade_recebida_fisica"))
        .select_related("pedido__fornecedor", "pedido__projeto", "pedido__comprador", "produto")
        .annotate(previsao=Coalesce("previsao_interna", "pedido__previsao_interna", "pedido__data_prevista_erp"))
    )
    if p.get("projeto"):
        qs = qs.filter(pedido__projeto_id=p["projeto"])
    if p.get("comprador") == "meus":
        qs = qs.filter(pedido__comprador=u)
    elif p.get("comprador"):
        qs = qs.filter(pedido__comprador_id=p["comprador"])
    if p.get("fornecedor"):
        qs = qs.filter(pedido__fornecedor_id=p["fornecedor"])
    if p.get("busca"):
        b = p["busca"]
        qs = qs.filter(Q(descricao__icontains=b) | Q(pedido__numero__icontains=b)
                       | Q(pedido__fornecedor__nome__icontains=b))
    contagem = {
        "atrasadas": qs.filter(previsao__lt=hoje).count(),
        "hoje": qs.filter(previsao=hoje).count(),
        "proximos_7": qs.filter(previsao__gt=hoje, previsao__lte=hoje + timedelta(days=7)).count(),
        "sem_previsao": qs.filter(previsao__isnull=True).count(),
    }
    janela = p.get("janela", "7")
    if janela == "atrasadas":
        qs = qs.filter(previsao__lt=hoje)
    elif janela == "hoje":
        qs = qs.filter(previsao=hoje)
    elif janela in ("7", "30"):
        qs = qs.filter(previsao__lte=hoje + timedelta(days=int(janela)))
    elif janela == "sem_previsao":
        qs = qs.filter(previsao__isnull=True)
    qs = qs.order_by(F("previsao").asc(nulls_last=True), "pedido__numero", "sequencia")
    itens, por_obra = [], {}
    for i in qs[:1000]:
        ped = i.pedido
        obra = str(ped.projeto) if ped.projeto_id else "Sem obra"
        atrasado = bool(i.previsao and i.previsao < hoje)
        por_obra.setdefault(obra, {"obra": obra, "projeto": ped.projeto_id, "itens": 0, "atrasados": 0})
        por_obra[obra]["itens"] += 1
        por_obra[obra]["atrasados"] += int(atrasado)
        itens.append({
            "id": i.pk, "pedido": ped.pk, "pedido_numero": ped.numero, "sequencia": i.sequencia,
            "descricao": i.descricao or (str(i.produto) if i.produto_id else ""), "unidade": i.unidade,
            "quantidade_pedida": i.quantidade_pedida, "saldo": i.saldo, "previsao": i.previsao,
            "atrasado": atrasado, "dias_atraso": (hoje - i.previsao).days if atrasado else 0,
            "fornecedor_nome": str(ped.fornecedor) if ped.fornecedor_id else None,
            "projeto": ped.projeto_id, "projeto_nome": obra, "comprador_nome": str(ped.comprador or "") or None,
            "status_item": i.status_item, "criticidade": ped.criticidade_vigente, "exemplo": ped.exemplo,
        })
    return Response({
        "contagem": contagem,
        "por_obra": sorted(por_obra.values(), key=lambda o: (-o["atrasados"], -o["itens"])),
        "itens": itens, "truncado": len(itens) >= 1000,
    })
