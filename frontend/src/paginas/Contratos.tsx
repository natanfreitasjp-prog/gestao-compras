import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { data, moeda, PERIODICIDADE, SeloStatus, STATUS_CONTRATO, TIPO_CONTRATO } from '../status'
import type { Contrato, ContratoDetalhe, FornecedorLista, LocacaoItem } from '../tipos'

interface Resumo { ativos: number; vencendo_60: number; vencidos: number; reajuste_60: number; itens_locados: number; devolucoes_atrasadas: number; devolucoes_7_dias: number }

// Contratos e locações: vigência, reajuste, equipamentos por obra e devoluções.
export default function Contratos() {
  const { tem } = useAuth()
  const opcoes = useOpcoes()
  const [params, setParams] = useSearchParams()
  const [novo, setNovo] = useState(false)
  const aba = params.get('aba') ?? 'contratos'
  const filtro = (k: string) => params.get(k) ?? ''
  const mudar = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); p.delete('page'); setParams(p) }
  const resumo = useQuery({ queryKey: ['contratos-resumo'], queryFn: () => api<Resumo>('/contratos/resumo/') })
  const r = resumo.data
  const indicador = (rotulo: string, valor: number | undefined, cor: string, acao: () => void) => (
    <button onClick={acao} className="rounded-lg border border-slate-200 bg-white p-3 text-left shadow-sm hover:border-marca">
      <div className="text-xs text-slate-500">{rotulo}</div>
      <div className={`text-2xl font-semibold tabular-nums ${valor ? cor : 'text-slate-400'}`}>{valor ?? '—'}</div>
    </button>
  )

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Vigência, reajuste e equipamentos locados por obra, com aviso antes do vencimento e na devolução atrasada.">Contratos e locações</Titulo>
        {tem('contratos.criar') && <Botao onClick={() => setNovo(!novo)}>{novo ? 'Fechar' : 'Novo contrato'}</Botao>}
      </div>
      {novo && <NovoContrato />}
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-6">
        {indicador('Contratos ativos', r?.ativos, 'text-slate-900', () => setParams({}))}
        {indicador('Vencem em 60 dias', r?.vencendo_60, 'text-yellow-700', () => setParams({ alerta: 'vencendo' }))}
        {indicador('Vencidos', r?.vencidos, 'text-red-700', () => setParams({ alerta: 'vencidos' }))}
        {indicador('Reajuste em 60 dias', r?.reajuste_60, 'text-orange-700', () => setParams({ alerta: 'reajuste' }))}
        {indicador('Equipamentos locados', r?.itens_locados, 'text-slate-900', () => setParams({ aba: 'locacoes' }))}
        {indicador('Devoluções atrasadas', r?.devolucoes_atrasadas, 'text-red-700', () => setParams({ aba: 'locacoes', situacao: 'atrasadas' }))}
      </div>
      <div className="mb-3 flex flex-wrap gap-2">
        {[['contratos', 'Contratos'], ['locacoes', 'Equipamentos por obra']].map(([v, rot]) => (
          <button key={v} onClick={() => setParams(v === 'contratos' ? {} : { aba: v })} className={`rounded-full px-3 py-1 text-sm ${aba === v ? 'bg-marca text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{rot}</button>
        ))}
        <select className={`${classeInputLivre} ml-auto w-56`} value={filtro('projeto')} onChange={(e) => mudar('projeto', e.target.value)} aria-label="Obra">
          <option value="">Todas as obras</option>
          {opcoes.data?.obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
        </select>
        <select className={`${classeInputLivre} w-48`} value={filtro('responsavel')} onChange={(e) => mudar('responsavel', e.target.value)} aria-label="Responsável">
          <option value="">Todos os responsáveis</option>
          <option value="meus">Sob minha responsabilidade</option>
        </select>
      </div>
      {aba === 'contratos' ? <ListaContratos params={params} mudar={mudar} /> : <ListaLocacoes params={params} mudar={mudar} />}
    </>
  )
}

function ListaContratos({ params, mudar }: { params: URLSearchParams; mudar: (k: string, v: string) => void }) {
  const filtro = (k: string) => params.get(k) ?? ''
  const q = params.toString()
  const lista = useQuery({ queryKey: ['contratos', q], queryFn: () => api<Paginado<Contrato>>(`/contratos/?${q}`) })
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        <input className={`${classeInputLivre} w-64`} placeholder="Número, objeto, fornecedor ou equipamento" defaultValue={filtro('busca')}
          onKeyDown={(e) => e.key === 'Enter' && mudar('busca', (e.target as HTMLInputElement).value)} aria-label="Buscar" />
        <select className={`${classeInputLivre} w-52`} value={filtro('tipo')} onChange={(e) => mudar('tipo', e.target.value)} aria-label="Tipo">
          <option value="">Todos os tipos</option>
          {Object.entries(TIPO_CONTRATO).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
        </select>
        <select className={`${classeInputLivre} w-40`} value={filtro('status')} onChange={(e) => mudar('status', e.target.value)} aria-label="Status">
          <option value="">Ativos</option><option value="ENCERRADO">Encerrados</option><option value="CANCELADO">Cancelados</option>
        </select>
        <select className={`${classeInputLivre} w-48`} value={filtro('alerta')} onChange={(e) => mudar('alerta', e.target.value)} aria-label="Alerta">
          <option value="">Sem filtro de prazo</option><option value="vencendo">Vencem em 60 dias</option><option value="vencidos">Vencidos</option>
          <option value="reajuste">Reajuste em 60 dias</option><option value="devolucao">Com devolução atrasada</option>
        </select>
      </div>
      <Cartao>
        {!lista.data ? <p className="text-sm text-slate-500">Carregando…</p> : !lista.data.results.length ? <p className="text-sm text-slate-500">Nenhum contrato encontrado.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr><th className="py-1 pr-3">Contrato</th><th className="py-1 pr-3">Fornecedor</th><th className="py-1 pr-3">Obra</th><th className="py-1 pr-3">Vigência</th><th className="py-1 pr-3">Reajuste</th><th className="py-1 pr-3 text-right">Mensal</th><th className="py-1 pr-3">Equip.</th><th className="py-1">Responsável</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {lista.data.results.map((c) => (
                  <tr key={c.id} className="hover:bg-slate-50">
                    <td className="py-1.5 pr-3">
                      <Link to={`/contratos/${c.id}`} className="font-medium text-marca hover:underline">{c.objeto}</Link>
                      {c.exemplo && <span className="ml-1"><Selo cor="amarelo">EXEMPLO</Selo></span>}
                      <div className="text-xs text-slate-400">{c.numero || 'sem número'} · {c.tipo_nome}</div>
                    </td>
                    <td className="py-1.5 pr-3">{c.fornecedor_nome}</td>
                    <td className="py-1.5 pr-3">{c.projeto_nome ?? '—'}</td>
                    <td className="py-1.5 pr-3"><Vigencia c={c} /></td>
                    <td className="py-1.5 pr-3">{c.data_reajuste ? <>{data(c.data_reajuste)}<div className="text-xs text-slate-400">{c.indice_reajuste}</div></> : '—'}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{moeda(c.valor_mensal)}</td>
                    <td className="py-1.5 pr-3">{c.itens_em_uso ? <>{c.itens_em_uso}{!!c.devolucoes_atrasadas && <span className="ml-1"><Selo cor="vermelho">{c.devolucoes_atrasadas} atrasada(s)</Selo></span>}</> : '—'}</td>
                    <td className="py-1.5">{c.responsavel_nome}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Cartao>
    </>
  )
}

export function Vigencia({ c }: { c: Contrato }) {
  if (c.status !== 'ATIVO') return <SeloStatus mapa={STATUS_CONTRATO} valor={c.status} />
  if (!c.fim) return <span className="text-slate-600">Indeterminado</span>
  const d = c.dias_para_fim ?? 0
  return (
    <div>
      {data(c.fim)}
      <div>
        {d < 0 ? <Selo cor="vermelho">Vencido há {-d}d</Selo> : d <= c.dias_aviso ? <Selo cor="amarelo">Vence em {d}d</Selo> : null}
        {c.renovacao_automatica && <span className="ml-1 text-xs text-slate-400">renova sozinho</span>}
      </div>
    </div>
  )
}

function ListaLocacoes({ params, mudar }: { params: URLSearchParams; mudar: (k: string, v: string) => void }) {
  const situacao = params.get('situacao') ?? 'em_uso'
  const q = new URLSearchParams({ situacao, projeto: params.get('projeto') ?? '', responsavel: params.get('responsavel') ?? '' }).toString()
  const lista = useQuery({ queryKey: ['locacoes', q], queryFn: () => api<Paginado<LocacaoItem>>(`/locacoes/?${q}`) })
  const porObra = new Map<string, LocacaoItem[]>()
  lista.data?.results.forEach((i) => { const k = i.projeto_nome ?? 'Sem obra'; porObra.set(k, [...(porObra.get(k) ?? []), i]) })
  return (
    <>
      <div className="mb-3 flex gap-2">
        {[['em_uso', 'Em uso'], ['atrasadas', 'Devolução atrasada'], ['devolvidos', 'Devolvidos']].map(([v, r]) => (
          <button key={v} onClick={() => mudar('situacao', v)} className={`rounded-full px-3 py-1 text-sm ${situacao === v ? 'bg-slate-800 text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{r}</button>
        ))}
      </div>
      {!lista.data ? <p className="text-sm text-slate-500">Carregando…</p> : !lista.data.results.length ? <Cartao><p className="text-sm text-slate-500">Nenhum equipamento.</p></Cartao> : (
        <div className="space-y-4">
          {[...porObra.entries()].map(([obra, itens]) => (
            <Cartao key={obra} titulo={`${obra} · ${itens.length} ${itens.length === 1 ? 'equipamento' : 'equipamentos'}`}>
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1 pr-3">Equipamento</th><th className="py-1 pr-3">Contrato</th><th className="py-1 pr-3">Chegada</th><th className="py-1 pr-3">Devolução prevista</th><th className="py-1 pr-3 text-right">Valor</th><th className="py-1">Responsável</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {itens.map((i) => (
                    <tr key={i.id}>
                      <td className="py-1.5 pr-3 font-medium">{i.descricao}{i.identificacao && <div className="text-xs font-normal text-slate-400">{i.identificacao}</div>}</td>
                      <td className="py-1.5 pr-3"><Link to={`/contratos/${i.contrato}`} className="text-marca hover:underline">{i.contrato_numero || i.contrato_objeto}</Link><div className="text-xs text-slate-400">{i.fornecedor_nome}</div></td>
                      <td className="py-1.5 pr-3">{data(i.entrada)}</td>
                      <td className="py-1.5 pr-3">{i.devolucao ? <span className="text-slate-500">Devolvido {data(i.devolucao)}</span> : <>{data(i.devolucao_prevista)}{i.devolucao_atrasada && <span className="ml-1"><Selo cor="vermelho">Atrasada</Selo></span>}</>}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{Number(i.quantidade) !== 1 && `${Number(i.quantidade)} × `}{moeda(i.valor_unitario)} <span className="text-xs text-slate-400">{PERIODICIDADE[i.periodicidade]}</span></td>
                      <td className="py-1.5">{i.responsavel_nome}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Cartao>
          ))}
        </div>
      )}
    </>
  )
}

