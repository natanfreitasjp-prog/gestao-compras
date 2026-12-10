import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cartao, classeInputLivre, dataHora, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { data, numero } from '../status'

interface Definicao {
  chave: string; titulo: string; descricao: string; status: [string, string][]
  filtro_data: string; usa_fornecedor: boolean; usa_projeto: boolean; usa_dias: boolean; pode_exportar: boolean
}
interface Coluna { chave: string; titulo: string; tipo: string }
interface Previa {
  titulo: string; filtros: string; colunas: Coluna[]; resumo: [string, string | number][]
  total: number; linhas: Record<string, unknown>[]; limite: number
}
interface Fornecedor { id: string; razao_social: string; nome_fantasia?: string; cnpj?: string }

const FILTROS = ['de', 'ate', 'usuario', 'fornecedor', 'projeto', 'status', 'busca', 'dias']

function celula(v: unknown, tipo: string) {
  if (v === null || v === undefined || v === '') return ''
  if (tipo === 'data') return data(String(v))
  if (tipo === 'datahora') return dataHora(String(v))
  if (tipo === 'moeda') return Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })
  if (tipo === 'pct') return `${numero(String(v))}%`
  if (tipo === 'numero') return numero(String(v))
  if (typeof v === 'boolean') return v ? 'Sim' : 'Não'
  return String(v)
}

