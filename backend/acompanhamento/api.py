from datetime import date, timedelta

from django.db.models import Avg, Count, F, Q
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from contas.drf import PermissaoPorAcao, requer
from contas.models import Usuario
from core.models import Auditoria
from pedidos.api import PedidoListaSerializer
from pedidos.models import Criticidade, PedidoCompra, StatusAprovacao, StatusEntrega
from tarefas.api import TarefaSerializer
from tarefas.models import Tarefa

from . import alertas, servicos
from .models import Alerta, Configuracao, Divergencia, Feriado, Followup, Notificacao, RegraFrequencia
from .serializers import (
    AlertaDetalheSerializer, AlertaSerializer, ConfiguracaoSerializer, DivergenciaSerializer, FeriadoSerializer,
    NotificacaoSerializer, RegraFrequenciaSerializer,
)

ORDEM_CRITICIDADE = {Criticidade.CRITICA: 0, Criticidade.ALTA: 1, Criticidade.MEDIA: 2, Criticidade.BAIXA: 3, "": 4}


def _abertos(qs):
    return qs.exclude(status_entrega=StatusEntrega.ENTREGUE).exclude(
        status_aprovacao__in=[StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO])


def _alvo(request, permissao_todos):
    """Usuário cujo painel será mostrado: o próprio, ou outro se tiver permissão."""
    alvo = request.query_params.get("comprador")
    if alvo and str(alvo) != str(request.user.pk):
        if not request.user.tem_permissao(permissao_todos):
            raise PermissionDenied("Você só pode ver os seus próprios dados.")
        u = Usuario.objects.filter(pk=alvo).first()
        if u is None:
            raise ValidationError({"comprador": "Usuário não encontrado."})
        return u
    return request.user


# ---------------- Minha fila ----------------
@api_view(["GET"])
@permission_classes([requer("followup.ver")])
def minha_fila(request):
    """O que o comprador precisa tratar hoje: follow-ups vencidos/de hoje (por
    criticidade), tarefas abertas e avisos ativos."""
    u = _alvo(request, "followup.ver_todos")
    hoje = timezone.localdate()
    pedidos = list(
        _abertos(PedidoCompra.objects.filter(comprador=u, proximo_followup__lte=hoje))
        .select_related("fornecedor", "projeto", "comprador")
    )
    pedidos.sort(key=lambda p: (ORDEM_CRITICIDADE.get(p.criticidade_vigente or "", 4), p.proximo_followup))
    proximos = _abertos(PedidoCompra.objects.filter(comprador=u, proximo_followup__gt=hoje,
                                                    proximo_followup__lte=hoje + timedelta(days=7)))
    tarefas = Tarefa.objects.filter(responsavel=u, status__in=Tarefa.ABERTAS).select_related(
        "responsavel", "solicitante", "pedido", "fornecedor")
    avisos = Alerta.objects.filter(responsavel=u, estado__in=alertas.ATIVOS).order_by("-critico", "criado_em")
    return Response({
        "usuario": {"id": u.pk, "nome": str(u)},
        "followups_hoje": PedidoListaSerializer(pedidos, many=True).data,
        "proximos_7_dias": proximos.count(),
        "tarefas": TarefaSerializer(tarefas, many=True).data,
        "avisos": AlertaSerializer(avisos[:100], many=True).data,
    })


# ---------------- avisos ----------------
class AlertaViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "followup.ver", "retrieve": "followup.ver", "ciente": "followup.ver",
                           "adiar": "followup.criar", "comentar": "followup.ver_todos"}

    def get_queryset(self):
        u, p = self.request.user, self.request.query_params
        qs = Alerta.objects.select_related("responsavel")
        if not u.tem_permissao("followup.ver_todos"):
            qs = qs.filter(responsavel=u)
        elif p.get("responsavel") == "meus":
            qs = qs.filter(responsavel=u)
        elif p.get("responsavel"):
            qs = qs.filter(responsavel_id=p["responsavel"])
        estado = p.get("estado", "ativos")
        if estado == "ativos":
            qs = qs.filter(estado__in=alertas.ATIVOS)
        elif estado:
            qs = qs.filter(estado=estado)
        if p.get("tipo"):
            qs = qs.filter(tipo=p["tipo"])
        if p.get("pedido"):
            qs = qs.filter(pedido_id=p["pedido"])
        return qs.order_by("-critico", "-criado_em")

    def get_serializer_class(self):
        return AlertaDetalheSerializer if self.action == "retrieve" else AlertaSerializer

    def _executar(self, func, *args):
        a = self.get_object()
        try:
            func(a, self.request.user, *args)
        except ValueError as e:
            raise ValidationError({"detail": str(e)})
        a.refresh_from_db()
        return Response(AlertaDetalheSerializer(a).data)

    @action(detail=True, methods=["post"])
    def ciente(self, request, pk=None):
        return self._executar(alertas.marcar_ciente)

    @action(detail=True, methods=["post"])
    def adiar(self, request, pk=None):
        try:
            ate = date.fromisoformat(request.data.get("ate", ""))
        except ValueError:
            raise ValidationError({"ate": "Informe a data (AAAA-MM-DD)."})
        return self._executar(alertas.adiar, ate, request.data.get("motivo", ""))

    @action(detail=True, methods=["post"])
    def comentar(self, request, pk=None):
        return self._executar(alertas.comentar, request.data.get("texto", ""))


