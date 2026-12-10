import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../api'
import { Cartao, classeInputLivre, Titulo } from '../componentes/ui'
import type { IndicadoresComprador } from '../tipos'

const pct = (v: number | null) => (v === null ? '—' : `${v.toLocaleString('pt-BR')}%`)

function Celula({ v, ruim, bom, sufixo = '' }: { v: number | null; ruim?: (n: number) => boolean; bom?: (n: number) => boolean; sufixo?: string }) {
  const cor = v === null ? 'text-slate-400' : ruim?.(v) ? 'text-red-700 font-semibold' : bom?.(v) ? 'text-green-700' : ''
  return <td className={`py-1.5 pr-3 text-right tabular-nums ${cor}`}>{v === null ? '—' : sufixo === '%' ? pct(v) : `${v.toLocaleString('pt-BR')}${sufixo}`}</td>
}

// Painel de desempenho de acompanhamento por comprador.
export default function Desempenho() {
  const hoje = new Date()
  const [de, setDe] = useState(new Date(hoje.getTime() - 30 * 86400000).toISOString().slice(0, 10))
  const [ate, setAte] = useState(hoje.toISOString().slice(0, 10))
  const q = useQuery({
    queryKey: ['desempenho', de, ate],
    queryFn: () => api<{ compradores: IndicadoresComprador[] }>(`/indicadores/desempenho/?de=${de}&ate=${ate}`),
  })
  return (
    <>
      <Titulo sub="Follow-ups em dia, qualidade dos registros, entregas e tarefas no prazo, tempo de ciência e escalonamentos.">Desempenho dos compradores</Titulo>
      <div className="mb-3 flex flex-wrap items-end gap-3 text-sm">
        <label>De <input type="date" className={`${classeInputLivre} w-40`} value={de} onChange={(e) => setDe(e.target.value)} /></label>
        <label>Até <input type="date" className={`${classeInputLivre} w-40`} value={ate} onChange={(e) => setAte(e.target.value)} /></label>
      </div>
      <Cartao>
        {!q.data ? <p className="text-sm text-slate-500">Carregando…</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-1 pr-3">Comprador</th>
                  <th className="py-1 pr-3 text-right" title="Pedidos em aberto sob responsabilidade">Pedidos abertos</th>
                  <th className="py-1 pr-3 text-right" title="Follow-ups registrados no período">Follow-ups</th>
                  <th className="py-1 pr-3 text-right" title="Pedidos abertos com follow-up em dia">Em dia</th>
                  <th className="py-1 pr-3 text-right">Vencidos</th>
                  <th className="py-1 pr-3 text-right" title="Registros com retorno do fornecedor, próxima data e justificativa quando mudou o prazo">Qualidade</th>
                  <th className="py-1 pr-3 text-right">Pedidos atrasados</th>
                  <th className="py-1 pr-3 text-right" title="Entregues no período dentro da previsão">Entregas no prazo</th>
                  <th className="py-1 pr-3 text-right">Tarefas concluídas</th>
                  <th className="py-1 pr-3 text-right">Tarefas no prazo</th>
                  <th className="py-1 pr-3 text-right">Tarefas atrasadas</th>
                  <th className="py-1 pr-3 text-right" title="Tempo médio entre atribuição e ciência">Ciência (h)</th>
                  <th className="py-1 pr-3 text-right" title="Avisos escalados ao coordenador por falta de tratamento">Escalados</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {q.data.compradores.map((c) => (
                  <tr key={c.usuario}>
                    <td className="py-1.5 pr-3 font-medium">{c.nome}</td>
                    <Celula v={c.pedidos_abertos} />
                    <Celula v={c.followups_registrados} />
                    <Celula v={c.followups_em_dia_pct} sufixo="%" ruim={(n) => n < 80} bom={(n) => n >= 95} />
                    <Celula v={c.followups_vencidos} ruim={(n) => n > 0} />
                    <Celula v={c.qualidade_followup_pct} sufixo="%" ruim={(n) => n < 70} bom={(n) => n >= 90} />
                    <Celula v={c.pedidos_atrasados} ruim={(n) => n > 0} />
                    <Celula v={c.entregas_no_prazo_pct} sufixo="%" ruim={(n) => n < 80} bom={(n) => n >= 95} />
                    <Celula v={c.tarefas_concluidas} />
                    <Celula v={c.tarefas_no_prazo_pct} sufixo="%" ruim={(n) => n < 80} bom={(n) => n >= 95} />
                    <Celula v={c.tarefas_atrasadas} ruim={(n) => n > 0} />
                    <Celula v={c.horas_ate_ciencia} ruim={(n) => n > 24} />
                    <Celula v={c.avisos_escalados} ruim={(n) => n > 0} />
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
