import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInput, Selo, Titulo } from '../componentes/ui'
import { data } from '../status'
import type { Produto } from '../tipos'

export default function Produtos() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const [busca, setBusca] = useState('')
  const [pagina, setPagina] = useState(1)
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
      <Titulo sub="Catálogo completo importado do Sankhya (somente leitura). Marque os materiais essenciais para a obra: eles pesam na criticidade dos pedidos.">
        Catálogo de produtos
      </Titulo>
      <Cartao>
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
                <th className="py-2">Sincronizado</th>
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
                  <td className="py-1.5 text-xs text-slate-500">{data(p.sincronizado_em)}</td>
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