# ---------------- notificações (sino) ----------------
class NotificacaoViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = NotificacaoSerializer

    def get_queryset(self):
        qs = Notificacao.objects.filter(usuario=self.request.user)
        if self.request.query_params.get("nao_lidas"):
            qs = qs.filter(lida_em__isnull=True)
        return qs

    @action(detail=False, methods=["get"])
    def contagem(self, request):
        return Response({"nao_lidas": Notificacao.objects.filter(usuario=request.user, lida_em__isnull=True).count()})

    @action(detail=True, methods=["post"])
    def lida(self, request, pk=None):
        n = self.get_object()
        if not n.lida_em:
            n.lida_em = timezone.now()
            n.save(update_fields=["lida_em"])
        return Response(NotificacaoSerializer(n).data)

    @action(detail=False, methods=["post"])
    def ler_todas(self, request):
        n = Notificacao.objects.filter(usuario=request.user, lida_em__isnull=True).update(lida_em=timezone.now())
        return Response({"marcadas": n})


# ---------------- divergências ----------------
class DivergenciaViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "pedidos.ver", "justificar": "pedidos.editar"}
    serializer_class = DivergenciaSerializer

    def get_queryset(self):
        p = self.request.query_params
        qs = Divergencia.objects.select_related("pedido", "item", "nota", "responsavel")
        status = p.get("status", "ABERTA")
        if status:
            qs = qs.filter(status=status)
        if p.get("responsavel") == "meus":
            qs = qs.filter(responsavel=self.request.user)
        if p.get("pedido"):
            qs = qs.filter(pedido_id=p["pedido"])
        return qs

    @action(detail=True, methods=["post"])
    def justificar(self, request, pk=None):
        d = self.get_object()
        u = request.user
        if d.responsavel_id != u.pk and not u.tem_permissao("pedidos.ver_todos"):
            raise PermissionDenied("Somente o comprador responsável ou o coordenador pode justificar.")
        servicos.justificar_divergencia(d, u, request.data.get("justificativa", ""))
        alertas.resolver_alertas_do_pedido(d.pedido)
        return Response(DivergenciaSerializer(d).data)


