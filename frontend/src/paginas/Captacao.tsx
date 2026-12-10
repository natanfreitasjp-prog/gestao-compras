import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, Titulo } from '../componentes/ui'
import type { Categoria, Oportunidade, Usuario } from '../tipos'

interface Painel {
  mes: string
  funil: { etapa: string; nome: string; total: number }[]
  metas: { id: number; nome: string; categoria: string | null; meta: number; realizado: number; pct: number | null }[]
}

const ETAPAS = ['PROSPECCAO', 'CONTATO', 'DOCUMENTACAO', 'HOMOLOGACAO', 'CADASTRADO']
const NOMES: Record<string, string> = { PROSPECCAO: 'Prospecção', CONTATO: 'Contato feito', DOCUMENTACAO: 'Documentação', HOMOLOGACAO: 'Em homologação', CADASTRADO: 'Cadastrado', DESCARTADO: 'Descartado' }
const ORIGENS: Record<string, string> = { INDICACAO: 'Indicação', PESQUISA: 'Pesquisa / internet', FEIRA: 'Feira / evento', PROCUROU: 'Fornecedor nos procurou', OBRA: 'Necessidade de obra', OUTRA: 'Outra' }

// Captação de fornecedores: funil por etapa e metas de cadastro do mês.
export default function Captacao() {
  const { tem } = useAuth()
  const [nova, setNova] = useState(false)
  const painel = useQuery({ queryKey: ['captacao', 'painel'], queryFn: () => api<Painel>('/captacao/painel/') })
  const ops = useQuery({ queryKey: ['oportunidades'], queryFn: () => api<Paginado<Oportunidade>>('/oportunidades/?page_size=200') })
  const p = painel.data
  const maxFunil = Math.max(1, ...(p?.funil.filter((f) => f.etapa !== 'DESCARTADO').map((f) => f.total) ?? [1]))
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Do primeiro contato até o fornecedor homologado na Vendor List.">Captação de fornecedores</Titulo>
        {tem('captacao.criar') && <Botao onClick={() => setNova(!nova)}>{nova ? 'Fechar' : 'Nova oportunidade'}</Botao>}
      </div>
      {nova && <NovaOportunidade onCriada={() => setNova(false)} />}
      <div className="mb-4 grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Cartao titulo="Funil">
            <div className="space-y-1.5">
              {p?.funil.filter((f) => f.etapa !== 'DESCARTADO').map((f) => (
                <div key={f.etapa} className="flex items-center gap-3 text-sm">
                  <span className="w-32 text-slate-600">{f.nome}</span>
                  <div className="h-6 flex-1 rounded bg-slate-50"><div className="h-full rounded bg-blue-200" style={{ width: `${(100 * f.total) / maxFunil}%` }} /></div>
                  <span className="w-8 text-right tabular-nums font-medium">{f.total}</span>
                </div>
              ))}
              {p && <p className="pt-1 text-xs text-slate-500">Descartadas: {p.funil.find((f) => f.etapa === 'DESCARTADO')?.total ?? 0}</p>}
            </div>
          </Cartao>
        </div>
        <Cartao titulo="Metas do mês (fornecedores homologados)">
          {!p?.metas.length ? <p className="text-sm text-slate-500">Nenhuma meta definida para este mês.</p> : (
            <ul className="space-y-2 text-sm">
              {p.metas.map((m) => (
                <li key={m.id}>
                  <div className="flex justify-between"><span>{m.nome}{m.categoria && <span className="text-xs text-slate-500"> · {m.categoria}</span>}</span><span className="tabular-nums">{m.realizado}/{m.meta}</span></div>
                  <div className="h-2 overflow-hidden rounded-full bg-slate-100"><div className={`h-full ${(m.pct ?? 0) >= 100 ? 'bg-green-500' : 'bg-marca'}`} style={{ width: `${Math.min(100, m.pct ?? 0)}%` }} /></div>
                </li>
              ))}
            </ul>
          )}
          {tem('captacao.configurar') && <NovaMeta mes={p?.mes} />}
        </Cartao>
      </div>
      <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-5">
        {ETAPAS.map((e) => (
          <div key={e} className="rounded-lg bg-slate-100/70 p-2">
            <div className="mb-2 px-1 text-xs font-semibold uppercase text-slate-500">{NOMES[e]}</div>
            <div className="space-y-2">
              {ops.data?.results.filter((o) => o.etapa === e).map((o) => <CartaoOportunidade key={o.id} o={o} />)}
            </div>
          </div>
        ))}
      </div>
    </>
  )
}

