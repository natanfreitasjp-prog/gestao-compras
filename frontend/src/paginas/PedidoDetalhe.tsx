import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, dataHora, Selo, Titulo } from '../componentes/ui'
import { FLUXOS } from '../fluxos'
import { APROVACAO, data, ENTREGA, moeda, NF, numero, SeloPrazo, SeloStatus } from '../status'
import type { PedidoDetalhe as Pedido, RegistroAuditoria, Usuario } from '../tipos'

function Info({ rotulo, children, erp }: { rotulo: string; children: ReactNode; erp?: boolean }) {
  return (
    <div>
      <dt className="flex items-center gap-1 text-xs text-slate-500">
        {rotulo}
        {erp && <span className="rounded bg-slate-100 px-1 text-[10px] font-medium text-slate-500" title="Dado oficial do Sankhya, não editável">Sankhya</span>}
      </dt>
      <dd className="text-sm text-slate-900">{children || '—'}</dd>
    </div>
  )
}

export default function PedidoDetalhe() {
  const { id } = useParams()
  const { usuario, tem } = useAuth()
  const qc = useQueryClient()
  const [aba, setAba] = useState<'itens' | 'historico'>('itens')
  const { data: p, isLoading } = useQuery({ queryKey: ['pedido', id], queryFn: () => api<Pedido>(`/pedidos/${id}/`) })

  if (isLoading || !p) return <p className="text-sm text-slate-500">Carregando…</p>
  const podeEditar = tem('pedidos.editar') && (p.comprador === usuario?.id || tem('pedidos.ver_todos'))
  const atualizado = (novo: Pedido) => {
    qc.setQueryData(['pedido', id], novo)
    qc.invalidateQueries({ queryKey: ['auditoria', 'pedidocompra', id] })
    qc.invalidateQueries({ queryKey: ['pedidos'] })
  }

  return (
    <>
      <Link to="/pedidos" className="text-sm text-marca hover:underline">← Pedidos</Link>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
        <Titulo sub={`${p.fornecedor_nome ?? 'Fornecedor não identificado'} · ${p.projeto_nome ?? 'sem obra'} · ${FLUXOS[p.fluxo] ?? ''}`}>
          Pedido {p.numero} {p.exemplo && <Selo cor="azul">EXEMPLO</Selo>}
        </Titulo>
        <div className="flex flex-wrap gap-2">
          <SeloStatus mapa={APROVACAO} valor={p.status_aprovacao} />
          <SeloStatus mapa={ENTREGA} valor={p.status_entrega} />
          <SeloStatus mapa={NF} valor={p.status_nf} />
          {p.status_entrega !== 'ENTREGUE' && <SeloPrazo atrasado={p.atrasado} dias={p.dias_atraso} previsao={p.previsao_vigente} />}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Cartao titulo="Dados do pedido">
            <dl className="grid grid-cols-2 gap-4 md:grid-cols-3">
              <Info rotulo="Nº único (NUNOTA)" erp>{p.codigo_sankhya}</Info>
              <Info rotulo="TOP" erp>{p.top_codigo}</Info>
              <Info rotulo="Emissão" erp>{data(p.data_emissao)}</Info>
              <Info rotulo="Empresa" erp>{p.empresa_nome}</Info>
              <Info rotulo="Fornecedor" erp>{p.fornecedor_nome} {p.fornecedor_cnpj && <span className="text-slate-500">({p.fornecedor_cnpj})</span>}</Info>
              <Info rotulo="Obra / projeto" erp>{p.projeto_nome}</Info>
              <Info rotulo="Centro de custo" erp>{p.centro_custo_nome}</Info>
              <Info rotulo="Condição de pagamento" erp>{p.condicao_pagamento_nome}</Info>
              <Info rotulo="Valor total" erp>{moeda(p.valor_total)}</Info>
              <Info rotulo="Previsão de entrega" erp>{data(p.data_prevista_erp)}</Info>
              <Info rotulo="Aprovado em" erp>{dataHora(p.data_aprovacao)}</Info>
              <Info rotulo="Entregue em">{data(p.data_entrega_efetiva)}</Info>
              <Info rotulo="Comprador">
                {p.comprador_nome ?? <span className="text-orange-600">Não vinculado (cód. Sankhya {p.codigo_comprador_sankhya || '—'})</span>}
                {p.comprador_definido_manualmente && <span className="ml-1 text-xs text-slate-500">(definido pelo coordenador)</span>}
              </Info>
              <Info rotulo="Última sincronização">{dataHora(p.sincronizado_em)}</Info>
              <Info rotulo="Última atualização">{dataHora(p.atualizado_em)} {p.atualizado_por_nome && `· ${p.atualizado_por_nome}`}</Info>
            </dl>
            {p.observacoes_erp && <p className="mt-4 rounded bg-slate-50 p-3 text-sm text-slate-700"><strong>Observação do Sankhya:</strong> {p.observacoes_erp}</p>}
          </Cartao>

          <div className="mt-4 rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="flex gap-4 border-b border-slate-100 px-4">
              {(['itens', 'historico'] as const).map((a) => (
                <button key={a} onClick={() => setAba(a)} className={`py-3 text-sm ${aba === a ? 'border-b-2 border-marca font-medium text-marca' : 'text-slate-500'}`}>
                  {a === 'itens' ? `Itens (${p.itens.length})` : 'Histórico'}
                </button>
              ))}
            </div>
            <div className="p-4">{aba === 'itens' ? <Itens p={p} /> : <Historico id={p.id} />}</div>
          </div>
        </div>

        <div className="space-y-4">
          <Acompanhamento p={p} podeEditar={podeEditar} onSalvo={atualizado} />
          {tem('pedidos.atribuir') && <Reatribuir p={p} onSalvo={atualizado} />}
          <Cartao titulo="Follow-up">
            <p className="text-sm text-slate-500">Registro de contatos com o fornecedor, linha do tempo e próxima data de acompanhamento entram na Fase 2.</p>
          </Cartao>
        </div>
      </div>
    </>
  )
}

