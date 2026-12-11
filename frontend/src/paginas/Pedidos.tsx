import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { api, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInput, Selo, Titulo } from '../componentes/ui'
import { FLUXOS } from '../fluxos'
import { APROVACAO, data, ENTREGA, moeda, NF, SeloPrazo, SeloStatus } from '../status'
import type { PedidoLista } from '../tipos'

const SITUACOES: Record<string, string> = {
  abertos: 'Em aberto',
  atrasados: 'Atrasados',
  vencendo: 'Vencem em até 3 dias',
  aguardando_nf: 'Entregues sem NF',
  em_andamento: 'Aprovados em andamento',
}

export default function Pedidos() {
  const [params, setParams] = useSearchParams()
  const { tem } = useAuth()
  const pagina = Number(params.get('page') ?? 1)
  const qs = params.toString()
  const { data: d, isFetching } = useQuery({
    queryKey: ['pedidos', qs],
    queryFn: () => api<Paginado<PedidoLista>>(`/pedidos/?${qs}`),
    placeholderData: keepPreviousData,
  })

  const definir = (chave: string, valor: string) => {
    const p = new URLSearchParams(params)
    if (valor) p.set(chave, valor)
    else p.delete(chave)
    p.delete('page')
    setParams(p)
  }
  const sel = (chave: string, opcoes: Record<string, string>, vazio: string) => (
    <select className={`${classeInput} w-auto`} value={params.get(chave) ?? ''} onChange={(e) => definir(chave, e.target.value)}>
      <option value="">{vazio}</option>
      {Object.entries(opcoes).map(([v, r]) => (
        <option key={v} value={v}>{r}</option>
      ))}
    </select>
  )
  const total = d?.count ?? 0
  const paginas = Math.max(1, Math.ceil(total / 50))

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Pedidos cadastrados no sistema (e os do Sankhya, quando a integração estiver ligada).">
          Pedidos de compra
        </Titulo>
        {tem('pedidos.criar') && <Link to="/pedidos/novo" className="rounded-md bg-marca px-3 py-1.5 text-sm font-medium text-white hover:bg-blue-800">Novo pedido</Link>}
      </div>
      <Cartao>
        <div className="mb-3 flex flex-wrap gap-2">
          <input
            type="search"
            className={`${classeInput} w-64`}
            placeholder="Nº do pedido, fornecedor, CNPJ ou produto"
            defaultValue={params.get('busca') ?? ''}
            onKeyDown={(e) => e.key === 'Enter' && definir('busca', (e.target as HTMLInputElement).value)}
          />
          {sel('situacao', SITUACOES, 'Todas as situações')}
          {sel('status_aprovacao', Object.fromEntries(Object.entries(APROVACAO).map(([k, v]) => [k, v[0]])), 'Aprovação')}
          {sel('status_entrega', Object.fromEntries(Object.entries(ENTREGA).filter(([k]) => k !== 'CANCELADO').map(([k, v]) => [k, v[0]])), 'Entrega')}
          {sel('status_nf', Object.fromEntries(Object.entries(NF).map(([k, v]) => [k, v[0]])), 'Nota fiscal')}
          {sel('fluxo', Object.fromEntries(Object.entries(FLUXOS).filter(([k]) => k)), 'Fluxo')}
          {sel('comprador', { meus: 'Meus pedidos', sem: 'Sem comprador' }, 'Todos os compradores')}
          {qs && <Botao variante="secundario" onClick={() => setParams(new URLSearchParams())}>Limpar</Botao>}
        </div>
        <p className="mb-2 text-xs text-slate-500">{isFetching ? 'Atualizando…' : `${total} pedido(s)`}</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-3">Pedido</th>
                <th className="py-2 pr-3">Emissão</th>
                <th className="py-2 pr-3">Fornecedor</th>
                <th className="py-2 pr-3">Obra</th>
                <th className="py-2 pr-3">Comprador</th>
                <th className="py-2 pr-3 text-right">Valor</th>
                <th className="py-2 pr-3">Aprovação</th>
                <th className="py-2 pr-3">Entrega</th>
                <th className="py-2 pr-3">NF</th>
                <th className="py-2 pr-3">Prazo</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {d?.results.map((p) => (
                <tr key={p.id} className={p.atrasado ? 'bg-red-50/40' : ''}>
                  <td className="py-2 pr-3 whitespace-nowrap">
                    <Link to={`/pedidos/${p.id}`} className="font-medium text-marca hover:underline">{p.numero}</Link>
                    {p.exemplo && <span className="ml-1"><Selo cor="azul">EXEMPLO</Selo></span>}
                    <div className="text-xs text-slate-400">TOP {p.top_codigo ?? '—'} · {FLUXOS[p.fluxo] ?? p.fluxo}</div>
                  </td>
                  <td className="py-2 pr-3 whitespace-nowrap">{data(p.data_emissao)}</td>
                  <td className="py-2 pr-3">{p.fornecedor_nome ?? '—'}</td>
                  <td className="py-2 pr-3">{p.projeto_nome ?? '—'}</td>
                  <td className="py-2 pr-3">{p.comprador_nome ?? <span className="text-orange-600">Sem comprador</span>}</td>
                  <td className="py-2 pr-3 text-right tabular-nums whitespace-nowrap">{moeda(p.valor_total)}</td>
                  <td className="py-2 pr-3"><SeloStatus mapa={APROVACAO} valor={p.status_aprovacao} /></td>
                  <td className="py-2 pr-3"><SeloStatus mapa={ENTREGA} valor={p.status_entrega} /></td>
                  <td className="py-2 pr-3"><SeloStatus mapa={NF} valor={p.status_nf} /></td>
                  <td className="py-2 pr-3 whitespace-nowrap">
                    {p.status_entrega === 'ENTREGUE' ? <Selo cor="verde">Concluído</Selo> : <SeloPrazo atrasado={p.atrasado} dias={p.dias_atraso} previsao={p.previsao_vigente} />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {paginas > 1 && (
          <div className="mt-3 flex items-center gap-2 text-sm">
            <Botao variante="secundario" disabled={pagina <= 1} onClick={() => definir('page', String(pagina - 1))}>Anterior</Botao>
            <span>Página {pagina} de {paginas}</span>
            <Botao variante="secundario" disabled={pagina >= paginas} onClick={() => definir('page', String(pagina + 1))}>Próxima</Botao>
          </div>
        )}
      </Cartao>
    </>
  )
}
