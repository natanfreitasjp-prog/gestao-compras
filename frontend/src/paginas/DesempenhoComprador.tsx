import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Cartao, dataHora, Selo, Titulo } from '../componentes/ui'
import { data, SeloStatus, STATUS_TAREFA } from '../status'
import type { ItemCatalogo, MetaProgresso } from '../tipos'
import { BarrasMetas, corNota, usePeriodo, valorFmt, type Painel } from './Desempenho'

interface Detalhe {
  usuario: number; nome: string; catalogo: ItemCatalogo[]; indicadores: Record<string, number | null>; nota: number | null
  evolucao: { semana: string; nota: number | null; gravada: boolean; valores: Record<string, number | null> }[]
  metas: MetaProgresso[]
  pedidos_sem_followup: { id: string; numero: string; fornecedor: string; proximo_followup: string | null }[]
  pedidos_atrasados: { id: string; numero: string; fornecedor: string; previsao: string | null; dias_atraso: number }[]
  tarefas_abertas: { id: string; titulo: string; prazo: string; status: string; atrasada: boolean }[]
  ultimos_followups: { id: string; pedido: string; numero: string; registrado_em: string; canal: string; retorno: string; completo: boolean }[]
}

const GRUPOS: [string, string[]][] = [
  ['Follow-up', ['pedidos_abertos', 'pedidos_acompanhados', 'followups_registrados', 'followups_em_dia_pct', 'followups_vencidos', 'qualidade_followup_pct']],
  ['Prazos e entregas', ['pedidos_atrasados', 'entregas_no_prazo_pct', 'previsao_confiavel_pct', 'mudancas_prazo_por_pedido', 'atrasos_tratados_pct', 'avisos_escalados']],
  ['Tarefas', ['tarefas_concluidas', 'tarefas_no_prazo_pct', 'tarefas_atrasadas', 'horas_ate_ciencia', 'horas_ate_conclusao']],
  ['Fornecedores', ['fornecedores_prospectados', 'cadastros_completos']],
]