function Itens({ p }: { p: Pedido }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs uppercase text-slate-500">
          <tr>
            <th className="py-1 pr-3">#</th>
            <th className="py-1 pr-3">Produto</th>
            <th className="py-1 pr-3 text-right">Pedida</th>
            <th className="py-1 pr-3 text-right">Entregue</th>
            <th className="py-1 pr-3 text-right">Saldo</th>
            <th className="py-1 pr-3 text-right">Unitário</th>
            <th className="py-1 pr-3 text-right">Total</th>
            <th className="py-1">Situação</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {p.itens.map((i) => (
            <tr key={i.id}>
              <td className="py-1.5 pr-3 text-slate-400">{i.sequencia}</td>
              <td className="py-1.5 pr-3">
                {i.descricao}
                <div className="text-xs text-slate-400">cód. {i.produto_codigo ?? '—'} · {i.unidade}</div>
              </td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.quantidade_pedida)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.quantidade_entregue)}</td>
              <td className={`py-1.5 pr-3 text-right tabular-nums ${Number(i.saldo) > 0 ? 'font-semibold text-orange-600' : ''}`}>{numero(i.saldo)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{moeda(i.valor_unitario)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{moeda(i.valor_total)}</td>
              <td className="py-1.5"><SeloStatus mapa={ENTREGA} valor={i.status_item} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-xs text-slate-500">Conferência com recebimento e nota fiscal por item: Fase 2.</p>
    </div>
  )
}

function Acompanhamento({ p, podeEditar, onSalvo }: { p: Pedido; podeEditar: boolean; onSalvo: (x: Pedido) => void }) {
  const [obs, setObs] = useState(p.observacoes_internas)
  const [prev, setPrev] = useState(p.previsao_interna ?? '')
  const [just, setJust] = useState('')
  const [erro, setErro] = useState('')
  const mudouPrev = (prev || null) !== p.previsao_interna
  const salvar = useMutation({
    mutationFn: () =>
      enviar<Pedido>(`/pedidos/${p.id}/interno/`, { observacoes_internas: obs, previsao_interna: prev || null, ...(mudouPrev ? { justificativa: just } : {}) }, 'PATCH'),
    onSuccess: (n) => {
      setJust('')
      setErro('')
      onSalvo(n)
    },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <Cartao titulo="Acompanhamento interno">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
        <Campo rotulo="Previsão de entrega (follow-up)">
          <input type="date" className={classeInput} disabled={!podeEditar} value={prev} onChange={(e) => setPrev(e.target.value)} />
        </Campo>
        {mudouPrev && (
          <Campo rotulo="Justificativa da mudança (obrigatória)">
            <input className={classeInput} required value={just} onChange={(e) => setJust(e.target.value)} placeholder="Ex.: fornecedor informou atraso na fabricação" />
          </Campo>
        )}
        <Campo rotulo="Observações internas">
          <textarea className={classeInput} rows={3} disabled={!podeEditar} value={obs} onChange={(e) => setObs(e.target.value)} />
        </Campo>
        {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}
        {podeEditar ? (
          <Botao type="submit" disabled={salvar.isPending}>Salvar</Botao>
        ) : (
          <p className="text-xs text-slate-500">Somente o comprador responsável ou o coordenador atualiza este pedido.</p>
        )}
      </form>
    </Cartao>
  )
}

function Reatribuir({ p, onSalvo }: { p: Pedido; onSalvo: (x: Pedido) => void }) {
  const [comprador, setComprador] = useState('')
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const usuarios = useQuery({ queryKey: ['usuarios', ''], queryFn: () => api<Paginado<Usuario>>('/usuarios/?busca=') })
  const salvar = useMutation({
    mutationFn: () => enviar<Pedido>(`/pedidos/${p.id}/reatribuir/`, { comprador: Number(comprador), motivo }),
    onSuccess: (n) => { setMotivo(''); setComprador(''); setErro(''); onSalvo(n) },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <Cartao titulo="Trocar comprador responsável">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
        <select className={classeInput} required value={comprador} onChange={(e) => setComprador(e.target.value)}>
          <option value="">Selecione</option>
          {usuarios.data?.results.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.nome || u.email}</option>)}
        </select>
        <input className={classeInput} required placeholder="Motivo (obrigatório)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}
        <Botao type="submit" variante="secundario" disabled={salvar.isPending}>Reatribuir</Botao>
      </form>
    </Cartao>
  )
}

const ROTULOS: Record<string, string> = {
  status_aprovacao: 'Aprovação', status_entrega: 'Entrega', status_nf: 'NF', previsao_interna: 'Previsão interna',
  observacoes_internas: 'Observações internas', comprador: 'Comprador', data_prevista_erp: 'Previsão (Sankhya)',
  valor_total: 'Valor total', fluxo: 'Fluxo', data_aprovacao: 'Data de aprovação', data_entrega_efetiva: 'Data de entrega',
}

function Historico({ id }: { id: string }) {
  const h = useQuery({
    queryKey: ['auditoria', 'pedidocompra', id],
    queryFn: () => api<Paginado<RegistroAuditoria>>(`/auditoria/?entidade=pedidocompra&registro_id=${id}`),
  })
  if (!h.data?.results.length) return <p className="text-sm text-slate-500">Sem registros.</p>
  return (
    <ol className="space-y-3 border-l border-slate-200 pl-4 text-sm">
      {h.data.results.map((r) => (
        <li key={r.id}>
          <div className="text-xs text-slate-400">{dataHora(r.registrado_em)} · {r.usuario_nome}</div>
          {r.acao === 'CRIACAO' ? (
            <div>Pedido registrado no sistema</div>
          ) : (
            <div>
              <span className="font-medium">{ROTULOS[r.campo] ?? r.campo}</span>: {String(r.valor_anterior ?? '—')} → <strong>{String(r.valor_novo ?? '—')}</strong>
            </div>
          )}
          {r.motivo && <div className="text-slate-600">Justificativa: {r.motivo}</div>}
        </li>
      ))}
    </ol>
  )
}
