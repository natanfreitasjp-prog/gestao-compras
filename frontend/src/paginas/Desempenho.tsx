import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import type { IndicadoresComprador, ItemCatalogo, MetaProgresso } from '../tipos'

export interface Painel {
  de: string; ate: string; catalogo: ItemCatalogo[]; pesos: Record<string, number>
  compradores: IndicadoresComprador[]; metas: MetaProgresso[]; equipe: number
}

export function valorFmt(v: unknown, tipo: string) {
  if (v === null || v === undefined || v === '') return '—'
  const n = Number(v)
  if (tipo === 'pct') return `${n.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%`
  if (tipo === 'horas') return `${n.toLocaleString('pt-BR', { maximumFractionDigits: 1 })} h`
  return n.toLocaleString('pt-BR', { maximumFractionDigits: 2 })
}

export function corNota(n: number | null) {
  if (n === null) return 'text-slate-400'
  return n >= 85 ? 'text-green-700' : n >= 70 ? 'text-yellow-700' : 'text-red-700'
}

// Data local (não UTC) em AAAA-MM-DD: à noite no Brasil o UTC já é o dia seguinte.
const isoLocal = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

export function usePeriodo() {
  const [de, setDe] = useState(() => isoLocal(new Date(Date.now() - 30 * 86400000)))
  const [ate, setAte] = useState(() => isoLocal(new Date()))
  const campos = (
    <div className="flex flex-wrap items-end gap-3 text-sm">
      <label>De <input type="date" className={`${classeInputLivre} w-40`} value={de} onChange={(e) => setDe(e.target.value)} /></label>
      <label>Até <input type="date" className={`${classeInputLivre} w-40`} value={ate} onChange={(e) => setAte(e.target.value)} /></label>
    </div>
  )
  return { de, ate, campos }
}

const COLUNAS = ['followups_em_dia_pct', 'qualidade_followup_pct', 'tarefas_no_prazo_pct', 'entregas_no_prazo_pct', 'previsao_confiavel_pct',
  'atrasos_tratados_pct', 'pedidos_abertos', 'followups_registrados', 'followups_vencidos', 'pedidos_atrasados', 'tarefas_concluidas',
  'tarefas_atrasadas', 'fornecedores_prospectados', 'cadastros_completos', 'avisos_escalados']

