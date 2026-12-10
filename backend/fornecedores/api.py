from datetime import date, timedelta

from django.shortcuts import get_object_or_404

from django.db.models import Count, Exists, OuterRef, Q
from django.http import FileResponse
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from cadastros.models import CategoriaFornecimento, Fornecedor, SituacaoFornecedor
from contas.drf import PermissaoPorAcao, requer
from contas.models import Usuario
from core import contexto
from core.models import OrigemDado
from pedidos.models import PedidoCompra, StatusEntrega

from . import servicos
from .models import AvaliacaoFornecedor, ContatoFornecedor, DocumentoFornecedor, MetaCaptacao, Oportunidade, TipoDocumento


# ---------------- serializers ----------------
class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = CategoriaFornecimento
        fields = ["id", "nome", "descricao", "ativo"]


class TipoDocumentoSerializer(serializers.ModelSerializer):
    class Meta:
        model = TipoDocumento
        fields = ["id", "nome", "descricao", "obrigatorio", "exige_validade", "dias_aviso", "categorias", "ordem", "ativo"]


class DocumentoSerializer(serializers.ModelSerializer):
    tipo_nome = serializers.CharField(source="tipo.nome", read_only=True)
    situacao = serializers.CharField(read_only=True)
    enviado_por = serializers.CharField(source="criado_por.__str__", default=None, read_only=True)
    analisado_por_nome = serializers.CharField(source="analisado_por.__str__", default=None, read_only=True)
    fornecedor_nome = serializers.CharField(source="fornecedor.__str__", read_only=True)

    class Meta:
        model = DocumentoFornecedor
        fields = ["id", "fornecedor", "fornecedor_nome", "tipo", "tipo_nome", "nome_arquivo", "numero", "emissao",
                  "validade", "status", "situacao", "vigente", "criado_em", "enviado_por", "analisado_por_nome",
                  "analisado_em", "motivo_reprovacao"]


class ContatoSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)

    class Meta:
        model = ContatoFornecedor
        fields = ["id", "usuario_nome", "registrado_em", "canal", "assunto", "descricao"]


class AvaliacaoSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)
    pedido_numero = serializers.CharField(source="pedido.numero", default=None, read_only=True)
    media = serializers.FloatField(read_only=True)

    class Meta:
        model = AvaliacaoFornecedor
        fields = ["id", "usuario_nome", "registrado_em", "pedido", "pedido_numero", "nota_prazo", "nota_qualidade",
                  "nota_atendimento", "nota_preco", "media", "comentario"]


class FornecedorListaSerializer(serializers.ModelSerializer):
    situacao_nome = serializers.CharField(source="get_situacao_display", read_only=True)
    responsavel_nome = serializers.CharField(source="responsavel.__str__", default=None, read_only=True)
    categorias_nomes = serializers.SerializerMethodField()
    pedidos_abertos = serializers.IntegerField(read_only=True, default=0)
    docs_vencidos = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Fornecedor
        fields = ["id", "codigo_sankhya", "razao_social", "nome_fantasia", "cnpj", "cidade", "uf", "ativo", "origem",
                  "situacao", "situacao_nome", "responsavel", "responsavel_nome", "categorias", "categorias_nomes",
                  "nota_avaliacao", "homologacao_validade", "pedidos_abertos", "docs_vencidos"]

    def get_categorias_nomes(self, f):
        return [c.nome for c in f.categorias.all()]


class FornecedorDetalheSerializer(FornecedorListaSerializer):
    class Meta(FornecedorListaSerializer.Meta):
        fields = FornecedorListaSerializer.Meta.fields + [
            "inscricao_estadual", "email", "telefone", "contato_nome", "contato_cargo", "contato_telefone",
            "contato_email", "site", "observacoes_compras", "homologado_em", "restricao", "sincronizado_em",
        ]


CAMPOS_INTERNOS = {"categorias", "responsavel", "contato_nome", "contato_cargo", "contato_telefone", "contato_email",
                   "site", "observacoes_compras"}
CAMPOS_CADASTRO_MANUAL = {"razao_social", "nome_fantasia", "cnpj", "inscricao_estadual", "email", "telefone",
                          "cidade", "uf"}


class EdicaoFornecedorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Fornecedor
        fields = sorted(CAMPOS_INTERNOS | CAMPOS_CADASTRO_MANUAL)
        extra_kwargs = {"razao_social": {"required": False}}