// Os 13 relatórios gerenciais: prévia na tela e exportação em Excel ou PDF com os mesmos filtros.
export default function Relatorios() {
  const opcoes = useOpcoes()
  const [params, setParams] = useSearchParams()
  const lista = useQuery({ queryKey: ['relatorios'], queryFn: () => api<Definicao[]>('/relatorios/') })
  const chave = params.get('r') ?? lista.data?.[0]?.chave ?? ''
  const def = lista.data?.find((d) => d.chave === chave)
  const filtro = (k: string) => params.get(k) ?? ''
  const mudar = (k: string, v: string) => {
    const p = new URLSearchParams(params)
    if (v) p.set(k, v); else p.delete(k)
    setParams(p, { replace: true })
  }
  const escolher = (c: string) => {
    const p = new URLSearchParams()
    p.set('r', c)
    // Mantém filtros comuns ao trocar de relatório; situação é própria de cada um.
    for (const k of ['de', 'ate', 'usuario', 'projeto', 'fornecedor']) if (params.get(k)) p.set(k, params.get(k)!)
    setParams(p)
  }
  const consulta = new URLSearchParams()
  for (const k of FILTROS) if (filtro(k)) consulta.set(k, filtro(k))
  const q = consulta.toString()
  const previa = useQuery({
    queryKey: ['relatorio', chave, q], enabled: !!def,
    queryFn: () => api<Previa>(`/relatorios/${chave}/?${q}`),
  })
  const buscaForn = filtro('_forn')
  const fornecedores = useQuery({
    queryKey: ['fornecedores-busca', buscaForn], enabled: buscaForn.length >= 2,
    queryFn: () => api<{ results: Fornecedor[] } | Fornecedor[]>(`/fornecedores/?busca=${encodeURIComponent(buscaForn)}`),
  })
  const listaForn = fornecedores.data ? (Array.isArray(fornecedores.data) ? fornecedores.data : fornecedores.data.results) : []
  const link = (formato: string) => `/api/relatorios/${chave}/?${q}${q ? '&' : ''}formato=${formato}`

  return (
    <>
      <Titulo sub="Escolha o relatório, ajuste os filtros e confira a prévia. O arquivo exportado traz exatamente as mesmas linhas.">Relatórios</Titulo>
      <div className="grid gap-4 lg:grid-cols-[16rem_1fr]">
        <nav className="space-y-1" aria-label="Relatórios">
          {lista.data?.map((d) => (
            <button key={d.chave} onClick={() => escolher(d.chave)}
              className={`block w-full rounded-lg px-3 py-2 text-left text-sm ${d.chave === chave ? 'bg-marca text-white' : 'bg-white text-slate-700 ring-1 ring-slate-200 hover:ring-marca'}`}>
              {d.titulo}
            </button>
          ))}
        </nav>
        <div className="min-w-0 space-y-4">
          {def && (
            <Cartao titulo={def.titulo} acoes={def.pode_exportar ? (
              <div className="flex gap-2">
                <a href={link('xlsx')} className="rounded-md bg-emerald-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-800">Baixar Excel</a>
                <a href={link('pdf')} className="rounded-md bg-slate-700 px-3 py-1.5 text-sm font-medium text-white hover:bg-slate-800">Baixar PDF</a>
              </div>
            ) : <span className="text-xs text-slate-500">Seu perfil vê a prévia, mas não exporta.</span>}>
              <p className="mb-3 text-sm text-slate-600">{def.descricao}</p>
              <div className="flex flex-wrap items-end gap-2">
                <label className="text-xs text-slate-500">{def.filtro_data} de
                  <input type="date" className={`${classeInputLivre} block w-40`} value={filtro('de')} onChange={(e) => mudar('de', e.target.value)} />
                </label>
                <label className="text-xs text-slate-500">até
                  <input type="date" className={`${classeInputLivre} block w-40`} value={filtro('ate')} onChange={(e) => mudar('ate', e.target.value)} />
                </label>
                {def.usa_dias && (
                  <label className="text-xs text-slate-500">Próximos dias
                    <input type="number" min={1} className={`${classeInputLivre} block w-24`} defaultValue={filtro('dias') || '60'}
                      onBlur={(e) => mudar('dias', e.target.value === '60' ? '' : e.target.value)} />
                  </label>
                )}
                <label className="text-xs text-slate-500">Responsável
                  <select className={`${classeInputLivre} block w-48`} value={filtro('usuario')} onChange={(e) => mudar('usuario', e.target.value)}>
                    <option value="">Todos</option>
                    <option value="sem">Sem responsável</option>
                    {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
                  </select>
                </label>
                {def.usa_projeto && (
                  <label className="text-xs text-slate-500">Obra
                    <select className={`${classeInputLivre} block w-52`} value={filtro('projeto')} onChange={(e) => mudar('projeto', e.target.value)}>
                      <option value="">Todas</option>
                      {opcoes.data?.obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
                    </select>
                  </label>
                )}
                {def.status.length > 0 && (
                  <label className="text-xs text-slate-500">Situação
                    <select className={`${classeInputLivre} block w-44`} value={filtro('status')} onChange={(e) => mudar('status', e.target.value)}>
                      <option value="">Todas</option>
                      {def.status.map(([v, r]) => <option key={v} value={v}>{r}</option>)}
                    </select>
                  </label>
                )}
                {def.usa_fornecedor && (
                  <label className="text-xs text-slate-500">Fornecedor
                    {filtro('fornecedor') ? (
                      <span className="flex items-center gap-1">
                        <span className={`${classeInputLivre} block w-52 truncate bg-slate-50`}>{filtro('_fornome') || 'Selecionado'}</span>
                        <button className="text-sm text-slate-500 hover:text-red-700" aria-label="Limpar fornecedor"
                          onClick={() => { const p = new URLSearchParams(params); ['fornecedor', '_fornome', '_forn'].forEach((k) => p.delete(k)); setParams(p, { replace: true }) }}>✕</button>
                      </span>
                    ) : (
                      <span className="relative block">
                        <input className={`${classeInputLivre} block w-52`} placeholder="Nome ou CNPJ" defaultValue={buscaForn}
                          onChange={(e) => mudar('_forn', e.target.value)} />
                        {listaForn.length > 0 && (
                          <ul className="absolute z-10 mt-1 max-h-60 w-72 overflow-auto rounded-md border border-slate-200 bg-white text-sm text-slate-700 shadow">
                            {listaForn.slice(0, 15).map((f) => (
                              <li key={f.id}>
                                <button className="block w-full px-2 py-1 text-left hover:bg-slate-100"
                                  onClick={() => { const p = new URLSearchParams(params); p.set('fornecedor', String(f.id)); p.set('_fornome', f.nome_fantasia || f.razao_social); p.delete('_forn'); setParams(p, { replace: true }) }}>
                                  {f.nome_fantasia || f.razao_social}{f.cnpj && <span className="ml-1 text-xs text-slate-400">{f.cnpj}</span>}
                                </button>
                              </li>
                            ))}
                          </ul>
                        )}
                      </span>
                    )}
                  </label>
                )}
                <label className="text-xs text-slate-500">Busca
                  <input className={`${classeInputLivre} block w-48`} placeholder="Texto livre" defaultValue={filtro('busca')} key={chave}
                    onKeyDown={(e) => e.key === 'Enter' && mudar('busca', (e.target as HTMLInputElement).value)}
                    onBlur={(e) => mudar('busca', e.target.value)} />
                </label>
              </div>
            </Cartao>
          )}
          {previa.isError && <Cartao><p className="text-sm text-red-700">{(previa.error as Error).message}</p></Cartao>}
          {previa.data && (
            <>
              {previa.data.resumo.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {previa.data.resumo.map(([rot, v]) => (
                    <div key={rot} className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-sm">
                      <div className="text-xs text-slate-500">{rot}</div>
                      <div className="text-lg font-semibold">{typeof v === 'number' ? numero(v) : v}</div>
                    </div>
                  ))}
                </div>
              )}
              <Cartao titulo={`Prévia: ${previa.data.total} ${previa.data.total === 1 ? 'linha' : 'linhas'}`}>
                <p className="mb-2 text-xs text-slate-500">Filtros: {previa.data.filtros}
                  {previa.data.total > previa.data.limite && ` · mostrando as ${previa.data.limite} primeiras; a exportação traz todas.`}</p>
                {!previa.data.linhas.length ? <p className="text-sm text-slate-500">Nenhum registro com esses filtros.</p> : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead className="text-xs uppercase text-slate-500">
                        <tr>{previa.data.colunas.map((c) => (
                          <th key={c.chave} className={`whitespace-nowrap py-1 pr-3 ${['moeda', 'numero', 'pct'].includes(c.tipo) ? 'text-right' : ''}`}>{c.titulo}</th>
                        ))}</tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {previa.data.linhas.map((l, i) => (
                          <tr key={i} className="hover:bg-slate-50">
                            {previa.data.colunas.map((c) => (
                              <td key={c.chave} className={`py-1.5 pr-3 ${['moeda', 'numero', 'pct'].includes(c.tipo) ? 'whitespace-nowrap text-right tabular-nums' : c.tipo.startsWith('data') ? 'whitespace-nowrap' : ''}`}>{celula(l[c.chave], c.tipo)}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Cartao>
            </>
          )}
        </div>
      </div>
    </>
  )
}
