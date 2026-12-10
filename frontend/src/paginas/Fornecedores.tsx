import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { data, SeloStatus, SITUACAO_FORNECEDOR } from '../status'
import type { Categoria, FornecedorDetalhe, FornecedorLista } from '../tipos'

// Vendor List: fornecedores com situação de homologação, categorias, documentos e avaliação.
export default function Fornecedores() {
  const { tem } = useAuth()
  const [params, setParams] = useSearchParams()
  const [novo, setNovo] = useState(false)
  const filtro = (k: string) => params.get(k) ?? ''
  const mudar = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); p.delete('page'); setParams(p) }
  const pagina = Number(params.get('page') ?? 1)
  const q = params.toString()
  const lista = useQuery({ queryKey: ['fornecedores', q], queryFn: () => api<Paginado<FornecedorLista>>(`/fornecedores/?${q}`) })
  const cats = useQuery({ queryKey: ['categorias'], queryFn: () => api<Paginado<Categoria>>('/categorias-fornecimento/') })

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Fornecedores do Sankhya e captados, com homologação, documentos e avaliação.">Vendor List</Titulo>
        {tem('fornecedores.criar') && <Botao onClick={() => setNovo(!novo)}>{novo ? 'Fechar' : 'Novo fornecedor'}</Botao>}
      </div>
      {novo && <NovoFornecedor />}
      <div className="mb-3 flex flex-wrap gap-2">
        <input className={`${classeInputLivre} w-72`} placeholder="Razão social, fantasia, CNPJ ou código" defaultValue={filtro('busca')}
          onKeyDown={(e) => e.key === 'Enter' && mudar('busca', (e.target as HTMLInputElement).value)} aria-label="Buscar" />
        <select className={`${classeInputLivre} w-52`} value={filtro('situacao')} onChange={(e) => mudar('situacao', e.target.value)} aria-label="Situação">
          <option value="">Todas as situações</option>
          {Object.entries(SITUACAO_FORNECEDOR).map(([v, [r]]) => <option key={v} value={v}>{r}</option>)}
        </select>
        <select className={`${classeInputLivre} w-56`} value={filtro('categoria')} onChange={(e) => mudar('categoria', e.target.value)} aria-label="Categoria">
          <option value="">Todas as categorias</option>
          {cats.data?.results.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
        </select>
        <select className={`${classeInputLivre} w-48`} value={filtro('docs')} onChange={(e) => mudar('docs', e.target.value)} aria-label="Documentos">
          <option value="">Documentos: todos</option>
          <option value="vencidos">Com documento vencido</option>
        </select>
        <select className={`${classeInputLivre} w-44`} value={filtro('responsavel')} onChange={(e) => mudar('responsavel', e.target.value)} aria-label="Responsável">
          <option value="">Todos</option>
          <option value="meus">Sob minha responsabilidade</option>
        </select>
        <select className={`${classeInputLivre} w-44`} value={filtro('ordem')} onChange={(e) => mudar('ordem', e.target.value)} aria-label="Ordenar">
          <option value="">Ordem alfabética</option>
          <option value="pedidos">Mais pedidos abertos</option>
          <option value="nota">Melhor avaliação</option>
        </select>
      </div>
      <Cartao>
        {!lista.data ? <p className="text-sm text-slate-500">Carregando…</p> : !lista.data.results.length ? <p className="text-sm text-slate-500">Nenhum fornecedor encontrado.</p> : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr><th className="py-1 pr-3">Fornecedor</th><th className="py-1 pr-3">Categorias</th><th className="py-1 pr-3">Situação</th><th className="py-1 pr-3 text-right">Pedidos abertos</th><th className="py-1 pr-3 text-right">Nota</th><th className="py-1">Responsável</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {lista.data.results.map((f) => (
                    <tr key={f.id} className="hover:bg-slate-50">
                      <td className="py-1.5 pr-3">
                        <Link to={`/fornecedores/${f.id}`} className="font-medium text-marca hover:underline">{f.nome_fantasia || f.razao_social}</Link>
                        {f.origem === 'MANUAL' && <span className="ml-1"><Selo cor="azul">Fora do Sankhya</Selo></span>}
                        <div className="text-xs text-slate-400">{f.cnpj || 'sem CNPJ'}{f.cidade && ` · ${f.cidade}/${f.uf}`}</div>
                      </td>
                      <td className="py-1.5 pr-3 text-xs text-slate-600">{f.categorias_nomes.join(', ') || '—'}</td>
                      <td className="py-1.5 pr-3">
                        <div className="flex flex-wrap gap-1">
                          <SeloStatus mapa={SITUACAO_FORNECEDOR} valor={f.situacao} />
                          {f.docs_vencidos && <Selo cor="vermelho">Documento vencido</Selo>}
                        </div>
                        {f.homologacao_validade && <div className="text-xs text-slate-400">até {data(f.homologacao_validade)}</div>}
                      </td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{f.pedidos_abertos}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{f.nota_avaliacao ? Number(f.nota_avaliacao).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) : '—'}</td>
                      <td className="py-1.5">{f.responsavel_nome ?? <span className="text-slate-400">—</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="mt-3 flex items-center justify-between text-sm text-slate-500">
              <span>{lista.data.count} fornecedores</span>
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

function NovoFornecedor() {
  const navegar = useNavigate()
  const [f, setF] = useState({ razao_social: '', nome_fantasia: '', cnpj: '', cidade: '', uf: '', contato_nome: '', contato_telefone: '', contato_email: '' })
  const [erro, setErro] = useState('')
  const criar = useMutation({
    mutationFn: () => enviar<FornecedorDetalhe>('/fornecedores/', f),
    onSuccess: (n) => navegar(`/fornecedores/${n.id}`),
    onError: (e: Error) => setErro(e.message),
  })
  const campo = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <div className="mb-4">
      <Cartao titulo="Novo fornecedor (ainda não cadastrado no Sankhya)">
        <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); criar.mutate() }}>
          <div className="md:col-span-2"><Campo rotulo="Razão social"><input required className={classeInput} value={f.razao_social} onChange={campo('razao_social')} /></Campo></div>
          <Campo rotulo="Nome fantasia"><input className={classeInput} value={f.nome_fantasia} onChange={campo('nome_fantasia')} /></Campo>
          <Campo rotulo="CNPJ"><input className={classeInput} value={f.cnpj} onChange={campo('cnpj')} /></Campo>
          <Campo rotulo="Cidade"><input className={classeInput} value={f.cidade} onChange={campo('cidade')} /></Campo>
          <Campo rotulo="UF"><input maxLength={2} className={classeInput} value={f.uf} onChange={(e) => setF({ ...f, uf: e.target.value.toUpperCase() })} /></Campo>
          <Campo rotulo="Contato"><input className={classeInput} value={f.contato_nome} onChange={campo('contato_nome')} /></Campo>
          <Campo rotulo="Telefone"><input className={classeInput} value={f.contato_telefone} onChange={campo('contato_telefone')} /></Campo>
          {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-4">{erro}</p>}
          <div className="md:col-span-4"><Botao type="submit" disabled={criar.isPending}>Criar ficha</Botao></div>
        </form>
      </Cartao>
    </div>
  )
}
