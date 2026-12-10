import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, enviar } from '../api'
import { Botao, dataHora, Selo } from './ui'
import { data, moeda } from '../status'
import type { ExecucaoSync } from '../tipos'

interface Liberacao {
  id: string; evento: string; sequencia: number; solicitada_em: string | null; liberada_em: string | null
  situacao: 'PENDENTE' | 'LIBERADA' | 'REPROVADA'; liberador: string; valor: string; observacao: string; dias_esperando: number | null
}
interface Parcela {
  id: string; origem: string; desdobramento: string; vencimento: string | null; valor: string; data_baixa: string | null
  valor_baixa: string; provisao: boolean; situacao: 'PAGA' | 'VENCIDA' | 'A_VENCER'; historico: string
}
interface Dados {
  liberacoes: Liberacao[]; financeiro_ligado: boolean; parcelas: Parcela[]
  resumo_financeiro: { pago: string; a_vencer: string; vencido: string }
}

const LIB = { PENDENTE: ['amarelo', 'Aguardando'], LIBERADA: ['verde', 'Liberada'], REPROVADA: ['vermelho', 'Reprovada'] } as const
const FIN = { PAGA: ['verde', 'Paga'], VENCIDA: ['vermelho', 'Vencida'], A_VENCER: ['azul', 'A vencer'] } as const

// Como o pedido está no Sankhya: liberações (quem precisa aprovar) e o financeiro gerado.
export default function PedidoSankhya({ pedidoId, podeReimportar }: { pedidoId: string; podeReimportar: boolean }) {
  const qc = useQueryClient()
  const r = useQuery({ queryKey: ['pedido-sankhya', pedidoId], queryFn: () => api<Dados>(`/pedidos/${pedidoId}/sankhya/`) })
  const reimportar = useMutation({
    mutationFn: () => enviar<ExecucaoSync>(`/pedidos/${pedidoId}/reimportar/`, {}),
    onSuccess: () => {
      for (const k of ['pedido', 'pedido-sankhya', 'conferencia']) qc.invalidateQueries({ queryKey: [k] })
    },
  })
  const d = r.data
  if (!d) return <p className="text-sm text-slate-500">Carregando…</p>

  return (
    <div className="space-y-5">
      {podeReimportar && (
        <div className="flex flex-wrap items-center gap-3">
          <Botao variante="secundario" disabled={reimportar.isPending} onClick={() => reimportar.mutate()}>
            {reimportar.isPending ? 'Buscando no Sankhya…' : 'Reimportar este pedido do Sankhya'}
          </Botao>
          {reimportar.data && (
            <span className={`text-sm ${reimportar.data.situacao === 'FALHA' ? 'text-red-700' : 'text-green-700'}`}>{reimportar.data.mensagem}</span>
          )}
          {reimportar.isError && <span className="text-sm text-red-700">{(reimportar.error as Error).message}</span>}
        </div>
      )}
      <section>
        <h3 className="mb-2 text-sm font-semibold text-slate-700">Liberações (aprovação no Sankhya)</h3>
        {!d.liberacoes.length ? <p className="text-sm text-slate-500">Nenhuma liberação registrada para este pedido no Sankhya.</p> : (
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr><th className="py-1 pr-3">Evento</th><th className="py-1 pr-3">Quem libera</th><th className="py-1 pr-3">Pedida em</th>
                <th className="py-1 pr-3">Situação</th><th className="py-1 pr-3 text-right">Valor</th><th className="py-1">Observação</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {d.liberacoes.map((l) => (
                <tr key={l.id}>
                  <td className="py-1.5 pr-3">{l.evento || '—'}{l.sequencia > 0 && <span className="text-xs text-slate-400"> · seq. {l.sequencia}</span>}</td>
                  <td className="py-1.5 pr-3">{l.liberador || '—'}</td>
                  <td className="py-1.5 pr-3 whitespace-nowrap">{dataHora(l.solicitada_em)}</td>
                  <td className="py-1.5 pr-3"><Selo cor={LIB[l.situacao][0]}>{LIB[l.situacao][1]}</Selo>
                    {l.liberada_em && <span className="ml-1 text-xs text-slate-500">{dataHora(l.liberada_em)}</span>}
                    {l.dias_esperando !== null && <span className={`ml-1 text-xs ${l.dias_esperando > 2 ? 'text-red-700' : 'text-slate-500'}`}>há {l.dias_esperando} dia(s)</span>}</td>
                  <td className="py-1.5 pr-3 text-right tabular-nums">{moeda(l.valor)}</td>
                  <td className="py-1.5 text-slate-600">{l.observacao}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
      <section>
        <h3 className="mb-2 text-sm font-semibold text-slate-700">Financeiro (contas a pagar do pedido e das notas)</h3>
        {!d.financeiro_ligado ? (
          <p className="text-sm text-slate-500">A leitura do financeiro (TGFFIN) ainda está desligada. Ela é ligada quando o usuário de integração tiver acesso ao financeiro no Sankhya.</p>
        ) : !d.parcelas.length ? <p className="text-sm text-slate-500">Nenhuma parcela no Sankhya para este pedido.</p> : (
          <>
            <div className="mb-2 flex flex-wrap gap-2 text-sm">
              <span className="rounded bg-green-50 px-2 py-1 text-green-800">Pago {moeda(d.resumo_financeiro.pago)}</span>
              <span className="rounded bg-blue-50 px-2 py-1 text-blue-800">A vencer {moeda(d.resumo_financeiro.a_vencer)}</span>
              <span className="rounded bg-red-50 px-2 py-1 text-red-800">Vencido {moeda(d.resumo_financeiro.vencido)}</span>
            </div>
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr><th className="py-1 pr-3">Origem</th><th className="py-1 pr-3">Parcela</th><th className="py-1 pr-3">Vencimento</th>
                  <th className="py-1 pr-3 text-right">Valor</th><th className="py-1 pr-3">Situação</th><th className="py-1">Baixa</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {d.parcelas.map((f) => (
                  <tr key={f.id}>
                    <td className="py-1.5 pr-3">{f.origem}{f.provisao && <span className="ml-1 text-xs text-slate-400">(provisão)</span>}</td>
                    <td className="py-1.5 pr-3">{f.desdobramento || '—'}</td>
                    <td className="py-1.5 pr-3">{data(f.vencimento)}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{moeda(f.valor)}</td>
                    <td className="py-1.5 pr-3"><Selo cor={FIN[f.situacao][0]}>{FIN[f.situacao][1]}</Selo></td>
                    <td className="py-1.5">{f.data_baixa ? `${data(f.data_baixa)} · ${moeda(f.valor_baixa)}` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </section>
    </div>
  )
}
