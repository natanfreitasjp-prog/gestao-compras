import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, enviar } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, dataHora, Selo } from './ui'

interface Entidade {
  entidade: string; nome: string; estado: 'OK' | 'COM_ERROS' | 'ATRASADA' | 'FALHANDO' | 'NUNCA'; esperado_min: number
  ultima_execucao: string | null; ultima_situacao: string | null; ultima_mensagem: string
  ultimo_sucesso: string | null; minutos_desde_sucesso: number | null; falhas_seguidas: number
  execucoes_24h: number; falhas_24h: number; erros_24h: number; duracao_media_s: number | null
}
interface ItemConciliacao {
  verificacao: string; titulo: string; erp: number; sistema: number; faltando: string[]; sobrando: string[]
  diferentes: { codigo: string; erp: string; sistema: string }[]; total_faltando: number; total_sobrando: number
  total_diferentes: number; corrigidos: number; pendentes: number
}
interface Conciliacao {
  id: string; gatilho: string; disparado_por_nome: string | null; iniciada_em: string; finalizada_em: string | null
  janela_dias: number; situacao: string; situacao_nome: string; mensagem: string; itens: ItemConciliacao[]
}
interface Painel {
  saude: { banco: boolean; fila: boolean; agendador: boolean; agendador_minutos: number | null; ambiente_sankhya: string; financeiro_ligado: boolean }
  entidades: Entidade[]
  problemas: number
  conciliacao: Conciliacao | null
  historico_conciliacao: { id: string; iniciada_em: string; situacao: string; mensagem: string }[]
}

const ESTADO = {
  OK: ['verde', 'Em dia'], COM_ERROS: ['amarelo', 'Com erros em registros'], ATRASADA: ['laranja', 'Atrasada'],
  FALHANDO: ['vermelho', 'Falhando'], NUNCA: ['cinza', 'Nunca sincronizou'],
} as const
const SIT_CONC: Record<string, ['verde' | 'azul' | 'laranja' | 'vermelho' | 'cinza', string]> = {
  OK: ['verde', 'Sem divergências'], CORRIGIDA: ['azul', 'Corrigida'], DIVERGENTE: ['laranja', 'Com divergências'],
  FALHA: ['vermelho', 'Falha'], EM_ANDAMENTO: ['cinza', 'Em andamento'],
}

function idade(min: number | null) {
  if (min === null) return '—'
  if (min < 60) return `há ${min} min`
  if (min < 48 * 60) return `há ${Math.round(min / 60)} h`
  return `há ${Math.round(min / 1440)} dias`
}

function Sinal({ ok, rotulo, detalhe }: { ok: boolean; rotulo: string; detalhe?: string }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-sm">
      <span className={`h-2.5 w-2.5 rounded-full ${ok ? 'bg-green-500' : 'bg-red-500'}`} aria-hidden />
      <span className="font-medium">{rotulo}</span>
      <span className="text-slate-500">{detalhe ?? (ok ? 'ok' : 'com problema')}</span>
    </div>
  )
}

