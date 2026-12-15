"""Fluxo das tarefas direcionadas: criação (inclusive em lote), ciência,
andamento, conclusão com evidência de follow-up, aprovação do coordenador e
troca de responsável com motivo."""

from __future__ import annotations

from datetime import timedelta

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from acompanhamento import alertas
from acompanhamento.models import Followup
from core import contexto

from .models import Tarefa, TarefaAtribuicao, TarefaComentario

S = Tarefa.Status


def _link(t):
    return f"/tarefas?abrir={t.pk}"


def _garantir_responsavel(t: Tarefa, usuario):
    if t.responsavel_id != usuario.pk and not usuario.tem_permissao("tarefas.atribuir"):
        raise PermissionDenied("Somente o responsável pode atualizar esta tarefa.")


def _garantir_aberta(t: Tarefa):
    if not t.aberta:
        raise ValidationError("Esta tarefa já foi encerrada.")


def criar(solicitante, responsaveis, **dados) -> list[Tarefa]:
    """Cria uma tarefa por responsável (direcionamento em lote)."""
    if not responsaveis:
        raise ValidationError({"responsaveis": "Escolha ao menos um responsável."})
    outros = [r for r in responsaveis if r.pk != solicitante.pk]
    if outros and not solicitante.tem_permissao("tarefas.atribuir"):
        raise PermissionDenied("Você só pode criar tarefas para você mesmo.")
    if any(not r.is_active for r in responsaveis):
        raise ValidationError({"responsaveis": "Há responsável inativo na seleção."})
    if dados.get("prazo") and dados["prazo"] < timezone.localdate():
        raise ValidationError({"prazo": "O prazo não pode estar no passado."})
    criadas = []
    with transaction.atomic():
        for r in responsaveis:
            t = Tarefa(responsavel=r, solicitante=solicitante, atribuida_em=timezone.now(), **dados)
            t.full_clean(exclude=["followup_evidencia"])
            t.save()
            TarefaAtribuicao.objects.create(tarefa=t, responsavel_anterior=None, responsavel_novo=r,
                                            usuario=solicitante, motivo="Criação")
            if r.pk != solicitante.pk:
                alertas.notificar(r.pk, f"Nova tarefa: {t.titulo}", f"Prazo {t.prazo:%d/%m/%Y}. Solicitada por {solicitante}.",
                                  _link(t), "AZUL", imediata=True)
            criadas.append(t)
    for t in criadas:
        alertas.resolver_alertas_da_tarefa(t)
    return criadas


def ciente(t: Tarefa, usuario):
    if t.responsavel_id != usuario.pk:
        raise PermissionDenied("Somente o responsável pode dar ciência.")
    if not t.ciente_em:
        t.ciente_em = timezone.now()
        t.save()
    return t


def mudar_status(t: Tarefa, usuario, status: str, observacao=""):
    _garantir_responsavel(t, usuario)
    _garantir_aberta(t)
    if status not in (S.NAO_INICIADA, S.EM_ANDAMENTO, S.AGUARDANDO_TERCEIROS):
        raise ValidationError({"status": "Use concluir, aprovar ou cancelar para encerrar a tarefa."})
    if t.status == S.AGUARDANDO_APROVACAO:
        raise ValidationError("A conclusão aguarda aprovação: aprove ou devolva a tarefa.")
    agora = timezone.now()
    with contexto.motivo(observacao):
        t.status = status
        t.ciente_em = t.ciente_em or (agora if t.responsavel_id == usuario.pk else None)
        if status == S.EM_ANDAMENTO and not t.iniciada_em:
            t.iniciada_em = agora
        t.save()
    if observacao.strip():
        TarefaComentario.objects.create(tarefa=t, usuario=usuario, texto=observacao.strip())
    return t


CAMPOS_EDITAVEIS = ("titulo", "descricao", "prazo", "prioridade", "categoria", "observacoes")
CAMPOS_EDITAVEIS_ENCERRADA = ("observacoes", "justificativa_conclusao")