# ---------------- configuração ----------------
@api_view(["GET", "PATCH"])
@permission_classes([requer("followup.ver")])
def configuracao(request):
    cfg = Configuracao.atual()
    if request.method == "PATCH":
        if not request.user.tem_permissao("followup.configurar"):
            raise PermissionDenied("Somente o coordenador altera as regras.")
        antes = ConfiguracaoSerializer(cfg).data
        s = ConfiguracaoSerializer(cfg, data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        s.save()
        for campo, valor in s.data.items():
            if str(antes.get(campo)) != str(valor):
                Auditoria.registrar(modulo="followup", entidade="configuracao", registro_id=1,
                                    acao=Auditoria.Acao.ALTERACAO, campo=campo, anterior=antes.get(campo), novo=valor,
                                    descricao="Regras de acompanhamento")
    return Response({
        "configuracao": ConfiguracaoSerializer(cfg).data,
        "frequencias": RegraFrequenciaSerializer(RegraFrequencia.objects.all(), many=True).data,
        "feriados": FeriadoSerializer(Feriado.objects.filter(data__gte=timezone.localdate() - timedelta(days=30)),
                                      many=True).data,
    })


class RegraFrequenciaViewSet(mixins.ListModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "followup.ver", "update": "followup.configurar",
                           "partial_update": "followup.configurar"}
    queryset = RegraFrequencia.objects.all()
    serializer_class = RegraFrequenciaSerializer

    def perform_update(self, serializer):
        anterior = serializer.instance.frequencia_dias
        r = serializer.save()
        Auditoria.registrar(modulo="followup", entidade="regrafrequencia", registro_id=r.pk,
                            acao=Auditoria.Acao.ALTERACAO, campo="frequencia_dias", anterior=anterior,
                            novo=r.frequencia_dias, descricao=f"Frequência {r.get_nivel_display()}")


class FeriadoViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    permission_classes = [PermissaoPorAcao]
    permissoes_por_acao = {"list": "followup.ver", "create": "followup.configurar", "destroy": "followup.configurar"}
    queryset = Feriado.objects.all()
    serializer_class = FeriadoSerializer


# ---------------- desempenho do comprador ----------------
def _pct(parte, total):
    return round(100 * parte / total, 1) if total else None


def indicadores_comprador(u, de: date, ate: date) -> dict:
    hoje = timezone.localdate()
    pedidos = PedidoCompra.objects.filter(comprador=u)
    abertos = _abertos(pedidos)
    n_abertos = abertos.count()
    vencidos = abertos.filter(proximo_followup__lt=hoje).count()
    fus = Followup.objects.filter(usuario=u, registrado_em__date__gte=de, registrado_em__date__lte=ate)
    n_fus = fus.count()
    completos = sum(1 for f in fus.only("fornecedor_retornou", "proxima_data", "previsao_nova",
                                         "previsao_anterior", "justificativa") if f.completo)
    atrasados = sum(1 for p in abertos.only("previsao_interna", "data_prevista_erp", "status_entrega",
                                            "status_aprovacao") if p.atrasado)
    entregues = pedidos.filter(status_entrega=StatusEntrega.ENTREGUE, data_entrega_efetiva__gte=de,
                               data_entrega_efetiva__lte=ate)
    n_entregues = entregues.count()
    no_prazo = sum(1 for p in entregues if p.previsao_vigente is None or p.data_entrega_efetiva <= p.previsao_vigente)
    tarefas = Tarefa.objects.filter(responsavel=u)
    concl = tarefas.filter(concluida_em__date__gte=de, concluida_em__date__lte=ate,
                           status__in=[Tarefa.Status.CONCLUIDA, Tarefa.Status.AGUARDANDO_APROVACAO])
    n_concl = concl.count()
    concl_prazo = concl.filter(concluida_em__date__lte=F("prazo")).count()
    t_atrasadas = tarefas.filter(status__in=Tarefa.ABERTAS, prazo__lt=hoje).count()
    ciencia = tarefas.filter(atribuida_em__date__gte=de, atribuida_em__date__lte=ate, ciente_em__isnull=False).aggregate(
        media=Avg(F("ciente_em") - F("atribuida_em")))["media"]
    escalados = Alerta.objects.filter(responsavel=u, escalado_em__date__gte=de, escalado_em__date__lte=ate).count()
    previsao_mudou = fus.exclude(previsao_nova__isnull=True).count()
    return {
        "usuario": u.pk, "nome": str(u),
        "pedidos_abertos": n_abertos,
        "followups_registrados": n_fus,
        "followups_em_dia_pct": _pct(n_abertos - vencidos, n_abertos),
        "followups_vencidos": vencidos,
        "qualidade_followup_pct": _pct(completos, n_fus),
        "pedidos_atrasados": atrasados,
        "entregas_no_prazo_pct": _pct(no_prazo, n_entregues),
        "tarefas_concluidas": n_concl,
        "tarefas_no_prazo_pct": _pct(concl_prazo, n_concl),
        "tarefas_atrasadas": t_atrasadas,
        "horas_ate_ciencia": round(ciencia.total_seconds() / 3600, 1) if ciencia else None,
        "avisos_escalados": escalados,
        "mudancas_de_previsao": previsao_mudou,
    }


@api_view(["GET"])
@permission_classes([requer("indicadores.ver")])
def desempenho(request):
    """Painel de desempenho de acompanhamento. Período padrão: últimos 30 dias.
    Sem `comprador`, o coordenador vê todos; o comprador vê só o próprio."""
    hoje = timezone.localdate()
    try:
        de = date.fromisoformat(request.query_params.get("de") or str(hoje - timedelta(days=30)))
        ate = date.fromisoformat(request.query_params.get("ate") or str(hoje))
    except ValueError:
        raise ValidationError({"detail": "Datas no formato AAAA-MM-DD."})
    todos = request.user.tem_permissao("indicadores.ver_todos")
    if request.query_params.get("comprador") or not todos:
        usuarios = [_alvo(request, "indicadores.ver_todos")]
    else:
        usuarios = list(Usuario.objects.filter(is_active=True).filter(
            Q(pedidos__isnull=False) | Q(tarefas__isnull=False) | Q(perfil__codigo="comprador")).distinct())
    linhas = [indicadores_comprador(u, de, ate) for u in usuarios]
    linhas.sort(key=lambda x: (-(x["followups_vencidos"] + x["tarefas_atrasadas"]), x["nome"]))
    return Response({"de": de, "ate": ate, "compradores": linhas})


# ---------------- Calendário de prazos ----------------
@api_view(["GET"])
@permission_classes([requer("dashboard.ver")])
def calendario(request):
    """Prazos do mês num só lugar: entregas previstas, follow-ups, tarefas,
    documentos de fornecedor, fim e reajuste de contratos, devoluções de
    locação e necessidade das requisições. `?mes=AAAA-MM`; `?escopo=todos`
    (com permissão de ver todos) ou o painel de um comprador (`?comprador=id`)."""
    from calendar import monthrange

    from contratos.models import Contrato, LocacaoItem
    from fornecedores.models import DocumentoFornecedor
    from requisicoes.models import ABERTAS as REQ_ABERTAS, Requisicao

    hoje = timezone.localdate()
    try:
        ano, mes = (int(x) for x in request.query_params.get("mes", hoje.strftime("%Y-%m")).split("-"))
        inicio = date(ano, mes, 1)
    except ValueError:
        raise ValidationError({"mes": "Use o formato AAAA-MM."})
    fim = date(ano, mes, monthrange(ano, mes)[1])
    todos = request.query_params.get("escopo") == "todos"
    if todos and not request.user.tem_permissao("pedidos.ver_todos"):
        raise PermissionDenied("Você só pode ver o seu próprio calendário.")
    u = None if todos else _alvo(request, "pedidos.ver_todos")

    def meu(qs, campo):
        return qs if u is None else qs.filter(**{campo: u})

    eventos = []

    def add(d, tipo, titulo, link, cor, detalhe="", pendente=True):
        eventos.append({"data": d, "tipo": tipo, "titulo": titulo, "detalhe": detalhe, "link": link, "cor": cor,
                        "atrasado": bool(pendente and d < hoje)})

    pedidos = meu(_abertos(PedidoCompra.objects.select_related("fornecedor", "projeto")), "comprador")
    for p in pedidos.filter(status_aprovacao=StatusAprovacao.APROVADO).filter(
            Q(previsao_interna__range=(inicio, fim)) | Q(previsao_interna__isnull=True,
                                                         data_prevista_erp__range=(inicio, fim))):
        add(p.previsao_vigente, "ENTREGA", f"Entrega do pedido {p.numero}", f"/pedidos/{p.pk}", "AZUL",
            f"{p.fornecedor or 'Fornecedor não informado'} · {p.projeto or 'sem obra'}")
    for p in pedidos.filter(proximo_followup__range=(inicio, fim)):
        add(p.proximo_followup, "FOLLOWUP", f"Follow-up do pedido {p.numero}", f"/pedidos/{p.pk}", "LARANJA",
            str(p.fornecedor or ""))
    for t in meu(Tarefa.objects.filter(status__in=Tarefa.ABERTAS, prazo__range=(inicio, fim)), "responsavel") \
            .select_related("responsavel"):
        add(t.prazo, "TAREFA", t.titulo, f"/tarefas?abrir={t.pk}", "ROXO", f"Responsável: {t.responsavel}")
    docs = DocumentoFornecedor.objects.select_related("fornecedor", "tipo").filter(
        vigente=True, status="APROVADO", validade__range=(inicio, fim), fornecedor__ativo=True)
    for d in meu(docs, "fornecedor__responsavel"):
        add(d.validade, "DOCUMENTO", f"{d.tipo} vence: {d.fornecedor}", f"/fornecedores/{d.fornecedor_id}", "AMARELO")
    contratos = meu(Contrato.objects.filter(status=Contrato.Status.ATIVO).select_related("fornecedor"), "responsavel")
    for c in contratos.filter(fim__range=(inicio, fim)):
        add(c.fim, "CONTRATO_FIM", f"Fim do contrato: {c.objeto}", f"/contratos/{c.pk}", "VERMELHO",
            f"{c.fornecedor}{' · renovação automática' if c.renovacao_automatica else ''}")
    for c in contratos.filter(data_reajuste__range=(inicio, fim)):
        add(c.data_reajuste, "REAJUSTE", f"Reajuste: {c.objeto}", f"/contratos/{c.pk}", "AMARELO",
            c.indice_reajuste or "")
    itens = LocacaoItem.objects.filter(contrato__status=Contrato.Status.ATIVO, devolucao__isnull=True,
                                       devolucao_prevista__range=(inicio, fim)).select_related("projeto", "contrato")
    for i in meu(itens, "contrato__responsavel"):
        add(i.devolucao_prevista, "DEVOLUCAO", f"Devolver: {i.descricao}", f"/contratos/{i.contrato_id}", "VERMELHO",
            f"{i.projeto or 'sem obra'}{' · ' + i.identificacao if i.identificacao else ''}")
    reqs = Requisicao.objects.filter(situacao__in=REQ_ABERTAS, data_necessidade__range=(inicio, fim)) \
        .select_related("projeto")
    for r in meu(reqs, "comprador"):
        add(r.data_necessidade, "REQUISICAO", f"Necessidade da requisição {r.numero}", f"/requisicoes/{r.pk}",
            "VERDE", str(r.projeto or ""))
    eventos.sort(key=lambda e: (e["data"], e["tipo"]))
    return Response({"inicio": inicio, "fim": fim, "eventos": eventos})
