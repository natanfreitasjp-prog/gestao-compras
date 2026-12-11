"""Carrega dados DEMONSTRATIVOS para testar as telas sem o Sankhya.

Tudo é marcado como EXEMPLO (nomes, e-mails @exemplo.com.br e o campo
`exemplo` dos pedidos). Só roda com DEBUG=true e AMBIENTE_TESTE=true (a base
de testes, separada da real), para nunca misturar com dados reais.
"""

import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from cadastros.models import CentroCusto, CondicaoPagamento, Empresa, Fornecedor, ProdutoServico, ProjetoObra
from contas.models import Perfil, Usuario
from core import contexto
from pedidos.models import PedidoCompra, PedidoItem, StatusAprovacao, StatusEntrega, StatusNF

FORNECEDORES = ["Aço Forte", "Cimentos Brasil", "Elétrica Central", "EPI Seguro", "Locadora Máquinas", "Tintas Cor"]
PRODUTOS = [
    ("Cimento CP-II 50kg", "SC", "08.01"), ("Vergalhão CA-50 10mm", "BR", "08.02"), ("Cabo flexível 6mm", "M", "08.03"),
    ("Luva de vaqueta", "PAR", "05.01"), ("Capacete classe B", "UN", "05.01"), ("Furadeira de impacto", "UN", "06.01"),
    ("Tinta acrílica 18L", "GL", "08.04"), ("Papel A4 resma", "CX", "04.01"), ("Notebook", "UN", "07.01"),
    ("Disjuntor 32A", "UN", "08.03"),
]
OBRAS = ["Obra Residencial Norte", "Galpão Industrial Sul", "Subestação Leste"]
COMPRADORES = [("joao", "João"), ("maria", "Maria"), ("carlos", "Carlos")]


