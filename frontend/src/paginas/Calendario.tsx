import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInputLivre, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'

interface Evento { data: string; tipo: string; titulo: string; detalhe: string; link: string; cor: string; atrasado: boolean }

const TIPOS: Record<string, [string, string]> = {
  ENTREGA: ['Entrega prevista', 'bg-blue-100 text-blue-800'],
  FOLLOWUP: ['Follow-up', 'bg-orange-100 text-orange-800'],
  TAREFA: ['Tarefa', 'bg-purple-100 text-purple-800'],
  DOCUMENTO: ['Documento vence', 'bg-yellow-100 text-yellow-800'],
  CONTRATO_FIM: ['Fim de contrato', 'bg-red-100 text-red-800'],
  REAJUSTE: ['Reajuste', 'bg-yellow-100 text-yellow-800'],
  DEVOLUCAO: ['Devolução de locação', 'bg-red-100 text-red-800'],
  REQUISICAO: ['Necessidade da obra', 'bg-green-100 text-green-800'],
}
const DIAS = ['Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb', 'Dom']
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

// Todos os prazos do mês num só lugar.
export default function Calendario() {
  const { tem } = useAuth()
  const opcoes = useOpcoes()
  const hoje = new Date()
  const [mes, setMes] = useState(new Date(hoje.getFullYear(), hoje.getMonth(), 1))
  const [quem, setQuem] = useState(tem('pedidos.ver_todos') ? 'todos' : '')
  const [ocultos, setOcultos] = useState<string[]>([])
  const [dia, setDia] = useState<string | null>(null)
  const chave = `${mes.getFullYear()}-${String(mes.getMonth() + 1).padStart(2, '0')}`
  const filtroQuem = quem === 'todos' ? '&escopo=todos' : quem ? `&comprador=${quem}` : ''
  const r = useQuery({ queryKey: ['calendario', chave, quem], queryFn: () => api<{ eventos: Evento[] }>(`/calendario/?mes=${chave}${filtroQuem}`) })
  const eventos = (r.data?.eventos ?? []).filter((e) => !ocultos.includes(e.tipo))
  const porDia = new Map<string, Evento[]>()
  eventos.forEach((e) => porDia.set(e.data, [...(porDia.get(e.data) ?? []), e]))
  const inicio = new Date(mes)
  inicio.setDate(1 - ((mes.getDay() + 6) % 7))
  const celulas = Array.from({ length: 42 }, (_, i) => { const d = new Date(inicio); d.setDate(inicio.getDate() + i); return d })
  const semanas = celulas[35].getMonth() !== mes.getMonth() ? 5 : 6
  const hojeIso = iso(hoje)
  const doDia = dia ? porDia.get(dia) ?? [] : []

  return (
    <>
      <Titulo sub="Entregas, follow-ups, tarefas, documentos, contratos, devoluções e necessidade das obras.">Calendário de prazos</Titulo>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Botao variante="secundario" onClick={() => setMes(new Date(mes.getFullYear(), mes.getMonth() - 1, 1))} aria-label="Mês anterior">‹</Botao>
        <span className="w-40 text-center font-semibold capitalize">{mes.toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' })}</span>
        <Botao variante="secundario" onClick={() => setMes(new Date(mes.getFullYear(), mes.getMonth() + 1, 1))} aria-label="Próximo mês">›</Botao>
        <Botao variante="secundario" onClick={() => setMes(new Date(hoje.getFullYear(), hoje.getMonth(), 1))}>Hoje</Botao>
        {tem('pedidos.ver_todos') && (
          <select className={`${classeInputLivre} ml-auto w-52`} value={quem} onChange={(e) => setQuem(e.target.value)} aria-label="De quem">
            <option value="">Meus prazos</option>
            <option value="todos">Toda a equipe</option>
            {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
          </select>
        )}
      </div>
      <div className="mb-3 flex flex-wrap gap-1.5">
        {Object.entries(TIPOS).map(([k, [rot, cls]]) => (
          <button key={k} onClick={() => setOcultos(ocultos.includes(k) ? ocultos.filter((x) => x !== k) : [...ocultos, k])}
            className={`rounded-full px-2 py-0.5 text-xs ${ocultos.includes(k) ? 'bg-slate-100 text-slate-400 line-through' : cls}`}>{rot}</button>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-4">
        <div className="lg:col-span-3">
          <div className="grid grid-cols-7 overflow-hidden rounded-lg border border-slate-200 bg-slate-200 text-sm" style={{ gap: 1 }}>
            {DIAS.map((d) => <div key={d} className="bg-slate-50 px-2 py-1 text-xs font-medium text-slate-500">{d}</div>)}
            {celulas.slice(0, semanas * 7).map((d) => {
              const k = iso(d)
              const evs = porDia.get(k) ?? []
              const fora = d.getMonth() !== mes.getMonth()
              return (
                <button key={k} onClick={() => setDia(k)} className={`min-h-24 bg-white p-1 text-left align-top ${fora ? 'opacity-40' : ''} ${dia === k ? 'ring-2 ring-inset ring-marca' : ''}`}>
                  <div className={`mb-0.5 text-xs ${k === hojeIso ? 'inline-block rounded-full bg-marca px-1.5 text-white' : 'text-slate-500'}`}>{d.getDate()}</div>
                  {evs.slice(0, 3).map((e, i) => (
                    <div key={i} className={`mb-0.5 truncate rounded px-1 text-[11px] ${TIPOS[e.tipo]?.[1]} ${e.atrasado ? 'ring-1 ring-red-500' : ''}`} title={e.titulo}>{e.titulo}</div>
                  ))}
                  {evs.length > 3 && <div className="text-[11px] text-slate-500">+{evs.length - 3} mais</div>}
                </button>
              )
            })}
          </div>
          {r.isLoading && <p className="mt-2 text-sm text-slate-500">Carregando…</p>}
        </div>
        <Cartao titulo={dia ? new Date(dia + 'T00:00:00').toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: 'long' }) : 'Escolha um dia'}>
          {!dia ? <p className="text-sm text-slate-500">Clique num dia para ver os prazos. Contorno vermelho = prazo já passou e continua pendente.</p>
            : !doDia.length ? <p className="text-sm text-slate-500">Nenhum prazo neste dia.</p> : (
              <ul className="space-y-2 text-sm">
                {doDia.map((e, i) => (
                  <li key={i}>
                    <span className={`rounded px-1.5 py-0.5 text-[11px] ${TIPOS[e.tipo]?.[1]}`}>{TIPOS[e.tipo]?.[0]}</span>
                    <Link to={e.link} className="mt-0.5 block font-medium text-marca hover:underline">{e.titulo}</Link>
                    {e.detalhe && <div className="text-xs text-slate-500">{e.detalhe}</div>}
                    {e.atrasado && <div className="text-xs text-red-700">Prazo passou e continua pendente</div>}
                  </li>
                ))}
              </ul>
            )}
        </Cartao>
      </div>
    </>
  )
}