def editar(t: Tarefa, usuario, dados: dict):
    """Ajuste manual de uma tarefa (quadro de tarefas internas). Quem criou a
    tarefa, ou quem distribui tarefas, pode corrigir título, prazo etc. enquanto
    ela está aberta; depois de encerrada, só o resultado e as observações."""
    if t.solicitante_id != usuario.pk and not usuario.tem_permissao("tarefas.atribuir"):
        raise PermissionDenied("Somente quem criou a tarefa pode editá-la.")
    permitidos = CAMPOS_EDITAVEIS + ("justificativa_conclusao",) if t.aberta else CAMPOS_EDITAVEIS_ENCERRADA
    invalidos = sorted(set(dados) - set(permitidos))
    if invalidos:
        raise ValidationError({invalidos[0]: "Este campo não pode ser alterado agora."})
    novo_prazo = dados.get("prazo")
    if novo_prazo and novo_prazo != t.prazo and novo_prazo < timezone.localdate():
        raise ValidationError({"prazo": "O prazo não pode estar no passado."})
    for k, v in dados.items():
        setattr(t, k, v.strip() if isinstance(v, str) else v)
    t.full_clean(exclude=["followup_evidencia"])
    t.save()
    return t


def evidencia_followup(t: Tarefa):
    if not t.pedido_id:
        return None
    return (
        Followup.objects.filter(pedido_id=t.pedido_id, usuario_id=t.responsavel_id, registrado_em__gte=t.atribuida_em)
        .order_by("-registrado_em").first()
    )


def concluir(t: Tarefa, usuario, justificativa=""):
    _garantir_responsavel(t, usuario)
    _garantir_aberta(t)
    if t.status == S.AGUARDANDO_APROVACAO:
        raise ValidationError("A conclusão já foi enviada e aguarda aprovação do coordenador.")
    evidencia = None
    if t.exige_followup:
        evidencia = evidencia_followup(t)
        if evidencia is None:
            raise ValidationError(
                "Esta tarefa exige um follow-up registrado no pedido depois da atribuição. Registre o follow-up primeiro."
            )
    agora = timezone.now()
    precisa_aprovar = t.exige_aprovacao and not usuario.tem_permissao("tarefas.aprovar")
    with transaction.atomic(), contexto.motivo(justificativa):
        t.status = S.AGUARDANDO_APROVACAO if precisa_aprovar else S.CONCLUIDA
        t.concluida_em = agora  # mede o prazo pela entrega do responsável
        t.iniciada_em = t.iniciada_em or agora
        t.ciente_em = t.ciente_em or agora
        t.followup_evidencia = evidencia
        t.justificativa_conclusao = justificativa.strip()
        t.save()
    if precisa_aprovar:
        alertas.notificar(t.solicitante_id, f"Tarefa para aprovar: {t.titulo}", f"Concluída por {usuario}.",
                          _link(t), "AZUL", imediata=True)
    alertas.resolver_alertas_da_tarefa(t)
    return t


def aprovar(t: Tarefa, usuario):
    if t.status != S.AGUARDANDO_APROVACAO:
        raise ValidationError("A tarefa não está aguardando aprovação.")
    t.status = S.CONCLUIDA
    t.save()
    alertas.notificar(t.responsavel_id, f"Tarefa aprovada: {t.titulo}", "", _link(t), "AZUL")
    return t


def devolver(t: Tarefa, usuario, motivo: str):
    if t.status != S.AGUARDANDO_APROVACAO:
        raise ValidationError("A tarefa não está aguardando aprovação.")
    if not motivo.strip():
        raise ValidationError({"motivo": "Explique o que falta para aprovar."})
    with contexto.motivo(motivo):
        t.status, t.concluida_em = S.EM_ANDAMENTO, None
        t.save()
    TarefaComentario.objects.create(tarefa=t, usuario=usuario, texto=f"Devolvida: {motivo.strip()}")
    alertas.notificar(t.responsavel_id, f"Tarefa devolvida: {t.titulo}", motivo.strip(), _link(t), "LARANJA",
                      imediata=True)
    alertas.resolver_alertas_da_tarefa(t)
    return t


