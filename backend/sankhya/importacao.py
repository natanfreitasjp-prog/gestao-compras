"""Importação (somente leitura) dos dados do Sankhya para o sistema.

Para cada entidade: busca página a página (incremental pela data de alteração,
quando a entidade tem), guarda a cópia bruta em SyncRegistro e aplica no
modelo por `codigo_sankhya` (upsert), o que impede duplicidade. Só campos de
origem ERP são tocados; campos internos nunca são sobrescritos.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from django.db import transaction
from django.utils import timezone

from cadastros.models import (
    CentroCusto, CondicaoPagamento, Empresa, Fornecedor, ProdutoServico, ProjetoObra, TopSankhya,
)
from contas.models import Usuario
from core import contexto
from core.models import OrigemDado
from pedidos.models import (
    LiberacaoSankhya, NotaFiscalEntrada, NotaFiscalItem, ParcelaFinanceira, PedidoCompra, PedidoItem,
    StatusAprovacao, StatusEntrega,
)

from . import mapeamento as m
from .cliente import ClienteSankhya, ErroSankhya
from .models import SyncErro, SyncExecucao, SyncRegistro

log = logging.getLogger(__name__)

LOTE_ITENS = 100


# ---------------- conversões ----------------
def texto(v) -> str:
    return "" if v is None else str(v).strip()


def decimal(v) -> Decimal:
    if v in (None, ""):
        return Decimal("0")
    s = str(v).strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return Decimal(s)
    except InvalidOperation:
        return Decimal("0")


def data(v) -> date | None:
    dh = data_hora(v)
    return dh.date() if dh else None


def data_hora(v) -> datetime | None:
    s = texto(v)
    if not s:
        return None
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            dh = datetime.strptime(s[:19], fmt)
            return timezone.make_aware(dh) if timezone.is_naive(dh) else dh
        except ValueError:
            continue
    return None


def sim(v) -> bool:
    return texto(v).upper() == "S"


def formato_sankhya(dh: datetime) -> str:
    return timezone.localtime(dh).strftime("%d/%m/%Y %H:%M:%S")


# ---------------- upsert ----------------
def aplicar(modelo, codigo: str, valores: dict[str, Any]) -> str | None:
    """Cria ou atualiza pelo código Sankhya. Retorna 'novo', 'alterado' ou None."""
    agora = timezone.now()
    obj = modelo.objects.filter(codigo_sankhya=codigo).first()
    if obj is None:
        obj = modelo(codigo_sankhya=codigo, origem=OrigemDado.ERP, sincronizado_em=agora, **valores)
        obj.save()
        return "novo"
    mudou = obj.origem != OrigemDado.ERP or any(getattr(obj, k) != v for k, v in valores.items())
    if not mudou:
        modelo.objects.filter(pk=obj.pk).update(sincronizado_em=agora)
        return None
    for k, v in valores.items():
        setattr(obj, k, v)
    obj.origem = OrigemDado.ERP
    obj.sincronizado_em = agora
    obj.save()
    return "alterado"


def _id_por_codigo(modelo, codigo) -> Any:
    c = texto(codigo)
    if not c or c == "0":
        return None
    return modelo.objects.filter(codigo_sankhya=c).values_list("pk", flat=True).first()


# ---------------- importadores ----------------
def _so(imp) -> str:
    """Filtro extra quando a importação é de registros específicos (ex.: um pedido)."""
    so = getattr(imp, "so", None)
    return f" AND this.NUNOTA IN ({','.join(str(int(n)) for n in so)})" if so else ""


class Importador:
    nome = ""
    entidade: m.Entidade
    modelo = None

    def __init__(self, cliente: ClienteSankhya, execucao: SyncExecucao):
        self.cliente, self.ex = cliente, execucao

    # Subclasses
    def codigo(self, reg) -> str:
        return texto(reg[self.entidade.chave[0]])

    def valores(self, reg) -> dict[str, Any]:
        raise NotImplementedError

    def criterio(self, desde: datetime | None) -> tuple[str | None, list[tuple[Any, str]]]:
        partes, params = [], []
        if self.entidade.filtro_fixo:
            partes.append(self.entidade.filtro_fixo)
        if desde and self.entidade.campo_alteracao:
            partes.append(f"this.{self.entidade.campo_alteracao} >= ?")
            params.append((formato_sankhya(desde), "D"))
        return (" AND ".join(partes) or None), params

    def registros(self, desde):
        expr, params = self.criterio(desde)
        return self.cliente.carregar_todos(
            self.entidade.nome, list(self.entidade.campos), criterio=expr, parametros=params
        )

    def processar(self, registros: Iterable[dict]) -> list[dict]:
        lidos = []
        for reg in registros:
            self.ex.lidos += 1
            codigo = ""
            try:
                codigo = self.codigo(reg)
                SyncRegistro.objects.create(execucao=self.ex, entidade=self.nome, codigo_sankhya=codigo, dados=reg)
                with transaction.atomic():
                    r = aplicar(self.modelo, codigo, self.valores(reg))
                if r == "novo":
                    self.ex.novos += 1
                elif r == "alterado":
                    self.ex.alterados += 1
                lidos.append(reg)
            except Exception as e:  # noqa: BLE001 - um registro com problema não para a importação
                log.exception("Erro ao importar %s %s", self.nome, codigo)
                self.erro(str(e), codigo, reg)
        return lidos

    def erro(self, mensagem, codigo="", dados=None):
        self.ex.erros += 1
        SyncErro.objects.create(
            execucao=self.ex, entidade=self.nome, codigo_sankhya=codigo, mensagem=mensagem[:2000], dados=dados
        )

    def executar(self, desde):
        return self.processar(self.registros(desde))


class ImportadorEmpresa(Importador):
    nome, entidade, modelo = "empresas", m.EMPRESA, Empresa

    def valores(self, r):
        return {"nome": texto(r.get("NOMEFANTASIA")) or texto(r.get("RAZAOSOCIAL")),
                "razao_social": texto(r.get("RAZAOSOCIAL")), "cnpj": texto(r.get("CGC")), "ativo": True}


class ImportadorProjeto(Importador):
    nome, entidade, modelo = "projetos", m.PROJETO, ProjetoObra

    def valores(self, r):
        return {"nome": texto(r.get("IDENTIFICACAO")), "abreviatura": texto(r.get("ABREVIATURA")),
                "ativo": texto(r.get("ATIVO")).upper() != "N"}


class ImportadorCentroCusto(Importador):
    nome, entidade, modelo = "centros_custo", m.CENTRO_CUSTO, CentroCusto

    def valores(self, r):
        return {"nome": texto(r.get("DESCRCENCUS")), "ativo": texto(r.get("ATIVO")).upper() != "N"}


class ImportadorCondicaoPagamento(Importador):
    nome, entidade, modelo = "condicoes_pagamento", m.CONDICAO_PAGAMENTO, CondicaoPagamento

    def processar(self, registros):
        # TGFTPV guarda versões por data (DHALTER): fica a mais recente de cada código.
        recentes: dict[str, dict] = {}
        for r in registros:
            c = self.codigo(r)
            atual = recentes.get(c)
            if atual is None or (data_hora(r.get("DHALTER")) or datetime.min.replace(tzinfo=timezone.utc)) >= (
                data_hora(atual.get("DHALTER")) or datetime.min.replace(tzinfo=timezone.utc)
            ):
                recentes[c] = r
        return super().processar(recentes.values())

    def valores(self, r):
        return {"nome": texto(r.get("DESCRTIPVENDA")), "ativo": texto(r.get("ATIVO")).upper() != "N"}


class ImportadorProduto(Importador):
    nome, entidade, modelo = "produtos", m.PRODUTO, ProdutoServico

    def valores(self, r):
        return {
            "descricao": texto(r.get("DESCRPROD")), "unidade": texto(r.get("CODVOL")),
            "grupo": texto(r.get("CODGRUPOPROD")), "marca": texto(r.get("MARCA")),
            "ncm": texto(r.get("NCM")), "referencia": texto(r.get("REFERENCIA")),
            "ativo": texto(r.get("ATIVO")).upper() != "N",
        }


class ImportadorFornecedor(Importador):
    nome, entidade, modelo = "fornecedores", m.FORNECEDOR, Fornecedor

    def processar(self, registros):
        return super().processar(self.vincular_manuais(r) for r in registros)

    def vincular_manuais(self, r):
        """Fornecedor captado (origem manual) que chegou ao Sankhya: liga pelo CNPJ
        em vez de criar outro, preservando documentos e homologação."""
        codigo, cnpj = texto(r.get("CODPARC")), "".join(c for c in texto(r.get("CGC_CPF")) if c.isdigit())
        if cnpj and codigo and not Fornecedor.objects.filter(codigo_sankhya=codigo).exists():
            for f in Fornecedor.objects.filter(origem=OrigemDado.MANUAL, codigo_sankhya__isnull=True).exclude(cnpj=""):
                if "".join(c for c in f.cnpj if c.isdigit()) == cnpj:
                    Fornecedor.objects.filter(pk=f.pk).update(codigo_sankhya=codigo)
                    break
        return r

    def valores(self, r):
        return {
            "razao_social": texto(r.get("RAZAOSOCIAL")) or texto(r.get("NOMEPARC")),
            "nome_fantasia": texto(r.get("NOMEPARC")), "cnpj": texto(r.get("CGC_CPF")),
            "inscricao_estadual": texto(r.get("IDENTINSCESTAD")), "email": texto(r.get("EMAIL")),
            "telefone": texto(r.get("TELEFONE")), "ativo": texto(r.get("ATIVO")).upper() != "N",
        }


class ImportadorPedido(Importador):
    nome, entidade, modelo = "pedidos", m.PEDIDO, PedidoCompra

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.tops = TopSankhya.codigos(TopSankhya.Tipo.PEDIDO_COMPRA)

    def criterio(self, desde):
        expr, params = super().criterio(desde)
        tops = ",".join(str(int(t)) for t in self.tops)
        filtro = f"this.CODTIPOPER IN ({tops})" + _so(self)
        return (f"{filtro} AND {expr}" if expr else filtro), params

    def executar(self, desde):
        if not self.tops:
            raise ErroSankhya(
                "Nenhuma TOP de pedido de compra configurada. Cadastre as TOPs em Integração Sankhya > TOPs."
            )
        cabecalhos = self.processar(self.registros(desde))
        nunotas = [int(self.codigo(c)) for c in cabecalhos]
        for i in range(0, len(nunotas), LOTE_ITENS):
            lote = nunotas[i : i + LOTE_ITENS]
            self.importar_itens(lote)
            self.atualizar_aprovacao(lote, {self.codigo(c): c for c in cabecalhos})
        self.atualizar_compradores_e_entrega(nunotas)
        acompanhar(PedidoCompra.objects.filter(codigo_sankhya__in=[str(n) for n in nunotas]))
        return cabecalhos

    def valores(self, r):
        for campo, modelo in (("CODPARC", Fornecedor),):
            if texto(r.get(campo)) and not _id_por_codigo(modelo, r.get(campo)):
                self.erro(f"Fornecedor {texto(r.get(campo))} ainda não importado; pedido ficará sem fornecedor.",
                          texto(r.get("NUNOTA")))
        return {
            "numero": texto(r.get("NUMNOTA")) or texto(r.get("NUNOTA")),
            "top_codigo": int(texto(r.get("CODTIPOPER")) or 0) or None,
            "empresa_id": _id_por_codigo(Empresa, r.get("CODEMP")),
            "fornecedor_id": _id_por_codigo(Fornecedor, r.get("CODPARC")),
            "projeto_id": _id_por_codigo(ProjetoObra, r.get("CODPROJ")),
            "centro_custo_id": _id_por_codigo(CentroCusto, r.get("CODCENCUS")),
            "condicao_pagamento_id": _id_por_codigo(CondicaoPagamento, r.get("CODTIPVENDA")),
            "codigo_comprador_sankhya": texto(r.get("CODVEND")),
            "data_emissao": data(r.get("DTNEG")),
            "data_prevista_erp": data(r.get("DTPREVENT")),
            "valor_total": decimal(r.get("VLRNOTA")).quantize(Decimal("0.01")),
            "observacoes_erp": texto(r.get("OBSERVACAO")),
        }

    def importar_itens(self, nunotas):
        e = m.ITEM_PEDIDO
        regs = self.cliente.carregar_todos(
            e.nome, list(e.campos), criterio=f"this.NUNOTA IN ({','.join(map(str, nunotas))})"
        )
        for r in regs:
            codigo = f"{texto(r.get('NUNOTA'))}-{texto(r.get('SEQUENCIA'))}"
            try:
                pedido_id = _id_por_codigo(PedidoCompra, r.get("NUNOTA"))
                produto_id = _id_por_codigo(ProdutoServico, r.get("CODPROD"))
                descricao = ""
                if produto_id:
                    descricao = ProdutoServico.objects.filter(pk=produto_id).values_list("descricao", flat=True).first()
                SyncRegistro.objects.create(execucao=self.ex, entidade="itens_pedido", codigo_sankhya=codigo, dados=r)
                with transaction.atomic():
                    aplicar(PedidoItem, codigo, {
                        "pedido_id": pedido_id, "sequencia": int(texto(r.get("SEQUENCIA")) or 0),
                        "produto_id": produto_id, "descricao": descricao or f"Produto {texto(r.get('CODPROD'))}",
                        "unidade": texto(r.get("CODVOL")),
                        "quantidade_pedida": decimal(r.get("QTDNEG")),
                        "quantidade_entregue": decimal(r.get("QTDENTREGUE")),
                        "valor_unitario": decimal(r.get("VLRUNIT")),
                        "valor_total": decimal(r.get("VLRTOT")).quantize(Decimal("0.01")),
                        "cancelado": False,
                    })
            except Exception as ex:  # noqa: BLE001
                self.erro(f"Item {codigo}: {ex}", codigo, r)

    def atualizar_aprovacao(self, nunotas, cabecalhos):
        e = m.LIBERACAO
        libs: dict[str, list[dict]] = {}
        try:
            for r in self.cliente.carregar_todos(
                e.nome, list(e.campos),
                criterio=f"this.TABELA = 'TGFCAB' AND this.NUCHAVE IN ({','.join(map(str, nunotas))})",
            ):
                libs.setdefault(texto(r.get("NUCHAVE")), []).append(r)
        except ErroSankhya as ex:
            self.erro(f"Não foi possível ler as liberações (TSILIB): {ex}. Usando a situação do pedido.")
        gravar_liberacoes(self, libs, "pedido")
        for nunota in map(str, nunotas):
            status, quando = status_aprovacao(libs.get(nunota, []), cabecalhos.get(nunota, {}))
            p = PedidoCompra.objects.filter(codigo_sankhya=nunota).first()
            if p and (p.status_aprovacao != status or p.data_aprovacao != quando):
                p.status_aprovacao, p.data_aprovacao = status, quando
                p.save()

    def atualizar_compradores_e_entrega(self, nunotas):
        compradores = dict(
            Usuario.objects.exclude(codigo_sankhya="").values_list("codigo_sankhya", "pk")
        )
        for p in PedidoCompra.objects.filter(codigo_sankhya__in=[str(n) for n in nunotas]).prefetch_related("itens__produto"):
            mudou = False
            if not p.comprador_definido_manualmente:
                novo = compradores.get(p.codigo_comprador_sankhya)
                if novo != p.comprador_id:
                    p.comprador_id, mudou = novo, True
            fluxo = p.calcular_fluxo()
            if fluxo != p.fluxo:
                p.fluxo, mudou = fluxo, True
            entrega = p.calcular_status_entrega()
            if entrega != p.status_entrega:
                p.status_entrega, mudou = entrega, True
                if entrega == StatusEntrega.ENTREGUE and not p.data_entrega_efetiva:
                    p.data_entrega_efetiva = timezone.localdate()
            if mudou:
                p.save()


class ImportadorNotaEntrada(Importador):
    """Notas de entrada (TOPs de nota de entrada) com itens e o vínculo com o
    pedido de origem (TGFVAR), para a conferência pedido × recebimento × NF."""

    nome, entidade, modelo = "notas_entrada", m.PEDIDO, NotaFiscalEntrada

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.tops = TopSankhya.codigos(TopSankhya.Tipo.NOTA_ENTRADA)

    def criterio(self, desde):
        expr, params = super().criterio(desde)
        filtro = f"this.CODTIPOPER IN ({','.join(str(int(t)) for t in self.tops)})" + _so(self)
        return (f"{filtro} AND {expr}" if expr else filtro), params

    def valores(self, r):
        return {
            "numero": texto(r.get("NUMNOTA")) or texto(r.get("NUNOTA")),
            "top_codigo": int(texto(r.get("CODTIPOPER")) or 0) or None,
            "fornecedor_id": _id_por_codigo(Fornecedor, r.get("CODPARC")),
            "data_entrada": data(r.get("DTNEG")),
            "valor_total": decimal(r.get("VLRNOTA")).quantize(Decimal("0.01")),
            "confirmada": texto(r.get("STATUSNOTA")).upper() in m.STATUSNOTA_CONFIRMADA,
        }

    def executar(self, desde):
        if not self.tops:
            raise ErroSankhya("Nenhuma TOP de nota de entrada configurada (Integração Sankhya > TOPs).")
        cabecalhos = self.processar(self.registros(desde))
        nunotas = [int(self.codigo(c)) for c in cabecalhos]
        pedidos: set[int] = set()
        for i in range(0, len(nunotas), LOTE_ITENS):
            lote = nunotas[i : i + LOTE_ITENS]
            vinculos = self.ler_vinculos(lote)
            pedidos |= self.importar_itens(lote, vinculos)
        acompanhar(PedidoCompra.objects.filter(pk__in=pedidos))
        return cabecalhos

    def ler_vinculos(self, nunotas) -> dict[str, tuple[str, Decimal]]:
        """{"NUNOTA-SEQ da nota": ("NUNOTA-SEQ do pedido", quantidade atendida)}"""
        e = m.VINCULO_PEDIDO_NOTA
        out = {}
        try:
            regs = self.cliente.carregar_todos(
                e.nome, list(e.campos), criterio=f"this.NUNOTA IN ({','.join(map(str, nunotas))})"
            )
        except ErroSankhya as ex:
            self.erro(f"Não foi possível ler o vínculo pedido × nota (TGFVAR): {ex}")
            return out
        for r in regs:
            chave = f"{texto(r.get('NUNOTA'))}-{texto(r.get('SEQUENCIA'))}"
            out[chave] = (f"{texto(r.get('NUNOTAORIG'))}-{texto(r.get('SEQUENCIAORIG'))}", decimal(r.get("QTDATENDIDA")))
        return out

    def importar_itens(self, nunotas, vinculos) -> set[int]:
        e = m.ITEM_PEDIDO
        pedidos: set[int] = set()
        regs = self.cliente.carregar_todos(
            e.nome, list(e.campos), criterio=f"this.NUNOTA IN ({','.join(map(str, nunotas))})"
        )
        for r in regs:
            codigo = f"{texto(r.get('NUNOTA'))}-{texto(r.get('SEQUENCIA'))}"
            try:
                origem, qtd_atendida = vinculos.get(codigo, (None, Decimal("0")))
                item_pedido = PedidoItem.objects.filter(codigo_sankhya=origem).only("pk", "pedido_id").first() if origem else None
                if origem and not item_pedido:
                    self.erro(f"Item {codigo}: pedido de origem {origem} ainda não importado.", codigo, r)
                SyncRegistro.objects.create(execucao=self.ex, entidade="itens_nota", codigo_sankhya=codigo, dados=r)
                with transaction.atomic():
                    aplicar(NotaFiscalItem, codigo, {
                        "nota_id": _id_por_codigo(NotaFiscalEntrada, r.get("NUNOTA")),
                        "sequencia": int(texto(r.get("SEQUENCIA")) or 0),
                        "produto_id": _id_por_codigo(ProdutoServico, r.get("CODPROD")),
                        "unidade": texto(r.get("CODVOL")),
                        "quantidade": decimal(r.get("QTDNEG")),
                        "valor_unitario": decimal(r.get("VLRUNIT")),
                        "pedido_item_id": item_pedido.pk if item_pedido else None,
                        "quantidade_atendida": qtd_atendida,
                    })
                    if item_pedido:
                        NotaFiscalItem.objects.filter(codigo_sankhya=codigo).update(pedido_id=item_pedido.pedido_id)
                        pedidos.add(item_pedido.pedido_id)
            except Exception as ex:  # noqa: BLE001
                self.erro(f"Item da nota {codigo}: {ex}", codigo, r)
        return pedidos


class ImportadorRequisicao(Importador):
    """Requisições (TOPs do tipo requisição), com itens, aprovação e o vínculo
    com os pedidos gerados a partir delas (TGFVAR, NUNOTAORIG = requisição)."""

    nome, entidade = "requisicoes", m.PEDIDO
    RELIGAR = 500  # requisições abertas revistas a cada execução

    def __init__(self, *a, **kw):
        from requisicoes.models import Requisicao

        super().__init__(*a, **kw)
        self.modelo = Requisicao
        self.tops = TopSankhya.codigos(TopSankhya.Tipo.REQUISICAO)

    def criterio(self, desde):
        expr, params = super().criterio(desde)
        filtro = f"this.CODTIPOPER IN ({','.join(str(int(t)) for t in self.tops)})" + _so(self)
        return (f"{filtro} AND {expr}" if expr else filtro), params

    def valores(self, r):
        return {
            "numero": texto(r.get("NUMNOTA")) or texto(r.get("NUNOTA")),
            "top_codigo": int(texto(r.get("CODTIPOPER")) or 0) or None,
            "empresa_id": _id_por_codigo(Empresa, r.get("CODEMP")),
            "projeto_id": _id_por_codigo(ProjetoObra, r.get("CODPROJ")),
            "centro_custo_id": _id_por_codigo(CentroCusto, r.get("CODCENCUS")),
            "solicitante_sankhya": texto(r.get("CODUSU")),
            "data_emissao": data(r.get("DTNEG")),
            "data_necessidade": data(r.get("DTPREVENT")),
            "valor_total": decimal(r.get("VLRNOTA")).quantize(Decimal("0.01")),
            "observacoes_erp": texto(r.get("OBSERVACAO")),
        }

    def executar(self, desde):
        from requisicoes import servicos as rs
        from requisicoes.models import ABERTAS, Requisicao

        if not self.tops:
            raise ErroSankhya("Nenhuma TOP de requisição configurada (Integração Sankhya > TOPs).")
        cabecalhos = self.processar(self.registros(desde))
        novos = [int(self.codigo(c)) for c in cabecalhos]
        por_codigo = {self.codigo(c): c for c in cabecalhos}
        for i in range(0, len(novos), LOTE_ITENS):
            lote = novos[i : i + LOTE_ITENS]
            self.importar_itens(lote)
            self.atualizar_aprovacao(lote, por_codigo)
        abertas = list(
            Requisicao.objects.filter(situacao__in=ABERTAS).exclude(codigo_sankhya__isnull=True)
            .order_by("-data_emissao").values_list("codigo_sankhya", flat=True)[: self.RELIGAR]
        )
        todas = sorted(set(novos) | {int(c) for c in abertas if c.isdigit()})
        for i in range(0, len(todas), LOTE_ITENS):
            self.ligar_pedidos(todas[i : i + LOTE_ITENS])
        for r in Requisicao.objects.filter(codigo_sankhya__in=[str(n) for n in todas]):
            rs.atualizar(r)
        return cabecalhos

    def importar_itens(self, nunotas):
        from requisicoes.models import Requisicao, RequisicaoItem

        e = m.ITEM_PEDIDO
        for r in self.cliente.carregar_todos(e.nome, list(e.campos), criterio=f"this.NUNOTA IN ({','.join(map(str, nunotas))})"):
            codigo = f"{texto(r.get('NUNOTA'))}-{texto(r.get('SEQUENCIA'))}"
            try:
                produto_id = _id_por_codigo(ProdutoServico, r.get("CODPROD"))
                descricao = ProdutoServico.objects.filter(pk=produto_id).values_list("descricao", flat=True).first() if produto_id else ""
                with transaction.atomic():
                    aplicar(RequisicaoItem, codigo, {
                        "requisicao_id": _id_por_codigo(Requisicao, r.get("NUNOTA")),
                        "sequencia": int(texto(r.get("SEQUENCIA")) or 0), "produto_id": produto_id,
                        "descricao": descricao or f"Produto {texto(r.get('CODPROD'))}", "unidade": texto(r.get("CODVOL")),
                        "quantidade": decimal(r.get("QTDNEG")), "cancelado": False,
                    })
            except Exception as ex:  # noqa: BLE001
                self.erro(f"Item da requisição {codigo}: {ex}", codigo, r)

    def atualizar_aprovacao(self, nunotas, cabecalhos):
        from requisicoes.models import Requisicao

        e = m.LIBERACAO
        libs: dict[str, list[dict]] = {}
        try:
            for r in self.cliente.carregar_todos(
                e.nome, list(e.campos),
                criterio=f"this.TABELA = 'TGFCAB' AND this.NUCHAVE IN ({','.join(map(str, nunotas))})",
            ):
                libs.setdefault(texto(r.get("NUCHAVE")), []).append(r)
        except ErroSankhya as ex:
            self.erro(f"Não foi possível ler as liberações (TSILIB): {ex}. Usando a situação da requisição.")
        gravar_liberacoes(self, libs, "requisicao")
        for nunota in map(str, nunotas):
            status, quando = status_aprovacao(libs.get(nunota, []), cabecalhos.get(nunota, {}))
            req = Requisicao.objects.filter(codigo_sankhya=nunota).first()
            if req and (req.status_aprovacao != status or req.data_aprovacao != quando):
                req.status_aprovacao, req.data_aprovacao = status, quando
                req.save()

    def ligar_pedidos(self, nunotas):
        from requisicoes.models import RequisicaoItem

        e = m.VINCULO_PEDIDO_NOTA
        try:
            regs = list(self.cliente.carregar_todos(
                e.nome, list(e.campos), criterio=f"this.NUNOTAORIG IN ({','.join(map(str, nunotas))})"
            ))
        except ErroSankhya as ex:
            self.erro(f"Não foi possível ler o vínculo requisição × pedido (TGFVAR): {ex}")
            return
        for r in regs:
            item_req = RequisicaoItem.objects.filter(
                codigo_sankhya=f"{texto(r.get('NUNOTAORIG'))}-{texto(r.get('SEQUENCIAORIG'))}").first()
            item_ped = PedidoItem.objects.filter(
                codigo_sankhya=f"{texto(r.get('NUNOTA'))}-{texto(r.get('SEQUENCIA'))}").first()
            if item_req and item_ped:
                item_req.itens_pedido.add(item_ped)


def _nomes_usuarios(cliente, codigos) -> dict[str, str]:
    codigos = sorted({c for c in codigos if c and c != "0"})
    if not codigos:
        return {}
    e = m.USUARIO_SANKHYA
    try:
        regs = cliente.carregar_todos(e.nome, list(e.campos), criterio=f"this.CODUSU IN ({','.join(map(str, map(int, codigos)))})")
        return {texto(r.get("CODUSU")): texto(r.get("NOMEUSU")) for r in regs}
    except (ErroSankhya, ValueError):
        return {}  # sem o nome, a tela mostra o código


def gravar_liberacoes(imp: Importador, libs: dict[str, list[dict]], alvo: str):
    """Guarda cada liberação (quem libera, quando foi pedida e liberada) do pedido ou da requisição."""
    from requisicoes.models import Requisicao

    modelo_alvo = PedidoCompra if alvo == "pedido" else Requisicao
    todas = [r for regs in libs.values() for r in regs]
    nomes = _nomes_usuarios(imp.cliente, [texto(r.get("CODUSULIB")) for r in todas])
    for nunota, regs in libs.items():
        alvo_id = _id_por_codigo(modelo_alvo, nunota)
        for r in regs:
            codigo = "-".join(texto(r.get(k)) for k in m.LIBERACAO.chave)
            try:
                with transaction.atomic():
                    aplicar(LiberacaoSankhya, codigo, {
                        "pedido_id": alvo_id if alvo == "pedido" else None,
                        "requisicao_id": alvo_id if alvo != "pedido" else None,
                        "nuchave": int(nunota), "evento": texto(r.get("EVENTO")),
                        "sequencia": int(texto(r.get("SEQUENCIA")) or 0),
                        "solicitada_em": data_hora(r.get("DHSOLICIT")), "liberada_em": data_hora(r.get("DHLIB")),
                        "reprovada": sim(r.get("REPROVADO")),
                        "solicitante_codigo": texto(r.get("CODUSUSOLICIT")),
                        "liberador_codigo": texto(r.get("CODUSULIB")),
                        "liberador_nome": nomes.get(texto(r.get("CODUSULIB")), ""),
                        "valor": decimal(r.get("VLRATUAL")).quantize(Decimal("0.01")),
                        "observacao": texto(r.get("OBSLIB")),
                    })
            except Exception as ex:  # noqa: BLE001
                imp.erro(f"Liberação {codigo}: {ex}", codigo, r)


class ImportadorFinanceiro(Importador):
    """Parcelas a pagar (TGFFIN) dos pedidos e das notas de entrada já importados.
    Na primeira vez (ou completa) lê pelos NUNOTA conhecidos; depois, pelo que mudou."""

    nome, entidade, modelo = "financeiro", m.FINANCEIRO, ParcelaFinanceira

    def executar(self, desde):
        from django.conf import settings

        if not settings.SANKHYA_LER_FINANCEIRO:
            raise ErroSankhya("A leitura do financeiro está desligada (SANKHYA_LER_FINANCEIRO=false no .env).")
        self.pedidos = dict(PedidoCompra.objects.exclude(codigo_sankhya=None).values_list("codigo_sankhya", "pk"))
        self.notas = dict(NotaFiscalEntrada.objects.exclude(codigo_sankhya=None).values_list("codigo_sankhya", "pk"))
        if desde and not getattr(self, "so", None):
            return self.processar(r for r in self.registros(desde) if self._conhecido(r))
        lidos = []
        nunotas = sorted(getattr(self, "so", None) or (int(c) for c in [*self.pedidos, *self.notas] if c.isdigit()))
        for i in range(0, len(nunotas), LOTE_ITENS):
            lote = ",".join(map(str, nunotas[i : i + LOTE_ITENS]))
            expr = f"{self.entidade.filtro_fixo} AND this.NUNOTA IN ({lote})"
            lidos += self.processar(self.cliente.carregar_todos(self.entidade.nome, list(self.entidade.campos), criterio=expr))
        return lidos

    def _conhecido(self, r):
        n = texto(r.get("NUNOTA"))
        return n in self.pedidos or n in self.notas

    def valores(self, r):
        n = texto(r.get("NUNOTA"))
        return {
            "pedido_id": self.pedidos.get(n), "nota_id": self.notas.get(n), "nunota": int(n) if n.isdigit() else None,
            "desdobramento": texto(r.get("DESDOBRAMENTO")), "data_negociacao": data(r.get("DTNEG")),
            "vencimento": data(r.get("DTVENC")),
            "valor": decimal(r.get("VLRDESDOB")).quantize(Decimal("0.01")),
            "data_baixa": data(r.get("DHBAIXA")),
            "valor_baixa": decimal(r.get("VLRBAIXA")).quantize(Decimal("0.01")),
            "provisao": sim(r.get("PROVISAO")), "historico": texto(r.get("HISTORICO")),
        }


def acompanhar(pedidos):
    """Depois de importar: recalcula status/criticidade, confere pedido × NF e atualiza os avisos."""
    from acompanhamento import alertas, servicos

    cfg = servicos.Configuracao.atual()
    for p in pedidos:
        try:
            servicos.atualizar_pedido(p, cfg)
            servicos.conferir_pedido(p, cfg)
            alertas.resolver_alertas_do_pedido(p, cfg)
        except Exception:  # noqa: BLE001 - o acompanhamento não pode derrubar a importação
            log.exception("Falha ao atualizar o acompanhamento do pedido %s", p.pk)


def status_aprovacao(liberacoes: list[dict], cabecalho: dict):
    if liberacoes:
        if any(sim(r.get("REPROVADO")) for r in liberacoes):
            return StatusAprovacao.REPROVADO, None
        if all(data_hora(r.get("DHLIB")) for r in liberacoes):
            return StatusAprovacao.APROVADO, max(data_hora(r.get("DHLIB")) for r in liberacoes)
        return StatusAprovacao.AGUARDANDO, None
    if texto(cabecalho.get("STATUSNOTA")).upper() in m.STATUSNOTA_APROVADO:
        return StatusAprovacao.APROVADO, None
    return StatusAprovacao.AGUARDANDO, None


IMPORTADORES = {
    i.nome: i for i in (
        ImportadorEmpresa, ImportadorProjeto, ImportadorCentroCusto, ImportadorCondicaoPagamento,
        ImportadorFornecedor, ImportadorProduto, ImportadorPedido, ImportadorNotaEntrada, ImportadorRequisicao,
        ImportadorFinanceiro,
    )
}
CADASTROS = ["empresas", "projetos", "centros_custo", "condicoes_pagamento", "fornecedores", "produtos"]
ORDEM = CADASTROS + ["pedidos", "notas_entrada", "requisicoes", "financeiro"]


def ordem_ativa() -> list[str]:
    """Entidades que a sincronização completa roda (o financeiro só se estiver liberado)."""
    from django.conf import settings

    return [n for n in ORDEM if n != "financeiro" or settings.SANKHYA_LER_FINANCEIRO]


def _ultima_sincronizacao(nome) -> datetime | None:
    ex = (
        SyncExecucao.objects.filter(
            entidade=nome, situacao__in=[SyncExecucao.Situacao.SUCESSO, SyncExecucao.Situacao.SUCESSO_COM_ERROS]
        ).order_by("-iniciado_em").first()
    )
    return ex.iniciado_em - timedelta(minutes=10) if ex else None


def importar(nome: str, *, gatilho=SyncExecucao.Gatilho.AGENDADO, usuario=None, completo=False,
             cliente: ClienteSankhya | None = None) -> SyncExecucao:
    from django.conf import settings

    classe = IMPORTADORES[nome]
    andamento = SyncExecucao.objects.filter(
        entidade=nome, situacao=SyncExecucao.Situacao.EM_ANDAMENTO,
        iniciado_em__gte=timezone.now() - timedelta(minutes=30),
    ).first()
    if andamento:
        return andamento  # já há uma importação desta entidade rodando
    desde = None if completo else _ultima_sincronizacao(nome)
    ex = SyncExecucao.objects.create(
        entidade=nome, gatilho=gatilho, disparado_por=usuario, ambiente=settings.SANKHYA_ENV
    )

    def rodar(cli):
        classe(cli, ex).executar(desde)
        return "Importação completa" if desde is None else f"Alterados desde {formato_sankhya(desde)}"

    return _executar(ex, rodar, cliente)


def _executar(ex: SyncExecucao, rodar, cliente=None) -> SyncExecucao:
    """Roda a importação no contexto do Sankhya e fecha a execução com a situação e a mensagem."""
    try:
        cliente = cliente or ClienteSankhya.das_configuracoes()
        with contexto.contexto_sistema("Sankhya"):
            texto_ok = rodar(cliente)
        ex.situacao = SyncExecucao.Situacao.SUCESSO_COM_ERROS if ex.erros else SyncExecucao.Situacao.SUCESSO
        ex.mensagem = texto_ok + (f" · {ex.erros} erro(s), veja a lista de erros." if ex.erros else "")
    except ErroSankhya as e:
        ex.situacao, ex.mensagem = SyncExecucao.Situacao.FALHA, str(e)
    except Exception as e:  # noqa: BLE001
        log.exception("Falha na importação %s", ex.entidade)
        ex.situacao, ex.mensagem = SyncExecucao.Situacao.FALHA, f"Erro inesperado: {e}"
    ex.finalizado_em = timezone.now()
    ex.save()
    if ex.situacao == SyncExecucao.Situacao.FALHA:
        from . import monitoramento

        monitoramento.avisar_falha(ex)
    return ex


def importar_pedido(nunota: int, usuario=None, cliente: ClienteSankhya | None = None) -> SyncExecucao:
    """Reimporta um pedido, as notas de entrada ligadas a ele e o financeiro (se liberado)."""
    from django.conf import settings

    ex = SyncExecucao.objects.create(entidade="pedido_unico", gatilho=SyncExecucao.Gatilho.MANUAL,
                                     disparado_por=usuario, ambiente=settings.SANKHYA_ENV)

    def rodar(cli):
        imp = ImportadorPedido(cli, ex)
        imp.so = [nunota]
        if not imp.executar(None):
            raise ErroSankhya(f"Pedido {nunota} não encontrado no Sankhya nas TOPs de pedido configuradas.")
        e = m.VINCULO_PEDIDO_NOTA
        notas = sorted({int(texto(r.get("NUNOTA"))) for r in cli.carregar_todos(
            e.nome, ["NUNOTA", "NUNOTAORIG"], criterio=f"this.NUNOTAORIG = {int(nunota)}") if texto(r.get("NUNOTA"))})
        if notas:
            impn = ImportadorNotaEntrada(cli, ex)
            impn.so = notas
            impn.executar(None)
        if settings.SANKHYA_LER_FINANCEIRO:
            impf = ImportadorFinanceiro(cli, ex)
            impf.so = [nunota, *notas]
            impf.executar(None)
        return f"Pedido {nunota} reimportado" + (f" com {len(notas)} nota(s) de entrada" if notas else "")

    return _executar(ex, rodar, cliente)


def importar_varios(nomes, **kw) -> list[SyncExecucao]:
    cliente = kw.pop("cliente", None)
    try:
        cliente = cliente or ClienteSankhya.das_configuracoes()
    except ErroSankhya:
        cliente = None  # cada execução registrará a falha de credenciais
    return [importar(n, cliente=cliente, **kw) for n in nomes]