function CartaoOportunidade({ o }: { o: Oportunidade }) {
  const qc = useQueryClient()
  const [aberto, setAberto] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const pronto = () => { setErro(''); qc.invalidateQueries({ queryKey: ['oportunidades'] }); qc.invalidateQueries({ queryKey: ['captacao'] }) }
  const mover = useMutation({ mutationFn: (etapa: string) => enviar(`/oportunidades/${o.id}/mover/`, { etapa, motivo }), onSuccess: pronto, onError: (e: Error) => setErro(e.message) })
  const levar = useMutation({ mutationFn: () => enviar(`/oportunidades/${o.id}/levar-para-vendor-list/`, {}), onSuccess: pronto, onError: (e: Error) => setErro(e.message) })
  const i = ETAPAS.indexOf(o.etapa)
  return (
    <div className="rounded-md border border-slate-200 bg-white p-2.5 text-sm shadow-sm">
      <button className="w-full text-left" onClick={() => setAberto(!aberto)}>
        <div className="font-medium text-slate-900">{o.nome}</div>
        <div className="text-xs text-slate-500">{o.categoria_nome ?? 'sem categoria'} · {o.responsavel_nome}</div>
      </button>
      {o.fornecedor && <Link className="mt-1 block text-xs text-marca hover:underline" to={`/fornecedores/${o.fornecedor}`}>Ficha: {o.fornecedor_situacao}</Link>}
      {aberto && (
        <div className="mt-2 space-y-1.5 border-t border-slate-100 pt-2 text-xs">
          {o.cnpj && <div>CNPJ {o.cnpj}</div>}
          {(o.contato_nome || o.telefone || o.email) && <div>{[o.contato_nome, o.telefone, o.email].filter(Boolean).join(' · ')}</div>}
          {o.cidade && <div>{o.cidade}/{o.uf}</div>}
          <div>Origem: {ORIGENS[o.origem]}</div>
          {o.observacoes && <div className="text-slate-600">{o.observacoes}</div>}
          <div className="flex flex-wrap gap-1 pt-1">
            {i > 0 && o.etapa !== 'CADASTRADO' && <Botao variante="secundario" className="!px-2 !py-0.5 text-xs" onClick={() => mover.mutate(ETAPAS[i - 1])}>←</Botao>}
            {!o.fornecedor && <Botao className="!px-2 !py-0.5 text-xs" onClick={() => levar.mutate()}>Levar para a Vendor List</Botao>}
            {i < ETAPAS.length - 2 && (o.fornecedor || i < 1) && <Botao variante="secundario" className="!px-2 !py-0.5 text-xs" onClick={() => mover.mutate(ETAPAS[i + 1])}>Avançar →</Botao>}
          </div>
          {o.etapa !== 'CADASTRADO' && (
            <div className="flex gap-1">
              <input className={`${classeInputLivre} flex-1 !py-0.5 text-xs`} placeholder="Motivo do descarte" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
              <Botao variante="secundario" className="!px-2 !py-0.5 text-xs" onClick={() => mover.mutate('DESCARTADO')}>Descartar</Botao>
            </div>
          )}
          {erro && <p className="text-red-700">{erro}</p>}
        </div>
      )}
    </div>
  )
}