// Indicadores da equipe: comparativo com nota e ranking, metas e pesos (coordenador).
export default function Desempenho() {
  const { tem, usuario } = useAuth()
  const [aba, setAba] = useState('ranking')
  const { de, ate, campos } = usePeriodo()
  const q = useQuery({ queryKey: ['indicadores', de, ate], queryFn: () => api<Painel>(`/indicadores/painel/?de=${de}&ate=${ate}`) })
  if (!tem('indicadores.ver_todos')) return <Navigate to={`/indicadores/${usuario?.id}`} replace />
  const cat = Object.fromEntries((q.data?.catalogo ?? []).map((c) => [c.chave, c]))
  const abas = [['ranking', 'Comparativo e ranking'], ['metas', 'Metas'], ...(tem('indicadores.configurar') ? [['pesos', 'Pesos da nota']] : [])]

  return (
    <>
      <Titulo sub="Nota de 0 a 100 que combina prazo, qualidade do follow-up, tarefas e reação a atrasos. Quantidade de registros sozinha não conta.">Desempenho dos compradores</Titulo>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div className="flex gap-2">
          {abas.map(([v, r]) => <button key={v} onClick={() => setAba(v)} className={`rounded-full px-3 py-1 text-sm ${aba === v ? 'bg-marca text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{r}</button>)}
        </div>
        {aba === 'ranking' && campos}
      </div>
      {aba === 'ranking' && (
        <Cartao>
          {!q.data ? <p className="text-sm text-slate-500">Carregando…</p> : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs text-slate-500">
                  <tr>
                    <th className="py-1 pr-3">#</th><th className="py-1 pr-3">Comprador</th><th className="py-1 pr-3 text-right">Nota</th>
                    {COLUNAS.map((k) => <th key={k} className={`py-1 pr-3 text-right font-medium ${cat[k]?.na_nota ? 'text-marca' : ''}`} title={cat[k]?.na_nota ? 'Entra na nota' : ''}>{cat[k]?.nome}</th>)}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {q.data.compradores.map((c) => (
                    <tr key={c.usuario} className="hover:bg-slate-50">
                      <td className="py-1.5 pr-3 tabular-nums text-slate-500">{c.posicao ?? '—'}</td>
                      <td className="py-1.5 pr-3 font-medium"><Link to={`/indicadores/${c.usuario}`} className="text-marca hover:underline">{c.nome}</Link></td>
                      <td className={`py-1.5 pr-3 text-right text-base font-semibold tabular-nums ${corNota(c.nota)}`}>{valorFmt(c.nota, 'qtd')}</td>
                      {COLUNAS.map((k) => {
                        const v = c[k] as number | null
                        const ruim = v !== null && ((cat[k]?.tipo === 'pct' && v < 80) || (cat[k]?.sentido === -1 && cat[k]?.tipo === 'qtd' && v > 0))
                        return <td key={k} className={`py-1.5 pr-3 text-right tabular-nums ${ruim ? 'font-semibold text-red-700' : ''}`}>{valorFmt(v, cat[k]?.tipo ?? 'qtd')}</td>
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 text-xs text-slate-500">Colunas em azul entram na nota. Indicador sem base no período (ex.: nenhuma entrega) fica de fora e os pesos dos outros são redistribuídos.</p>
            </div>
          )}
        </Cartao>
      )}
      {aba === 'metas' && <Metas catalogo={q.data?.catalogo ?? []} />}
      {aba === 'pesos' && <Pesos />}
    </>
  )
}

export function BarrasMetas({ metas }: { metas: MetaProgresso[] }) {
  if (!metas.length) return <p className="text-sm text-slate-500">Nenhuma meta para este mês.</p>
  return (
    <ul className="space-y-3 text-sm">
      {metas.map((m) => (
        <li key={m.id}>
          <div className="flex justify-between gap-2">
            <span><b>{m.nome}</b> · {m.indicador_nome}</span>
            <span className="tabular-nums">{valorFmt(m.valor, m.tipo)} {m.sentido < 0 ? 'máx.' : 'de'} {valorFmt(m.alvo, m.tipo)}
              {m.atingida === true && <span className="ml-1"><Selo cor="verde">Atingida</Selo></span>}</span>
          </div>
          <div className="mt-1 h-2 rounded bg-slate-100"><div className={`h-2 rounded ${m.atingida ? 'bg-green-500' : 'bg-marca'}`} style={{ width: `${m.pct ?? 0}%` }} /></div>
        </li>
      ))}
    </ul>
  )
}

interface MetaCadastro { id: string; usuario: number | null; usuario_nome: string | null; indicador: string; indicador_nome: string; mes: string; alvo: string; ativo: boolean; observacao: string }

function Metas({ catalogo }: { catalogo: ItemCatalogo[] }) {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const opcoes = useOpcoes()
  const [mes, setMes] = useState(() => isoLocal(new Date()).slice(0, 7))
  const progresso = useQuery({
    queryKey: ['metas-progresso', mes],
    queryFn: () => { const [a, m] = mes.split('-').map(Number); const fim = isoLocal(new Date(a, m, 0)); return api<Painel>(`/indicadores/painel/?de=${mes}-01&ate=${fim}`) },
  })
  const cadastro = useQuery({ queryKey: ['metas-cadastro', mes], queryFn: () => api<Paginado<MetaCadastro>>(`/metas-indicadores/?mes=${mes}`) })
  const [f, setF] = useState({ usuario: '', indicador: 'followups_em_dia_pct', alvo: '', observacao: '' })
  const [erro, setErro] = useState('')
  const atualizar = () => { qc.invalidateQueries({ queryKey: ['metas-progresso'] }); qc.invalidateQueries({ queryKey: ['metas-cadastro'] }); qc.invalidateQueries({ queryKey: ['indicadores'] }) }
  const criar = useMutation({
    mutationFn: () => enviar('/metas-indicadores/', { ...f, usuario: f.usuario ? Number(f.usuario) : null, mes: `${mes}-01` }),
    onSuccess: () => { setF({ ...f, alvo: '', observacao: '' }); setErro(''); atualizar() },
    onError: (e: Error) => setErro(e.message),
  })
  const desativar = useMutation({ mutationFn: (m: MetaCadastro) => enviar(`/metas-indicadores/${m.id}/`, { ativo: !m.ativo }, 'PATCH'), onSuccess: atualizar })
  const metas = catalogo.filter((c) => c.sentido !== 0)
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Cartao titulo="Progresso das metas" acoes={<input type="month" className={`${classeInputLivre} w-40`} value={mes} onChange={(e) => setMes(e.target.value)} aria-label="Mês" />}>
        {progresso.data ? <BarrasMetas metas={progresso.data.metas} /> : <p className="text-sm text-slate-500">Carregando…</p>}
      </Cartao>
      <Cartao titulo="Metas cadastradas">
        <ul className="mb-3 divide-y divide-slate-100 text-sm">
          {cadastro.data?.results.map((m) => (
            <li key={m.id} className={`flex items-center justify-between gap-2 py-1.5 ${m.ativo ? '' : 'text-slate-400 line-through'}`}>
              <span><b>{m.usuario_nome ?? 'Equipe'}</b> · {m.indicador_nome}: {valorFmt(Number(m.alvo), catalogo.find((c) => c.chave === m.indicador)?.tipo ?? 'qtd')}{m.observacao && <span className="text-xs text-slate-400"> ({m.observacao})</span>}</span>
              {tem('indicadores.configurar') && <Botao variante="secundario" onClick={() => desativar.mutate(m)}>{m.ativo ? 'Desativar' : 'Reativar'}</Botao>}
            </li>
          ))}
          {cadastro.data && !cadastro.data.results.length && <li className="py-1.5 text-slate-500">Nenhuma meta neste mês.</li>}
        </ul>
        {tem('indicadores.configurar') && (
          <form className="grid gap-2 border-t border-slate-100 pt-3 md:grid-cols-2" onSubmit={(e) => { e.preventDefault(); criar.mutate() }}>
            <Campo rotulo="Para quem">
              <select className={classeInput} value={f.usuario} onChange={(e) => setF({ ...f, usuario: e.target.value })}>
                <option value="">Equipe (meta coletiva)</option>
                {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Indicador">
              <select className={classeInput} value={f.indicador} onChange={(e) => setF({ ...f, indicador: e.target.value })}>
                {metas.map((c) => <option key={c.chave} value={c.chave}>{c.nome}{c.sentido < 0 ? ' (máximo)' : ''}</option>)}
              </select>
            </Campo>
            <Campo rotulo={metas.find((c) => c.chave === f.indicador)?.tipo === 'pct' ? 'Alvo (%)' : 'Alvo'}><input required inputMode="decimal" className={classeInput} value={f.alvo} onChange={(e) => setF({ ...f, alvo: e.target.value })} /></Campo>
            <Campo rotulo="Observação"><input className={classeInput} value={f.observacao} onChange={(e) => setF({ ...f, observacao: e.target.value })} /></Campo>
            {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-2">{erro}</p>}
            <div className="md:col-span-2"><Botao type="submit" disabled={criar.isPending}>Adicionar meta</Botao></div>
          </form>
        )}
      </Cartao>
    </div>
  )
}

function Pesos() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['pesos'], queryFn: () => api<{ pesos: Record<string, number>; indicadores: ItemCatalogo[] }>('/indicadores/configuracao/') })
  const [pesos, setPesos] = useState<Record<string, number> | null>(null)
  const [msg, setMsg] = useState('')
  const atual = pesos ?? q.data?.pesos ?? {}
  const total = Object.values(atual).reduce((a, b) => a + Number(b || 0), 0)
  const salvar = useMutation({
    mutationFn: () => enviar('/indicadores/configuracao/', { pesos: atual }, 'PATCH'),
    onSuccess: () => { setMsg('Pesos salvos.'); qc.invalidateQueries({ queryKey: ['indicadores'] }); qc.invalidateQueries({ queryKey: ['pesos'] }) },
    onError: (e: Error) => setMsg(e.message),
  })
  return (
    <Cartao titulo="Pesos da nota de desempenho">
      <p className="mb-3 text-sm text-slate-600">A nota é a média ponderada destes indicadores. Peso zero tira o indicador da nota.</p>
      <div className="grid gap-3 md:grid-cols-3">
        {q.data?.indicadores.map((c) => (
          <Campo key={c.chave} rotulo={`${c.nome} (${total ? Math.round((100 * Number(atual[c.chave] ?? 0)) / total) : 0}%)`}>
            <input type="number" min={0} className={classeInput} value={atual[c.chave] ?? 0} onChange={(e) => setPesos({ ...atual, [c.chave]: Number(e.target.value) })} />
          </Campo>
        ))}
      </div>
      <div className="mt-3 flex items-center gap-3"><Botao onClick={() => salvar.mutate()} disabled={salvar.isPending || !pesos}>Salvar pesos</Botao>{msg && <span className="text-sm text-slate-600">{msg}</span>}</div>
    </Cartao>
  )
}