// Painel de um comprador: nota, indicadores, evolução semanal, metas e os registros por trás dos números.
export default function DesempenhoComprador() {
  const { id } = useParams()
  const { tem } = useAuth()
  const { de, ate, campos } = usePeriodo()
  const q = useQuery({ queryKey: ['indicador-comprador', id, de, ate], queryFn: () => api<Detalhe>(`/indicadores/comprador/${id}/?de=${de}&ate=${ate}`) })
  const pos = useQuery({ queryKey: ['indicadores', de, ate], queryFn: () => api<Painel>(`/indicadores/painel/?de=${de}&ate=${ate}`) })
  if (!q.data) return <p className="text-sm text-slate-500">{q.error ? (q.error as Error).message : 'Carregando…'}</p>
  const x = q.data
  const cat = Object.fromEntries(x.catalogo.map((c) => [c.chave, c]))
  const linha = pos.data?.compradores.find((c) => c.usuario === x.usuario)
  const maxNota = 100

  return (
    <>
      {tem('indicadores.ver_todos') && <div className="mb-2 text-sm"><Link to="/indicadores" className="text-marca hover:underline">← Desempenho da equipe</Link></div>}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <Titulo sub="Os números abaixo podem ser conferidos nos registros listados no fim da página.">{x.nome}</Titulo>
        <div className="mb-5">{campos}</div>
      </div>
      <div className="mb-4 grid gap-4 lg:grid-cols-4">
        <Cartao titulo="Nota do período">
          <div className={`text-4xl font-semibold tabular-nums ${corNota(x.nota)}`}>{valorFmt(x.nota, 'qtd')}</div>
          {linha?.posicao && <p className="mt-1 text-sm text-slate-600">{linha.posicao}º lugar entre {pos.data?.equipe} compradores</p>}
        </Cartao>
        <div className="lg:col-span-3">
          <Cartao titulo="Evolução semanal da nota">
            <div className="flex h-32 items-end gap-2">
              {x.evolucao.map((s) => (
                <div key={s.semana} className="flex flex-1 flex-col items-center justify-end gap-1">
                  <span className="text-xs tabular-nums text-slate-600">{s.nota === null ? '—' : Math.round(s.nota)}</span>
                  <div className={`w-full rounded-t ${s.gravada ? 'bg-marca' : 'bg-blue-300'}`} style={{ height: `${s.nota === null ? 2 : Math.max(4, (s.nota / maxNota) * 90)}px` }} title={s.gravada ? 'Semana encerrada (gravada)' : 'Semana atual'} />
                  <span className="text-[10px] text-slate-400">{data(s.semana).slice(0, 5)}</span>
                </div>
              ))}
            </div>
          </Cartao>
        </div>
      </div>
      <div className="mb-4 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {GRUPOS.map(([titulo, chaves]) => (
          <Cartao key={titulo} titulo={titulo}>
            <dl className="space-y-1.5 text-sm">
              {chaves.map((k) => (
                <div key={k} className="flex justify-between gap-2">
                  <dt className={cat[k]?.na_nota ? 'text-marca' : 'text-slate-600'}>{cat[k]?.nome ?? k}</dt>
                  <dd className="font-semibold tabular-nums">{valorFmt(x.indicadores[k], cat[k]?.tipo ?? 'qtd')}</dd>
                </div>
              ))}
            </dl>
          </Cartao>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Cartao titulo="Metas do mês"><BarrasMetas metas={x.metas} /></Cartao>
        <Cartao titulo={`Tarefas abertas (${x.tarefas_abertas.length})`}>
          <ul className="divide-y divide-slate-100 text-sm">
            {x.tarefas_abertas.map((t) => (
              <li key={t.id} className="flex items-center justify-between gap-2 py-1.5">
                <Link to={`/tarefas?abrir=${t.id}`} className="text-marca hover:underline">{t.titulo}</Link>
                <span className="flex items-center gap-2"><span className={t.atrasada ? 'font-medium text-red-700' : ''}>{data(t.prazo)}</span><SeloStatus mapa={STATUS_TAREFA} valor={t.status} /></span>
              </li>
            ))}
            {!x.tarefas_abertas.length && <li className="py-1.5 text-slate-500">Nenhuma.</li>}
          </ul>
        </Cartao>
        <Cartao titulo={`Pedidos sem follow-up (${x.pedidos_sem_followup.length})`}>
          <ul className="divide-y divide-slate-100 text-sm">
            {x.pedidos_sem_followup.map((p) => (
              <li key={p.id} className="flex justify-between gap-2 py-1.5"><Link to={`/pedidos/${p.id}`} className="text-marca hover:underline">{p.numero}</Link><span className="text-slate-600">{p.fornecedor}</span><span className="text-red-700">previsto {data(p.proximo_followup)}</span></li>
            ))}
            {!x.pedidos_sem_followup.length && <li className="py-1.5 text-slate-500">Nenhum.</li>}
          </ul>
        </Cartao>
        <Cartao titulo={`Pedidos atrasados (${x.pedidos_atrasados.length})`}>
          <ul className="divide-y divide-slate-100 text-sm">
            {x.pedidos_atrasados.map((p) => (
              <li key={p.id} className="flex justify-between gap-2 py-1.5"><Link to={`/pedidos/${p.id}`} className="text-marca hover:underline">{p.numero}</Link><span className="text-slate-600">{p.fornecedor}</span><Selo cor="vermelho">{p.dias_atraso}d</Selo></li>
            ))}
            {!x.pedidos_atrasados.length && <li className="py-1.5 text-slate-500">Nenhum.</li>}
          </ul>
        </Cartao>
        <div className="lg:col-span-2">
          <Cartao titulo="Últimos follow-ups">
            <ul className="divide-y divide-slate-100 text-sm">
              {x.ultimos_followups.map((f) => (
                <li key={f.id} className="py-1.5">
                  <div className="text-xs text-slate-400">{dataHora(f.registrado_em)} · {f.canal} · <Link to={`/pedidos/${f.pedido}`} className="text-marca hover:underline">pedido {f.numero}</Link>
                    {!f.completo && <span className="ml-1 text-orange-700">(registro incompleto)</span>}</div>
                  {f.retorno}
                </li>
              ))}
              {!x.ultimos_followups.length && <li className="py-1.5 text-slate-500">Nenhum follow-up registrado.</li>}
            </ul>
          </Cartao>
        </div>
      </div>
    </>
  )
}
