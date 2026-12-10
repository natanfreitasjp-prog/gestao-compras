import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Cartao, classeInput, Titulo } from '../componentes/ui'
import { moeda, SeloPrazo } from '../status'
import type { PedidoLista } from '../tipos'
import { FLUXOS } from '../fluxos'

interface Dados {
  indicadores: Record<string, number> & { valor_total: string | null }
  por_comprador: { comprador: number | null; nome: string; total: number; abertos: number; atrasados: number; aguardando_aprovacao: number }[]
  mais_atrasados: PedidoLista[]
  por_fluxo: { fluxo: string; total: number; abertos: number }[]
}

const tons = {
  neutro: 'border-slate-200',
  atencao: 'border-orange-300 bg-orange-50/40',
  critico: 'border-red-300 bg-red-50/40',
  ok: 'border-green-300 bg-green-50/40',
}

function Card({ rotulo, valor, link, tom = 'neutro' }: { rotulo: string; valor: number | string; link: string; tom?: keyof typeof tons }) {
  return (
    <Link to={link} className={`block rounded-lg border bg-white p-4 shadow-sm transition hover:shadow ${tons[tom]}`}>
      <div className="text-sm text-slate-500">{rotulo}</div>
      <div className="mt-1 text-2xl font-semibold text-slate-900">{valor}</div>
    </Link>
  )
}