# ---------------- Vendor List ----------------
def _abertos():
    return PedidoCompra.objects.exclude(status_entrega=StatusEntrega.ENTREGUE).exclude(
        status_aprovacao__in=["CANCELADO", "REPROVADO"])


class FornecedorViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                        viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "fornecedores.ver", "retrieve": "fornecedores.ver", "create": "fornecedores.criar",
        "editar": "fornecedores.editar", "documentos": "fornecedores.ver", "enviar_documento": "fornecedores.editar",
        "contatos": "fornecedores.ver", "registrar_contato": "fornecedores.editar",
        "avaliacoes": "fornecedores.ver", "avaliar": "fornecedores.editar",
        "enviar_para_analise": "fornecedores.editar", "homologar": "fornecedores.aprovar",
        "reprovar": "fornecedores.aprovar", "bloquear": "fornecedores.aprovar", "desbloquear": "fornecedores.aprovar",
        "resumo": "fornecedores.ver",
    }
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        p = self.request.query_params
        hoje = timezone.localdate()
        vencidos = DocumentoFornecedor.objects.filter(fornecedor=OuterRef("pk"), vigente=True, status="APROVADO",
                                                      validade__lt=hoje, tipo__obrigatorio=True)
        qs = Fornecedor.objects.select_related("responsavel").prefetch_related("categorias").annotate(
            pedidos_abertos=Count("pedidos", filter=Q(pedidos__in=_abertos()), distinct=True),
            docs_vencidos=Exists(vencidos),
        )
        if p.get("busca"):
            b = p["busca"].strip()
            qs = qs.filter(Q(razao_social__icontains=b) | Q(nome_fantasia__icontains=b) | Q(cnpj__icontains=b)
                           | Q(codigo_sankhya=b))
        if p.get("situacao"):
            qs = qs.filter(situacao__in=p["situacao"].split(","))
        if p.get("categoria"):
            qs = qs.filter(categorias=p["categoria"])
        if p.get("responsavel") == "meus":
            qs = qs.filter(responsavel=self.request.user)
        if p.get("docs") == "vencidos":
            qs = qs.filter(docs_vencidos=True)
        if p.get("ativos", "1") == "1":
            qs = qs.filter(ativo=True)
        if p.get("ordem") == "pedidos":
            qs = qs.order_by("-pedidos_abertos", "razao_social")
        elif p.get("ordem") == "nota":
            qs = qs.order_by(F_nulls_last("nota_avaliacao"), "razao_social")
        return qs

    def get_serializer_class(self):
        return FornecedorDetalheSerializer if self.action != "list" else FornecedorListaSerializer

    def retrieve(self, request, pk=None):
        f = self.get_object()
        dados = FornecedorDetalheSerializer(f).data
        itens = servicos.checklist(f)
        dados["checklist"] = [
            {"tipo": TipoDocumentoSerializer(i["tipo"]).data, "situacao": i["situacao"],
             "documento": DocumentoSerializer(i["documento"]).data if i["documento"] else None}
            for i in itens
        ]
        dados["progresso"] = servicos.percentual(f, itens)
        pedidos = f.pedidos.all()
        entregues = pedidos.filter(status_entrega=StatusEntrega.ENTREGUE).exclude(data_entrega_efetiva=None)
        no_prazo = sum(1 for x in entregues if x.previsao_vigente is None or x.data_entrega_efetiva <= x.previsao_vigente)
        dados["pedidos"] = {"total": pedidos.count(), "abertos": pedidos.filter(pk__in=_abertos()).count(),
                            "entregues": entregues.count(),
                            "no_prazo_pct": round(100 * no_prazo / entregues.count()) if entregues.count() else None}
        return Response(dados)

    def create(self, request):
        """Fornecedor que ainda não está no Sankhya (origem manual)."""
        s = EdicaoFornecedorSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if not s.validated_data.get("razao_social"):
            raise ValidationError({"razao_social": "Informe a razão social."})
        aviso = servicos.duplicidade(s.validated_data.get("cnpj", ""))
        if aviso:
            raise ValidationError({"cnpj": aviso})
        f = s.save(origem=OrigemDado.MANUAL, responsavel=s.validated_data.get("responsavel") or request.user)
        return Response(FornecedorDetalheSerializer(self.get_queryset().get(pk=f.pk)).data, status=201)

    @action(detail=True, methods=["patch"])
    def editar(self, request, pk=None):
        f = self.get_object()
        permitidos = set(CAMPOS_INTERNOS)
        if f.origem != OrigemDado.ERP:
            permitidos |= CAMPOS_CADASTRO_MANUAL
        extras = set(request.data) - permitidos - {"motivo"}
        if extras:
            raise ValidationError({"detail": "Campos do Sankhya não são editados aqui: " + ", ".join(sorted(extras))})
        if "responsavel" in request.data and not request.user.tem_permissao("fornecedores.atribuir"):
            if str(request.data["responsavel"]) not in ("", "None", str(f.responsavel_id)):
                raise PermissionDenied("Só o coordenador troca o responsável.")
        s = EdicaoFornecedorSerializer(f, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        with contexto.motivo(request.data.get("motivo", "")):
            s.save()
        return self.retrieve(request, pk)

    # documentos
    @action(detail=True, methods=["get"])
    def documentos(self, request, pk=None):
        """Histórico completo de envios (inclusive substituídos)."""
        f = self.get_object()
        return Response(DocumentoSerializer(f.documentos.select_related("tipo", "criado_por", "analisado_por"),
                                            many=True).data)

    @documentos.mapping.post
    def enviar_documento(self, request, pk=None):
        f = self.get_object()
        arquivo = request.FILES.get("arquivo")
        if not arquivo:
            raise ValidationError({"arquivo": "Anexe o arquivo."})
        tipo = TipoDocumento.objects.filter(pk=request.data.get("tipo")).first()
        if tipo is None:
            raise ValidationError({"tipo": "Escolha o tipo de documento."})

        def _data(campo):
            v = request.data.get(campo)
            try:
                return date.fromisoformat(v) if v else None
            except ValueError:
                raise ValidationError({campo: "Data inválida."})

        d = servicos.enviar_documento(f, tipo, arquivo, request.user, request.data.get("numero", ""),
                                      _data("emissao"), _data("validade"))
        return Response(DocumentoSerializer(d).data, status=201)

    # contatos e avaliações
    @action(detail=True, methods=["get"])
    def contatos(self, request, pk=None):
        return Response(ContatoSerializer(self.get_object().contatos.select_related("usuario"), many=True).data)

    @contatos.mapping.post
    def registrar_contato(self, request, pk=None):
        c = servicos.registrar_contato(self.get_object(), request.user, request.data.get("canal", "OUTRO"),
                                       request.data.get("assunto", ""), request.data.get("descricao", ""))
        return Response(ContatoSerializer(c).data, status=201)

    @action(detail=True, methods=["get"])
    def avaliacoes(self, request, pk=None):
        return Response(AvaliacaoSerializer(self.get_object().avaliacoes.select_related("usuario", "pedido"),
                                            many=True).data)

    @avaliacoes.mapping.post
    def avaliar(self, request, pk=None):
        f = self.get_object()
        d = request.data
        pedido = PedidoCompra.objects.filter(pk=d.get("pedido")).first() if d.get("pedido") else None
        try:
            notas = {k: int(d.get(k, 0)) for k in ("nota_prazo", "nota_qualidade", "nota_atendimento", "nota_preco")}
        except (TypeError, ValueError):
            raise ValidationError({"detail": "Notas inválidas."})
        a = servicos.avaliar(f, request.user, pedido=pedido, comentario=d.get("comentario", ""), **notas)
        return Response(AvaliacaoSerializer(a).data, status=201)

    # homologação
    def _situacao(self, func, *args):
        f = func(self.get_object(), self.request.user, *args)
        return self.retrieve(self.request, f.pk)

    @action(detail=True, methods=["post"], url_path="enviar-para-analise")
    def enviar_para_analise(self, request, pk=None):
        return self._situacao(servicos.enviar_para_analise)

    @action(detail=True, methods=["post"])
    def homologar(self, request, pk=None):
        return self._situacao(servicos.homologar, request.data.get("meses", 12), request.data.get("restricao", ""))

    @action(detail=True, methods=["post"])
    def reprovar(self, request, pk=None):
        return self._situacao(servicos.reprovar, request.data.get("motivo", ""))

    @action(detail=True, methods=["post"])
    def bloquear(self, request, pk=None):
        return self._situacao(servicos.bloquear, request.data.get("motivo", ""))

    @action(detail=True, methods=["post"])
    def desbloquear(self, request, pk=None):
        return self._situacao(servicos.desbloquear, request.data.get("motivo", ""))

    @action(detail=False, methods=["get"])
    def resumo(self, request):
        qs = Fornecedor.objects.filter(ativo=True)
        por_situacao = dict(qs.values_list("situacao").annotate(n=Count("id")))
        hoje = timezone.localdate()
        docs = DocumentoFornecedor.objects.filter(vigente=True, fornecedor__ativo=True)
        return Response({
            "por_situacao": {k: por_situacao.get(k, 0) for k in SituacaoFornecedor.values},
            "documentos_para_analisar": docs.filter(status="RECEBIDO").count(),
            "documentos_vencidos": docs.filter(status="APROVADO", validade__lt=hoje).count(),
            "homologacao_vencida": qs.filter(homologacao_validade__lt=hoje).count(),
        })


def F_nulls_last(campo):
    from django.db.models import F

    return F(campo).desc(nulls_last=True)


# ---------------- documentos (fila de análise, download) ----------------
class DocumentoViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "fornecedores.ver", "arquivo": "fornecedores.ver",
                           "aprovar": "fornecedores.aprovar", "reprovar": "fornecedores.aprovar"}
    serializer_class = DocumentoSerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = DocumentoFornecedor.objects.select_related("tipo", "fornecedor", "criado_por", "analisado_por")
        hoje = timezone.localdate()
        situacao = p.get("situacao", "analisar")
        if situacao == "analisar":
            qs = qs.filter(vigente=True, status="RECEBIDO").order_by("criado_em")
        elif situacao == "vencidos":
            qs = qs.filter(vigente=True, status="APROVADO", validade__lt=hoje).order_by("validade")
        elif situacao == "vencendo":
            qs = qs.filter(vigente=True, status="APROVADO", validade__gte=hoje,
                           validade__lte=hoje + timedelta(days=60)).order_by("validade")
        return qs

    @action(detail=True, methods=["get"])
    def arquivo(self, request, pk=None):
        d = get_object_or_404(DocumentoFornecedor, pk=pk)
        return FileResponse(d.arquivo.open("rb"), as_attachment=False, filename=d.nome_arquivo)

    @action(detail=True, methods=["post"])
    def aprovar(self, request, pk=None):
        d = servicos.aprovar_documento(get_object_or_404(DocumentoFornecedor, pk=pk), request.user)
        return Response(DocumentoSerializer(d).data)

    @action(detail=True, methods=["post"])
    def reprovar(self, request, pk=None):
        d = servicos.reprovar_documento(get_object_or_404(DocumentoFornecedor, pk=pk), request.user,
                                        request.data.get("motivo", ""))
        return Response(DocumentoSerializer(d).data)


