from datetime import date

from django.http import HttpResponse
from django.utils import timezone
from django.utils.text import slugify
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from contas.drf import requer

from . import exportar
from .definicoes import Filtros, catalogo, por_chave

LIMITE_PREVIA = 200


def _pode(usuario, r):
    return usuario.tem_permissao(f"{r.permissao}.ver")


@api_view(["GET"])
@permission_classes([requer("relatorios.ver")])
def lista(request):
    u = request.user
    return Response([{
        "chave": r.chave, "titulo": r.titulo, "descricao": r.descricao, "status": r.status,
        "filtro_data": r.filtro_data, "usa_fornecedor": r.usa_fornecedor, "usa_projeto": r.usa_projeto,
        "usa_dias": r.usa_dias, "pode_exportar": u.tem_permissao("relatorios.exportar"),
    } for r in catalogo() if _pode(u, r)])


def _filtros(p) -> Filtros:
    def d(k):
        if not p.get(k):
            return None
        try:
            return date.fromisoformat(p[k])
        except ValueError:
            raise ValidationError({k: "Data no formato AAAA-MM-DD."})

    try:
        dias = int(p.get("dias") or 60)
    except ValueError:
        raise ValidationError({"dias": "Número de dias inválido."})
    f = Filtros(de=d("de"), ate=d("ate"), usuario=p.get("usuario", ""), fornecedor=p.get("fornecedor", ""),
                projeto=p.get("projeto", ""), status=p.get("status", ""), busca=p.get("busca", "").strip(),
                dias=max(1, min(dias, 3650)))
    if f.de and f.ate and f.de > f.ate:
        raise ValidationError({"de": "A data inicial é depois da final."})
    return f


def _texto_filtros(r, f: Filtros) -> str:
    from cadastros.models import Fornecedor, ProjetoObra
    from contas.models import Usuario

    partes = []
    if f.de or f.ate:
        partes.append(f"{r.filtro_data or 'Data'}: {f.de:%d/%m/%Y}" if f.de else f"{r.filtro_data or 'Data'}: início")
        partes[-1] += f" a {f.ate:%d/%m/%Y}" if f.ate else " em diante"
    if f.usuario == "sem":
        partes.append("Sem responsável")
    elif f.usuario:
        partes.append(f"Responsável: {Usuario.objects.filter(pk=f.usuario).first() or f.usuario}")
    if f.fornecedor:
        partes.append(f"Fornecedor: {Fornecedor.objects.filter(pk=f.fornecedor).first() or f.fornecedor}")
    if f.projeto:
        partes.append(f"Obra: {ProjetoObra.objects.filter(pk=f.projeto).first() or f.projeto}")
    if f.status:
        partes.append(f"Situação: {dict(r.status).get(f.status, f.status)}")
    if r.usa_dias:
        partes.append(f"Próximos {f.dias} dias")
    if f.busca:
        partes.append(f"Busca: {f.busca}")
    return "; ".join(partes) or "nenhum"


@api_view(["GET"])
@permission_classes([requer("relatorios.ver")])
def gerar(request, chave):
    """`?formato=json` (prévia na tela), `xlsx` ou `pdf`, com os mesmos filtros."""
    r = por_chave(chave)
    if r is None:
        raise NotFound("Relatório não encontrado.")
    u = request.user
    if not _pode(u, r):
        raise PermissionDenied("Você não tem acesso ao módulo deste relatório.")
    formato = request.query_params.get("formato", "json")
    if formato not in ("json", "xlsx", "pdf"):
        raise ValidationError({"formato": "Use json, xlsx ou pdf."})
    if formato != "json" and not u.tem_permissao("relatorios.exportar"):
        raise PermissionDenied("Seu perfil não pode exportar relatórios.")
    f = _filtros(request.query_params)
    from django.core.exceptions import ValidationError as ErroDjango

    try:
        colunas, linhas, resumo = r.gerar(f, u)
    except (ValueError, ErroDjango):  # filtro com id inválido (ex.: UUID malformado)
        raise ValidationError({"detail": "Filtro inválido."})
    texto = _texto_filtros(r, f)
    if formato == "json":
        return Response({"titulo": r.titulo, "filtros": texto, "colunas": colunas, "resumo": resumo,
                         "total": len(linhas), "linhas": linhas[:LIMITE_PREVIA], "limite": LIMITE_PREVIA})
    nome = f"{slugify(r.titulo)}-{timezone.localdate():%Y-%m-%d}"
    if formato == "xlsx":
        conteudo = exportar.excel(r.titulo, colunas, linhas, resumo, texto, str(u))
        tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        conteudo = exportar.pdf(r.titulo, colunas, linhas, resumo, texto, str(u))
        tipo = "application/pdf"
    resp = HttpResponse(conteudo, content_type=tipo)
    resp["Content-Disposition"] = f'attachment; filename="{nome}.{formato}"'
    return resp
