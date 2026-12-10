import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, type Paginado } from '../api'
import type { Notificacao } from '../tipos'
import { dataHora } from './ui'

const PONTO: Record<string, string> = {
  VERMELHO: 'bg-red-500', LARANJA: 'bg-orange-500', AMARELO: 'bg-yellow-400', AZUL: 'bg-blue-500',
}

// Sino de notificações: avisos de prazo, tarefas novas, escalonamentos. Atualiza a cada minuto.
export default function Sino() {
  const [aberto, setAberto] = useState(false)
  const qc = useQueryClient()
  const navegar = useNavigate()
  const contagem = useQuery({
    queryKey: ['notificacoes', 'contagem'],
    queryFn: () => api<{ nao_lidas: number }>('/notificacoes/contagem/'),
    refetchInterval: 60_000,
  })
  const lista = useQuery({
    queryKey: ['notificacoes', 'lista'],
    queryFn: () => api<Paginado<Notificacao>>('/notificacoes/'),
    enabled: aberto,
  })
  const atualizar = () => qc.invalidateQueries({ queryKey: ['notificacoes'] })
  const ler = useMutation({ mutationFn: (id: number) => api(`/notificacoes/${id}/lida/`, { method: 'POST' }), onSuccess: atualizar })
  const lerTodas = useMutation({ mutationFn: () => api('/notificacoes/ler_todas/', { method: 'POST' }), onSuccess: atualizar })
  const n = contagem.data?.nao_lidas ?? 0

  return (
    <div className="relative">
      <button onClick={() => setAberto(!aberto)} className="relative rounded p-1.5 text-slate-600 hover:bg-slate-100" aria-label={`Notificações (${n} não lidas)`}>
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0" /></svg>
        {n > 0 && <span className="absolute -right-0.5 -top-0.5 rounded-full bg-red-600 px-1.5 text-[10px] font-semibold text-white">{n > 99 ? '99+' : n}</span>}
      </button>
      {aberto && (
        <>
          <div className="fixed inset-0 z-30" onClick={() => setAberto(false)} />
          <div className="absolute right-0 z-40 mt-2 w-96 max-w-[90vw] rounded-lg border border-slate-200 bg-white shadow-lg">
            <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
              <span className="text-sm font-semibold">Notificações</span>
              {n > 0 && <button className="text-xs text-marca hover:underline" onClick={() => lerTodas.mutate()}>Marcar todas como lidas</button>}
            </div>
            <ul className="max-h-96 divide-y divide-slate-100 overflow-y-auto">
              {lista.data?.results.length === 0 && <li className="p-4 text-sm text-slate-500">Nada por aqui.</li>}
              {lista.data?.results.map((x) => (
                <li key={x.id}>
                  <button
                    className={`flex w-full gap-2 px-3 py-2 text-left text-sm hover:bg-slate-50 ${x.lida_em ? 'text-slate-500' : ''}`}
                    onClick={() => { if (!x.lida_em) ler.mutate(x.id); setAberto(false); if (x.link) navegar(x.link) }}
                  >
                    <span className={`mt-1.5 h-2 w-2 flex-none rounded-full ${x.lida_em ? 'bg-slate-200' : PONTO[x.cor] ?? 'bg-blue-500'}`} />
                    <span className="min-w-0">
                      <span className={`block ${x.lida_em ? '' : 'font-medium text-slate-900'}`}>{x.titulo}</span>
                      {x.texto && <span className="block truncate text-xs text-slate-500">{x.texto}</span>}
                      <span className="text-[11px] text-slate-400">{dataHora(x.criada_em)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </>
      )}
    </div>
  )
}
