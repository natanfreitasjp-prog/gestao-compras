"""Regras da Vendor List: checklist de documentos, homologação, contatos,
avaliação e captação."""

from __future__ import annotations

import os
from datetime import date

from dateutil.relativedelta import relativedelta
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Avg, F
from django.utils import timezone

from acompanhamento import alertas
from cadastros.models import Fornecedor, SituacaoFornecedor as S
from core import contexto
from core.models import OrigemDado

from .models import AvaliacaoFornecedor, ContatoFornecedor, DocumentoFornecedor, MetaCaptacao, Oportunidade, TipoDocumento

EXTENSOES = {".pdf", ".jpg", ".jpeg", ".png", ".doc", ".docx", ".xls", ".xlsx", ".zip"}
TAMANHO_MAXIMO = 20 * 1024 * 1024  # 20 MB


def so_digitos(v: str) -> str:
    return "".join(c for c in (v or "") if c.isdigit())


def _link(f):
    return f"/fornecedores/{f.pk}"


# ---------------- checklist ----------------
def checklist(f: Fornecedor) -> list[dict]:
    """Um item por documento exigido (pelas categorias do fornecedor), com o envio vigente."""
    vigentes = {d.tipo_id: d for d in f.documentos.filter(vigente=True).select_related("tipo")}
    itens = []
    for t in TipoDocumento.exigidos_para(f):
        d = vigentes.get(t.pk)
        itens.append({"tipo": t, "documento": d, "situacao": d.situacao if d else "PENDENTE"})
    return itens


def percentual(f: Fornecedor, itens: list[dict] | None = None) -> dict:
    itens = itens if itens is not None else checklist(f)
    obrig = [i for i in itens if i["tipo"].obrigatorio]
    ok = [i for i in obrig if i["situacao"] in ("APROVADO", "VENCENDO")]
    pendentes = [i["tipo"].nome for i in obrig if i["situacao"] not in ("APROVADO", "VENCENDO")]
    return {
        "exigidos": len(obrig), "aprovados": len(ok),
        "pct": round(100 * len(ok) / len(obrig)) if obrig else 100, "pendentes": pendentes,
    }


# ---------------- documentos ----------------
def enviar_documento(f: Fornecedor, tipo: TipoDocumento, arquivo, usuario, numero="", emissao: date | None = None,
                     validade: date | None = None) -> DocumentoFornecedor:
    ext = os.path.splitext(arquivo.name)[1].lower()
    if ext not in EXTENSOES:
        raise ValidationError({"arquivo": f"Formato não aceito ({ext or 'sem extensão'}). Use PDF, imagem, Word, Excel ou ZIP."})
    if arquivo.size > TAMANHO_MAXIMO:
        raise ValidationError({"arquivo": "Arquivo maior que 20 MB."})
    if tipo.exige_validade and not validade:
        raise ValidationError({"validade": "Este documento exige a data de validade."})
    if validade and emissao and validade < emissao:
        raise ValidationError({"validade": "A validade não pode ser anterior à emissão."})
    if not tipo.ativo:
        raise ValidationError({"tipo": "Tipo de documento inativo."})
    with transaction.atomic():
        for antigo in f.documentos.filter(tipo=tipo, vigente=True):
            with contexto.motivo("Substituído por novo envio"):
                antigo.vigente = False
                antigo.save()
        d = DocumentoFornecedor(fornecedor=f, tipo=tipo, nome_arquivo=os.path.basename(arquivo.name)[:200],
                                numero=numero, emissao=emissao, validade=validade)
        d.arquivo.save(os.path.basename(arquivo.name), arquivo, save=False)
        d.save()
    for c in alertas.coordenadores().exclude(pk=usuario.pk):
        alertas.notificar(c.pk, f"Documento para analisar: {tipo}", f"{f} · enviado por {usuario}", _link(f), "AZUL")
    alertas.resolver_alertas_do_fornecedor(f)
    return d


