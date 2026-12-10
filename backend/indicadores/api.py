from datetime import date, timedelta

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from contas.drf import PermissaoPorAcao, requer
from contas.models import Usuario

from . import servicos
from .models import CATALOGO, INDICADORES_DA_NOTA, ConfiguracaoIndicadores, MetaIndicador


def periodo(request, dias=30):
    hoje = timezone.localdate()
    try:
        de = date.fromisoformat(request.query_params.get("de") or str(hoje - timedelta(days=dias)))
        ate = date.fromisoformat(request.query_params.get("ate") or str(hoje))
    except ValueError:
        raise ValidationError({"detail": "Datas no formato AAAA-MM-DD."})
    if de > ate:
        raise ValidationError({"detail": "A data inicial é depois da final."})
    return de, ate


def catalogo():
    return [{"chave": k, "nome": n, "tipo": t, "sentido": s, "na_nota": k in INDICADORES_DA_NOTA}
            for k, (n, t, s) in CATALOGO.items()]


@api_view(["GET"])
@permission_classes([requer("indicadores.ver")])
def painel_indicadores(request):
    """Comparativo da equipe com nota e ranking (coordenador) ou só a própria
    linha (comprador). Metas do mês da data final."""
    de, ate = periodo(request)
    u = request.user
    todos = u.tem_permissao("indicadores.ver_todos")
    alvo = request.query_params.get("comprador")
    if alvo and not todos and str(alvo) != str(u.pk):
        raise PermissionDenied("Você só pode ver os seus próprios indicadores.")
    equipe = list(servicos.compradores())
    if not todos and u not in equipe:
        equipe.append(u)
    linhas = servicos.painel(equipe, de, ate)
    if not todos:  # o comprador vê a própria linha e a posição, sem os colegas
        linhas = [x for x in linhas if x["usuario"] == u.pk]
    elif alvo:
        linhas = [x for x in linhas if str(x["usuario"]) == str(alvo)]
    metas = servicos.progresso_metas(ate, None if todos else u)
    return Response({
        "de": de, "ate": ate, "catalogo": catalogo(), "pesos": ConfiguracaoIndicadores.atual().pesos,
        "compradores": linhas, "metas": metas, "equipe": len(equipe),
    })


@api_view(["GET"])
@permission_classes([requer("indicadores.ver")])
def painel_comprador(request, pk):
    """Painel de um comprador: indicadores, evolução semanal, metas e os
    registros por trás dos números (para conferir)."""
    from acompanhamento.models import Followup
    from pedidos.models import PedidoCompra
    from tarefas.models import Tarefa

    u = get_object_or_404(Usuario, pk=pk)
    if u.pk != request.user.pk and not request.user.tem_permissao("indicadores.ver_todos"):
        raise PermissionDenied("Você só pode ver os seus próprios indicadores.")
    de, ate = periodo(request)
    hoje = timezone.localdate()
    v = servicos.calcular(u, de, ate)
    abertos = servicos._abertos(PedidoCompra.objects.filter(comprador=u)).select_related("fornecedor")
    sem_fu = abertos.filter(proximo_followup__lt=hoje).order_by("proximo_followup")[:50]
    atrasados = [p for p in abertos if p.atrasado][:50]
    tarefas = Tarefa.objects.filter(responsavel=u, status__in=Tarefa.ABERTAS).order_by("prazo")[:50]
    fus = Followup.objects.filter(usuario=u).select_related("pedido").order_by("-registrado_em")[:20]

    def ped(p):
        return {"id": p.pk, "numero": p.numero, "fornecedor": str(p.fornecedor or ""),
                "previsao": p.previsao_vigente, "proximo_followup": p.proximo_followup, "dias_atraso": p.dias_atraso}

    return Response({
        "usuario": u.pk, "nome": str(u), "de": de, "ate": ate, "catalogo": catalogo(),
        "indicadores": v, "nota": servicos.nota(v),
        "evolucao": servicos.evolucao(u),
        "metas": [m for m in servicos.progresso_metas(ate, u)],
        "pedidos_sem_followup": [ped(p) for p in sem_fu],
        "pedidos_atrasados": [ped(p) for p in atrasados],
        "tarefas_abertas": [{"id": t.pk, "titulo": t.titulo, "prazo": t.prazo, "status": t.status,
                             "atrasada": t.atrasada} for t in tarefas],
        "ultimos_followups": [{"id": f.pk, "pedido": f.pedido_id, "numero": f.pedido.numero,
                               "registrado_em": f.registrado_em, "canal": f.get_canal_display(),
                               "retorno": f.retorno, "completo": f.completo} for f in fus],
    })


@api_view(["GET", "PATCH"])
@permission_classes([requer("indicadores.ver")])
def configuracao(request):
    cfg = ConfiguracaoIndicadores.atual()
    if request.method == "PATCH":
        if not request.user.tem_permissao("indicadores.configurar"):
            raise PermissionDenied("Somente o coordenador ajusta os pesos.")
        pesos = request.data.get("pesos")
        if not isinstance(pesos, dict):
            raise ValidationError({"pesos": "Informe os pesos."})
        try:
            cfg.pesos = {k: float(v) for k, v in pesos.items()}
        except (TypeError, ValueError):
            raise ValidationError({"pesos": "Os pesos precisam ser números."})
        cfg.full_clean()
        cfg.save()
    return Response({"pesos": cfg.pesos, "indicadores": [c for c in catalogo() if c["na_nota"]]})


class MetaSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.StringRelatedField(source="usuario", default=None)
    indicador_nome = serializers.CharField(source="get_indicador_display", read_only=True)

    class Meta:
        model = MetaIndicador
        fields = ["id", "usuario", "usuario_nome", "indicador", "indicador_nome", "mes", "alvo", "ativo",
                  "observacao"]
        validators = []

    def validate(self, dados):
        from copy import copy

        from django.core.exceptions import ValidationError as ErroModelo

        if not self.instance and "ativo" not in self.initial_data:
            dados["ativo"] = True  # formulário sem o campo não deve criar meta inativa
        inst = copy(self.instance) if self.instance else MetaIndicador()
        for k, v in dados.items():
            setattr(inst, k, v)
        try:
            inst.clean()
        except ErroModelo as e:
            raise ValidationError(e.message_dict)
        dados["mes"] = inst.mes
        repetida = MetaIndicador.objects.filter(usuario=inst.usuario, indicador=inst.indicador, mes=inst.mes)
        if self.instance:
            repetida = repetida.exclude(pk=self.instance.pk)
        if repetida.exists():
            raise ValidationError({"indicador": "Já existe meta deste indicador para esta pessoa neste mês."})
        return dados


class MetaViewSet(viewsets.ModelViewSet):
    """Metas individuais e coletivas. O coordenador define; o comprador vê as suas e as da equipe."""

    serializer_class = MetaSerializer
    permission_classes = [PermissaoPorAcao]
    http_method_names = ["get", "post", "patch"]
    permissoes_por_acao = {"list": "indicadores.ver", "retrieve": "indicadores.ver",
                           "create": "indicadores.configurar", "partial_update": "indicadores.configurar"}

    def get_queryset(self):
        from django.db.models import Q

        u, p = self.request.user, self.request.query_params
        qs = MetaIndicador.objects.select_related("usuario")
        if not u.tem_permissao("indicadores.ver_todos"):
            qs = qs.filter(Q(usuario=u) | Q(usuario__isnull=True))
        if p.get("mes"):
            try:
                qs = qs.filter(mes=date.fromisoformat(p["mes"][:7] + "-01"))
            except ValueError:
                raise ValidationError({"mes": "Use AAAA-MM."})
        return qs
