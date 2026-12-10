import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { api, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { data, SeloStatus, SITUACAO_REQUISICAO } from '../status'
import type { RequisicaoLista } from '../tipos'

interface Painel {
  por_situacao: { situacao: string; nome: string; quantidade: number }[]
  sem_comprador: number
  necessidade_vencida: number
  etapas: { etapa: string; nome: string; media_dias: number | null; quantidade: number }[]
}

// Requisições do Sankhya com a situação calculada pelos pedidos gerados e o tempo de cada etapa.
export default function Requisicoes() {
  const { tem } = useAuth()
  const opcoes = useOpcoes()
  const [params, setParams] = useSearchParams()
  const filtro = (k: string, padrao = '') => params.get(k) ?? padrao
  const mudar = (k: string, v: string) => { const p = new URLSearchParams(params); p.set(k, v); if (!v && k !== 'situacao') p.delete(k); p.delete('page'); setParams(p) }
  const pagina = Number(params.get('page') ?? 1)
  const q = params.toString()
  const lista = useQuery({ queryKey: ['requisicoes', q], queryFn: () => api<Paginado<RequisicaoLista>>(`/requisicoes/?${q}`) })
  const painel = useQuery({
    queryKey: ['requisicoes-painel', filtro('projeto')],
    queryFn: () => api<Painel>(`/requisicoes-painel/?projeto=${filtro('projeto')}`),
  })
  const hoje = new Date().toISOString().slice(0, 10)

  return (
    <>
      <Titulo sub="Lidas do Sankhya (TOPs de requisição) e ligadas aos pedidos gerados a partir delas. Tempo em dias úteis.">Requisições de compra</Titulo>
      {painel.data && (
        <div className="mb-4 grid gap-4 lg:grid-cols-3">
          <Cartao titulo="Situação">
            <div className="grid grid-cols-2 gap-2 text-sm">
              {painel.data.por_situacao.filter((s) => s.situacao !== 'CANCELADA').map((s) => (
                <button key={s.situacao} onClick={() => mudar('situacao', s.situacao)} className="flex items-center justify-between rounded px-2 py-1 text-left hover:bg-slate-50">
                  <SeloStatus mapa={SITUACAO_REQUISICAO} valor={s.situacao} />
                  <span className="font-semibold tabular-nums">{s.quantidade}</span>
                </button>
              ))}
            </div>
          </Cartao>
          <Cartao titulo="Tempo médio por etapa (últimos 6 meses)">
            <ul className="space-y-1.5 text-sm">
              {painel.data.etapas.map((e) => (
                <li key={e.etapa} className="flex justify-between">
                  <span className="text-slate-600">{e.nome}</span>
                  <span className="font-semibold tabular-nums">{e.media_dias === null ? '—' : `${e.media_dias.toLocaleString('pt-BR')} dias`}<span className="ml-1 text-xs font-normal text-slate-400">({e.quantidade})</span></span>
                </li>
              ))}
            </ul>
          </Cartao>
          <Cartao titulo="Atenção">
            <div className="space-y-2 text-sm">
              <button onClick={() => { const p = new URLSearchParams(params); p.set('situacao', 'abertas'); p.set('comprador', 'sem'); setParams(p) }} className="flex w-full justify-between rounded px-2 py-1 hover:bg-slate-50">
                <span>Abertas sem comprador</span><span className="font-semibold text-orange-700">{painel.data.sem_comprador}</span>
              </button>
              <div className="flex justify-between px-2 py-1"><span>Necessidade da obra já passou</span><span className="font-semibold text-red-700">{painel.data.necessidade_vencida}</span></div>
            </div>
          </Cartao>
        </div>
      )}
      <div className="mb-3 flex flex-wrap gap-2">
        <input className={`${classeInputLivre} w-64`} placeholder="Número, solicitante, item ou obra" defaultValue={filtro('busca')}
          onKeyDown={(e) => e.key === 'Enter' && mudar('busca', (e.target as HTMLInputElement).value)} aria-label="Buscar" />
        <select className={`${classeInputLivre} w-56`} value={filtro('situacao', 'abertas')} onChange={(e) => mudar('situacao', e.target.value)} aria-label="Situação">
          <option value="abertas">Abertas</option>
          {Object.entries(SITUACAO_REQUISICAO).map(([v, [r]]) => <option key={v} value={v}>{r}</option>)}
          <option value="todas">Todas</option>
        </select>
        <select className={`${classeInputLivre} w-56`} value={filtro('projeto')} onChange={(e) => mudar('projeto', e.target.value)} aria-label="Obra">
          <option value="">Todas as obras</option>
          {opcoes.data?.obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
        </select>
        <select className={`${classeInputLivre} w-52`} value={filtro('comprador')} onChange={(e) => mudar('comprador', e.target.value)} aria-label="Comprador">
          <option value="">Todos os compradores</option>
          <option value="meus">Minhas requisições</option>
          <option value="sem">Sem comprador</option>
          {tem('requisicoes.ver_todos') && opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
        </select>
      </div>
      <Cartao>
        {!lista.data ? <p className="text-sm text-slate-500">Carregando…</p> : !lista.data.results.length ? <p className="text-sm text-slate-500">Nenhuma requisição encontrada.</p> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr><th className="py-1 pr-3">Requisição</th><th className="py-1 pr-3">Obra</th><th className="py-1 pr-3">Solicitante</th><th className="py-1 pr-3">Emissão</th><th className="py-1 pr-3">Necessidade</th><th className="py-1 pr-3">Situação</th><th className="py-1">Comprador</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lista.data.results.map((r) => {
                    const vencida = r.data_necessidade && r.data_necessidade < hoje && !['ENTREGUE', 'CANCELADA', 'REPROVADA'].includes(r.situacao)
                    return (
                      <tr key={r.id} className="hover:bg-slate-50">
                        <td className="py-1.5 pr-3">
                          <Link to={`/requisicoes/${r.id}`} className="font-medium text-marca hover:underline">{r.numero}</Link>
                          {r.exemplo && <span className="ml-1"><Selo cor="amarelo">EXEMPLO</Selo></span>}
                          <div className="text-xs text-slate-400">TOP {r.top_codigo ?? '—'} · {r.qtd_itens ?? 0} {r.qtd_itens === 1 ? 'item' : 'itens'}</div>
                        </td>
                        <td className="py-1.5 pr-3">{r.projeto_nome ?? '—'}</td>
                        <td className="py-1.5 pr-3 text-slate-600">{r.solicitante_sankhya || '—'}</td>
                        <td className="py-1.5 pr-3">{data(r.data_emissao)}</td>
                        <td className={`py-1.5 pr-3 ${vencida ? 'font-medium text-red-700' : ''}`}>{data(r.data_necessidade)}</td>
                        <td className="py-1.5 pr-3"><SeloStatus mapa={SITUACAO_REQUISICAO} valor={r.situacao} /></td>
                        <td className="py-1.5">{r.comprador_nome ?? <span className="text-orange-700">Sem comprador</span>}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-between text-sm text-slate-500">
              <span>{lista.data.count} requisições</span>
              <div className="flex gap-2">
                <Botao variante="secundario" disabled={!lista.data.previous} onClick={() => mudar('page', String(pagina - 1))}>Anterior</Botao>
                <Botao variante="secundario" disabled={!lista.data.next} onClick={() => mudar('page', String(pagina + 1))}>Próxima</Botao>
              </div>
            </div>
          </>
        )}
      </Cartao>
    </>
  )
}
