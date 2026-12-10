import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, enviar } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInput, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { APROVACAO, data, ENTREGA, numero, SeloStatus, SITUACAO_REQUISICAO } from '../status'
import type { Etapa, RequisicaoDetalhe as Req } from '../tipos'

export default function RequisicaoDetalhe() {
  const { id } = useParams()
  const { tem, usuario } = useAuth()
  const qc = useQueryClient()
  const r = useQuery({ queryKey: ['requisicao', id], queryFn: () => api<Req>(`/requisicoes/${id}/`) })
  const atualizar = (n: Req) => { qc.setQueryData(['requisicao', id], n); qc.invalidateQueries({ queryKey: ['requisicoes'] }) }
  if (!r.data) return <p className="text-sm text-slate-500">{r.error ? (r.error as Error).message : 'Carregando…'}</p>
  const x = r.data
  const podeAnotar = x.comprador === usuario?.id || tem('requisicoes.ver_todos')

  return (
    <>
      <div className="mb-2 text-sm"><Link to="/requisicoes" className="text-marca hover:underline">← Requisições</Link></div>
      <Titulo sub={<>{x.projeto_nome ?? 'Obra não informada'} · solicitada por {x.solicitante_sankhya || '—'} em {data(x.data_emissao)}{x.exemplo && <> · <Selo cor="amarelo">EXEMPLO</Selo></>}</>}>
        Requisição {x.numero}
      </Titulo>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <SeloStatus mapa={SITUACAO_REQUISICAO} valor={x.situacao} />
        <SeloStatus mapa={APROVACAO} valor={x.status_aprovacao} />
        {x.data_necessidade && <span className="text-sm text-slate-600">Necessidade da obra: <b>{data(x.data_necessidade)}</b></span>}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Cartao titulo="Tempo por etapa (dias úteis)"><Etapas etapas={x.etapas} /></Cartao>
          <Cartao titulo={`Itens (${x.itens.length})`}>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1 pr-3">#</th><th className="py-1 pr-3">Item</th><th className="py-1 pr-3 text-right">Qtd.</th><th className="py-1">Pedido(s)</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {x.itens.map((i) => (
                    <tr key={i.id} className={i.cancelado ? 'text-slate-400 line-through' : ''}>
                      <td className="py-1.5 pr-3">{i.sequencia}</td>
                      <td className="py-1.5 pr-3">{i.descricao}{i.produto_codigo && <span className="ml-1 text-xs text-slate-400">({i.produto_codigo})</span>}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.quantidade)} {i.unidade}</td>
                      <td className="py-1.5">
                        {i.pedidos.length ? i.pedidos.map((p) => (
                          <div key={`${p.pedido}-${p.sequencia}`} className="flex items-center gap-2">
                            <Link to={`/pedidos/${p.pedido}`} className="text-marca hover:underline">{p.numero}</Link>
                            <SeloStatus mapa={ENTREGA} valor={p.status_entrega} />
                          </div>
                        )) : <span className="text-orange-700">Ainda sem pedido</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Cartao>
          <Cartao titulo={`Pedidos gerados (${x.pedidos.length})`}>
            {!x.pedidos.length ? <p className="text-sm text-slate-500">Nenhum pedido ligado a esta requisição no Sankhya.</p> : (
              <ul className="divide-y divide-slate-100 text-sm">
                {x.pedidos.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center gap-2 py-1.5">
                    <Link to={`/pedidos/${p.id}`} className="font-medium text-marca hover:underline">{p.numero}</Link>
                    <span className="text-slate-600">{p.fornecedor || '—'}</span>
                    <span className="text-xs text-slate-400">emitido {data(p.data_emissao)} · previsão {data(p.previsao_vigente)} · {p.comprador_nome || 'sem comprador'}</span>
                    <span className="ml-auto flex gap-1"><SeloStatus mapa={APROVACAO} valor={p.status_aprovacao} /><SeloStatus mapa={ENTREGA} valor={p.status_entrega} /></span>
                  </li>
                ))}
              </ul>
            )}
          </Cartao>
        </div>
        <div className="space-y-4">
          <Cartao titulo="Comprador">
            <p className="text-sm">{x.comprador_nome ?? <span className="text-orange-700">Ainda sem comprador</span>}</p>
            <p className="mt-1 text-xs text-slate-400">Assumido automaticamente do pedido gerado, quando houver.</p>
            {tem('requisicoes.atribuir') && <Atribuir req={x} onFeito={atualizar} />}
          </Cartao>
          <Cartao titulo="Observações">
            {x.observacoes_erp && <p className="mb-2 whitespace-pre-line text-sm text-slate-600"><span className="text-xs font-medium uppercase text-slate-400">Sankhya: </span>{x.observacoes_erp}</p>}
            {podeAnotar ? <Anotar req={x} onFeito={atualizar} /> : <p className="whitespace-pre-line text-sm">{x.observacoes_internas || '—'}</p>}
          </Cartao>
        </div>
      </div>
    </>
  )
}

export function Etapas({ etapas }: { etapas: Etapa[] }) {
  return (
    <ol className="grid gap-2 sm:grid-cols-4">
      {etapas.map((e) => (
        <li key={e.etapa} className={`rounded-md border p-3 text-sm ${e.em_andamento ? 'border-blue-300 bg-blue-50' : e.fim ? 'border-green-200 bg-green-50' : 'border-slate-200 bg-slate-50 text-slate-400'}`}>
          <div className="text-xs font-medium uppercase">{e.nome}</div>
          <div className="mt-1 text-lg font-semibold tabular-nums">{e.dias === null ? '—' : `${e.dias} ${e.dias === 1 ? 'dia' : 'dias'}`}</div>
          <div className="text-xs">{e.inicio ? `${data(e.inicio)} → ${e.fim ? data(e.fim) : 'em andamento'}` : 'não iniciada'}</div>
        </li>
      ))}
    </ol>
  )
}

function Atribuir({ req, onFeito }: { req: Req; onFeito: (r: Req) => void }) {
  const opcoes = useOpcoes()
  const [novo, setNovo] = useState(req.comprador ? String(req.comprador) : '')
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: () => enviar<Req>(`/requisicoes/${req.id}/atribuir/`, { comprador: novo ? Number(novo) : null }),
    onSuccess: (r) => { setErro(''); onFeito(r) },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <form className="mt-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      <select className={`${classeInputLivre} flex-1`} value={novo} onChange={(e) => setNovo(e.target.value)} aria-label="Comprador">
        <option value="">Sem comprador</option>
        {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
      </select>
      <Botao type="submit" variante="secundario" disabled={m.isPending}>Atribuir</Botao>
      {erro && <p className="text-xs text-red-700">{erro}</p>}
    </form>
  )
}

function Anotar({ req, onFeito }: { req: Req; onFeito: (r: Req) => void }) {
  const [texto, setTexto] = useState(req.observacoes_internas)
  const m = useMutation({ mutationFn: () => enviar<Req>(`/requisicoes/${req.id}/observacoes/`, { observacoes_internas: texto }), onSuccess: onFeito })
  return (
    <form onSubmit={(e) => { e.preventDefault(); m.mutate() }} className="space-y-2">
      <textarea rows={3} className={classeInput} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Anotações internas da compra" aria-label="Observações internas" />
      <Botao type="submit" variante="secundario" disabled={m.isPending || texto === req.observacoes_internas}>Salvar</Botao>
    </form>
  )
}