def aprovar_documento(d: DocumentoFornecedor, usuario):
    if not d.vigente or d.status != DocumentoFornecedor.Status.RECEBIDO:
        raise ValidationError("Só é possível analisar o envio vigente que aguarda análise.")
    if d.vencido:
        raise ValidationError("Documento já vencido: peça a versão atualizada.")
    d.status, d.analisado_por, d.analisado_em = DocumentoFornecedor.Status.APROVADO, usuario, timezone.now()
    d.save()
    alertas.resolver_alertas_do_fornecedor(d.fornecedor)
    return d


def reprovar_documento(d: DocumentoFornecedor, usuario, motivo: str):
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo da reprovação."})
    if not d.vigente or d.status != DocumentoFornecedor.Status.RECEBIDO:
        raise ValidationError("Só é possível analisar o envio vigente que aguarda análise.")
    with contexto.motivo(motivo):
        d.status, d.analisado_por, d.analisado_em = DocumentoFornecedor.Status.REPROVADO, usuario, timezone.now()
        d.motivo_reprovacao = motivo.strip()
        d.save()
    alertas.notificar(d.fornecedor.responsavel_id, f"Documento reprovado: {d.tipo}", f"{d.fornecedor}: {motivo.strip()}",
                      _link(d.fornecedor), "LARANJA", imediata=True)
    return d


# ---------------- homologação ----------------
def _mudar_situacao(f: Fornecedor, situacao, motivo, **campos):
    with transaction.atomic(), contexto.motivo(motivo):
        f.situacao = situacao
        for k, v in campos.items():
            setattr(f, k, v)
        f.save()


def enviar_para_analise(f: Fornecedor, usuario):
    if f.situacao not in (S.EM_CADASTRO, S.REPROVADO):
        raise ValidationError("Só fornecedores em cadastro ou reprovados vão para análise.")
    faltando = [i["tipo"].nome for i in checklist(f) if i["tipo"].obrigatorio and i["situacao"] in ("PENDENTE", "REPROVADO", "VENCIDO")]
    if faltando:
        raise ValidationError(f"Envie antes os documentos obrigatórios: {', '.join(faltando)}.")
    _mudar_situacao(f, S.EM_ANALISE, "Enviado para análise")
    for c in alertas.coordenadores():
        alertas.notificar(c.pk, f"Fornecedor para homologar: {f}", f"Enviado por {usuario}", _link(f), "AZUL")
    return f


def homologar(f: Fornecedor, usuario, meses: int = 12, restricao: str = ""):
    if f.situacao == S.BLOQUEADO:
        raise ValidationError("Fornecedor bloqueado: desbloqueie antes de homologar.")
    if not 1 <= int(meses) <= 36:
        raise ValidationError({"meses": "Validade entre 1 e 36 meses."})
    p = percentual(f)
    if p["pct"] < 100 and not restricao.strip():
        raise ValidationError(
            f"Documentos obrigatórios pendentes ({', '.join(p['pendentes'])}). Aprove-os ou homologue com restrição, informando o motivo."
        )
    hoje = timezone.localdate()
    situacao = S.HOMOLOGADO_RESTRICAO if restricao.strip() else S.HOMOLOGADO
    _mudar_situacao(f, situacao, restricao.strip() or "Homologado", homologado_em=hoje,
                    homologacao_validade=hoje + relativedelta(months=int(meses)), restricao=restricao.strip())
    op = getattr(f, "oportunidade", None)
    if op and op.etapa != Oportunidade.Etapa.CADASTRADO:
        with contexto.motivo("Fornecedor homologado"):
            op.etapa, op.cadastrado_em = Oportunidade.Etapa.CADASTRADO, hoje
            op.save()
    alertas.notificar(f.responsavel_id, f"Fornecedor homologado: {f}", restricao.strip(), _link(f), "AZUL")
    return f


