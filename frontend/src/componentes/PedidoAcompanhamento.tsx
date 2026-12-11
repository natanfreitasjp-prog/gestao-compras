import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, enviar } from '../api'
import { CRITICIDADE, data, moeda, numero, SeloCriticidade, SeloStatus, ENTREGA } from '../status'
import type { Divergencia, Followup, LinhaConferencia, PedidoDetalhe as Pedido, Recebimento } from '../tipos'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, dataHora, Selo } from './ui'

const CANAIS: Record<string, string> = { TELEFONE: 'Telefone', EMAIL: 'E-mail', WHATSAPP: 'WhatsApp', PRESENCIAL: 'Presencial / visita', OUTRO: 'Outro' }

function useAtualizarPedido(id: string) {
  const qc = useQueryClient()
  return () => {
    for (const k of [['pedido', id], ['followups', id], ['conferencia', id], ['recebimentos', id], ['fila'], ['notificacoes']]) qc.invalidateQueries({ queryKey: k })
  }
}

// ---------------- follow-up: formulário + linha do tempo ----------------
export function Followups({ p, podeRegistrar }: { p: Pedido; podeRegistrar: boolean }) {
  const atualizar = useAtualizarPedido(p.id)
  const lista = useQuery({ queryKey: ['followups', p.id], queryFn: () => api<Followup[]>(`/pedidos/${p.id}/followups/`) })
  const vazio = { canal: 'TELEFONE', retorno: '', fornecedor_retornou: true, dificuldade: '', previsao_nova: '', justificativa: '', proxima_data: '' }
  const [f, setF] = useState(vazio)
  const [itens, setItens] = useState<string[]>([])
  const [aberto, setAberto] = useState(false)
  const [erro, setErro] = useState('')
  const mudou = !!f.previsao_nova && f.previsao_nova !== p.previsao_vigente
  const salvar = useMutation({
    mutationFn: () => enviar(`/pedidos/${p.id}/followups/`, { ...f, previsao_nova: f.previsao_nova || null, proxima_data: f.proxima_data || null, itens }),
    onSuccess: () => { setF(vazio); setItens([]); setAberto(false); setErro(''); atualizar() },
    onError: (e: Error) => setErro(e.message),
  })
  const hoje = new Date().toISOString().slice(0, 10)
  const campo = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })

  return (
    <Cartao titulo="Follow-up" acoes={podeRegistrar && !p.status_entrega.startsWith('ENTREGUE') && <Botao variante="secundario" onClick={() => setAberto(!aberto)}>{aberto ? 'Fechar' : 'Registrar'}</Botao>}>
      <p className="mb-3 text-sm">
        Próximo acompanhamento:{' '}
        <strong className={p.proximo_followup && p.proximo_followup < hoje ? 'text-red-700' : ''}>{data(p.proximo_followup)}</strong>
      </p>
      {aberto && (
        <form className="mb-4 space-y-3 rounded-md bg-slate-50 p-3" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
          <div className="grid grid-cols-2 gap-2">
            <Campo rotulo="Canal">
              <select className={classeInput} value={f.canal} onChange={campo('canal')}>{Object.entries(CANAIS).map(([v, r]) => <option key={v} value={v}>{r}</option>)}</select>
            </Campo>
            <Campo rotulo="Fornecedor retornou?">
              <select className={classeInput} value={f.fornecedor_retornou ? 's' : 'n'} onChange={(e) => setF({ ...f, fornecedor_retornou: e.target.value === 's' })}>
                <option value="s">Sim</option><option value="n">Não, sem retorno</option>
              </select>
            </Campo>
          </div>
          <Campo rotulo="Retorno / descrição do contato"><textarea required rows={2} className={classeInput} value={f.retorno} onChange={campo('retorno')} /></Campo>
          <Campo rotulo="Dificuldade encontrada (opcional)"><input className={classeInput} value={f.dificuldade} onChange={campo('dificuldade')} /></Campo>
          <div className="grid grid-cols-2 gap-2">
            <Campo rotulo="Nova previsão de entrega"><input type="date" className={classeInput} value={f.previsao_nova} onChange={campo('previsao_nova')} /></Campo>
            <Campo rotulo="Próximo follow-up"><input type="date" min={hoje} className={classeInput} value={f.proxima_data} onChange={campo('proxima_data')} /></Campo>
          </div>
          {mudou && <Campo rotulo="Justificativa da nova previsão (obrigatória)"><input required className={classeInput} value={f.justificativa} onChange={campo('justificativa')} /></Campo>}
          {p.itens.length > 1 && (
            <div className="text-sm">
              <span className="mb-1 block font-medium text-slate-700">Somente estes itens (opcional)</span>
              {p.itens.filter((i) => Number(i.saldo) > 0).map((i) => (
                <label key={i.id} className="flex items-center gap-2">
                  <input type="checkbox" checked={itens.includes(i.id)} onChange={() => setItens(itens.includes(i.id) ? itens.filter((x) => x !== i.id) : [...itens, i.id])} />
                  #{i.sequencia} {i.descricao}
                </label>
              ))}
            </div>
          )}
          <p className="text-xs text-slate-500">Sem data de próximo follow-up, o sistema agenda pela criticidade do pedido.</p>
          {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}
          <Botao type="submit" disabled={salvar.isPending}>Salvar follow-up</Botao>
        </form>
      )}
      {!lista.data?.length ? <p className="text-sm text-slate-500">Nenhum follow-up registrado.</p> : (
        <ol className="space-y-3 border-l border-slate-200 pl-4 text-sm">
          {lista.data.map((x) => (
            <li key={x.id}>
              <div className="text-xs text-slate-400">{dataHora(x.registrado_em)} · {x.usuario_nome} · {x.canal_nome}</div>
              <div className="flex flex-wrap gap-1.5 py-0.5">
                {!x.fornecedor_retornou && <Selo cor="laranja">Sem retorno</Selo>}
                {x.mudou_previsao && <Selo cor="amarelo">Previsão {data(x.previsao_anterior)} → {data(x.previsao_nova)}</Selo>}
                {x.itens.length > 0 && <Selo>{x.itens.length} item(ns)</Selo>}
              </div>
              <div className="whitespace-pre-line text-slate-800">{x.retorno}</div>
              {x.dificuldade && <div className="text-slate-600">Dificuldade: {x.dificuldade}</div>}
              {x.justificativa && <div className="text-slate-600">Justificativa: {x.justificativa}</div>}
              {x.proxima_data && <div className="text-xs text-slate-500">Próximo: {data(x.proxima_data)}</div>}
            </li>
          ))}
        </ol>
      )}
    </Cartao>
  )
}