function NovoContrato() {
  const navegar = useNavigate()
  const { tem, usuario } = useAuth()
  const opcoes = useOpcoes()
  const [busca, setBusca] = useState('')
  const forns = useQuery({ queryKey: ['fornecedores-busca', busca], queryFn: () => api<Paginado<FornecedorLista>>(`/fornecedores/?busca=${encodeURIComponent(busca)}`), enabled: busca.length >= 2 })
  const [f, setF] = useState({ tipo: 'LOCACAO', numero: '', objeto: '', fornecedor: '', projeto: '', responsavel: String(usuario?.id ?? ''), inicio: '', fim: '', valor_mensal: '', valor_total: '', indice_reajuste: '', data_reajuste: '', renovacao_automatica: false, dias_aviso: '30', observacoes: '' })
  const [erro, setErro] = useState('')
  const campo = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const criar = useMutation({
    mutationFn: () => enviar<ContratoDetalhe>('/contratos/', {
      ...f, projeto: f.projeto || null, fim: f.fim || null, data_reajuste: f.data_reajuste || null, responsavel: Number(f.responsavel),
      valor_mensal: f.valor_mensal || '0', valor_total: f.valor_total || '0', dias_aviso: Number(f.dias_aviso || 30),
    }),
    onSuccess: (c) => navegar(`/contratos/${c.id}`),
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <div className="mb-4">
      <Cartao titulo="Novo contrato">
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); criar.mutate() }}>
          <Campo rotulo="Tipo"><select className={classeInput} value={f.tipo} onChange={campo('tipo')}>{Object.entries(TIPO_CONTRATO).map(([v, r]) => <option key={v} value={v}>{r}</option>)}</select></Campo>
          <div className="md:col-span-2"><Campo rotulo="Objeto"><input required className={classeInput} value={f.objeto} onChange={campo('objeto')} placeholder="Ex.: Locação de escavadeira para terraplenagem" /></Campo></div>
          <Campo rotulo="Número"><input className={classeInput} value={f.numero} onChange={campo('numero')} /></Campo>
          <div className="md:col-span-2">
            <Campo rotulo="Fornecedor">
              <input className={classeInput} placeholder="Digite 2 letras do nome ou o CNPJ" value={busca} onChange={(e) => { setBusca(e.target.value); setF({ ...f, fornecedor: '' }) }} />
            </Campo>
            {busca.length >= 2 && !f.fornecedor && (
              <ul className="mt-1 max-h-40 overflow-y-auto rounded border border-slate-200 text-sm">
                {forns.data?.results.map((x) => <li key={x.id}><button type="button" className="w-full px-2 py-1 text-left hover:bg-slate-50" onClick={() => { setF({ ...f, fornecedor: x.id }); setBusca(x.nome_fantasia || x.razao_social) }}>{x.nome_fantasia || x.razao_social} <span className="text-xs text-slate-400">{x.cnpj}</span></button></li>)}
                {forns.data && !forns.data.results.length && <li className="px-2 py-1 text-slate-500">Nenhum fornecedor. Cadastre na Vendor List.</li>}
              </ul>
            )}
          </div>
          <Campo rotulo="Obra"><select className={classeInput} value={f.projeto} onChange={campo('projeto')}><option value="">—</option>{opcoes.data?.obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}</select></Campo>
          <Campo rotulo="Responsável">
            <select className={classeInput} value={f.responsavel} onChange={campo('responsavel')} disabled={!tem('contratos.ver_todos')}>
              {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
            </select>
          </Campo>
          <Campo rotulo="Início"><input required type="date" className={classeInput} value={f.inicio} onChange={campo('inicio')} /></Campo>
          <Campo rotulo="Fim (vazio = indeterminado)"><input type="date" className={classeInput} value={f.fim} onChange={campo('fim')} /></Campo>
          <Campo rotulo="Valor mensal (R$)"><input inputMode="decimal" className={classeInput} value={f.valor_mensal} onChange={campo('valor_mensal')} /></Campo>
          <Campo rotulo="Valor total (R$)"><input inputMode="decimal" className={classeInput} value={f.valor_total} onChange={campo('valor_total')} /></Campo>
          <Campo rotulo="Índice de reajuste"><input className={classeInput} value={f.indice_reajuste} onChange={campo('indice_reajuste')} placeholder="IPCA, IGP-M, INCC" /></Campo>
          <Campo rotulo="Próximo reajuste"><input type="date" className={classeInput} value={f.data_reajuste} onChange={campo('data_reajuste')} /></Campo>
          <Campo rotulo="Avisar com (dias)"><input type="number" min={1} className={classeInput} value={f.dias_aviso} onChange={campo('dias_aviso')} /></Campo>
          <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={f.renovacao_automatica} onChange={(e) => setF({ ...f, renovacao_automatica: e.target.checked })} /> Renovação automática</label>
          {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-4">{erro}</p>}
          <div className="md:col-span-4"><Botao type="submit" disabled={criar.isPending || !f.fornecedor}>Cadastrar contrato</Botao></div>
        </form>
      </Cartao>
    </div>
  )
}