def reprovar(f: Fornecedor, usuario, motivo: str):
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo."})
    _mudar_situacao(f, S.REPROVADO, motivo.strip())
    alertas.notificar(f.responsavel_id, f"Fornecedor reprovado: {f}", motivo.strip(), _link(f), "LARANJA", imediata=True)
    return f


def bloquear(f: Fornecedor, usuario, motivo: str):
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo do bloqueio."})
    _mudar_situacao(f, S.BLOQUEADO, motivo.strip())
    alertas.resolver_alertas_do_fornecedor(f)
    return f


def desbloquear(f: Fornecedor, usuario, motivo: str):
    if f.situacao != S.BLOQUEADO:
        raise ValidationError("O fornecedor não está bloqueado.")
    if not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo do desbloqueio."})
    _mudar_situacao(f, S.EM_CADASTRO, motivo.strip(), homologado_em=None, homologacao_validade=None)
    return f


# ---------------- contatos e avaliação ----------------
def registrar_contato(f: Fornecedor, usuario, canal, assunto, descricao=""):
    if not assunto.strip():
        raise ValidationError({"assunto": "Informe o assunto."})
    return ContatoFornecedor.objects.create(fornecedor=f, usuario=usuario, canal=canal, assunto=assunto.strip(),
                                            descricao=descricao.strip())


def avaliar(f: Fornecedor, usuario, *, nota_prazo, nota_qualidade, nota_atendimento, nota_preco, pedido=None,
            comentario=""):
    notas = [nota_prazo, nota_qualidade, nota_atendimento, nota_preco]
    if any(not 1 <= int(n) <= 5 for n in notas):
        raise ValidationError("As notas vão de 1 a 5.")
    if pedido is not None and pedido.fornecedor_id != f.pk:
        raise ValidationError({"pedido": "O pedido não é deste fornecedor."})
    if pedido is not None and AvaliacaoFornecedor.objects.filter(pedido=pedido, usuario=usuario).exists():
        raise ValidationError({"pedido": "Você já avaliou este pedido."})
    a = AvaliacaoFornecedor.objects.create(
        fornecedor=f, usuario=usuario, pedido=pedido, nota_prazo=nota_prazo, nota_qualidade=nota_qualidade,
        nota_atendimento=nota_atendimento, nota_preco=nota_preco, comentario=comentario.strip(),
    )
    media = f.avaliacoes.aggregate(
        m=Avg((F("nota_prazo") + F("nota_qualidade") + F("nota_atendimento") + F("nota_preco")) / 4.0)
    )["m"]
    Fornecedor.objects.filter(pk=f.pk).update(nota_avaliacao=round(media, 2) if media is not None else None)
    return a


# ---------------- captação ----------------
def duplicidade(cnpj: str, excluir_oportunidade=None) -> str | None:
    d = so_digitos(cnpj)
    if not d:
        return None
    for forn in Fornecedor.objects.exclude(cnpj="").only("cnpj", "razao_social", "nome_fantasia"):
        if so_digitos(forn.cnpj) == d:
            return f"Já existe na Vendor List: {forn}."
    abertas = Oportunidade.objects.exclude(etapa=Oportunidade.Etapa.DESCARTADO)
    if excluir_oportunidade is not None:
        abertas = abertas.exclude(pk=excluir_oportunidade.pk)
    for o in abertas.exclude(cnpj="").only("cnpj", "nome", "responsavel"):
        if so_digitos(o.cnpj) == d:
            return f"Já está em captação: {o.nome} (responsável {o.responsavel})."
    return None


def criar_oportunidade(usuario, responsavel=None, **dados) -> Oportunidade:
    responsavel = responsavel or usuario
    if responsavel.pk != usuario.pk and not usuario.tem_permissao("captacao.atribuir"):
        raise PermissionDenied("Você só pode registrar oportunidades para você mesmo.")
    aviso = duplicidade(dados.get("cnpj", ""))
    if aviso:
        raise ValidationError({"cnpj": aviso})
    o = Oportunidade(responsavel=responsavel, **dados)
    o.full_clean(exclude=["fornecedor"])
    o.save()
    return o


