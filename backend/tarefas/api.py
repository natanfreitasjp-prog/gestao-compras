from django.db.models import Q
from django.utils import timezone
from datetime import timedelta

from rest_framework import mixins, serializers, viewsets
from rest_framework.pagination import PageNumberPagination
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from contas.drf import PermissaoPorAcao
from contas.models import Usuario

from . import servicos
from .models import Tarefa, TarefaAtribuicao, TarefaComentario, TarefaRecorrente


class ComentarioSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)

    class Meta:
        model = TarefaComentario
        fields = ["id", "usuario", "usuario_nome", "texto", "registrado_em"]


class AtribuicaoSerializer(serializers.ModelSerializer):
    anterior_nome = serializers.StringRelatedField(source="responsavel_anterior", default=None)
    novo_nome = serializers.CharField(source="responsavel_novo.__str__", read_only=True)
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)

    class Meta:
        model = TarefaAtribuicao
        fields = ["id", "anterior_nome", "novo_nome", "usuario_nome", "motivo", "registrado_em"]


class TarefaSerializer(serializers.ModelSerializer):
    responsavel_nome = serializers.CharField(source="responsavel.__str__", read_only=True)
    solicitante_nome = serializers.CharField(source="solicitante.__str__", read_only=True)
    pedido_numero = serializers.CharField(source="pedido.numero", default=None, read_only=True)
    fornecedor_nome = serializers.StringRelatedField(source="fornecedor", default=None)
    atrasada = serializers.BooleanField(read_only=True)
    aberta = serializers.BooleanField(read_only=True)

    class Meta:
        model = Tarefa
        fields = [
            "id", "titulo", "descricao", "responsavel", "responsavel_nome", "solicitante", "solicitante_nome",
            "prazo", "prioridade", "criticidade", "status", "categoria", "pedido", "pedido_numero", "fornecedor",
            "fornecedor_nome", "observacoes", "exige_aprovacao", "exige_followup", "ciente_em", "iniciada_em",
            "concluida_em", "atribuida_em", "followup_evidencia", "justificativa_conclusao", "atrasada", "aberta",
            "criado_em",
        ]
        read_only_fields = fields


class TarefaDetalheSerializer(TarefaSerializer):
    comentarios = ComentarioSerializer(many=True, read_only=True)
    atribuicoes = AtribuicaoSerializer(many=True, read_only=True)

    class Meta(TarefaSerializer.Meta):
        fields = TarefaSerializer.Meta.fields + ["comentarios", "atribuicoes"]
        read_only_fields = fields


class NovaTarefaSerializer(serializers.ModelSerializer):
    responsaveis = serializers.PrimaryKeyRelatedField(queryset=Usuario.objects.all(), many=True)

    class Meta:
        model = Tarefa
        fields = ["titulo", "descricao", "responsaveis", "prazo", "prioridade", "criticidade", "categoria", "pedido",
                  "fornecedor", "observacoes", "exige_aprovacao", "exige_followup"]


class EditarTarefaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tarefa
        fields = ["titulo", "descricao", "prazo", "prioridade", "categoria", "observacoes", "justificativa_conclusao"]
        extra_kwargs = {f: {"required": False} for f in fields}


class PaginaTarefas(PageNumberPagination):
    page_size = 50
    page_size_query_param = "tamanho"  # o quadro pede tudo de uma vez
    max_page_size = 500


class TarefaViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    pagination_class = PaginaTarefas
    permissoes_por_acao = {
        "list": "tarefas.ver", "retrieve": "tarefas.ver", "create": "tarefas.criar", "editar": "tarefas.editar",
        "ciente": "tarefas.ver", "status": "tarefas.editar", "concluir": "tarefas.editar",
        "comentar": "tarefas.ver", "aprovar": "tarefas.aprovar", "devolver": "tarefas.aprovar",
        "cancelar": "tarefas.atribuir", "reatribuir": "tarefas.atribuir",
    }

    def get_queryset(self):
        u, p = self.request.user, self.request.query_params
        qs = Tarefa.objects.select_related("responsavel", "solicitante", "pedido", "fornecedor")
        if self.action == "retrieve":
            qs = qs.prefetch_related("comentarios__usuario", "atribuicoes")
        if not u.tem_permissao("tarefas.ver_todos"):
            qs = qs.filter(Q(responsavel=u) | Q(solicitante=u))
        if self.action != "list":
            return qs  # filtros de tela só valem para a lista; abrir uma tarefa encerrada precisa funcionar
        if p.get("responsavel") == "meus":
            qs = qs.filter(responsavel=u)
        elif p.get("responsavel"):
            qs = qs.filter(responsavel_id=p["responsavel"])
        situacao = p.get("situacao", "abertas")
        if situacao == "abertas":
            qs = qs.filter(status__in=Tarefa.ABERTAS)
        elif situacao == "atrasadas":
            qs = qs.filter(status__in=Tarefa.ABERTAS, prazo__lt=timezone.localdate())
        elif situacao == "aprovar":
            qs = qs.filter(status=Tarefa.Status.AGUARDANDO_APROVACAO)
        elif situacao == "encerradas":
            qs = qs.exclude(status__in=Tarefa.ABERTAS)
        elif situacao == "quadro":
            # quadro (kanban): todas as abertas + concluídas/canceladas nos últimos 30 dias
            desde = timezone.now() - timedelta(days=30)
            qs = qs.filter(Q(status__in=Tarefa.ABERTAS) | Q(atualizado_em__gte=desde))
        if p.get("pedido"):
            qs = qs.filter(pedido_id=p["pedido"])
        if p.get("busca"):
            qs = qs.filter(Q(titulo__icontains=p["busca"]) | Q(descricao__icontains=p["busca"]))
        return qs

    def get_serializer_class(self):
        return TarefaDetalheSerializer if self.action == "retrieve" else TarefaSerializer

    def _resposta(self, t):
        t.refresh_from_db()
        return Response(TarefaDetalheSerializer(t).data)

    def create(self, request):
        s = NovaTarefaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        dados = dict(s.validated_data)
        responsaveis = dados.pop("responsaveis")
        criadas = servicos.criar(request.user, responsaveis, **dados)
        return Response(TarefaSerializer(criadas, many=True).data, status=201)

    @action(detail=True, methods=["post"])
    def editar(self, request, pk=None):
        s = EditarTarefaSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return self._resposta(servicos.editar(self.get_object(), request.user, dict(s.validated_data)))

    @action(detail=True, methods=["post"])
    def ciente(self, request, pk=None):
        return self._resposta(servicos.ciente(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        t = servicos.mudar_status(self.get_object(), request.user, request.data.get("status", ""),
                                  request.data.get("observacao", ""))
        return self._resposta(t)

    @action(detail=True, methods=["post"])
    def concluir(self, request, pk=None):
        return self._resposta(servicos.concluir(self.get_object(), request.user, request.data.get("justificativa", "")))

    @action(detail=True, methods=["post"])
    def aprovar(self, request, pk=None):
        return self._resposta(servicos.aprovar(self.get_object(), request.user))

    @action(detail=True, methods=["post"])
    def devolver(self, request, pk=None):
        return self._resposta(servicos.devolver(self.get_object(), request.user, request.data.get("motivo", "")))

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        return self._resposta(servicos.cancelar(self.get_object(), request.user, request.data.get("motivo", "")))

    @action(detail=True, methods=["post"])
    def reatribuir(self, request, pk=None):
        novo = Usuario.objects.filter(pk=request.data.get("responsavel")).first()
        if novo is None:
            raise ValidationError({"responsavel": "Escolha o novo responsável."})
        return self._resposta(servicos.reatribuir(self.get_object(), request.user, novo, request.data.get("motivo", "")))

    @action(detail=True, methods=["post"])
    def comentar(self, request, pk=None):
        servicos.comentar(self.get_object(), request.user, request.data.get("texto", ""))
        return self._resposta(self.get_object())


class RecorrenteSerializer(serializers.ModelSerializer):
    responsavel_nome = serializers.CharField(source="responsavel.__str__", read_only=True)
    solicitante_nome = serializers.CharField(source="solicitante.__str__", read_only=True)
    frequencia_nome = serializers.CharField(source="get_frequencia_display", read_only=True)
    abertas = serializers.SerializerMethodField()

    class Meta:
        model = TarefaRecorrente
        fields = ["id", "titulo", "descricao", "responsavel", "responsavel_nome", "solicitante", "solicitante_nome",
                  "frequencia", "frequencia_nome", "dia_semana", "dia_mes", "prazo_dias", "prioridade", "categoria",
                  "exige_aprovacao", "ativo", "ultima_geracao", "abertas"]
        read_only_fields = ["solicitante", "ultima_geracao"]

    def get_abertas(self, obj):
        return obj.tarefas.filter(status__in=Tarefa.ABERTAS).count()

    def validate(self, dados):
        from copy import copy

        from django.core.exceptions import ValidationError as ErroModelo

        if dados.get("frequencia") == TarefaRecorrente.Frequencia.DIARIA:
            dados["dia_semana"] = dados["dia_mes"] = None
        inst = copy(self.instance) if self.instance else TarefaRecorrente()
        for k, v in dados.items():
            setattr(inst, k, v)
        try:
            inst.clean()
        except ErroModelo as e:
            raise ValidationError(e.message_dict)
        return dados


class RecorrenteViewSet(viewsets.ModelViewSet):
    """Tarefas recorrentes (rotinas): o coordenador distribui; o sistema gera a
    tarefa no dia certo, às 6h30."""

    serializer_class = RecorrenteSerializer
    permission_classes = [PermissaoPorAcao]
    http_method_names = ["get", "post", "patch"]
    permissoes_por_acao = {
        "list": "tarefas.ver", "retrieve": "tarefas.ver", "create": "tarefas.atribuir",
        "partial_update": "tarefas.atribuir",
    }

    def get_queryset(self):
        u = self.request.user
        qs = TarefaRecorrente.objects.select_related("responsavel", "solicitante")
        if not u.tem_permissao("tarefas.ver_todos"):
            qs = qs.filter(responsavel=u)
        if self.request.query_params.get("ativo") == "1":
            qs = qs.filter(ativo=True)
        return qs

    def perform_create(self, serializer):
        serializer.save(solicitante=self.request.user)