class Command(BaseCommand):
    help = "Cria dados demonstrativos marcados como EXEMPLO (somente com DEBUG=true)."

    def add_arguments(self, parser):
        parser.add_argument("--pedidos", type=int, default=40)

    def handle(self, pedidos, **_):
        if not settings.DEBUG:
            raise CommandError("Dados de exemplo só podem ser criados com DEBUG=true.")
        if not settings.AMBIENTE_TESTE:
            raise CommandError(
                "Dados de exemplo só entram na base de TESTES (AMBIENTE_TESTE=true), para não misturar com os "
                "dados reais. No Codespace use ./carregar-dados-teste."
            )
        rnd = random.Random(42)
        hoje = timezone.localdate()
        perfil = Perfil.objects.get(codigo="comprador")
        compradores = []
        for i, (login, nome) in enumerate(COMPRADORES, start=1):
            u, _ = Usuario.objects.get_or_create(
                email=f"{login}@exemplo.com.br",
                defaults={"first_name": nome, "last_name": "(EXEMPLO)", "perfil": perfil, "codigo_sankhya": f"9{i}"},
            )
            compradores.append(u)
        empresa, _ = Empresa.objects.get_or_create(codigo_sankhya="EX-1", defaults={"nome": "EXEMPLO Engenharia"})
        obras = [ProjetoObra.objects.get_or_create(codigo_sankhya=f"EX-P{i}", defaults={"nome": f"EXEMPLO {n}"})[0] for i, n in enumerate(OBRAS)]
        cc, _ = CentroCusto.objects.get_or_create(codigo_sankhya="EX-CC1", defaults={"nome": "EXEMPLO Suprimentos"})
        cond, _ = CondicaoPagamento.objects.get_or_create(codigo_sankhya="EX-C1", defaults={"nome": "EXEMPLO 28 dias"})
        forns = [
            Fornecedor.objects.get_or_create(
                codigo_sankhya=f"EX-F{i}",
                defaults={"razao_social": f"EXEMPLO {n} Ltda", "nome_fantasia": f"EXEMPLO {n}", "cnpj": f"00.000.000/000{i}-00"},
            )[0]
            for i, n in enumerate(FORNECEDORES)
        ]
        prods = [
            ProdutoServico.objects.get_or_create(
                codigo_sankhya=f"EX-{i}", defaults={"descricao": f"EXEMPLO {d}", "unidade": u, "grupo": g}
            )[0]
            for i, (d, u, g) in enumerate(PRODUTOS)
        ]
        criados = 0
        for n in range(pedidos):
            codigo = f"EX-{1000 + n}"
            if PedidoCompra.objects.filter(codigo_sankhya=codigo).exists():
                continue
            emissao = hoje - timedelta(days=rnd.randint(1, 60))
            aprov = rnd.choices(list(StatusAprovacao), weights=[3, 10, 1, 1])[0]
            p = PedidoCompra.objects.create(
                codigo_sankhya=codigo, numero=f"EX{1000 + n}", top_codigo=rnd.choice([101, 106, 107, 110]),
                empresa=empresa, fornecedor=rnd.choice(forns), projeto=rnd.choice(obras), centro_custo=cc,
                condicao_pagamento=cond, comprador=rnd.choice(compradores), data_emissao=emissao,
                data_prevista_erp=emissao + timedelta(days=rnd.randint(5, 45)), status_aprovacao=aprov,
                observacoes_erp="Pedido de EXEMPLO (dado demonstrativo).", exemplo=True,
            )
            total = Decimal("0")
            for seq in range(1, rnd.randint(1, 4) + 1):
                prod = rnd.choice(prods)
                qtd = Decimal(rnd.randint(1, 100))
                entregue = qtd if aprov == StatusAprovacao.APROVADO and rnd.random() < 0.35 else (
                    Decimal(rnd.randint(0, int(qtd))) if aprov == StatusAprovacao.APROVADO and rnd.random() < 0.3 else Decimal("0")
                )
                unit = Decimal(rnd.randint(5, 900))
                PedidoItem.objects.create(
                    codigo_sankhya=f"{codigo}-{seq}", pedido=p, sequencia=seq, produto=prod, descricao=prod.descricao,
                    unidade=prod.unidade, quantidade_pedida=qtd, quantidade_entregue=entregue, valor_unitario=unit,
                    valor_total=qtd * unit,
                )
                total += qtd * unit
            p.valor_total = total
            p.status_entrega = p.calcular_status_entrega()
            p.fluxo = p.calcular_fluxo()
            if p.status_entrega == StatusEntrega.ENTREGUE:
                p.data_entrega_efetiva = min(hoje, p.data_prevista_erp)
                if rnd.random() < 0.6:
                    p.status_nf, p.data_lancamento_nf = StatusNF.LANCADA, p.data_entrega_efetiva
            p.save()
            criados += 1
        self.stdout.write(self.style.SUCCESS(f"{criados} pedidos de EXEMPLO criados."))
        self.acompanhamento(rnd, compradores)
        self.fornecedores(rnd, compradores)
        self.complementar(rnd, compradores)
        self.gerencial(compradores)
        self.integracao()

    def acompanhamento(self, rnd, compradores):
        """Fase 2: criticidade, alguns follow-ups e tarefas de EXEMPLO, e os avisos."""
        from acompanhamento import alertas, servicos
        from acompanhamento.models import Followup
        from tarefas.models import Tarefa

        exemplos = list(PedidoCompra.objects.filter(exemplo=True))
        for p in exemplos:
            servicos.atualizar_pedido(p)
        if not Followup.objects.filter(pedido__exemplo=True).exists():
            for p in rnd.sample(exemplos, min(10, len(exemplos))):
                p.refresh_from_db()
                if p.comprador_id and not p.encerrado:
                    with contexto.usar(contexto.Contexto(usuario_id=p.comprador_id)):
                        servicos.registrar_followup(
                            p, p.comprador, canal=rnd.choice(["TELEFONE", "EMAIL", "WHATSAPP"]),
                            retorno="EXEMPLO: fornecedor confirmou o andamento do pedido.",
                            fornecedor_retornou=rnd.random() < 0.8,
                        )
        coord = Usuario.objects.filter(perfil__codigo="coordenador", is_active=True).first()
        if coord and not Tarefa.objects.filter(titulo__startswith="EXEMPLO").exists():
            with contexto.usar(contexto.Contexto(usuario_id=coord.pk)):
                for i, c in enumerate(compradores):
                    p = next((x for x in exemplos if x.comprador_id == c.pk and not x.encerrado), None)
                    if p is None:
                        continue
                    Tarefa.objects.create(
                        titulo=f"EXEMPLO: confirmar entrega do pedido {p.numero}", responsavel=c, solicitante=coord,
                        prazo=timezone.localdate() + timedelta(days=i - 1), categoria=Tarefa.Categoria.ACOMPANHAMENTO,
                        pedido=p, exige_followup=True, prioridade=rnd.choice(["ALTA", "NORMAL"]),
                    )
        r = alertas.gerar_alertas()
        self.stdout.write(self.style.SUCCESS(f"Acompanhamento de EXEMPLO pronto: {r}"))

    def fornecedores(self, rnd, compradores):
        """Fase 3: categorias, documentos, homologação e captação de EXEMPLO."""
        from datetime import date

        from django.core.files.base import ContentFile

        from cadastros.models import CategoriaFornecimento
        from fornecedores import servicos
        from fornecedores.models import Oportunidade, TipoDocumento

        coord = Usuario.objects.filter(perfil__codigo="coordenador", is_active=True).first()
        if coord is None or Oportunidade.objects.filter(nome__startswith="EXEMPLO").exists():
            return
        cats = list(CategoriaFornecimento.objects.all())
        hoje = timezone.localdate()
        with contexto.usar(contexto.Contexto(usuario_id=coord.pk)):
            for i, f in enumerate(Fornecedor.objects.filter(razao_social__startswith="EXEMPLO")):
                f.responsavel = compradores[i % len(compradores)]
                f.save()
                f.categorias.set(rnd.sample(cats, 1))
                for t in TipoDocumento.exigidos_para(f).filter(obrigatorio=True):
                    if i % 3 == 2 and rnd.random() < 0.5:
                        continue  # alguns ficam pendentes
                    validade = hoje + timedelta(days=rnd.choice([-5, 12, 90, 180])) if t.exige_validade else None
                    arquivo = ContentFile(b"%PDF-1.4 EXEMPLO", name=f"EXEMPLO_{t.pk}.pdf")
                    arquivo.size = len(b"%PDF-1.4 EXEMPLO")
                    d = servicos.enviar_documento(f, t, arquivo, f.responsavel, validade=validade)
                    if validade is None or validade >= hoje:
                        if rnd.random() < 0.85:
                            servicos.aprovar_documento(d, coord)
                    else:
                        d.status, d.analisado_por = "APROVADO", coord
                        d.save()
                if i % 3 == 0:
                    servicos.homologar(f, coord, restricao="" if servicos.percentual(f)["pct"] == 100 else "EXEMPLO: documentos em regularização")
            nomes = ["EXEMPLO Areal Vale", "EXEMPLO Pré-moldados Sul", "EXEMPLO Locadora Alfa", "EXEMPLO Uniformes Já",
                     "EXEMPLO Fretes Rápidos", "EXEMPLO Ferragens Centro"]
            for i, nome in enumerate(nomes):
                o = servicos.criar_oportunidade(coord, compradores[i % len(compradores)], nome=nome,
                                                categoria=rnd.choice(cats), cidade="Cidade EXEMPLO", uf="SP")
                if i >= 2:
                    servicos.levar_para_vendor_list(o, coord)
            for c in compradores:
                servicos.MetaCaptacao.objects.get_or_create(usuario=c, mes=hoje.replace(day=1), categoria=None,
                                                            defaults={"quantidade": 2})
        self.stdout.write(self.style.SUCCESS("Vendor List e captação de EXEMPLO prontas."))

    def integracao(self):
        """Fase 6: liberações e parcelas de EXEMPLO (as parcelas só aparecem com SANKHYA_LER_FINANCEIRO=true)."""
        from pedidos.models import LiberacaoSankhya, ParcelaFinanceira

        if LiberacaoSankhya.objects.filter(codigo_sankhya__startswith="EX-").exists():
            return
        agora, hoje = timezone.now(), timezone.localdate()
        with contexto.contexto_sistema("EXEMPLO"):
            for i, p in enumerate(PedidoCompra.objects.filter(exemplo=True).order_by("numero")[:12]):
                pendente = p.status_aprovacao == StatusAprovacao.AGUARDANDO
                LiberacaoSankhya.objects.create(
                    codigo_sankhya=f"EX-LIB-{p.numero}", pedido=p, nuchave=90000 + i, evento="18", sequencia=1,
                    solicitada_em=agora - timedelta(days=3 + i % 4),
                    liberada_em=None if pendente else agora - timedelta(days=1 + i % 3),
                    liberador_codigo="12", liberador_nome="EXEMPLO Diretor de Obras", valor=p.valor_total,
                    observacao="EXEMPLO: liberação por alçada de valor",
                )
                for n in (1, 2):
                    venc = hoje + timedelta(days=(n * 30) - 40 + i)
                    ParcelaFinanceira.objects.create(
                        codigo_sankhya=f"EX-FIN-{p.numero}-{n}", pedido=p, desdobramento=str(n), vencimento=venc,
                        valor=(p.valor_total / 2).quantize(Decimal("0.01")), provisao=True,
                        data_baixa=venc if venc < hoje - timedelta(days=5) else None,
                        valor_baixa=(p.valor_total / 2).quantize(Decimal("0.01")) if venc < hoje - timedelta(days=5) else 0,
                        historico="EXEMPLO",
                    )
        self.stdout.write(self.style.SUCCESS("Liberações e parcelas de EXEMPLO criadas."))

    def gerencial(self, compradores):
        """Fase 5: metas do mês de EXEMPLO (individuais e uma coletiva)."""
        from indicadores.models import MetaIndicador

        mes = timezone.localdate().replace(day=1)
        if MetaIndicador.objects.filter(mes=mes, observacao__startswith="EXEMPLO").exists():
            return
        obs = "EXEMPLO: meta de demonstração"
        MetaIndicador.objects.create(usuario=None, indicador="followups_em_dia_pct", mes=mes, alvo=90, observacao=obs)
        MetaIndicador.objects.create(usuario=None, indicador="fornecedores_prospectados", mes=mes, alvo=10, observacao=obs)
        for u in compradores:
            MetaIndicador.objects.create(usuario=u, indicador="tarefas_no_prazo_pct", mes=mes, alvo=85, observacao=obs)
            MetaIndicador.objects.create(usuario=u, indicador="pedidos_atrasados", mes=mes, alvo=3, observacao=obs)
        self.stdout.write(self.style.SUCCESS("Metas de EXEMPLO do mês criadas."))

    def complementar(self, rnd, compradores):
        """Fase 4: requisições ligadas aos pedidos, contratos/locações e tarefas recorrentes de EXEMPLO."""
        from acompanhamento import alertas
        from contratos import servicos as cs
        from contratos.models import Contrato
        from requisicoes import servicos as rs
        from requisicoes.models import Requisicao, RequisicaoItem
        from tarefas.models import TarefaRecorrente

        coord = Usuario.objects.filter(perfil__codigo="coordenador", is_active=True).first()
        if coord is None or Requisicao.objects.filter(exemplo=True).exists():
            return
        hoje = timezone.localdate()
        agora = timezone.now()
        pedidos = list(PedidoCompra.objects.filter(exemplo=True).prefetch_related("itens"))
        # requisições: uma por pedido (para metade deles) e algumas ainda sem pedido
        n = 0
        for p in pedidos[: len(pedidos) // 2] + [None] * 6:
            n += 1
            emissao = (p.data_emissao - timedelta(days=rnd.randint(2, 10))) if p else hoje - timedelta(days=rnd.randint(0, 12))
            aprovada = p is not None or rnd.random() < 0.5
            r = Requisicao.objects.create(
                codigo_sankhya=f"EX-R{n}", numero=f"EXR{500 + n}", top_codigo=rnd.choice([3, 4, 6]),
                projeto=p.projeto if p else rnd.choice(list(ProjetoObra.objects.filter(codigo_sankhya__startswith="EX-P"))),
                solicitante_sankhya=rnd.choice(["ENG.OBRA (EXEMPLO)", "ALMOX (EXEMPLO)", "ADM (EXEMPLO)"]),
                data_emissao=emissao, data_necessidade=emissao + timedelta(days=rnd.randint(7, 30)),
                status_aprovacao=StatusAprovacao.APROVADO if aprovada else StatusAprovacao.AGUARDANDO,
                data_aprovacao=agora - timedelta(days=(hoje - emissao).days - 1) if aprovada else None,
                observacoes_erp="Requisição de EXEMPLO (dado demonstrativo).", exemplo=True,
            )
            itens = list(p.itens.all()) if p else []
            for seq, pi in enumerate(itens or [None, None], start=1):
                ri = RequisicaoItem.objects.create(
                    codigo_sankhya=f"EX-R{n}-{seq}", requisicao=r, sequencia=seq,
                    produto=pi.produto if pi else None, descricao=pi.descricao if pi else "EXEMPLO item a comprar",
                    unidade=pi.unidade if pi else "UN", quantidade=pi.quantidade_pedida if pi else Decimal("10"),
                )
                if pi:
                    ri.itens_pedido.add(pi)
            rs.atualizar(r)
        forn = list(Fornecedor.objects.filter(razao_social__startswith="EXEMPLO"))
        obras = list(ProjetoObra.objects.filter(codigo_sankhya__startswith="EX-P"))
        locadora = next((f for f in forn if "Locadora" in f.razao_social), forn[0])
        with contexto.usar(contexto.Contexto(usuario_id=coord.pk)):
            defs = [
                ("EXEMPLO-L01", "Locação de equipamentos para terraplenagem", Contrato.Tipo.LOCACAO, 20, 45),
                ("EXEMPLO-L02", "Locação de andaimes e escoras", Contrato.Tipo.LOCACAO, 200, -5),
                ("EXEMPLO-S01", "Vigilância patrimonial do canteiro", Contrato.Tipo.SERVICO, 150, 200),
                ("EXEMPLO-F01", "Fornecimento contínuo de concreto usinado", Contrato.Tipo.FORNECIMENTO, 300, 25),
            ]
            for i, (num, obj, tipo, ini, dur) in enumerate(defs):
                inicio = hoje - timedelta(days=ini)
                c = cs.criar(coord, numero=num, objeto=obj, tipo=tipo,
                             fornecedor=locadora if tipo == Contrato.Tipo.LOCACAO else rnd.choice(forn),
                             projeto=obras[i % len(obras)], responsavel=compradores[i % len(compradores)],
                             inicio=inicio, fim=hoje + timedelta(days=dur),
                             valor_mensal=Decimal(rnd.randint(8, 60) * 1000), indice_reajuste=rnd.choice(["IPCA", "IGP-M", "INCC"]),
                             data_reajuste=hoje + timedelta(days=rnd.choice([12, 40, 90])), exemplo=True,
                             observacoes="Contrato de EXEMPLO (dado demonstrativo).")
                if tipo == Contrato.Tipo.LOCACAO:
                    for j, (desc, ident, per, val) in enumerate([
                        ("Escavadeira hidráulica 20t", "EX-PLACA-1A23", "MES", 28000),
                        ("Rolo compactador", "EX-SERIE-778", "MES", 14000),
                        ("Andaime tubular (módulo)", "", "MES", 35),
                        ("Gerador 80 kVA", "EX-PAT-0042", "DIA", 650),
                    ][i * 2: i * 2 + 2]):
                        cs.adicionar_item(c, coord, descricao=desc, identificacao=ident, periodicidade=per,
                                          valor_unitario=Decimal(val), quantidade=Decimal(40 if "módulo" in desc else 1),
                                          projeto=obras[(i + j) % len(obras)], entrada=inicio + timedelta(days=2),
                                          devolucao_prevista=hoje + timedelta(days=[-3, 6, 15, -1][i * 2 + j]))
                cs.registrar_evento(c, coord, "MEDICAO", "EXEMPLO: medição do mês anterior", valor=c.valor_mensal,
                                    data=hoje - timedelta(days=10))
            for titulo, freq, extra in [
                ("EXEMPLO: atualizar planilha de saldo de contratos", "SEMANAL", {"dia_semana": 0}),
                ("EXEMPLO: conferir requisições sem comprador", "DIARIA", {}),
                ("EXEMPLO: fechar medições de locação", "MENSAL", {"dia_mes": 25}),
            ]:
                TarefaRecorrente.objects.create(titulo=titulo, frequencia=freq, responsavel=rnd.choice(compradores),
                                                solicitante=coord, prazo_dias=1, **extra)
        r = alertas.gerar_alertas()
        self.stdout.write(self.style.SUCCESS(f"Requisições, contratos e rotinas de EXEMPLO prontos: {r}"))
