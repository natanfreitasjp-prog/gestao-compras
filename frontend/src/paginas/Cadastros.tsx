import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, enviar } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, Campo, classeInput, Selo, Titulo } from '../componentes/ui'

// Cadastros básicos digitados à mão (modo sem Sankhya). Não há exclusão: desative o registro.

interface Registro {
  id: string
  codigo_sankhya: string | null
  nome: string
  ativo: boolean
  origem: string
  [campo: string]: string | boolean | null
}

interface Tipo {
  chave: string
  titulo: string
  url: string
  extras: { campo: string; rotulo: string }[]
}

const TIPOS: Tipo[] = [
  { chave: 'obras', titulo: 'Obras e projetos', url: '/obras/', extras: [{ campo: 'abreviatura', rotulo: 'Abreviatura' }] },
  { chave: 'empresas', titulo: 'Empresas', url: '/empresas/', extras: [{ campo: 'razao_social', rotulo: 'Razão social' }, { campo: 'cnpj', rotulo: 'CNPJ' }] },
  { chave: 'centros', titulo: 'Centros de custo', url: '/centros-custo/', extras: [] },
  { chave: 'condicoes', titulo: 'Condições de pagamento', url: '/condicoes-pagamento/', extras: [] },
]

export default function Cadastros() {
  const [aba, setAba] = useState(TIPOS[0].chave)
  const tipo = TIPOS.find((t) => t.chave === aba)!
  return (
    <>
      <Titulo sub="Cadastre aqui o que os pedidos usam. Produtos ficam no Catálogo de produtos e fornecedores na Vendor List.">
        Cadastros básicos
      </Titulo>
      <div className="mb-4 flex flex-wrap gap-2 text-sm">
        {TIPOS.map((t) => (
          <button key={t.chave} onClick={() => setAba(t.chave)}
            className={`rounded-md px-3 py-1.5 ${aba === t.chave ? 'bg-marca text-white' : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50'}`}>
            {t.titulo}
          </button>
        ))}
        <Link to="/produtos" className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-slate-700 hover:bg-slate-50">Produtos →</Link>
        <Link to="/fornecedores" className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-slate-700 hover:bg-slate-50">Fornecedores →</Link>
      </div>
      <Lista key={tipo.chave} tipo={tipo} />
    </>
  )
}

function Lista({ tipo }: { tipo: Tipo }) {
  const { tem } = useAuth()
  const [busca, setBusca] = useState('')
  const [editando, setEditando] = useState<Registro | 'novo' | null>(null)
  const { data: lista = [], isLoading } = useQuery({
    queryKey: ['cadastro', tipo.chave, busca],
    queryFn: () => api<Registro[]>(`${tipo.url}?busca=${encodeURIComponent(busca)}`),
  })
  return (
    <Cartao titulo={tipo.titulo} acoes={tem('cadastros.criar') && <Botao onClick={() => setEditando('novo')}>Novo</Botao>}>
      {editando && <Formulario tipo={tipo} registro={editando === 'novo' ? null : editando} fechar={() => setEditando(null)} />}
      <input type="search" className={`${classeInput} mb-3 max-w-sm`} placeholder="Buscar"
        onKeyDown={(e) => { if (e.key === 'Enter') setBusca((e.target as HTMLInputElement).value) }} />
      {isLoading ? <p className="text-sm text-slate-500">Carregando…</p> : lista.length === 0 ? (
        <p className="text-sm text-slate-500">Nada cadastrado ainda. Clique em <b>Novo</b>.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-3">Nome</th>
                {tipo.extras.map((x) => <th key={x.campo} className="py-2 pr-3">{x.rotulo}</th>)}
                <th className="py-2 pr-3">Situação</th>
                <th className="py-2 pr-3">Origem</th>
                <th className="py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {lista.map((r) => (
                <tr key={r.id}>
                  <td className="py-1.5 pr-3">{r.nome}</td>
                  {tipo.extras.map((x) => <td key={x.campo} className="py-1.5 pr-3">{String(r[x.campo] ?? '')}</td>)}
                  <td className="py-1.5 pr-3">{r.ativo ? <Selo cor="verde">Ativo</Selo> : <Selo>Inativo</Selo>}</td>
                  <td className="py-1.5 pr-3 text-xs text-slate-500">{r.origem === 'ERP' ? 'Sankhya' : 'Manual'}</td>
                  <td className="py-1.5 text-right">
                    {tem('cadastros.editar') && r.origem !== 'ERP' && (
                      <button className="text-marca hover:underline" onClick={() => setEditando(r)}>Editar</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Cartao>
  )
}

function Formulario({ tipo, registro, fechar }: { tipo: Tipo; registro: Registro | null; fechar: () => void }) {
  const qc = useQueryClient()
  const inicial: Record<string, string | boolean> = { nome: registro?.nome ?? '', ativo: registro?.ativo ?? true }
  for (const x of tipo.extras) inicial[x.campo] = String(registro?.[x.campo] ?? '')
  const [f, setF] = useState(inicial)
  const [erro, setErro] = useState('')
  const salvar = useMutation({
    mutationFn: () => registro ? enviar(`${tipo.url}${registro.id}/`, f, 'PATCH') : enviar(tipo.url, f),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['cadastro', tipo.chave] })
      qc.invalidateQueries({ queryKey: ['opcoes'] })
      fechar()
    },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <form className="mb-4 grid gap-3 rounded-md border border-blue-100 bg-blue-50/40 p-3 md:grid-cols-4"
      onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
      <div className="md:col-span-2">
        <Campo rotulo="Nome"><input required autoFocus className={classeInput} value={String(f.nome)} onChange={(e) => setF({ ...f, nome: e.target.value })} /></Campo>
      </div>
      {tipo.extras.map((x) => (
        <Campo key={x.campo} rotulo={x.rotulo}>
          <input className={classeInput} value={String(f[x.campo])} onChange={(e) => setF({ ...f, [x.campo]: e.target.value })} />
        </Campo>
      ))}
      <label className="flex items-center gap-2 self-end text-sm">
        <input type="checkbox" checked={!!f.ativo} onChange={(e) => setF({ ...f, ativo: e.target.checked })} /> Ativo
      </label>
      {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-4">{erro}</p>}
      <div className="flex gap-2 md:col-span-4">
        <Botao type="submit" disabled={salvar.isPending}>{registro ? 'Salvar' : 'Cadastrar'}</Botao>
        <Botao type="button" variante="secundario" onClick={fechar}>Cancelar</Botao>
      </div>
    </form>
  )
}
