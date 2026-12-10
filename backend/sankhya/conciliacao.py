"""Conciliação noturna: compara o que está no Sankhya com o que está no sistema.

Para pedidos, notas de entrada e requisições dos últimos N dias (pela data de
negociação) e para os fornecedores ativos, lê só as chaves (e o valor) no
Sankhya e confronta com o banco do sistema:

- faltando: está no Sankhya e não no sistema → reimporta na hora;
- valores diferentes (pedidos e notas): reimporta na hora;
- sobrando: está no sistema e não no Sankhya (excluído, TOP trocada ou fora do
  filtro) → só aponta, porque nada é apagado no sistema.

Depois da correção confere de novo. Se ainda houver divergência, avisa o
coordenador. Somente leitura no Sankhya, como toda a integração.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from cadastros.models import Fornecedor, TopSankhya
from core import contexto
from core.models import OrigemDado
from pedidos.models import NotaFiscalEntrada, PedidoCompra

from . import importacao as imp
from . import mapeamento as m
from .cliente import ClienteSankhya, ErroSankhya
from .models import Conciliacao, ConciliacaoItem, SyncExecucao

log = logging.getLogger(__name__)
AMOSTRA = 50
LOTE_CORRECAO = 100


def _janela():
    return int(getattr(settings, "SANKHYA_CONCILIACAO_DIAS", 90))


class Verificacao:
    chave = titulo = ""
    importador: type[imp.Importador] | None = None
    compara_valor = False

    def __init__(self, cliente, desde):
        self.cliente, self.desde = cliente, desde

    def erp(self) -> dict[str, Decimal | None]:
        raise NotImplementedError

    def sistema(self) -> dict[str, Decimal | None]:
        raise NotImplementedError

    def comparar(self):
        erp, sis = self.erp(), self.sistema()
        faltando = sorted(set(erp) - set(sis), key=_ordem)
        sobrando = sorted(set(sis) - set(erp), key=_ordem)
        diferentes = []
        if self.compara_valor:
            diferentes = sorted(
                (c for c in set(erp) & set(sis) if erp[c] is not None and sis[c] is not None and erp[c] != sis[c]),
                key=_ordem,
            )
        return erp, sis, faltando, sobrando, diferentes, {c: (erp[c], sis[c]) for c in diferentes}

    def corrigir(self, codigos, ex) -> None:
        if not self.importador or not codigos:
            return
        for i in range(0, len(codigos), LOTE_CORRECAO):
            i_ = self.importador(self.cliente, ex)
            i_.so = [int(c) for c in codigos[i : i + LOTE_CORRECAO]]
            i_.executar(None)


def _ordem(c):
    return (len(c), c)


class _PorTop(Verificacao):
    tipo_top = ""
    compara_valor = True

    def tops(self):
        return [int(t) for t in TopSankhya.codigos(self.tipo_top)]

    def erp(self):
        tops = self.tops()
        if not tops:
            return {}
        regs = self.cliente.carregar_todos(
            m.PEDIDO.nome, ["NUNOTA", "VLRNOTA"],
            criterio=f"this.CODTIPOPER IN ({','.join(map(str, tops))}) AND this.DTNEG >= ?",
            parametros=[(self.desde.strftime("%d/%m/%Y"), "D")],
        )
        return {imp.texto(r.get("NUNOTA")): imp.decimal(r.get("VLRNOTA")).quantize(Decimal("0.01")) for r in regs}


class Pedidos(_PorTop):
    chave, titulo, tipo_top, importador = "pedidos", "Pedidos de compra", TopSankhya.Tipo.PEDIDO_COMPRA, imp.ImportadorPedido

    def sistema(self):
        qs = PedidoCompra.objects.filter(origem=OrigemDado.ERP, data_emissao__gte=self.desde, top_codigo__in=self.tops())
        return dict(qs.values_list("codigo_sankhya", "valor_total"))


class Notas(_PorTop):
    chave, titulo, tipo_top, importador = "notas_entrada", "Notas de entrada", TopSankhya.Tipo.NOTA_ENTRADA, imp.ImportadorNotaEntrada

    def sistema(self):
        qs = NotaFiscalEntrada.objects.filter(origem=OrigemDado.ERP, data_entrada__gte=self.desde, top_codigo__in=self.tops())
        return dict(qs.values_list("codigo_sankhya", "valor_total"))


class Requisicoes(_PorTop):
    chave, titulo, tipo_top, importador = "requisicoes", "Requisições", TopSankhya.Tipo.REQUISICAO, imp.ImportadorRequisicao
    compara_valor = False

    def sistema(self):
        from requisicoes.models import Requisicao

        qs = Requisicao.objects.filter(origem=OrigemDado.ERP, data_emissao__gte=self.desde, top_codigo__in=self.tops())
        return {c: None for c in qs.values_list("codigo_sankhya", flat=True)}


class Fornecedores(Verificacao):
    chave, titulo = "fornecedores", "Fornecedores ativos"

    def erp(self):
        regs = self.cliente.carregar_todos(
            m.FORNECEDOR.nome, ["CODPARC"], criterio=f"{m.FORNECEDOR.filtro_fixo} AND this.ATIVO = 'S'"
        )
        return {imp.texto(r.get("CODPARC")): None for r in regs}

    def sistema(self):
        qs = Fornecedor.objects.filter(origem=OrigemDado.ERP, ativo=True).exclude(codigo_sankhya=None)
        return {c: None for c in qs.values_list("codigo_sankhya", flat=True)}

    def corrigir(self, codigos, ex):
        # Fornecedor faltando ou ativo só no Sankhya: reimporta pelo código.
        if not codigos:
            return
        i_ = imp.ImportadorFornecedor(self.cliente, ex)
        for i in range(0, len(codigos), LOTE_CORRECAO):
            lote = ",".join(str(int(c)) for c in codigos[i : i + LOTE_CORRECAO])
            i_.processar(self.cliente.carregar_todos(
                m.FORNECEDOR.nome, list(m.FORNECEDOR.campos), criterio=f"this.CODPARC IN ({lote})"))


VERIFICACOES = [Pedidos, Notas, Requisicoes, Fornecedores]


def conciliar(*, gatilho=SyncExecucao.Gatilho.AGENDADO, usuario=None, cliente: ClienteSankhya | None = None,
              corrigir: bool = True) -> Conciliacao:
    janela = _janela()
    desde = timezone.localdate() - timedelta(days=janela)
    c = Conciliacao.objects.create(gatilho=gatilho, disparado_por=usuario, ambiente=settings.SANKHYA_ENV,
                                   janela_dias=janela)
    # As correções ficam registradas como uma execução de sincronização, com os erros por registro.
    ex = SyncExecucao.objects.create(entidade="conciliacao", gatilho=gatilho, disparado_por=usuario,
                                     ambiente=settings.SANKHYA_ENV)
    try:
        cliente = cliente or ClienteSankhya.das_configuracoes()
        pendentes_total = corrigidos_total = 0
        with contexto.contexto_sistema("Sankhya"):
            for classe in VERIFICACOES:
                v = classe(cliente, desde)
                erp, sis, faltando, sobrando, diferentes, valores = v.comparar()
                item = ConciliacaoItem(
                    conciliacao=c, verificacao=v.chave, titulo=v.titulo, erp=len(erp), sistema=len(sis),
                    faltando=faltando[:AMOSTRA], sobrando=sobrando[:AMOSTRA],
                    diferentes=[{"codigo": k, "erp": str(valores[k][0]), "sistema": str(valores[k][1])}
                                for k in diferentes[:AMOSTRA]],
                    total_faltando=len(faltando), total_sobrando=len(sobrando), total_diferentes=len(diferentes),
                )
                a_corrigir = faltando + diferentes
                if corrigir and a_corrigir:
                    v.corrigir(a_corrigir, ex)
                    _, sis2, faltando2, _, diferentes2, _ = v.comparar()
                    restantes = len(faltando2) + len(diferentes2)
                    item.corrigidos = max(0, len(a_corrigir) - restantes)
                    item.sistema = len(sis2)
                    item.pendentes = restantes + len(sobrando)
                else:
                    item.pendentes = len(a_corrigir) + len(sobrando)
                item.save()
                pendentes_total += item.pendentes
                corrigidos_total += item.corrigidos
        if pendentes_total:
            c.situacao = Conciliacao.Situacao.DIVERGENTE
            c.mensagem = f"{pendentes_total} divergência(s) continuam depois da correção."
        elif corrigidos_total:
            c.situacao = Conciliacao.Situacao.CORRIGIDA
            c.mensagem = f"{corrigidos_total} registro(s) reimportado(s); tudo confere."
        else:
            c.situacao, c.mensagem = Conciliacao.Situacao.OK, "Sankhya e sistema conferem."
        ex.situacao = SyncExecucao.Situacao.SUCESSO_COM_ERROS if ex.erros else SyncExecucao.Situacao.SUCESSO
        ex.mensagem = f"Conciliação: {c.mensagem}"
    except ErroSankhya as e:
        c.situacao, c.mensagem = Conciliacao.Situacao.FALHA, str(e)
        ex.situacao, ex.mensagem = SyncExecucao.Situacao.FALHA, str(e)
    except Exception as e:  # noqa: BLE001
        log.exception("Falha na conciliação")
        c.situacao, c.mensagem = Conciliacao.Situacao.FALHA, f"Erro inesperado: {e}"
        ex.situacao, ex.mensagem = SyncExecucao.Situacao.FALHA, c.mensagem
    agora = timezone.now()
    c.finalizada_em = ex.finalizado_em = agora
    c.save()
    ex.save()
    if c.situacao in (Conciliacao.Situacao.DIVERGENTE, Conciliacao.Situacao.FALHA):
        from . import monitoramento

        monitoramento.avisar_conciliacao(c)
    return c
