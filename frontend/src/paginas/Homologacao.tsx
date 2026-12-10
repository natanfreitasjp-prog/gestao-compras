import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInputLivre, dataHora, Titulo } from '../componentes/ui'
import { data } from '../status'
import type { Categoria, DocumentoFornecedor, FornecedorLista, TipoDocumento } from '../tipos'

interface Resumo { por_situacao: Record<string, number>; documentos_para_analisar: number; documentos_vencidos: number; homologacao_vencida: number }

// Homologação: fila de documentos para analisar, vencimentos, fornecedores em análise e configuração dos documentos.
export default function Homologacao() {
  const { tem } = useAuth()
  const [fila, setFila] = useState<'analisar' | 'vencidos' | 'vencendo'>('analisar')
  const resumo = useQuery({ queryKey: ['fornecedores', 'resumo'], queryFn: () => api<Resumo>('/fornecedores/resumo/') })
  const docs = useQuery({ queryKey: ['documentos', fila], queryFn: () => api<Paginado<DocumentoFornecedor>>(`/documentos-fornecedor/?situacao=${fila}`) })
  const analise = useQuery({ queryKey: ['fornecedores', 'situacao=EM_ANALISE'], queryFn: () => api<Paginado<FornecedorLista>>('/fornecedores/?situacao=EM_ANALISE') })
  const r = resumo.data
  const Indicador = ({ n, rotulo, cor = '' }: { n: number | undefined; rotulo: string; cor?: string }) => (
    <div className="rounded-lg border border-slate-200 bg-white p-3 shadow-sm"><div className={`text-2xl font-semibold ${cor}`}>{n ?? '—'}</div><div className="text-xs text-slate-500">{rotulo}</div></div>
  )
  return (
    <>
      <Titulo sub="Documentos para analisar, vencimentos e fornecedores aguardando homologação.">Homologação e cadastro</Titulo>
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-6">
        <Indicador n={r?.por_situacao.HOMOLOGADO} rotulo="Homologados" cor="text-green-700" />
        <Indicador n={r?.por_situacao.HOMOLOGADO_RESTRICAO} rotulo="Com restrição" />
        <Indicador n={r?.por_situacao.EM_ANALISE} rotulo="Em análise" />
        <Indicador n={r?.documentos_para_analisar} rotulo="Documentos para analisar" cor="text-marca" />
        <Indicador n={r?.documentos_vencidos} rotulo="Documentos vencidos" cor={r?.documentos_vencidos ? 'text-red-700' : ''} />
        <Indicador n={r?.homologacao_vencida} rotulo="Homologação vencida" cor={r?.homologacao_vencida ? 'text-red-700' : ''} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Cartao titulo="Documentos" acoes={
            <div className="flex gap-1">
              {([['analisar', 'Para analisar'], ['vencidos', 'Vencidos'], ['vencendo', 'Vencem em 60 dias']] as const).map(([v, t]) => (
                <button key={v} onClick={() => setFila(v)} className={`rounded-full px-2.5 py-0.5 text-xs ${fila === v ? 'bg-marca text-white' : 'ring-1 ring-slate-200'}`}>{t}</button>
              ))}
            </div>}>
            {!docs.data?.results.length ? <p className="text-sm text-slate-500">Nada nesta fila.</p> : (
              <ul className="divide-y divide-slate-100">{docs.data.results.map((d) => <LinhaDocumento key={d.id} d={d} podeAnalisar={fila === 'analisar' && tem('fornecedores.aprovar')} />)}</ul>
            )}
          </Cartao>
        </div>
        <Cartao titulo={`Aguardando homologação (${analise.data?.count ?? 0})`}>
          {!analise.data?.results.length ? <p className="text-sm text-slate-500">Nenhum fornecedor em análise.</p> : (
            <ul className="divide-y divide-slate-100 text-sm">
              {analise.data.results.map((f) => <li key={f.id} className="py-2"><Link className="font-medium text-marca hover:underline" to={`/fornecedores/${f.id}`}>{f.nome_fantasia || f.razao_social}</Link><div className="text-xs text-slate-500">{f.categorias_nomes.join(', ') || 'sem categoria'} · {f.responsavel_nome ?? 'sem responsável'}</div></li>)}
            </ul>
          )}
        </Cartao>
      </div>
      {tem('fornecedores.configurar') && <Configuracao />}
    </>
  )
}

