"""Avisadores: geram alertas por situação (pedido vencendo/atrasado, follow-up
vencido, tarefa perto do prazo/atrasada, divergência), direcionados ao
comprador responsável, com lembrete e escalonamento ao coordenador em dias
úteis. Cada alerta gera notificações (sino) e e-mail: imediato para o que é
crítico e resumo diário para o resto.

Um alerta tem uma `chave` que identifica a situação. Enquanto a situação
existir o alerta continua ativo (um só por chave); quando deixa de existir, o
alerta é resolvido automaticamente.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from pedidos.models import Criticidade, PedidoCompra, StatusAprovacao, StatusEntrega

from .models import Alerta, AlertaEvento, Configuracao, Divergencia, Notificacao, dias_uteis_entre

E = Alerta.Estado
T = Alerta.Tipo
C = Alerta.Cor
ATIVOS = [E.ABERTO, E.CIENTE, E.ESCALADO]


@dataclass
class Condicao:
    tipo: str
    chave: str
    titulo: str
    cor: str
    responsavel_id: int | None
    mensagem: str = ""
    critico: bool = False
    pedido_id: int | None = None
    tarefa_id: int | None = None
    fornecedor_id: int | None = None
    contrato_id: int | None = None
    extras: dict = field(default_factory=dict)


def coordenadores():
    from contas.models import Usuario

    return Usuario.objects.filter(is_active=True, perfil__codigo="coordenador")


def _fmt(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "sem data"


# ---------------- condições ----------------
def condicoes_pedido(p: PedidoCompra, cfg: Configuracao, hoje: date) -> list[Condicao]:
    if p.encerrado or p.status_aprovacao != StatusAprovacao.APROVADO and not p.proximo_followup:
        return []
    out: list[Condicao] = []
    nivel = p.criticidade_vigente
    critico = nivel == Criticidade.CRITICA
    forn = str(p.fornecedor) if p.fornecedor_id else "fornecedor não informado"
    prev = p.previsao_vigente
    if p.status_aprovacao == StatusAprovacao.APROVADO and prev:
        if prev < hoje:
            dias = dias_uteis_entre(prev, hoje)
            out.append(Condicao(
                T.PEDIDO_ATRASADO, f"{T.PEDIDO_ATRASADO}:{p.pk}", f"Pedido {p.numero} extrapolou o prazo",
                C.VERMELHO, p.comprador_id, critico=True, pedido_id=p.pk,
                mensagem=f"{forn}. Previsão {_fmt(prev)}, {dias} dia(s) útil(eis) de atraso.",
            ))
        elif dias_uteis_entre(hoje, prev) <= cfg.dias_aviso_vencimento:
            out.append(Condicao(
                T.PEDIDO_VENCENDO, f"{T.PEDIDO_VENCENDO}:{p.pk}", f"Pedido {p.numero} vence em {_fmt(prev)}",
                C.AMARELO, p.comprador_id, critico=critico, pedido_id=p.pk,
                mensagem=f"{forn}. Confirme a entrega com o fornecedor.",
            ))
    if p.proximo_followup and p.proximo_followup < hoje:
        out.append(Condicao(
            T.FOLLOWUP_VENCIDO, f"{T.FOLLOWUP_VENCIDO}:{p.pk}", f"Follow-up do pedido {p.numero} vencido",
            C.LARANJA, p.comprador_id, critico=critico, pedido_id=p.pk,
            mensagem=f"{forn}. Acompanhamento previsto para {_fmt(p.proximo_followup)}.",
        ))
    return out


def condicoes_divergencia(d: Divergencia) -> list[Condicao]:
    if d.status != Divergencia.Status.ABERTA:
        return []
    sem_nf = d.tipo == Divergencia.Tipo.RECEBIDO_SEM_NF
    tipo = T.RECEBIDO_SEM_NF if sem_nf else T.DIVERGENCIA
    detalhe = f" Esperado: {d.esperado}. Encontrado: {d.encontrado}." if d.esperado or d.encontrado else ""
    return [Condicao(
        tipo, f"{tipo}:{d.pk}", f"Pedido {d.pedido.numero}: {d.get_tipo_display().lower()}",
        C.LARANJA if sem_nf else C.VERMELHO, d.responsavel_id or d.pedido.comprador_id, pedido_id=d.pedido_id,
        mensagem=f"Justifique ou corrija no Sankhya.{detalhe}", extras={"divergencia": d.pk},
    )]


def condicoes_tarefa(t, hoje: date) -> list[Condicao]:
    if not t.aberta:
        return []
    critico = t.prioridade == t.Prioridade.URGENTE or t.criticidade == Criticidade.CRITICA
    if t.prazo < hoje:
        return [Condicao(
            T.TAREFA_ATRASADA, f"{T.TAREFA_ATRASADA}:{t.pk}", f"Tarefa atrasada: {t.titulo}",
            C.VERMELHO, t.responsavel_id, critico=True, tarefa_id=t.pk, pedido_id=t.pedido_id,
            mensagem=f"Prazo era {_fmt(t.prazo)}.",
        )]
    if dias_uteis_entre(hoje, t.prazo) <= 1:
        return [Condicao(
            T.TAREFA_VENCENDO, f"{T.TAREFA_VENCENDO}:{t.pk}", f"Tarefa vence em {_fmt(t.prazo)}: {t.titulo}",
            C.AMARELO, t.responsavel_id, critico=critico, tarefa_id=t.pk, pedido_id=t.pedido_id,
        )]
    return []


def condicoes_documento(doc, hoje: date) -> list[Condicao]:
    """Documento aprovado e vigente perto do vencimento ou vencido."""
    if not doc.vigente or doc.status != "APROVADO" or not doc.validade:
        return []
    f = doc.fornecedor
    if doc.validade < hoje:
        tipo, cor, titulo = T.DOCUMENTO_VENCIDO, C.VERMELHO, f"{doc.tipo} vencido: {f}"
    elif (doc.validade - hoje).days <= doc.tipo.dias_aviso:
        tipo, cor, titulo = T.DOCUMENTO_VENCENDO, C.AMARELO, f"{doc.tipo} vence em {_fmt(doc.validade)}: {f}"
    else:
        return []
    return [Condicao(
        tipo, f"{tipo}:{doc.pk}", titulo, cor, f.responsavel_id, fornecedor_id=f.pk,
        critico=tipo == T.DOCUMENTO_VENCIDO and doc.tipo.obrigatorio,
        mensagem=f"Validade {_fmt(doc.validade)}. Peça o documento atualizado ao fornecedor.",
    )]


def documentos_para_avisar():
    from fornecedores.models import DocumentoFornecedor

    return DocumentoFornecedor.objects.select_related("fornecedor", "tipo").filter(
        vigente=True, status="APROVADO", validade__isnull=False, fornecedor__ativo=True,
    ).exclude(fornecedor__situacao__in=["REPROVADO", "BLOQUEADO"])


def resolver_alertas_do_fornecedor(fornecedor, hoje: date | None = None):
    hoje = hoje or timezone.localdate()
    conds = []
    for d in documentos_para_avisar().filter(fornecedor=fornecedor):
        conds += condicoes_documento(d, hoje)
    return _aplicar(conds, Q(fornecedor=fornecedor, tipo__in=[T.DOCUMENTO_VENCENDO, T.DOCUMENTO_VENCIDO]))


TIPOS_CONTRATO = [T.CONTRATO_VENCENDO, T.CONTRATO_VENCIDO, T.REAJUSTE_PROXIMO, T.DEVOLUCAO_ATRASADA]


def condicoes_contrato(c, hoje: date) -> list[Condicao]:
    """Contrato ativo perto do fim ou vencido, reajuste próximo e itens locados
    com devolução atrasada. Contrato com renovação automática não avisa o fim,
    só o reajuste."""
    if c.status != "ATIVO":
        return []
    out: list[Condicao] = []
    base = dict(responsavel_id=c.responsavel_id, contrato_id=c.pk, fornecedor_id=c.fornecedor_id)
    nome = f"{c.numero + ' · ' if c.numero else ''}{c.objeto}"
    if c.fim and not c.renovacao_automatica:
        if c.fim < hoje:
            out.append(Condicao(T.CONTRATO_VENCIDO, f"{T.CONTRATO_VENCIDO}:{c.pk}", f"Contrato vencido: {nome}",
                                C.VERMELHO, critico=True, **base,
                                mensagem=f"Fim em {_fmt(c.fim)}. Renove, encerre ou registre a devolução."))
        elif (c.fim - hoje).days <= c.dias_aviso:
            out.append(Condicao(T.CONTRATO_VENCENDO, f"{T.CONTRATO_VENCENDO}:{c.pk}",
                                f"Contrato vence em {_fmt(c.fim)}: {nome}", C.AMARELO, **base,
                                mensagem="Decida entre renovar, renegociar ou encerrar."))
    if c.data_reajuste and (c.data_reajuste - hoje).days <= c.dias_aviso:
        out.append(Condicao(T.REAJUSTE_PROXIMO, f"{T.REAJUSTE_PROXIMO}:{c.pk}",
                            f"Reajuste {'vencido' if c.data_reajuste < hoje else 'em ' + _fmt(c.data_reajuste)}: {nome}",
                            C.LARANJA if c.data_reajuste < hoje else C.AMARELO, **base,
                            mensagem=f"Índice: {c.indice_reajuste or 'não informado'}. Registre o reajuste negociado."))
    for i in c.itens.all():
        if i.devolucao is None and i.devolucao_prevista and i.devolucao_prevista < hoje:
            obra = f" na obra {i.projeto}" if i.projeto_id else ""
            out.append(Condicao(T.DEVOLUCAO_ATRASADA, f"{T.DEVOLUCAO_ATRASADA}:{i.pk}",
                                f"Devolução atrasada: {i.descricao}{obra}", C.VERMELHO, critico=True, **base,
                                mensagem=f"Devolução prevista em {_fmt(i.devolucao_prevista)}. "
                                         f"Cada dia a mais gera custo de locação."))
    return out


def contratos_para_avisar():
    from contratos.models import Contrato

    return Contrato.objects.filter(status="ATIVO").select_related("fornecedor").prefetch_related("itens__projeto")


def resolver_alertas_do_contrato(contrato, hoje: date | None = None):
    hoje = hoje or timezone.localdate()
    c = contratos_para_avisar().filter(pk=contrato.pk).first()
    conds = condicoes_contrato(c, hoje) if c else []
    return _aplicar(conds, Q(contrato=contrato, tipo__in=TIPOS_CONTRATO))


# ---------------- notificações ----------------
def notificar(usuario_id, titulo, texto="", link="", cor="", imediata=False, alerta=None):
    if not usuario_id:
        return None
    return Notificacao.objects.create(
        usuario_id=usuario_id, titulo=titulo[:200], texto=texto, link=link[:200], cor=cor, imediata=imediata,
        alerta=alerta,
    )


def _notificar_coordenadores(titulo, texto, link, cor, alerta=None, exceto=None):
    for c in coordenadores().exclude(pk=exceto):
        notificar(c.pk, titulo, texto, link, cor, imediata=True, alerta=alerta)


# ---------------- sincronização de alertas ----------------
def _aplicar(condicoes: list[Condicao], escopo: Q) -> dict:
    """Cria os alertas novos e resolve os ativos do `escopo` que não estão mais em `condicoes`."""
    agora = timezone.now()
    criados = resolvidos = 0
    chaves = {c.chave for c in condicoes}
    ativos = {a.chave: a for a in Alerta.objects.filter(escopo, estado__in=ATIVOS)}
    for c in condicoes:
        a = ativos.get(c.chave)
        if a:
            mudou = []
            for campo in ("titulo", "mensagem", "cor", "critico"):
                if getattr(a, campo) != getattr(c, campo):
                    setattr(a, campo, getattr(c, campo))
                    mudou.append(campo)
            if c.responsavel_id != a.responsavel_id:
                a.responsavel_id = c.responsavel_id
                mudou.append("responsavel")
                notificar(c.responsavel_id, c.titulo, c.mensagem, a.link, c.cor, imediata=c.critico, alerta=a)
            if mudou:
                a.save(update_fields=mudou)
            continue
        with transaction.atomic():
            a = Alerta.objects.create(
                tipo=c.tipo, chave=c.chave, titulo=c.titulo, mensagem=c.mensagem, cor=c.cor, critico=c.critico,
                responsavel_id=c.responsavel_id, pedido_id=c.pedido_id, tarefa_id=c.tarefa_id,
                fornecedor_id=c.fornecedor_id, contrato_id=c.contrato_id,
            )
            AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.DISPARO, texto=c.mensagem)
            if c.responsavel_id:
                notificar(c.responsavel_id, c.titulo, c.mensagem, a.link, c.cor, imediata=c.critico, alerta=a)
            else:  # sem comprador vinculado: vai direto ao coordenador
                _notificar_coordenadores(f"[Sem responsável] {c.titulo}", c.mensagem, a.link, c.cor, alerta=a)
        criados += 1
    for chave, a in ativos.items():
        if chave not in chaves:
            a.estado, a.resolvido_em = E.RESOLVIDO, agora
            a.save(update_fields=["estado", "resolvido_em"])
            AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.RESOLUCAO, texto="Situação normalizada.")
            resolvidos += 1
    return {"criados": criados, "resolvidos": resolvidos}


def resolver_alertas_do_pedido(p: PedidoCompra, cfg: Configuracao | None = None, hoje: date | None = None):
    """Reavalia na hora os alertas de um pedido (após follow-up, recebimento,
    sincronização), resolvendo o que deixou de valer."""
    cfg = cfg or Configuracao.atual()
    hoje = hoje or timezone.localdate()
    p = PedidoCompra.objects.select_related("fornecedor").get(pk=p.pk)
    conds = condicoes_pedido(p, cfg, hoje)
    for d in p.divergencias.select_related("pedido").filter(status=Divergencia.Status.ABERTA):
        conds += condicoes_divergencia(d)
    tipos = [T.PEDIDO_ATRASADO, T.PEDIDO_VENCENDO, T.FOLLOWUP_VENCIDO, T.DIVERGENCIA, T.RECEBIDO_SEM_NF]
    return _aplicar(conds, Q(pedido=p, tipo__in=tipos))


def resolver_alertas_da_tarefa(t, hoje: date | None = None):
    hoje = hoje or timezone.localdate()
    return _aplicar(condicoes_tarefa(t, hoje), Q(tarefa=t))


def gerar_alertas(hoje: date | None = None) -> dict:
    """Varredura completa (agendada): avalia todos os pedidos abertos, divergências e tarefas."""
    from tarefas.models import Tarefa

    cfg = Configuracao.atual()
    hoje = hoje or timezone.localdate()
    conds: list[Condicao] = []
    pedidos = (
        PedidoCompra.objects.select_related("fornecedor")
        .exclude(status_entrega=StatusEntrega.ENTREGUE)
        .exclude(status_aprovacao__in=[StatusAprovacao.CANCELADO, StatusAprovacao.REPROVADO])
    )
    for p in pedidos.iterator():
        conds += condicoes_pedido(p, cfg, hoje)
    for d in Divergencia.objects.select_related("pedido").filter(status=Divergencia.Status.ABERTA):
        conds += condicoes_divergencia(d)
    for t in Tarefa.objects.filter(status__in=Tarefa.ABERTAS):
        conds += condicoes_tarefa(t, hoje)
    for d in documentos_para_avisar():
        conds += condicoes_documento(d, hoje)
    for c in contratos_para_avisar():
        conds += condicoes_contrato(c, hoje)
    r = _aplicar(conds, Q())
    r.update(lembrar_e_escalonar(cfg, hoje))
    return r


def lembrar_e_escalonar(cfg: Configuracao | None = None, hoje: date | None = None) -> dict:
    """Sem tratamento: lembrete ao responsável após `dias_lembrete` dias úteis e
    escalonamento ao coordenador após `dias_escalonamento`. "Ciente" para os
    lembretes; adiar (com motivo) suspende ambos até a data informada."""
    cfg = cfg or Configuracao.atual()
    hoje = hoje or timezone.localdate()
    agora = timezone.now()
    lembretes = escalonados = 0
    qs = Alerta.objects.filter(estado__in=[E.ABERTO, E.CIENTE]).filter(Q(adiado_ate__isnull=True) | Q(adiado_ate__lt=hoje))
    for a in qs.select_related("responsavel"):
        criado = timezone.localdate(a.criado_em)
        if dias_uteis_entre(criado, hoje) >= cfg.dias_escalonamento:
            a.estado, a.escalado_em = E.ESCALADO, agora
            a.save(update_fields=["estado", "escalado_em"])
            resp = str(a.responsavel) if a.responsavel_id else "sem responsável"
            AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.ESCALONAMENTO,
                                        texto=f"Sem tratamento há {cfg.dias_escalonamento} dia(s) útil(eis).")
            _notificar_coordenadores(f"[Escalado] {a.titulo}", f"Responsável: {resp}. {a.mensagem}", a.link, a.cor,
                                     alerta=a, exceto=a.responsavel_id)
            escalonados += 1
            continue
        if a.estado == E.ABERTO and a.responsavel_id:
            ultimo = timezone.localdate(a.ultimo_lembrete_em or a.criado_em)
            if dias_uteis_entre(ultimo, hoje) >= cfg.dias_lembrete:
                a.ultimo_lembrete_em = agora
                a.save(update_fields=["ultimo_lembrete_em"])
                AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.LEMBRETE)
                notificar(a.responsavel_id, f"Lembrete: {a.titulo}", a.mensagem, a.link, a.cor, imediata=a.critico,
                          alerta=a)
                lembretes += 1
    return {"lembretes": lembretes, "escalonados": escalonados}


# ---------------- ações do usuário ----------------
def marcar_ciente(a: Alerta, usuario):
    if a.estado not in ATIVOS:
        raise ValueError("Este aviso já foi resolvido.")
    if a.estado == E.ABERTO:
        a.estado = E.CIENTE
    a.ciente_em = timezone.now()
    a.save(update_fields=["estado", "ciente_em"])
    AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.CIENTE, usuario=usuario)


def adiar(a: Alerta, usuario, ate: date, motivo: str):
    if a.estado not in ATIVOS:
        raise ValueError("Este aviso já foi resolvido.")
    if not motivo.strip():
        raise ValueError("Informe o motivo do adiamento.")
    if ate <= timezone.localdate():
        raise ValueError("A nova data precisa ser futura.")
    a.adiado_ate = ate
    a.save(update_fields=["adiado_ate"])
    AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.ADIAMENTO, usuario=usuario,
                                texto=f"Até {_fmt(ate)}: {motivo.strip()}")


def comentar(a: Alerta, usuario, texto: str):
    if not texto.strip():
        raise ValueError("Escreva o comentário.")
    AlertaEvento.objects.create(alerta=a, tipo=AlertaEvento.Tipo.COMENTARIO, usuario=usuario, texto=texto.strip())
    if a.responsavel_id and a.responsavel_id != usuario.pk:
        notificar(a.responsavel_id, f"Comentário em: {a.titulo}", texto.strip(), a.link, a.cor, imediata=True, alerta=a)


# ---------------- e-mail ----------------
def _url(link: str) -> str:
    return settings.FRONTEND_URL.rstrip("/") + link if link else settings.FRONTEND_URL


def enviar_emails_imediatos() -> int:
    enviados = 0
    pendentes = Notificacao.objects.filter(imediata=True, email_enviado_em__isnull=True).select_related("usuario")
    for n in pendentes[:200]:
        if n.usuario.email and n.usuario.is_active:
            send_mail(f"[Compras] {n.titulo}", f"{n.texto}\n\nAbrir: {_url(n.link)}", None, [n.usuario.email],
                      fail_silently=False)
            enviados += 1
        Notificacao.objects.filter(pk=n.pk).update(email_enviado_em=timezone.now())
    return enviados


def enviar_resumo_diario() -> int:
    """Um e-mail por pessoa com as notificações não imediatas ainda não enviadas
    e a lista de avisos ativos sob sua responsabilidade."""
    from contas.models import Usuario

    enviados = 0
    agora = timezone.now()
    for u in Usuario.objects.filter(is_active=True).exclude(email=""):
        notifs = list(Notificacao.objects.filter(usuario=u, imediata=False, email_enviado_em__isnull=True))
        avisos = list(Alerta.objects.filter(responsavel=u, estado__in=ATIVOS).order_by("-critico", "criado_em")[:50])
        if not notifs and not avisos:
            continue
        linhas = ["Bom dia! Resumo do acompanhamento de compras.", ""]
        if avisos:
            linhas.append(f"Avisos em aberto sob sua responsabilidade ({len(avisos)}):")
            linhas += [f"- {a.titulo} ({a.get_estado_display()}) {_url(a.link)}" for a in avisos]
            linhas.append("")
        if notifs:
            linhas.append("Novidades desde o último resumo:")
            linhas += [f"- {n.titulo}" for n in notifs]
        send_mail("[Compras] Resumo diário", "\n".join(linhas), None, [u.email], fail_silently=False)
        Notificacao.objects.filter(pk__in=[n.pk for n in notifs]).update(email_enviado_em=agora)
        enviados += 1
    return enviados
