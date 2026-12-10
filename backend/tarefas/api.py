from django.db.models import Q
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from contas.drf import PermissaoPorAcao
from contas.models import Usuario

from . import servicos
from .models import Tarefa, TarefaAtribuicao, TarefaComentario


class ComentarioSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)

    class Meta:
        model = TarefaComentario
        fields = ["id", "usuario", "usuario_nome", "texto", "registrado_em"]


class AtribuicaoSerializer(serializers.ModelSerializer):
    anterior_nome = serializers.CharField(source="responsavel_anterior.__str__", default=None, read_only=True)
    novo_nome = serializers.CharField(source="responsavel_novo.__str__", read_only=True)
    usuario_nome = serializers.CharField(source="usuario.__str__", read_only=True)

    class Meta:
        model = TarefaAtribuicao
        fields = ["id", "anterior_nome", "novo_nome", "usuario_nome", "motivo", "registrado_em"]


class TarefaSerializer(serializers.ModelSerializer):
    responsavel_nome = serializers.CharField(source="responsavel.__str__", read_only=True)
    solicitante_nome = serializers.CharField(source="solicitante.__str__", read_only=True)
    pedido_numero = serializers.CharField(source="pedido.numero", default=None, read_only=True)
    fornecedor_nome = serializers.CharField(source="fornecedor.__str__", default=None, read_only=True)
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


class TarefaViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {
        "list": "tarefas.ver", "retrieve": "tarefas.ver", "create": "tarefas.criar",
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