function LinhaDocumento({ d, podeAnalisar }: { d: DocumentoFornecedor; podeAnalisar: boolean }) {
  const qc = useQueryClient()
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: (acao: 'aprovar' | 'reprovar') => enviar(`/documentos-fornecedor/${d.id}/${acao}/`, acao === 'reprovar' ? { motivo } : {}),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['documentos'] }); qc.invalidateQueries({ queryKey: ['fornecedores'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <li className="py-2.5 text-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-medium">{d.tipo_nome}</div>
          <div className="text-xs text-slate-500">
            <Link className="text-marca hover:underline" to={`/fornecedores/${d.fornecedor}`}>{d.fornecedor_nome}</Link> · <a className="text-marca hover:underline" href={`/api/documentos-fornecedor/${d.id}/arquivo/`} target="_blank" rel="noreferrer">{d.nome_arquivo}</a>
            {d.validade && ` · validade ${data(d.validade)}`} · {dataHora(d.criado_em)}{d.enviado_por && ` · ${d.enviado_por}`}
          </div>
        </div>
        {podeAnalisar && (
          <div className="flex flex-none gap-2">
            <Botao onClick={() => m.mutate('aprovar')}>Aprovar</Botao>
            <input className={`${classeInputLivre} w-48`} placeholder="Motivo para reprovar" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            <Botao variante="secundario" onClick={() => m.mutate('reprovar')}>Reprovar</Botao>
          </div>
        )}
      </div>
      {erro && <p className="text-xs text-red-700">{erro}</p>}
    </li>
  )
}

function Configuracao() {
  const qc = useQueryClient()
  const cats = useQuery({ queryKey: ['categorias'], queryFn: () => api<Paginado<Categoria>>('/categorias-fornecimento/') })
  const tipos = useQuery({ queryKey: ['tipos-documento'], queryFn: () => api<Paginado<TipoDocumento>>('/tipos-documento/') })
  const [novaCat, setNovaCat] = useState('')
  const [novoTipo, setNovoTipo] = useState({ nome: '', obrigatorio: true, exige_validade: true, dias_aviso: 30, categorias: [] as number[] })
  const [msg, setMsg] = useState('')
  const ok = (t: string) => () => { setMsg(t); qc.invalidateQueries({ queryKey: ['categorias'] }); qc.invalidateQueries({ queryKey: ['tipos-documento'] }) }
  const err = (e: Error) => setMsg(e.message)
  const criarCat = useMutation({ mutationFn: () => enviar('/categorias-fornecimento/', { nome: novaCat }), onSuccess: () => { setNovaCat(''); ok('Categoria criada.')() }, onError: err })
  const criarTipo = useMutation({ mutationFn: () => enviar('/tipos-documento/', novoTipo), onSuccess: () => { setNovoTipo({ ...novoTipo, nome: '' }); ok('Documento criado.')() }, onError: err })
  const alterarTipo = useMutation({ mutationFn: ({ id, dados }: { id: string; dados: Partial<TipoDocumento> }) => enviar(`/tipos-documento/${id}/`, dados, 'PATCH'), onSuccess: ok('Documento atualizado.'), onError: err })
  const nomeCat = (id: number) => cats.data?.results.find((c) => c.id === id)?.nome ?? id
  return (
    <div className="mt-4">
      <Cartao titulo="Configuração: documentos exigidos e categorias">
        {msg && <p className="mb-3 rounded bg-blue-50 p-2 text-sm text-blue-800">{msg}</p>}
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1 pr-3">Documento</th><th className="py-1 pr-3">Exigido de</th><th className="py-1 pr-3">Obrigatório</th><th className="py-1 pr-3">Validade</th><th className="py-1 pr-3">Aviso (dias)</th><th className="py-1">Ativo</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {tipos.data?.results.map((t) => (
                <tr key={t.id}>
                  <td className="py-1.5 pr-3">{t.nome}</td>
                  <td className="py-1.5 pr-3 text-xs text-slate-600">{t.categorias.length ? t.categorias.map(nomeCat).join(', ') : 'Todos'}</td>
                  <td className="py-1.5 pr-3"><input type="checkbox" checked={t.obrigatorio} onChange={(e) => alterarTipo.mutate({ id: t.id, dados: { obrigatorio: e.target.checked } })} aria-label="Obrigatório" /></td>
                  <td className="py-1.5 pr-3"><input type="checkbox" checked={t.exige_validade} onChange={(e) => alterarTipo.mutate({ id: t.id, dados: { exige_validade: e.target.checked } })} aria-label="Exige validade" /></td>
                  <td className="py-1.5 pr-3"><input type="number" min={0} className={`${classeInputLivre} w-20`} defaultValue={t.dias_aviso} onBlur={(e) => Number(e.target.value) !== t.dias_aviso && alterarTipo.mutate({ id: t.id, dados: { dias_aviso: Number(e.target.value) } })} aria-label="Dias de aviso" /></td>
                  <td className="py-1.5"><input type="checkbox" checked={t.ativo} onChange={(e) => alterarTipo.mutate({ id: t.id, dados: { ativo: e.target.checked } })} aria-label="Ativo" /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <form className="mt-3 flex flex-wrap items-center gap-2 text-sm" onSubmit={(e) => { e.preventDefault(); criarTipo.mutate() }}>
          <input required className={`${classeInputLivre} w-72`} placeholder="Novo documento exigido" value={novoTipo.nome} onChange={(e) => setNovoTipo({ ...novoTipo, nome: e.target.value })} />
          <select multiple className={`${classeInputLivre} h-20 w-56`} value={novoTipo.categorias.map(String)} onChange={(e) => setNovoTipo({ ...novoTipo, categorias: Array.from(e.target.selectedOptions).map((o) => Number(o.value)) })} aria-label="Categorias (nenhuma = todos)">
            {cats.data?.results.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
          </select>
          <label className="flex items-center gap-1"><input type="checkbox" checked={novoTipo.exige_validade} onChange={(e) => setNovoTipo({ ...novoTipo, exige_validade: e.target.checked })} /> Tem validade</label>
          <label className="flex items-center gap-1"><input type="checkbox" checked={novoTipo.obrigatorio} onChange={(e) => setNovoTipo({ ...novoTipo, obrigatorio: e.target.checked })} /> Obrigatório</label>
          <Botao type="submit" variante="secundario">Incluir</Botao>
          <span className="w-full text-xs text-slate-400">Sem categoria selecionada, o documento é exigido de todos os fornecedores.</span>
        </form>
        <div className="mt-4 border-t border-slate-100 pt-3">
          <span className="text-sm font-medium">Categorias de fornecimento:</span> <span className="text-sm text-slate-600">{cats.data?.results.map((c) => c.nome).join(' · ')}</span>
          <form className="mt-2 flex gap-2" onSubmit={(e) => { e.preventDefault(); criarCat.mutate() }}>
            <input required className={`${classeInputLivre} w-72`} placeholder="Nova categoria" value={novaCat} onChange={(e) => setNovaCat(e.target.value)} />
            <Botao type="submit" variante="secundario">Incluir</Botao>
          </form>
        </div>
      </Cartao>
    </div>
  )
}