# ---------------- configuração: categorias e tipos de documento ----------------
class CategoriaViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin,
                       viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "fornecedores.ver", "create": "fornecedores.configurar",
                           "update": "fornecedores.configurar", "partial_update": "fornecedores.configurar"}
    queryset = CategoriaFornecimento.objects.all()
    serializer_class = CategoriaSerializer


class TipoDocumentoViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin,
                           viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "fornecedores.ver", "create": "fornecedores.configurar",
                           "update": "fornecedores.configurar", "partial_update": "fornecedores.configurar"}
    queryset = TipoDocumento.objects.prefetch_related("categorias")
    serializer_class = TipoDocumentoSerializer


# ---------------- captação ----------------
class OportunidadeSerializer(serializers.ModelSerializer):
    responsavel_nome = serializers.CharField(source="responsavel.__str__", read_only=True)
    categoria_nome = serializers.CharField(source="categoria.nome", default=None, read_only=True)
    etapa_nome = serializers.CharField(source="get_etapa_display", read_only=True)
    fornecedor_situacao = serializers.CharField(source="fornecedor.get_situacao_display", default=None, read_only=True)

    class Meta:
        model = Oportunidade
        fields = ["id", "nome", "cnpj", "categoria", "categoria_nome", "contato_nome", "telefone", "email", "cidade",
                  "uf", "origem", "etapa", "etapa_nome", "responsavel", "responsavel_nome", "observacoes",
                  "fornecedor", "fornecedor_situacao", "cadastrado_em", "motivo_descarte", "criado_em", "atualizado_em"]
        read_only_fields = ["etapa", "fornecedor", "cadastrado_em", "motivo_descarte"]
        extra_kwargs = {"responsavel": {"required": False}}


