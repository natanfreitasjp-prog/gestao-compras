"""Gera o Excel (openpyxl) e o PDF (WeasyPrint) a partir das colunas e linhas do relatório."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

from django.template.loader import render_to_string
from django.utils import timezone


def formatar(valor, tipo):
    if valor is None or valor == "":
        return ""
    if tipo == "data" and isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if tipo == "datahora" and isinstance(valor, datetime):
        return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M") if timezone.is_aware(valor) else valor.strftime("%d/%m/%Y %H:%M")
    if tipo == "moeda":
        s = f"{Decimal(valor):,.2f}"
        return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")
    if tipo == "pct":
        return f"{str(valor).replace('.', ',')}%"
    if tipo == "numero" and isinstance(valor, (float, Decimal)):
        return f"{valor:g}".replace(".", ",")
    return str(valor)


def excel(titulo, colunas, linhas, resumo, filtros_texto, gerado_por) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = titulo[:31]
    ws.append([titulo])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Filtros: {filtros_texto}"])
    ws.append([f"Gerado em {timezone.localtime():%d/%m/%Y %H:%M} por {gerado_por}"])
    if any(l.get("exemplo") for l in linhas):
        ws.append(["Atenção: há dados demonstrativos (EXEMPLO) neste relatório."])
        ws.cell(ws.max_row, 1).font = Font(bold=True, color="B45309")
    ws.append([])
    inicio = ws.max_row + 1
    ws.append([c["titulo"] for c in colunas])
    for cell in ws[inicio]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1E40AF")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    formatos = {"data": "DD/MM/YYYY", "datahora": "DD/MM/YYYY HH:MM", "moeda": 'R$ #,##0.00', "pct": '0.0"%"'}
    for l in linhas:
        linha = []
        for c in colunas:
            v = l.get(c["chave"])
            if isinstance(v, datetime) and timezone.is_aware(v):
                v = timezone.localtime(v).replace(tzinfo=None)
            elif isinstance(v, Decimal):
                v = float(v)
            linha.append(v)
        ws.append(linha)
        for i, c in enumerate(colunas, start=1):
            if c["tipo"] in formatos:
                ws.cell(ws.max_row, i).number_format = formatos[c["tipo"]]
    fim = ws.max_row
    if linhas:
        ws.auto_filter.ref = f"A{inicio}:{get_column_letter(len(colunas))}{fim}"
    ws.freeze_panes = f"A{inicio + 1}"
    for i, c in enumerate(colunas, start=1):
        maior = max([len(c["titulo"])] + [len(formatar(l.get(c["chave"]), c["tipo"])) for l in linhas[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, maior + 2), 60)
    if resumo:
        r = wb.create_sheet("Resumo")
        r.append([titulo]); r["A1"].font = Font(bold=True, size=14)
        r.append([f"Filtros: {filtros_texto}"]); r.append([])
        for k, v in resumo:
            r.append([k, v])
        r.column_dimensions["A"].width = 45
        r.column_dimensions["B"].width = 25
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf(titulo, colunas, linhas, resumo, filtros_texto, gerado_por) -> bytes:
    from weasyprint import HTML

    html = render_to_string("relatorios/relatorio.html", {
        "titulo": titulo, "filtros": filtros_texto, "gerado_em": timezone.localtime(), "gerado_por": gerado_por,
        "colunas": colunas, "resumo": resumo, "exemplo": any(l.get("exemplo") for l in linhas),
        "linhas": [[(formatar(l.get(c["chave"]), c["tipo"]), c["tipo"]) for c in colunas] for l in linhas],
        "total": len(linhas),
    })
    return HTML(string=html).write_pdf()
