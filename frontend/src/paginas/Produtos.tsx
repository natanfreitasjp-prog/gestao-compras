import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, Selo, Titulo } from '../componentes/ui'
import { data } from '../status'
import type { Produto } from '../tipos'

export default function Produtos() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const [busca, setBusca] = useState('')
  const [pagina, setPagina] = useState(1)
  const [editando, setEditando] = useState<Produto | 'novo' | null>(null)
  const { data: d } = useQuery({
    queryKey: ['produtos', busca, pagina],
    queryFn: () => api<Paginado<Produto>>(`/produtos/?busca=${encodeURIComponent(busca)}&page=${pagina}`),
    placeholderData: keepPreviousData,
  })
  const marcar = useMutation({
    mutationFn: (p: Produto) => enviar(`/produtos/${p.id}/`, { essencial_obra: !p.essencial_obra }, 'PATCH'),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['produtos'] }),
  })
  const paginas = Math.max(1, Math.ceil((d?.count ?? 0) / 50))

  return (
    <>
      <Titulo sub="Produtos e serviços usados nos pedidos. Marque os materiais essenciais para a obra: eles pesam na criticidade dos pedidos.">
        Catálogo de produtos
      </Titulo>
      <Cartao titulo="Produtos e serviços" acoes={tem('cadastros.criar') && <Botao onClick={() => setEditando('novo')}>Novo produto</Botao>}>
        {editando && <FormProduto produto={editando === 'novo' ? null : editando} fechar={() => setEditando(null)} />}
        <input
          type="search"
          className={`${classeInput} mb-3 max-w-sm`}
          placeholder="Código, descrição ou referência"
          onKeyDown={(e) => { if (e.key === 'Enter') { setBusca((e.target as HTMLInputElement).value); setPagina(1) } }}
        />
        <p className="mb-2 text-xs text-slate-500">{d?.count ?? 0} produto(s)</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-3">Código</th>
                <th className="py-2 pr-3">Descrição</th>
                <th className="py-2 pr-3">Un.</th>
                <th className="py-2 pr-3">Grupo</th>
                <th className="py-2 pr-3">Marca</th>
                <th className="py-2 pr-3 text-right">Pedidos em aberto</th>
                <th className="py-2 pr-3">Situação</th>
                <th className="py-2 pr-3">Essencial p/ obra</th>
                <th className="py-2" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {d?.results.map((p) => (
                <tr key={p.id}>
                  <td className="py-1.5 pr-3 tabular-nums">{p.codigo_sankhya}</td>
                  <td className="py-1.5 pr-3">{p.descricao}</td>
                  <td className="py-1.5 pr-3">{p.unidade}</td>
                  <td className="py-1.5 pr-3">{p.grupo}</td>
                  <td className="py-1.5 pr-3">{p.marca}</td>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{p.pedidos_abertos}</td>
                  <td className="py-1.5 pr-3">{p.ativo ? <Selo cor="verde">Ativo</Selo> : <Selo>Inativo</Selo>}</td>
                  <td className="py-1.5 pr-3">
                    <input type="checkbox" checked={p.essencial_obra} disabled={!tem('pedidos.editar') || marcar.isPending} onChange={() => marcar.mutate(p)} aria-label="Material essencial para a obra" />
                  </td>
                  <td className="py-1.5 text-right text-xs">
                    {p.origem === 'ERP' ? <span className="text-slate-500">Sankhya {data(p.sincronizado_em)}</span>
                      : tem('pedidos.editar') && <button className="text-marca hover:underline" onClick={() => setEditando(p)}>Editar</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {paginas > 1 && (
          <div className="mt-3 flex items-center gap-2 text-sm">
            <Botao variante="secundario" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</Botao>
            <span>Página {pagina} de {paginas}</span>
            <Botao variante="secundario" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Próxima</Botao>
          </div>
        )}
      </Cartao>
    </>
  )
}

function FormProduto({ produto, fechar }: { produto: Produto | null; fechar: () => void }) {
  const qc = useQueryClient()
  const [f, setF] = useState({
    descricao: produto?.descricao ?? '', unidade: produto?.unidade ?? '', grupo: produto?.grupo ?? '',
    marca: produto?.marca ?? '', referencia: produto?.referencia ?? '', ncm: produto?.ncm ?? '', ativo: produto?.ativo ?? true,
  })
  const [erro, setErro] = useState('')
  const salvar = useMutation({
    mutationFn: () => produto ? enviar(`/produtos/${produto.id}/`, f, 'PATCH') : enviar('/produtos/', f),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['produtos'] }); fechar() },
    onError: (e: Error) => setErro(e.message),
  })
  const campo = (k: 'descricao' | 'unidade' | 'grupo' | 'marca' | 'referencia' | 'ncm') =>
    (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  return (
    <form className="mb-4 grid gap-3 rounded-md border border-blue-100 bg-blue-50/40 p-3 md:grid-cols-6"
      onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
      <div className="md:col-span-3"><Campo rotulo="Descrição"><input required autoFocus className={classeInput} value={f.descricao} onChange={campo('descricao')} /></Campo></div>
      <Campo rotulo="Unidade (UN, SC, M…)"><input maxLength={10} className={classeInput} value={f.unidade} onChange={(e) => setF({ ...f, unidade: e.target.value.toUpperCase() })} /></Campo>
      <div className="md:col-span-2">
        <Campo rotulo="Grupo">
          <select className={classeInput} value={f.grupo} onChange={campo('grupo')}>
            <option value="">—</option>
            <option value="04.00">04 · Consumo interno (escritório, limpeza)</option>
            <option value="05.00">05 · Segurança do trabalho (EPI)</option>
            <option value="06.00">06 · Ferramentas</option>
            <option value="07.00">07 · Ativos (máquinas, equipamentos, TI)</option>
            <option value="08.00">08 · Materiais aplicados em obras</option>
            {f.grupo && !['04.00', '05.00', '06.00', '07.00', '08.00'].includes(f.grupo) && <option value={f.grupo}>{f.grupo}</option>}
          </select>
        </Campo>
      </div>
      <Campo rotulo="Marca"><input className={classeInput} value={f.marca} onChange={campo('marca')} /></Campo>
      <Campo rotulo="Referência"><input className={classeInput} value={f.referencia} onChange={campo('referencia')} /></Campo>
      <Campo rotulo="NCM"><input className={classeInput} value={f.ncm} onChange={campo('ncm')} /></Campo>
      <label className="flex items-center gap-2 self-end text-sm">
        <input type="checkbox" checked={f.ativo} onChange={(e) => setF({ ...f, ativo: e.target.checked })} /> Ativo
      </label>
      {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-6">{erro}</p>}
      <div className="flex gap-2 md:col-span-6">
        <Botao type="submit" disabled={salvar.isPending}>{produto ? 'Salvar' : 'Cadastrar'}</Botao>
        <Botao type="button" variante="secundario" onClick={fechar}>Cancelar</Botao>
      </div>
    </form>
  )
}