// ---------------- criticidade (coordenador) ----------------
export function Criticidade({ p, podeAlterar }: { p: Pedido; podeAlterar: boolean }) {
  const atualizar = useAtualizarPedido(p.id)
  const [nivel, setNivel] = useState(p.criticidade_manual)
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const salvar = useMutation({
    mutationFn: () => enviar(`/pedidos/${p.id}/criticidade/`, { nivel, motivo }),
    onSuccess: () => { setMotivo(''); setErro(''); atualizar() },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <Cartao titulo="Criticidade">
      <p className="text-sm">
        Vigente: <SeloCriticidade valor={p.criticidade_vigente} />{' '}
        <span className="text-xs text-slate-500">{p.criticidade_manual ? `(definida pelo coordenador; calculada: ${CRITICIDADE[p.criticidade]?.[0] ?? '—'})` : '(calculada pelo prazo, impacto e retorno do fornecedor)'}</span>
      </p>
      {podeAlterar && (
        <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
          <select className={classeInput} value={nivel} onChange={(e) => setNivel(e.target.value)} aria-label="Criticidade manual">
            <option value="">Automática</option>
            {Object.entries(CRITICIDADE).map(([v, [r]]) => <option key={v} value={v}>{r}</option>)}
          </select>
          <input required className={classeInput} placeholder="Motivo (obrigatório)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          {erro && <p className="text-xs text-red-700">{erro}</p>}
          <Botao type="submit" variante="secundario" disabled={salvar.isPending}>Salvar</Botao>
        </form>
      )}
    </Cartao>
  )
}

export function DirecionarTarefa({ p }: { p: Pedido }) {
  return (
    <Cartao titulo="Tarefa para o comprador">
      <p className="mb-2 text-sm text-slate-600">Direcione uma tarefa de acompanhamento deste pedido, com prazo e exigência de follow-up.</p>
      <Link className="text-sm font-medium text-marca hover:underline" to={`/tarefas?pedido=${p.id}&numero=${encodeURIComponent(p.numero)}`}>Direcionar tarefa →</Link>
    </Cartao>
  )
}

// ---------------- itens com recebimento físico ----------------
export function ItensComRecebimento({ p, podeReceber }: { p: Pedido; podeReceber: boolean }) {
  const atualizar = useAtualizarPedido(p.id)
  const recs = useQuery({ queryKey: ['recebimentos', p.id], queryFn: () => api<Recebimento[]>(`/pedidos/${p.id}/recebimentos/`) })
  const [item, setItem] = useState('')
  const [qtd, setQtd] = useState('')
  const [dia, setDia] = useState(new Date().toISOString().slice(0, 10))
  const [obs, setObs] = useState('')
  const [erro, setErro] = useState('')
  const salvar = useMutation({
    mutationFn: () => enviar(`/pedidos/${p.id}/recebimentos/`, { item, quantidade: qtd, data_recebimento: dia, observacao: obs }),
    onSuccess: () => { setItem(''); setQtd(''); setObs(''); setErro(''); atualizar() },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-xs uppercase text-slate-500">
          <tr>
            <th className="py-1 pr-3">#</th><th className="py-1 pr-3">Produto</th><th className="py-1 pr-3 text-right">Pedida</th>
            <th className="py-1 pr-3 text-right" title="Quantidade já coberta por nota fiscal lançada">{p.origem === 'MANUAL' ? 'Em NF' : 'Atendida ERP'}</th>
            <th className="py-1 pr-3 text-right" title="Recebimento físico registrado aqui">Recebida</th>
            <th className="py-1 pr-3 text-right">Saldo</th><th className="py-1 pr-3 text-right">Unitário</th>
            <th className="py-1 pr-3">Previsão</th><th className="py-1">Situação</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {p.itens.map((i) => (
            <tr key={i.id}>
              <td className="py-1.5 pr-3 text-slate-400">{i.sequencia}</td>
              <td className="py-1.5 pr-3">{i.descricao}<div className="text-xs text-slate-400">cód. {i.produto_codigo ?? '—'} · {i.unidade}</div></td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.quantidade_pedida)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.quantidade_entregue)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.quantidade_recebida_fisica)}</td>
              <td className={`py-1.5 pr-3 text-right tabular-nums ${Number(i.saldo) > 0 ? 'font-semibold text-orange-600' : ''}`}>{numero(i.saldo)}</td>
              <td className="py-1.5 pr-3 text-right tabular-nums">{moeda(i.valor_unitario)}</td>
              <td className="py-1.5 pr-3">{data(i.previsao_interna ?? p.previsao_vigente)}</td>
              <td className="py-1.5"><SeloStatus mapa={ENTREGA} valor={i.status_item} /></td>
            </tr>
          ))}
        </tbody>
      </table>
      {podeReceber && p.itens.some((i) => Number(i.saldo) > 0) && (
        <form className="mt-4 flex flex-wrap items-end gap-2 rounded-md bg-slate-50 p-3" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
          <span className="w-full text-sm font-medium text-slate-700">Registrar recebimento físico (material chegou, NF ainda não lançada)</span>
          <select required className={`${classeInputLivre} w-64`} value={item} onChange={(e) => setItem(e.target.value)} aria-label="Item">
            <option value="">Item</option>
            {p.itens.filter((i) => Number(i.saldo) > 0).map((i) => <option key={i.id} value={i.id}>#{i.sequencia} {i.descricao} (saldo {numero(i.saldo)})</option>)}
          </select>
          <input required type="number" step="any" min="0" className={`${classeInputLivre} w-28`} placeholder="Qtd." value={qtd} onChange={(e) => setQtd(e.target.value)} />
          <input required type="date" className={`${classeInputLivre} w-40`} value={dia} onChange={(e) => setDia(e.target.value)} />
          <input className={`${classeInputLivre} flex-1`} placeholder="Observação" value={obs} onChange={(e) => setObs(e.target.value)} />
          <Botao type="submit" disabled={salvar.isPending}>Registrar</Botao>
          {erro && <p className="w-full text-xs text-red-700">{erro}</p>}
        </form>
      )}
      {!!recs.data?.length && (
        <div className="mt-4">
          <h3 className="mb-1 text-xs font-semibold uppercase text-slate-500">Recebimentos registrados</h3>
          <ul className="text-sm">
            {recs.data.map((r) => <li key={r.id} className="py-0.5">{data(r.data_recebimento)} · #{r.item_sequencia} {r.item_descricao}: <strong>{numero(r.quantidade)}</strong> · {r.usuario_nome}{r.observacao && ` · ${r.observacao}`}</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}

// ---------------- conferência pedido × recebimento × NF ----------------
export function Conferencia({ p, podeJustificar }: { p: Pedido; podeJustificar: boolean }) {
  const q = useQuery({ queryKey: ['conferencia', p.id], queryFn: () => api<{ itens: LinhaConferencia[]; divergencias: Divergencia[] }>(`/pedidos/${p.id}/conferencia/`) })
  if (!q.data) return <p className="text-sm text-slate-500">Carregando…</p>
  return (
    <div className="space-y-4">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-500">
            <tr><th className="py-1 pr-3">#</th><th className="py-1 pr-3">Produto</th><th className="py-1 pr-3 text-right">Pedido</th><th className="py-1 pr-3 text-right">Recebido</th><th className="py-1 pr-3 text-right">Em NF</th><th className="py-1">Notas</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {q.data.itens.map((l) => {
              const semNf = Number(l.recebido_fisico) > Number(l.em_nf)
              return (
                <tr key={l.item}>
                  <td className="py-1.5 pr-3 text-slate-400">{l.sequencia}</td>
                  <td className="py-1.5 pr-3">{l.descricao}<div className="text-xs text-slate-400">{l.unidade} · {moeda(l.valor_unitario)}</div></td>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{numero(l.pedido)}</td>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{numero(l.recebido_fisico)}</td>
                  <td className={`py-1.5 pr-3 text-right tabular-nums ${semNf ? 'font-semibold text-orange-600' : ''}`}>{numero(l.em_nf)}</td>
                  <td className="py-1.5 text-xs">
                    {l.notas.length === 0 ? <span className="text-slate-400">Nenhuma NF</span> : l.notas.map((n, k) => (
                      <div key={k}>NF {n.nota} (TOP {n.top ?? '—'}) · {data(n.data)} · {numero(n.quantidade)} {n.unidade} × {moeda(n.valor_unitario)} {!n.confirmada && <Selo cor="amarelo">não confirmada</Selo>}</div>
                    ))}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div>
        <h3 className="mb-2 text-xs font-semibold uppercase text-slate-500">Divergências</h3>
        {!q.data.divergencias.length ? <p className="text-sm text-slate-500">Nenhuma divergência entre pedido, recebimento e NF.</p> : (
          <ul className="divide-y divide-slate-100">{q.data.divergencias.map((d) => <LinhaDivergencia key={d.id} d={d} pedidoId={p.id} podeJustificar={podeJustificar} />)}</ul>
        )}
      </div>
    </div>
  )
}

function LinhaDivergencia({ d, pedidoId, podeJustificar }: { d: Divergencia; pedidoId: string; podeJustificar: boolean }) {
  const atualizar = useAtualizarPedido(pedidoId)
  const [texto, setTexto] = useState('')
  const [erro, setErro] = useState('')
  const m = useMutation({ mutationFn: () => enviar(`/divergencias/${d.id}/justificar/`, { justificativa: texto }), onSuccess: () => { setErro(''); atualizar() }, onError: (e: Error) => setErro(e.message) })
  const cor = d.status === 'ABERTA' ? 'vermelho' : d.status === 'JUSTIFICADA' ? 'amarelo' : 'verde'
  return (
    <li className="py-2 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Selo cor={cor}>{d.status === 'ABERTA' ? 'Aberta' : d.status === 'JUSTIFICADA' ? 'Justificada' : 'Resolvida'}</Selo>
        <span className="font-medium">{d.tipo_nome}</span>
        {d.item_sequencia && <span className="text-slate-500">item #{d.item_sequencia}</span>}
        {d.nota_numero && <span className="text-slate-500">NF {d.nota_numero}</span>}
      </div>
      {(d.esperado || d.encontrado) && <div className="text-slate-600">Esperado: {d.esperado || '—'} · Encontrado: {d.encontrado || '—'}</div>}
      {d.justificativa && <div className="text-slate-600">Justificativa: {d.justificativa}</div>}
      {d.status === 'ABERTA' && podeJustificar && (
        <form className="mt-1 flex gap-2" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
          <input required className={classeInput} placeholder="Justificativa (ou corrija no Sankhya)" value={texto} onChange={(e) => setTexto(e.target.value)} />
          <Botao type="submit" variante="secundario" disabled={m.isPending}>Justificar</Botao>
        </form>
      )}
      {erro && <p className="text-xs text-red-700">{erro}</p>}
    </li>
  )
}