function Barras({ titulo, linhas }: { titulo: string; linhas: [string, number, string, string][] }) {
  const max = Math.max(1, ...linhas.map((l) => l[1]))
  return (
    <Cartao titulo={titulo}>
      <ul className="space-y-2">
        {linhas.map(([rotulo, n, cor, link]) => (
          <li key={rotulo}>
            <Link to={link} className="group grid grid-cols-[9rem_1fr_3rem] items-center gap-3 text-sm">
              <span className="text-slate-600 group-hover:text-slate-900">{rotulo}</span>
              <span className="h-3 rounded bg-slate-100">
                <span className={`block h-3 rounded ${cor}`} style={{ width: `${(n / max) * 100}%` }} />
              </span>
              <span className="text-right font-medium tabular-nums">{n}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Cartao>
  )
}

export default function Dashboard() {
  const [f, setF] = useState({ de: '', ate: '', comprador: '' })
  const qs = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()
  const { data: d, isLoading } = useQuery({ queryKey: ['dashboard', qs], queryFn: () => api<Dados>(`/dashboard/pedidos/?${qs}`) })
  const i = d?.indicadores
  const l = (extra: string) => `/pedidos?${[qs, extra].filter(Boolean).join('&')}`

  return (
    <>
      <Titulo sub="Clique em qualquer número para abrir a lista já filtrada.">Dashboard gerencial</Titulo>

      <div className="mb-4 flex flex-wrap items-end gap-3 rounded-lg border border-slate-200 bg-white p-3">
        <label className="text-xs text-slate-500">
          Emitidos de
          <input type="date" className={classeInput} value={f.de} onChange={(e) => setF({ ...f, de: e.target.value })} />
        </label>
        <label className="text-xs text-slate-500">
          até
          <input type="date" className={classeInput} value={f.ate} onChange={(e) => setF({ ...f, ate: e.target.value })} />
        </label>
        <label className="text-xs text-slate-500">
          Comprador
          <select className={classeInput} value={f.comprador} onChange={(e) => setF({ ...f, comprador: e.target.value })}>
            <option value="">Todos</option>
            <option value="meus">Meus pedidos</option>
            {d?.por_comprador.filter((c) => c.comprador).map((c) => (
              <option key={c.comprador} value={c.comprador!}>{c.nome}</option>
            ))}
            <option value="sem">Sem comprador vinculado</option>
          </select>
        </label>
        {qs && <button className="pb-2 text-sm text-marca hover:underline" onClick={() => setF({ de: '', ate: '', comprador: '' })}>Limpar filtros</button>}
      </div>

      {isLoading || !i ? (
        <p className="text-sm text-slate-500">Carregando indicadores…</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
            <Card rotulo="Pedidos em aberto" valor={i.abertos} link={l('situacao=abertos')} />
            <Card rotulo="Aguardando aprovação" valor={i.aguardando_aprovacao} link={l('status_aprovacao=AGUARDANDO')} tom="atencao" />
            <Card rotulo="Atrasados" valor={i.atrasados} link={l('situacao=atrasados')} tom={i.atrasados ? 'critico' : 'ok'} />
            <Card rotulo="Vencem em até 3 dias" valor={i.vencendo_3_dias} link={l('situacao=vencendo')} tom="atencao" />
            <Card rotulo="Entregues sem NF" valor={i.aguardando_nf} link={l('situacao=aguardando_nf')} tom={i.aguardando_nf ? 'atencao' : 'ok'} />
            <Card rotulo="Valor total" valor={moeda(i.valor_total)} link={l('')} />
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <Barras
              titulo="Aprovação"
              linhas={[
                ['Aguardando', i.aguardando_aprovacao, 'bg-yellow-400', l('status_aprovacao=AGUARDANDO')],
                ['Aprovados', i.aprovados, 'bg-green-500', l('status_aprovacao=APROVADO')],
                ['Reprovados', i.reprovados, 'bg-red-500', l('status_aprovacao=REPROVADO')],
                ['Cancelados', i.cancelados, 'bg-slate-400', l('status_aprovacao=CANCELADO')],
              ]}
            />
            <Barras
              titulo="Entrega"
              linhas={[
                ['Não entregues', i.nao_entregues, 'bg-slate-400', l('status_entrega=NAO_ENTREGUE')],
                ['Parciais', i.parciais, 'bg-orange-400', l('status_entrega=PARCIAL')],
                ['Entregues', i.entregues, 'bg-green-500', l('status_entrega=ENTREGUE')],
                ['Em andamento', i.em_andamento, 'bg-blue-500', l('situacao=em_andamento')],
              ]}
            />
            <Barras
              titulo="Nota fiscal"
              linhas={[
                ['NF lançada', i.nf_lancada, 'bg-green-500', l('status_nf=LANCADA')],
                ['NF não lançada', i.nf_nao_lancada, 'bg-slate-400', l('status_nf=NAO_LANCADA')],
                ['Entregues sem NF', i.aguardando_nf, 'bg-orange-400', l('situacao=aguardando_nf')],
              ]}
            />
          </div>

          <div className="mt-4">
            <Barras
              titulo="Pedidos em aberto por fluxo"
              linhas={d.por_fluxo.map((x) => [FLUXOS[x.fluxo] ?? x.fluxo, x.abertos, 'bg-blue-500', l(`fluxo=${x.fluxo}&situacao=abertos`)])}
            />
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <Cartao titulo="Pedidos mais atrasados">
              {d.mais_atrasados.length === 0 ? (
                <p className="text-sm text-green-700">Nenhum pedido atrasado.</p>
              ) : (
                <ul className="divide-y divide-slate-100 text-sm">
                  {d.mais_atrasados.map((p) => (
                    <li key={p.id}>
                      <Link to={`/pedidos/${p.id}`} className="flex items-center justify-between gap-3 py-2 hover:bg-slate-50">
                        <span>
                          <span className="font-medium">{p.numero}</span>{' '}
                          <span className="text-slate-500">· {p.fornecedor_nome ?? 'sem fornecedor'} · {p.comprador_nome ?? 'sem comprador'}</span>
                        </span>
                        <SeloPrazo atrasado={p.atrasado} dias={p.dias_atraso} previsao={p.previsao_vigente} />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </Cartao>
            <Cartao titulo="Pedidos por comprador">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr>
                    <th className="py-1">Comprador</th>
                    <th className="py-1 text-right">Em aberto</th>
                    <th className="py-1 text-right">Atrasados</th>
                    <th className="py-1 text-right">Aguard. aprovação</th>
                    <th className="py-1 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {d.por_comprador.map((c) => (
                    <tr key={c.comprador ?? 'sem'}>
                      <td className="py-1.5">
                        <Link className="hover:underline" to={`/pedidos?comprador=${c.comprador ?? 'sem'}`}>{c.nome}</Link>
                      </td>
                      <td className="py-1.5 text-right tabular-nums">{c.abertos}</td>
                      <td className={`py-1.5 text-right tabular-nums ${c.atrasados ? 'font-semibold text-red-600' : ''}`}>{c.atrasados}</td>
                      <td className="py-1.5 text-right tabular-nums">{c.aguardando_aprovacao}</td>
                      <td className="py-1.5 text-right tabular-nums">{c.total}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Cartao>
          </div>
        </>
      )}
    </>
  )
}
