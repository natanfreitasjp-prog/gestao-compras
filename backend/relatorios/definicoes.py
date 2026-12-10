"""Os 13 relatórios gerenciais. Cada um devolve colunas, linhas e um resumo,
usados igualmente na prévia da tela, no Excel e no PDF (assim os números
batem com as telas). Filtros comuns: de/ate (data), usuario (comprador ou
responsável), fornecedor, projeto, status e busca."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable

from django.db.models import Q
from django.utils import timezone

from pedidos.models import PedidoCompra, StatusAprovacao, StatusEntrega, StatusNF


@dataclass
class Filtros:
    de: date | None = None
    ate: date | None = None
    usuario: str = ""
    fornecedor: str = ""
    projeto: str = ""
    status: str = ""
    busca: str = ""
    dias: int = 60


@dataclass
class Relatorio:
    chave: str
    titulo: str
    descricao: str
    permissao: str  # módulo que precisa poder ver
    gerar: Callable
    status: list[tuple[str, str]] = field(default_factory=list)
    filtro_data: str = "Data"
    usa_fornecedor: bool = True
    usa_projeto: bool = True
    usa_dias: bool = False


def col(chave, titulo, tipo="texto"):
    return {"chave": chave, "titulo": titulo, "tipo": tipo}


def _nome(x):
    return str(x) if x else ""


# ---------------- pedidos ----------------
COLS_PEDIDO = [col("numero", "Pedido"), col("emissao", "Emissão", "data"), col("fornecedor", "Fornecedor"),
               col("obra", "Obra"), col("comprador", "Comprador"), col("valor", "Valor", "moeda")]


def _pedidos(f: Filtros, campo_data="data_emissao"):
    qs = PedidoCompra.objects.select_related("fornecedor", "projeto", "comprador").order_by("-data_emissao", "numero")
    if f.de:
        qs = qs.filter(**{f"{campo_data}__gte": f.de})
    if f.ate:
        qs = qs.filter(**{f"{campo_data}__lte": f.ate})
    if f.usuario == "sem":
        qs = qs.filter(comprador__isnull=True)
    elif f.usuario:
        qs = qs.filter(comprador_id=f.usuario)
    if f.fornecedor:
        qs = qs.filter(fornecedor_id=f.fornecedor)
    if f.projeto:
        qs = qs.filter(projeto_id=f.projeto)
    if f.busca:
        qs = qs.filter(Q(numero__icontains=f.busca) | Q(fornecedor__razao_social__icontains=f.busca)
                       | Q(fornecedor__nome_fantasia__icontains=f.busca))
    return qs


def _linha_pedido(p, **extra):
    return {"numero": p.numero, "emissao": p.data_emissao, "fornecedor": _nome(p.fornecedor), "obra": _nome(p.projeto),
            "comprador": _nome(p.comprador), "valor": p.valor_total, "exemplo": p.exemplo, **extra}


def pedidos_aprovacao(f: Filtros, usuario):
    qs = _pedidos(f)
    if f.status:
        qs = qs.filter(status_aprovacao=f.status)
    linhas = [_linha_pedido(p, aprovacao=p.get_status_aprovacao_display(),
                            data_aprovacao=timezone.localdate(p.data_aprovacao) if p.data_aprovacao else None)
              for p in qs]
    cont = Counter(l["aprovacao"] for l in linhas)
    return COLS_PEDIDO + [col("aprovacao", "Aprovação"), col("data_aprovacao", "Aprovado em", "data")], linhas, \
        [(k, v) for k, v in cont.most_common()]


def pedidos_entrega(f: Filtros, usuario):
    qs = _pedidos(f).filter(status_aprovacao=StatusAprovacao.APROVADO)
    if f.status:
        qs = qs.filter(status_entrega=f.status)
    linhas = [_linha_pedido(p, entrega=p.get_status_entrega_display(), previsao=p.previsao_vigente,
                            entregue_em=p.data_entrega_efetiva, atraso=p.dias_atraso or None) for p in qs]
    cont = Counter(l["entrega"] for l in linhas)
    return COLS_PEDIDO + [col("entrega", "Entrega"), col("previsao", "Previsão", "data"),
                          col("entregue_em", "Entregue em", "data"), col("atraso", "Dias de atraso", "numero")], \
        linhas, [(k, v) for k, v in cont.most_common()]


def pedidos_sem_nf(f: Filtros, usuario):
    hoje = timezone.localdate()
    qs = _pedidos(f).filter(status_nf=StatusNF.NAO_LANCADA).exclude(
        status_aprovacao__in=[StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO])
    if f.status:
        qs = qs.filter(status_entrega=f.status)
    linhas = [_linha_pedido(p, entrega=p.get_status_entrega_display(), entregue_em=p.data_entrega_efetiva,
                            dias_sem_nf=(hoje - p.data_entrega_efetiva).days if p.data_entrega_efetiva else None)
              for p in qs]
    entregues = sum(1 for l in linhas if l["entregue_em"])
    return COLS_PEDIDO + [col("entrega", "Entrega"), col("entregue_em", "Entregue em", "data"),
                          col("dias_sem_nf", "Dias desde a entrega", "numero")], linhas, \
        [("Pedidos sem NF", len(linhas)), ("Já entregues, sem NF", entregues)]


def pedidos_atrasados(f: Filtros, usuario):
    qs = _pedidos(f).filter(status_aprovacao=StatusAprovacao.APROVADO).exclude(status_entrega=StatusEntrega.ENTREGUE)
    if f.status:
        qs = qs.filter(criticidade=f.status) | qs.filter(criticidade_manual=f.status)
    linhas = []
    for p in qs:
        if not p.atrasado:
            continue
        linhas.append(_linha_pedido(p, previsao=p.previsao_vigente, atraso=p.dias_atraso,
                                    criticidade=p.get_criticidade_display() if not p.criticidade_manual
                                    else p.get_criticidade_manual_display(),
                                    ultimo_followup=timezone.localtime(p.ultimo_followup_em) if p.ultimo_followup_em else None,
                                    entrega=p.get_status_entrega_display()))
    linhas.sort(key=lambda l: -l["atraso"])
    media = round(sum(l["atraso"] for l in linhas) / len(linhas), 1) if linhas else 0
    return COLS_PEDIDO + [col("previsao", "Previsão", "data"), col("atraso", "Dias de atraso", "numero"),
                          col("criticidade", "Criticidade"), col("entrega", "Entrega"),
                          col("ultimo_followup", "Último follow-up", "datahora")], linhas, \
        [("Pedidos atrasados", len(linhas)), ("Atraso médio (dias)", media)]


def historico_followup(f: Filtros, usuario):
    from acompanhamento.models import Followup

    qs = Followup.objects.select_related("pedido__fornecedor", "pedido__projeto", "usuario").order_by(
        "pedido__numero", "registrado_em")
    if f.de:
        qs = qs.filter(registrado_em__date__gte=f.de)
    if f.ate:
        qs = qs.filter(registrado_em__date__lte=f.ate)
    if f.usuario:
        qs = qs.filter(usuario_id=f.usuario)
    if f.fornecedor:
        qs = qs.filter(pedido__fornecedor_id=f.fornecedor)
    if f.projeto:
        qs = qs.filter(pedido__projeto_id=f.projeto)
    if f.status:
        qs = qs.filter(canal=f.status)
    if f.busca:
        qs = qs.filter(Q(pedido__numero__icontains=f.busca) | Q(retorno__icontains=f.busca))
    linhas = [{
        "numero": x.pedido.numero, "fornecedor": _nome(x.pedido.fornecedor), "obra": _nome(x.pedido.projeto),
        "quando": timezone.localtime(x.registrado_em), "usuario": _nome(x.usuario), "canal": x.get_canal_display(),
        "retornou": "Sim" if x.fornecedor_retornou else "Não", "retorno": x.retorno,
        "previsao_anterior": x.previsao_anterior, "previsao_nova": x.previsao_nova if x.mudou_previsao else None,
        "justificativa": x.justificativa, "proxima": x.proxima_data, "exemplo": x.pedido.exemplo,
    } for x in qs[:5000]]
    return [col("numero", "Pedido"), col("fornecedor", "Fornecedor"), col("obra", "Obra"),
            col("quando", "Data e hora", "datahora"), col("usuario", "Responsável"), col("canal", "Canal"),
            col("retornou", "Fornecedor retornou"), col("retorno", "Retorno"),
            col("previsao_anterior", "Previsão anterior", "data"), col("previsao_nova", "Nova previsão", "data"),
            col("justificativa", "Justificativa"), col("proxima", "Próximo acompanhamento", "data")], linhas, \
        [("Follow-ups", len(linhas)), ("Pedidos", len({l["numero"] for l in linhas})),
         ("Com mudança de prazo", sum(1 for l in linhas if l["previsao_nova"]))]


# ---------------- fornecedores ----------------
def _fornecedores(f: Filtros):
    from cadastros.models import Fornecedor

    qs = Fornecedor.objects.filter(ativo=True).select_related("responsavel").prefetch_related("categorias") \
        .order_by("razao_social")
    if f.usuario:
        qs = qs.filter(responsavel_id=f.usuario)
    if f.fornecedor:
        qs = qs.filter(pk=f.fornecedor)
    if f.status:
        qs = qs.filter(situacao=f.status)
    if f.busca:
        qs = qs.filter(Q(razao_social__icontains=f.busca) | Q(nome_fantasia__icontains=f.busca)
                       | Q(cnpj__icontains=f.busca))
    return qs


COLS_FORN = [col("razao_social", "Razão social"), col("cnpj", "CNPJ"), col("categorias", "Categorias"),
             col("situacao", "Situação"), col("responsavel", "Responsável"), col("docs", "Documentos obrigatórios"),
             col("pct", "% concluído", "pct")]


def _linha_forn(x, p, **extra):
    return {"razao_social": x.razao_social, "cnpj": x.cnpj, "categorias": ", ".join(c.nome for c in x.categorias.all()),
            "situacao": x.get_situacao_display(), "responsavel": _nome(x.responsavel),
            "docs": f"{p['aprovados']} de {p['exigidos']}", "pct": p["pct"], **extra}


def fornecedores_completos(f: Filtros, usuario):
    from fornecedores import servicos

    linhas = []
    qs = _fornecedores(f)
    if f.de:
        qs = qs.filter(homologado_em__gte=f.de)
    if f.ate:
        qs = qs.filter(homologado_em__lte=f.ate)
    for x in qs:
        p = servicos.percentual(x)
        if p["pct"] == 100:
            linhas.append(_linha_forn(x, p, homologado_em=x.homologado_em, validade=x.homologacao_validade))
    return COLS_FORN + [col("homologado_em", "Homologado em", "data"), col("validade", "Validade da homologação", "data")], \
        linhas, [("Fornecedores com cadastro completo", len(linhas)),
                 ("Homologados", sum(1 for l in linhas if l["homologado_em"]))]


def fornecedores_incompletos(f: Filtros, usuario):
    from fornecedores import servicos

    linhas = []
    for x in _fornecedores(f).exclude(situacao__in=["REPROVADO", "BLOQUEADO"]):
        p = servicos.percentual(x)
        if p["pct"] < 100:
            linhas.append(_linha_forn(x, p, pendentes=", ".join(p["pendentes"])))
    linhas.sort(key=lambda l: l["pct"])
    return COLS_FORN + [col("pendentes", "Documentos que faltam")], linhas, \
        [("Fornecedores com cadastro incompleto", len(linhas)),
         ("Sem nenhum documento aprovado", sum(1 for l in linhas if l["pct"] == 0))]


def captacao(f: Filtros, usuario):
    from fornecedores.models import Oportunidade

    qs = Oportunidade.objects.select_related("responsavel", "categoria").order_by("-criado_em")
    if f.de:
        qs = qs.filter(criado_em__date__gte=f.de)
    if f.ate:
        qs = qs.filter(criado_em__date__lte=f.ate)
    if f.usuario:
        qs = qs.filter(responsavel_id=f.usuario)
    if f.status:
        qs = qs.filter(etapa=f.status)
    if f.busca:
        qs = qs.filter(Q(nome__icontains=f.busca) | Q(cnpj__icontains=f.busca))
    linhas = [{"nome": o.nome, "cnpj": o.cnpj, "categoria": _nome(o.categoria), "cidade": f"{o.cidade}/{o.uf}".strip("/"),
               "origem": o.get_origem_display(), "etapa": o.get_etapa_display(), "responsavel": _nome(o.responsavel),
               "criado": timezone.localdate(o.criado_em), "cadastrado": o.cadastrado_em} for o in qs]
    cont = Counter(l["etapa"] for l in linhas)
    cadastrados = sum(1 for l in linhas if l["cadastrado"])
    return [col("nome", "Empresa"), col("cnpj", "CNPJ"), col("categoria", "Categoria"), col("cidade", "Cidade"),
            col("origem", "Origem"), col("etapa", "Etapa"), col("responsavel", "Responsável"),
            col("criado", "Prospectado em", "data"), col("cadastrado", "Cadastrado em", "data")], linhas, \
        [("Prospectados", len(linhas)), ("Cadastrados", cadastrados),
         ("Conversão", f"{round(100 * cadastrados / len(linhas))}%" if linhas else "—")] + list(cont.most_common())


# ---------------- equipe ----------------
def desempenho(f: Filtros, usuario):
    from contas.models import Usuario
    from indicadores import servicos
    from indicadores.models import CATALOGO

    hoje = timezone.localdate()
    de, ate = f.de or hoje - timedelta(days=30), f.ate or hoje
    # A posição é sempre a do ranking da equipe toda, mesmo quando o relatório mostra só uma pessoa.
    equipe = list(servicos.compradores())
    if not usuario.tem_permissao("indicadores.ver_todos"):
        alvo = str(usuario.pk)
    else:
        alvo = f.usuario
    if alvo == "sem":  # todo comprador é responsável pelo próprio desempenho
        return [], [], [("Compradores", 0)]
    if alvo and not any(str(p.pk) == alvo for p in equipe):
        equipe += list(Usuario.objects.filter(pk=alvo))
    linhas = servicos.painel(equipe, de, ate)
    if alvo:
        linhas = [l for l in linhas if str(l["usuario"]) == alvo]
    chaves = ["followups_em_dia_pct", "qualidade_followup_pct", "tarefas_no_prazo_pct", "entregas_no_prazo_pct",
              "previsao_confiavel_pct", "atrasos_tratados_pct", "pedidos_abertos", "pedidos_acompanhados",
              "followups_registrados", "followups_vencidos", "pedidos_atrasados", "tarefas_concluidas",
              "tarefas_atrasadas", "fornecedores_prospectados", "cadastros_completos", "avisos_escalados"]
    cols = [col("posicao", "Posição", "numero"), col("nome", "Comprador"), col("nota", "Nota (0 a 100)", "numero")] + [
        col(k, CATALOGO[k][0], "pct" if CATALOGO[k][1] == "pct" else "numero") for k in chaves]
    metas = servicos.progresso_metas(ate, None if usuario.tem_permissao("indicadores.ver_todos") else usuario)
    resumo = [("Período", f"{de:%d/%m/%Y} a {ate:%d/%m/%Y}"), ("Compradores", len(linhas)),
              ("Metas do mês atingidas", f"{sum(1 for m in metas if m['atingida'])} de {len(metas)}")]
    return cols, linhas, resumo


def tarefas(f: Filtros, usuario):
    from tarefas.models import Tarefa

    qs = Tarefa.objects.select_related("responsavel", "solicitante", "pedido").order_by("prazo")
    if not usuario.tem_permissao("tarefas.ver_todos"):
        qs = qs.filter(Q(responsavel=usuario) | Q(solicitante=usuario))
    if f.de:
        qs = qs.filter(prazo__gte=f.de)
    if f.ate:
        qs = qs.filter(prazo__lte=f.ate)
    if f.usuario:
        qs = qs.filter(responsavel_id=f.usuario)
    if f.status == "PENDENTES":
        qs = qs.filter(status__in=Tarefa.ABERTAS)
    elif f.status == "CONCLUIDAS":
        qs = qs.filter(status=Tarefa.Status.CONCLUIDA)
    elif f.status:
        qs = qs.filter(status=f.status)
    if f.fornecedor:
        qs = qs.filter(fornecedor_id=f.fornecedor)
    if f.busca:
        qs = qs.filter(titulo__icontains=f.busca)
    linhas = [{"titulo": t.titulo, "categoria": t.get_categoria_display(), "responsavel": _nome(t.responsavel),
               "solicitante": _nome(t.solicitante), "prazo": t.prazo, "prioridade": t.get_prioridade_display(),
               "status": t.get_status_display(), "pedido": t.pedido.numero if t.pedido_id else "",
               "concluida": timezone.localdate(t.concluida_em) if t.concluida_em else None,
               "no_prazo": ("Sim" if t.concluida_no_prazo else "Não") if t.concluida_em else ("Atrasada" if t.atrasada else "")}
              for t in qs]
    abertas = sum(1 for t in qs if t.aberta)
    return [col("titulo", "Tarefa"), col("categoria", "Categoria"), col("responsavel", "Responsável"),
            col("solicitante", "Solicitante"), col("prazo", "Prazo", "data"), col("prioridade", "Prioridade"),
            col("status", "Situação"), col("pedido", "Pedido"), col("concluida", "Concluída em", "data"),
            col("no_prazo", "No prazo")], linhas, \
        [("Tarefas", len(linhas)), ("Pendentes", abertas), ("Concluídas", len(linhas) - abertas),
         ("Pendentes atrasadas", sum(1 for l in linhas if l["no_prazo"] == "Atrasada"))]


# ---------------- contratos e locações ----------------
def locacoes(f: Filtros, usuario):
    from contratos.models import LocacaoItem

    qs = LocacaoItem.objects.select_related("contrato__fornecedor", "contrato__responsavel", "projeto") \
        .order_by("projeto__nome", "devolucao_prevista")
    if f.status == "ATIVAS":
        qs = qs.filter(devolucao__isnull=True, contrato__status="ATIVO")
    elif f.status == "ENCERRADAS":
        qs = qs.filter(Q(devolucao__isnull=False) | ~Q(contrato__status="ATIVO"))
    if f.de:
        qs = qs.filter(Q(devolucao__isnull=True) | Q(devolucao__gte=f.de))
    if f.ate:
        qs = qs.filter(Q(entrada__isnull=True) | Q(entrada__lte=f.ate))
    if f.usuario:
        qs = qs.filter(contrato__responsavel_id=f.usuario)
    if f.fornecedor:
        qs = qs.filter(contrato__fornecedor_id=f.fornecedor)
    if f.projeto:
        qs = qs.filter(projeto_id=f.projeto)
    if f.busca:
        qs = qs.filter(Q(descricao__icontains=f.busca) | Q(identificacao__icontains=f.busca))
    linhas = [{"equipamento": i.descricao, "identificacao": i.identificacao, "obra": _nome(i.projeto),
               "contrato": i.contrato.numero or i.contrato.objeto, "fornecedor": _nome(i.contrato.fornecedor),
               "responsavel": _nome(i.contrato.responsavel), "quantidade": i.quantidade, "valor": i.valor_unitario,
               "cobranca": i.get_periodicidade_display(), "entrada": i.entrada, "prevista": i.devolucao_prevista,
               "devolvido": i.devolucao,
               "situacao": "Devolvido" if i.devolucao else ("Devolução atrasada" if i.devolucao_atrasada else "Em uso"),
               "exemplo": i.contrato.exemplo} for i in qs]
    cont = Counter(l["situacao"] for l in linhas)
    return [col("equipamento", "Equipamento"), col("identificacao", "Placa / patrimônio"), col("obra", "Obra"),
            col("contrato", "Contrato"), col("fornecedor", "Fornecedor"), col("responsavel", "Responsável"),
            col("quantidade", "Qtd.", "numero"), col("valor", "Valor unitário", "moeda"), col("cobranca", "Cobrança"),
            col("entrada", "Chegada", "data"), col("prevista", "Devolução prevista", "data"),
            col("devolvido", "Devolvido em", "data"), col("situacao", "Situação")], linhas, list(cont.most_common())


def contratos_vencimento(f: Filtros, usuario):
    from contratos.models import Contrato

    hoje = timezone.localdate()
    qs = Contrato.objects.filter(status="ATIVO", fim__isnull=False, fim__lte=hoje + timedelta(days=f.dias)) \
        .select_related("fornecedor", "projeto", "responsavel").order_by("fim")
    if f.status == "VENCIDOS":
        qs = qs.filter(fim__lt=hoje)
    elif f.status == "A_VENCER":
        qs = qs.filter(fim__gte=hoje)
    if f.usuario:
        qs = qs.filter(responsavel_id=f.usuario)
    if f.fornecedor:
        qs = qs.filter(fornecedor_id=f.fornecedor)
    if f.projeto:
        qs = qs.filter(projeto_id=f.projeto)
    if f.busca:
        qs = qs.filter(Q(objeto__icontains=f.busca) | Q(numero__icontains=f.busca))
    linhas = [{"numero": c.numero, "objeto": c.objeto, "tipo": c.get_tipo_display(), "fornecedor": _nome(c.fornecedor),
               "obra": _nome(c.projeto), "responsavel": _nome(c.responsavel), "fim": c.fim,
               "dias": (c.fim - hoje).days, "renovacao": "Sim" if c.renovacao_automatica else "Não",
               "reajuste": c.data_reajuste, "valor_mensal": c.valor_mensal, "exemplo": c.exemplo} for c in qs]
    return [col("numero", "Número"), col("objeto", "Objeto"), col("tipo", "Tipo"), col("fornecedor", "Fornecedor"),
            col("obra", "Obra"), col("responsavel", "Responsável"), col("fim", "Fim", "data"),
            col("dias", "Dias para o fim", "numero"), col("renovacao", "Renova sozinho"),
            col("reajuste", "Próximo reajuste", "data"), col("valor_mensal", "Valor mensal", "moeda")], linhas, \
        [("Contratos", len(linhas)), ("Já vencidos", sum(1 for l in linhas if l["dias"] < 0))]


def pendencias_criticas(f: Filtros, usuario):
    from acompanhamento.alertas import ATIVOS
    from acompanhamento.models import Alerta

    hoje = timezone.localdate()
    qs = Alerta.objects.filter(estado__in=ATIVOS).filter(Q(critico=True) | Q(cor=Alerta.Cor.VERMELHO)) \
        .select_related("responsavel", "pedido__projeto", "fornecedor", "contrato").order_by("criado_em")
    if f.de:
        qs = qs.filter(criado_em__date__gte=f.de)
    if f.ate:
        qs = qs.filter(criado_em__date__lte=f.ate)
    if f.usuario == "sem":
        qs = qs.filter(responsavel__isnull=True)
    elif f.usuario:
        qs = qs.filter(responsavel_id=f.usuario)
    if f.status:
        qs = qs.filter(tipo=f.status)
    if f.fornecedor:
        qs = qs.filter(Q(fornecedor_id=f.fornecedor) | Q(pedido__fornecedor_id=f.fornecedor))
    if f.projeto:
        qs = qs.filter(Q(pedido__projeto_id=f.projeto) | Q(contrato__projeto_id=f.projeto))
    linhas = [{"tipo": a.get_tipo_display(), "titulo": a.titulo, "detalhe": a.mensagem,
               "responsavel": _nome(a.responsavel) or "Sem responsável", "desde": timezone.localdate(a.criado_em),
               "dias": (hoje - timezone.localdate(a.criado_em)).days, "estado": a.get_estado_display(),
               "obra": _nome(a.pedido.projeto) if a.pedido_id else (_nome(a.contrato.projeto) if a.contrato_id else "")}
              for a in qs]
    por_resp = Counter(l["responsavel"] for l in linhas)
    return [col("tipo", "Tipo"), col("titulo", "Pendência"), col("detalhe", "Detalhe"), col("responsavel", "Responsável"),
            col("obra", "Obra"), col("desde", "Desde", "data"), col("dias", "Dias em aberto", "numero"),
            col("estado", "Estado")], linhas, \
        [("Pendências críticas", len(linhas)), ("Escaladas ao coordenador", sum(1 for l in linhas if l["estado"].startswith("Escalado")))] \
        + por_resp.most_common(5)


def _escolhas(enum):
    return [(v, r) for v, r in enum.choices]


def catalogo() -> list[Relatorio]:
    from acompanhamento.models import Alerta, Followup
    from cadastros.models import SituacaoFornecedor
    from fornecedores.models import Oportunidade
    from pedidos.models import Criticidade
    from tarefas.models import Tarefa

    return [
        Relatorio("pedidos-aprovacao", "Pedidos aprovados e pendentes", "Situação de aprovação dos pedidos do período.",
                  "pedidos", pedidos_aprovacao, _escolhas(StatusAprovacao), "Emissão"),
        Relatorio("pedidos-entrega", "Pedidos entregues e não entregues", "Pedidos aprovados pela situação de entrega.",
                  "pedidos", pedidos_entrega, _escolhas(StatusEntrega), "Emissão"),
        Relatorio("pedidos-sem-nf", "Pedidos sem NF lançada", "Pedidos sem nota fiscal lançada no Sankhya.",
                  "pedidos", pedidos_sem_nf, _escolhas(StatusEntrega), "Emissão"),
        Relatorio("pedidos-atrasados", "Pedidos atrasados", "Aprovados, não entregues e com a previsão vencida.",
                  "pedidos", pedidos_atrasados, _escolhas(Criticidade), "Emissão"),
        Relatorio("historico-followup", "Histórico de follow-up por pedido",
                  "Todos os acompanhamentos registrados, com previsão anterior e nova.", "followup",
                  historico_followup, _escolhas(Followup.Canal), "Registro"),
        Relatorio("fornecedores-completos", "Fornecedores com cadastro completo",
                  "Toda a documentação obrigatória aprovada.", "fornecedores", fornecedores_completos,
                  _escolhas(SituacaoFornecedor), "Homologação", usa_projeto=False),
        Relatorio("fornecedores-incompletos", "Fornecedores com cadastro incompleto",
                  "Com documentos obrigatórios pendentes, e quais faltam.", "fornecedores", fornecedores_incompletos,
                  _escolhas(SituacaoFornecedor), "", usa_projeto=False),
        Relatorio("captacao", "Captação de novos fornecedores", "Oportunidades prospectadas e conversão.",
                  "captacao", captacao, _escolhas(Oportunidade.Etapa), "Prospecção", usa_fornecedor=False,
                  usa_projeto=False),
        Relatorio("desempenho", "Desempenho individual dos compradores",
                  "Indicadores, nota e ranking do período.", "indicadores", desempenho, [], "Período",
                  usa_fornecedor=False, usa_projeto=False),
        Relatorio("tarefas", "Tarefas pendentes e concluídas", "Tarefas com prazo no período.", "tarefas", tarefas,
                  [("PENDENTES", "Pendentes"), ("CONCLUIDAS", "Concluídas")] + _escolhas(Tarefa.Status), "Prazo",
                  usa_projeto=False),
        Relatorio("locacoes", "Locações ativas e encerradas", "Equipamentos locados por obra.", "contratos",
                  locacoes, [("ATIVAS", "Ativas"), ("ENCERRADAS", "Encerradas")], "Período de uso"),
        Relatorio("contratos-vencimento", "Contratos próximos do vencimento",
                  "Contratos ativos que vencem nos próximos dias (ou já venceram).", "contratos",
                  contratos_vencimento, [("A_VENCER", "A vencer"), ("VENCIDOS", "Vencidos")], "", usa_dias=True),
        Relatorio("pendencias-criticas", "Pendências críticas do departamento",
                  "Avisos críticos em aberto, com responsável e tempo parado.", "dashboard", pendencias_criticas,
                  [(v, r) for v, r in Alerta.Tipo.choices], "Abertura"),
    ]


def por_chave(chave: str) -> Relatorio | None:
    return next((r for r in catalogo() if r.chave == chave), None)