class PaginaGrande(PageNumberPagination):
    page_size = 500


class OportunidadeViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                          viewsets.GenericViewSet):
    pagination_class = PaginaGrande  # o quadro do funil mostra todas as oportunidades abertas
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "captacao.ver", "retrieve": "captacao.ver", "create": "captacao.criar",
                           "editar": "captacao.editar", "mover": "captacao.editar",
                           "levar_para_vendor_list": "fornecedores.criar"}
    serializer_class = OportunidadeSerializer

    def get_queryset(self):
        p, u = self.request.query_params, self.request.user
        qs = Oportunidade.objects.select_related("responsavel", "categoria", "fornecedor")
        if p.get("responsavel") == "meus" or not u.tem_permissao("captacao.ver_todos"):
            qs = qs.filter(responsavel=u)
        elif p.get("responsavel"):
            qs = qs.filter(responsavel_id=p["responsavel"])
        if p.get("categoria"):
            qs = qs.filter(categoria_id=p["categoria"])
        if p.get("busca"):
            qs = qs.filter(Q(nome__icontains=p["busca"]) | Q(cnpj__icontains=p["busca"]))
        if p.get("encerradas") != "1":
            qs = qs.exclude(etapa=Oportunidade.Etapa.DESCARTADO)
        return qs

    def _garantir(self, o):
        u = self.request.user
        if o.responsavel_id != u.pk and not u.tem_permissao("captacao.atribuir"):
            raise PermissionDenied("Somente o responsável ou o coordenador altera esta oportunidade.")

    def create(self, request):
        s = OportunidadeSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        dados = dict(s.validated_data)
        responsavel = dados.pop("responsavel", None)
        o = servicos.criar_oportunidade(request.user, responsavel, **dados)
        return Response(OportunidadeSerializer(o).data, status=201)

    @action(detail=True, methods=["patch"])
    def editar(self, request, pk=None):
        o = self.get_object()
        self._garantir(o)
        if "responsavel" in request.data and not request.user.tem_permissao("captacao.atribuir"):
            raise PermissionDenied("Só o coordenador troca o responsável.")
        if request.data.get("cnpj") and servicos.so_digitos(request.data["cnpj"]) != servicos.so_digitos(o.cnpj):
            aviso = servicos.duplicidade(request.data["cnpj"], excluir_oportunidade=o)
            if aviso:
                raise ValidationError({"cnpj": aviso})
        s = OportunidadeSerializer(o, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        return Response(s.data)

    @action(detail=True, methods=["post"])
    def mover(self, request, pk=None):
        o = self.get_object()
        self._garantir(o)
        servicos.mover(o, request.user, request.data.get("etapa", ""), request.data.get("motivo", ""))
        return Response(OportunidadeSerializer(o).data)

    @action(detail=True, methods=["post"], url_path="levar-para-vendor-list")
    def levar_para_vendor_list(self, request, pk=None):
        o = self.get_object()
        self._garantir(o)
        servicos.levar_para_vendor_list(o, request.user)
        o.refresh_from_db()
        return Response(OportunidadeSerializer(o).data)


@api_view(["GET"])
@permission_classes([requer("captacao.ver")])
def painel_captacao(request):
    """Funil por etapa e metas do mês."""
    u = request.user
    todos = u.tem_permissao("captacao.ver_todos")
    try:
        mes = date.fromisoformat(request.query_params.get("mes") or timezone.localdate().replace(day=1).isoformat())
    except ValueError:
        raise ValidationError({"mes": "Use AAAA-MM-DD."})
    ops = Oportunidade.objects.all() if todos else Oportunidade.objects.filter(responsavel=u)
    contagem = dict(ops.values_list("etapa").annotate(n=Count("id")))
    funil = [{"etapa": e.value, "nome": e.label, "total": contagem.get(e.value, 0)} for e in Oportunidade.Etapa]
    return Response({
        "mes": mes.replace(day=1),
        "funil": funil,
        "metas": servicos.progresso_metas(mes, None if todos else u),
    })


class MetaSerializer(serializers.ModelSerializer):
    class Meta:
        model = MetaCaptacao
        fields = ["id", "usuario", "mes", "quantidade", "categoria"]


class MetaViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "captacao.ver", "create": "captacao.configurar",
                           "update": "captacao.configurar", "partial_update": "captacao.configurar"}
    serializer_class = MetaSerializer

    def get_queryset(self):
        qs = MetaCaptacao.objects.all()
        if not self.request.user.tem_permissao("captacao.ver_todos"):
            qs = qs.filter(usuario=self.request.user)
        return qs

    def perform_create(self, serializer):
        mes = serializer.validated_data["mes"].replace(day=1)
        if not Usuario.objects.filter(pk=serializer.validated_data["usuario"].pk, is_active=True).exists():
            raise ValidationError({"usuario": "Usuário inativo."})
        serializer.save(mes=mes)