// Saúde da integração: cada rotina, os processos agendados e a conciliação noturna.
export default function Monitoramento() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const painel = useQuery({ queryKey: ['monitoramento'], queryFn: () => api<Painel>('/sankhya/monitoramento/'), refetchInterval: 60000 })
  const [verConc, setVerConc] = useState<string | null>(null)
  const detalhe = useQuery({
    queryKey: ['conciliacao', verConc], enabled: !!verConc,
    queryFn: () => api<Conciliacao>(`/sankhya/conciliacoes/${verConc}/`),
  })
  const conciliar = useMutation({
    mutationFn: () => enviar<{ detail: string }>('/sankhya/conciliar/', {}),
    onSettled: () => setTimeout(() => qc.invalidateQueries({ queryKey: ['monitoramento'] }), 3000),
  })
  const d = painel.data
  if (!d) return <Cartao titulo="Monitoramento"><p className="text-sm text-slate-500">Carregando…</p></Cartao>
  const conc = verConc && detalhe.data ? detalhe.data : d.conciliacao

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Sinal ok={d.saude.banco} rotulo="Banco de dados" />
        <Sinal ok={d.saude.fila} rotulo="Fila (Redis)" />
        <Sinal ok={d.saude.agendador} rotulo="Rotinas agendadas"
          detalhe={d.saude.agendador_minutos === null ? 'sem sinal ainda' : `último sinal ${idade(d.saude.agendador_minutos)}`} />
        <Sinal ok={d.problemas === 0} rotulo="Sincronização" detalhe={d.problemas ? `${d.problemas} rotina(s) com problema` : 'todas em dia'} />
        {!d.saude.financeiro_ligado && (
          <span className="self-center text-xs text-slate-500">Financeiro (TGFFIN) desligado: ligue com SANKHYA_LER_FINANCEIRO=true depois de liberar o acesso no Sankhya.</span>
        )}
      </div>

      <Cartao titulo="Rotinas de sincronização">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-4">Rotina</th><th className="py-2 pr-4">Situação</th><th className="py-2 pr-4">Último sucesso</th>
                <th className="py-2 pr-4 text-right">Execuções 24h</th><th className="py-2 pr-4 text-right">Falhas 24h</th>
                <th className="py-2 pr-4 text-right">Erros em registros 24h</th><th className="py-2 pr-4 text-right">Duração média</th>
                <th className="py-2">Última mensagem</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {d.entidades.map((e) => (
                <tr key={e.entidade}>
                  <td className="py-2 pr-4 font-medium">{e.nome}<div className="text-xs font-normal text-slate-400">a cada {e.esperado_min} min</div></td>
                  <td className="whitespace-nowrap py-2 pr-4"><Selo cor={ESTADO[e.estado][0]}>{ESTADO[e.estado][1]}</Selo>
                    {e.falhas_seguidas > 0 && <div className="mt-0.5 text-xs text-red-700">{e.falhas_seguidas} falha(s) seguidas</div>}</td>
                  <td className="py-2 pr-4 whitespace-nowrap" title={e.ultimo_sucesso ? dataHora(e.ultimo_sucesso) : ''}>{idade(e.minutos_desde_sucesso)}</td>
                  <td className="py-2 pr-4 text-right tabular-nums">{e.execucoes_24h}</td>
                  <td className={`py-2 pr-4 text-right tabular-nums ${e.falhas_24h ? 'text-red-700' : ''}`}>{e.falhas_24h}</td>
                  <td className={`py-2 pr-4 text-right tabular-nums ${e.erros_24h ? 'text-orange-700' : ''}`}>{e.erros_24h}</td>
                  <td className="py-2 pr-4 text-right tabular-nums">{e.duracao_media_s === null ? '—' : `${e.duracao_media_s.toLocaleString('pt-BR')} s`}</td>
                  <td className="max-w-md py-2 text-xs text-slate-600">{e.ultima_mensagem}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Cartao>

      <div className="grid gap-4 lg:grid-cols-[1fr_18rem]">
        <Cartao titulo="Conciliação Sankhya × sistema" acoes={tem('sankhya.sincronizar') && (
          <Botao variante="secundario" disabled={conciliar.isPending} onClick={() => conciliar.mutate()}>{conciliar.isPending ? 'Iniciando…' : 'Conciliar agora'}</Botao>
        )}>
          {conciliar.isSuccess && <p className="mb-2 text-xs text-green-700">{conciliar.data.detail}</p>}
          {!conc ? <p className="text-sm text-slate-500">Nenhuma conciliação ainda. Ela roda toda noite às 2h30.</p> : (
            <>
              <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
                <Selo cor={SIT_CONC[conc.situacao]?.[0] ?? 'cinza'}>{SIT_CONC[conc.situacao]?.[1] ?? conc.situacao}</Selo>
                <span className="text-slate-600">{conc.mensagem}</span>
                <span className="text-xs text-slate-400">{dataHora(conc.iniciada_em)} · últimos {conc.janela_dias} dias
                  {conc.gatilho === 'MANUAL' && ` · manual (${conc.disparado_por_nome ?? '—'})`}</span>
              </div>
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500">
                  <tr><th className="py-1 pr-3">Verificação</th><th className="py-1 pr-3 text-right">Sankhya</th><th className="py-1 pr-3 text-right">Sistema</th>
                    <th className="py-1 pr-3 text-right">Faltando</th><th className="py-1 pr-3 text-right">Valor diferente</th><th className="py-1 pr-3 text-right">Só no sistema</th>
                    <th className="py-1 pr-3 text-right">Corrigidos</th><th className="py-1 text-right">Pendentes</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {conc.itens.map((i) => (
                    <tr key={i.verificacao} className="align-top">
                      <td className="py-1.5 pr-3">{i.titulo}
                        {(i.sobrando.length > 0 || i.faltando.length > 0) && (
                          <div className="text-xs text-slate-500">
                            {i.faltando.length > 0 && <>Faltavam: {i.faltando.slice(0, 10).join(', ')}{i.total_faltando > 10 && '…'}<br /></>}
                            {i.sobrando.length > 0 && <>Só no sistema: {i.sobrando.slice(0, 10).join(', ')}{i.total_sobrando > 10 && '…'}</>}
                          </div>
                        )}
                      </td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{i.erp}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{i.sistema}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{i.total_faltando}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{i.total_diferentes}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{i.total_sobrando}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums text-blue-700">{i.corrigidos}</td>
                      <td className={`py-1.5 text-right tabular-nums ${i.pendentes ? 'font-semibold text-orange-700' : ''}`}>{i.pendentes}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="mt-2 text-xs text-slate-500">O que falta ou tem valor diferente é reimportado na hora. O que existe só no sistema (excluído ou com TOP trocada no Sankhya) fica apontado para conferência, porque nada é apagado.</p>
            </>
          )}
        </Cartao>
        <Cartao titulo="Últimas conciliações">
          {!d.historico_conciliacao.length ? <p className="text-sm text-slate-500">Nenhuma ainda.</p> : (
            <ul className="space-y-1 text-sm">
              {d.historico_conciliacao.map((h) => (
                <li key={h.id}>
                  <button onClick={() => setVerConc(h.id === d.conciliacao?.id ? null : h.id)}
                    className={`flex w-full items-center justify-between gap-2 rounded px-1 py-0.5 text-left hover:bg-slate-50 ${conc?.id === h.id ? 'bg-slate-100' : ''}`}>
                    <span className="text-slate-600">{dataHora(h.iniciada_em)}</span>
                    <Selo cor={SIT_CONC[h.situacao]?.[0] ?? 'cinza'}>{SIT_CONC[h.situacao]?.[1] ?? h.situacao}</Selo>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Cartao>
      </div>
    </div>
  )
}