function NovaOportunidade({ onCriada }: { onCriada: () => void }) {
  const qc = useQueryClient()
  const cats = useQuery({ queryKey: ['categorias'], queryFn: () => api<Paginado<Categoria>>('/categorias-fornecimento/') })
  const [o, setO] = useState({ nome: '', cnpj: '', categoria: '', contato_nome: '', telefone: '', email: '', cidade: '', uf: '', origem: 'PESQUISA', observacoes: '' })
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: () => enviar('/oportunidades/', { ...o, categoria: o.categoria ? Number(o.categoria) : null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['oportunidades'] }); qc.invalidateQueries({ queryKey: ['captacao'] }); onCriada() },
    onError: (e: Error) => setErro(e.message),
  })
  const campo = (k: keyof typeof o) => (e: { target: { value: string } }) => setO({ ...o, [k]: e.target.value })
  return (
    <div className="mb-4">
      <Cartao titulo="Nova oportunidade">
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
          <div className="md:col-span-2"><Campo rotulo="Empresa"><input required className={classeInput} value={o.nome} onChange={campo('nome')} /></Campo></div>
          <Campo rotulo="CNPJ"><input className={classeInput} value={o.cnpj} onChange={campo('cnpj')} /></Campo>
          <Campo rotulo="Categoria">
            <select className={classeInput} value={o.categoria} onChange={campo('categoria')}><option value="">—</option>{cats.data?.results.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}</select>
          </Campo>
          <Campo rotulo="Contato"><input className={classeInput} value={o.contato_nome} onChange={campo('contato_nome')} /></Campo>
          <Campo rotulo="Telefone"><input className={classeInput} value={o.telefone} onChange={campo('telefone')} /></Campo>
          <Campo rotulo="E-mail"><input className={classeInput} value={o.email} onChange={campo('email')} /></Campo>
          <Campo rotulo="Origem"><select className={classeInput} value={o.origem} onChange={campo('origem')}>{Object.entries(ORIGENS).map(([k, r]) => <option key={k} value={k}>{r}</option>)}</select></Campo>
          <Campo rotulo="Cidade"><input className={classeInput} value={o.cidade} onChange={campo('cidade')} /></Campo>
          <Campo rotulo="UF"><input maxLength={2} className={classeInput} value={o.uf} onChange={(e) => setO({ ...o, uf: e.target.value.toUpperCase() })} /></Campo>
          <div className="md:col-span-2"><Campo rotulo="Observações"><input className={classeInput} value={o.observacoes} onChange={campo('observacoes')} /></Campo></div>
          {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-4">{erro}</p>}
          <div className="md:col-span-4"><Botao type="submit" disabled={m.isPending}>Registrar</Botao></div>
        </form>
      </Cartao>
    </div>
  )
}

function NovaMeta({ mes }: { mes?: string }) {
  const qc = useQueryClient()
  const usuarios = useQuery({ queryKey: ['usuarios', ''], queryFn: () => api<Paginado<Usuario>>('/usuarios/?busca=') })
  const [usuario, setUsuario] = useState('')
  const [qtd, setQtd] = useState('')
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: () => enviar('/metas-captacao/', { usuario: Number(usuario), quantidade: Number(qtd), mes }),
    onSuccess: () => { setQtd(''); setErro(''); qc.invalidateQueries({ queryKey: ['captacao'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <form className="mt-3 flex flex-wrap gap-2 border-t border-slate-100 pt-3" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      <select required className={`${classeInputLivre} flex-1`} value={usuario} onChange={(e) => setUsuario(e.target.value)} aria-label="Comprador">
        <option value="">Comprador</option>
        {usuarios.data?.results.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.nome || u.email}</option>)}
      </select>
      <input required type="number" min={1} className={`${classeInputLivre} w-20`} placeholder="Qtd." value={qtd} onChange={(e) => setQtd(e.target.value)} />
      <Botao type="submit" variante="secundario">Definir meta</Botao>
      {erro && <p className="w-full text-xs text-red-700">{erro}</p>}
    </form>
  )
}