def mover(o: Oportunidade, usuario, etapa: str, motivo: str = ""):
    E = Oportunidade.Etapa
    if etapa not in E.values:
        raise ValidationError({"etapa": "Etapa inválida."})
    if o.etapa in (E.CADASTRADO, E.DESCARTADO) and not usuario.tem_permissao("captacao.atribuir"):
        raise ValidationError("Oportunidade encerrada: só o coordenador reabre.")
    if etapa == E.DESCARTADO and not motivo.strip():
        raise ValidationError({"motivo": "Informe o motivo do descarte."})
    if etapa == E.CADASTRADO and not (o.fornecedor_id and o.fornecedor.homologado):
        raise ValidationError("Só conta como cadastrado quando o fornecedor estiver homologado na Vendor List.")
    if etapa in (E.DOCUMENTACAO, E.HOMOLOGACAO) and not o.fornecedor_id:
        raise ValidationError("Crie a ficha na Vendor List antes (botão Levar para a Vendor List).")
    with contexto.motivo(motivo.strip()):
        o.etapa = etapa
        if etapa == E.DESCARTADO:
            o.motivo_descarte = motivo.strip()
        o.cadastrado_em = timezone.localdate() if etapa == E.CADASTRADO else None
        o.save()
    return o


def levar_para_vendor_list(o: Oportunidade, usuario) -> Fornecedor:
    """Cria a ficha do fornecedor (origem manual, até aparecer no Sankhya)."""
    if o.fornecedor_id:
        raise ValidationError("Esta oportunidade já tem ficha na Vendor List.")
    if o.etapa == Oportunidade.Etapa.DESCARTADO:
        raise ValidationError("Oportunidade descartada.")
    aviso = duplicidade(o.cnpj, excluir_oportunidade=o)
    if aviso and aviso.startswith("Já existe"):
        raise ValidationError({"cnpj": aviso})
    with transaction.atomic():
        f = Fornecedor.objects.create(
            origem=OrigemDado.MANUAL, razao_social=o.nome, cnpj=o.cnpj, email=o.email, telefone=o.telefone,
            cidade=o.cidade, uf=o.uf, contato_nome=o.contato_nome, contato_email=o.email,
            contato_telefone=o.telefone, responsavel=o.responsavel,
        )
        if o.categoria_id:
            f.categorias.set([o.categoria_id])
        o.fornecedor = f
        if Oportunidade.FUNIL.index(o.etapa) < Oportunidade.FUNIL.index(Oportunidade.Etapa.DOCUMENTACAO):
            o.etapa = Oportunidade.Etapa.DOCUMENTACAO
        o.save()
    return f


def progresso_metas(mes: date, usuario=None) -> list[dict]:
    """Metas do mês com o realizado (oportunidades que chegaram a cadastrado no mês)."""
    inicio = mes.replace(day=1)
    fim = inicio + relativedelta(months=1)
    metas = MetaCaptacao.objects.filter(mes=inicio).select_related("usuario", "categoria")
    if usuario is not None:
        metas = metas.filter(usuario=usuario)
    out = []
    for m in metas:
        feitos = Oportunidade.objects.filter(responsavel=m.usuario, etapa=Oportunidade.Etapa.CADASTRADO,
                                             cadastrado_em__gte=inicio, cadastrado_em__lt=fim)
        if m.categoria_id:
            feitos = feitos.filter(categoria=m.categoria)
        n = feitos.count()
        out.append({"id": m.pk, "usuario": m.usuario_id, "nome": str(m.usuario),
                    "categoria": str(m.categoria) if m.categoria_id else None, "meta": m.quantidade,
                    "realizado": n, "pct": round(100 * n / m.quantidade) if m.quantidade else None})
    return out