def cancelar(t: Tarefa, usuario, motivo: str):
    _garantir_aberta(t)
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo do cancelamento."})
    with contexto.motivo(motivo):
        t.status = S.CANCELADA
        t.save()
    alertas.resolver_alertas_da_tarefa(t)
    return t


def reatribuir(t: Tarefa, usuario, novo, motivo: str):
    _garantir_aberta(t)
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo da troca de responsável."})
    if not novo.is_active:
        raise ValidationError({"responsavel": "Responsável inativo."})
    if novo.pk == t.responsavel_id:
        raise ValidationError({"responsavel": "Esta pessoa já é a responsável."})
    anterior = t.responsavel_id
    with transaction.atomic(), contexto.motivo(motivo):
        t.responsavel = novo
        t.atribuida_em = timezone.now()
        t.ciente_em = t.iniciada_em = None
        if t.status != S.NAO_INICIADA:
            t.status = S.NAO_INICIADA
        t.save()
        TarefaAtribuicao.objects.create(tarefa=t, responsavel_anterior_id=anterior, responsavel_novo=novo,
                                        usuario=usuario, motivo=motivo.strip())
    alertas.notificar(novo.pk, f"Tarefa atribuída a você: {t.titulo}", f"Motivo: {motivo.strip()}", _link(t), "AZUL",
                      imediata=True)
    alertas.resolver_alertas_da_tarefa(t)
    return t


def comentar(t: Tarefa, usuario, texto: str):
    if not texto.strip():
        raise ValidationError({"texto": "Escreva o comentário."})
    c = TarefaComentario.objects.create(tarefa=t, usuario=usuario, texto=texto.strip())
    for destino in {t.responsavel_id, t.solicitante_id} - {usuario.pk}:
        alertas.notificar(destino, f"Comentário em: {t.titulo}", texto.strip(), _link(t), "AZUL")
    return c


# ---------------- tarefas recorrentes ----------------
def gerar_recorrentes(hoje=None) -> int:
    """Gera, uma vez por dia, as tarefas das recorrências que vencem hoje.
    Só em dia útil: recorrência que cairia em feriado/fim de semana é gerada no
    próximo dia útil. Idempotente (usa `ultima_geracao`)."""
    from acompanhamento.models import Feriado, eh_dia_util, somar_dias_uteis

    from .models import TarefaRecorrente

    hoje = hoje or timezone.localdate()
    feriados = set(Feriado.objects.values_list("data", flat=True))
    if not eh_dia_util(hoje, feriados):
        return 0
    geradas = 0
    for r in TarefaRecorrente.objects.filter(ativo=True).select_related("responsavel", "solicitante"):
        if r.ultima_geracao and r.ultima_geracao >= hoje:
            continue
        # dias desde a última verificação (no máximo 31) que deveriam ter gerado
        inicio = r.ultima_geracao + timedelta(days=1) if r.ultima_geracao else hoje
        inicio = max(inicio, hoje - timedelta(days=31))
        d, devida = inicio, False
        while d <= hoje:
            if r.vence_em(d):
                devida = True
            d += timedelta(days=1)
        with transaction.atomic():
            TarefaRecorrente.objects.filter(pk=r.pk).update(ultima_geracao=hoje)
            if not devida or not r.responsavel.is_active:
                continue
            prazo = somar_dias_uteis(hoje, r.prazo_dias) if r.prazo_dias else hoje
            with contexto.contexto_sistema("Tarefas recorrentes"):
                t = Tarefa.objects.create(
                    titulo=r.titulo, descricao=r.descricao, responsavel=r.responsavel, solicitante=r.solicitante,
                    prazo=prazo, prioridade=r.prioridade, categoria=r.categoria, exige_aprovacao=r.exige_aprovacao,
                    recorrencia=r, atribuida_em=timezone.now(),
                )
                TarefaAtribuicao.objects.create(tarefa=t, responsavel_anterior=None, responsavel_novo=r.responsavel,
                                                usuario=r.solicitante, motivo="Tarefa recorrente")
            alertas.notificar(r.responsavel_id, f"Tarefa recorrente: {t.titulo}", f"Prazo {prazo:%d/%m/%Y}.",
                              _link(t), "AZUL")
            geradas += 1
    return geradas
