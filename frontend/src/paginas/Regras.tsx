import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, enviar } from '../api'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, Titulo } from '../componentes/ui'
import { CRITICIDADE, data } from '../status'

interface Dados {
  configuracao: Record<string, number | string>
  frequencias: { id: number; nivel: string; frequencia_dias: number }[]
  feriados: { id: number; data: string; descricao: string }[]
}

const CAMPOS: [string, string][] = [
  ['dias_aviso_vencimento', 'Avisar entrega que vence em até (dias úteis)'],
  ['dias_atraso_critico', 'Atraso que torna o pedido crítico (dias úteis)'],
  ['dias_aprovacao_parada', 'Aprovação parada que vira prioridade alta (dias úteis)'],
  ['dias_nf_pendente', 'Recebido sem NF vira divergência após (dias úteis)'],
  ['dias_lembrete', 'Lembrete ao comprador após (dias úteis)'],
  ['dias_escalonamento', 'Escalonar ao coordenador após (dias úteis)'],
  ['tolerancia_preco_pct', 'Tolerância de preço pedido × NF (%)'],
]

// Regras de prazos, frequência de follow-up e feriados (coordenador).
export default function Regras() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['regras'], queryFn: () => api<Dados>('/acompanhamento/configuracao/') })
  const [cfg, setCfg] = useState<Record<string, number | string>>({})
  const [msg, setMsg] = useState('')
  const [feriado, setFeriado] = useState({ data: '', descricao: '' })
  useEffect(() => { if (q.data) setCfg(q.data.configuracao) }, [q.data])
  const pronto = (t: string) => () => { setMsg(t); qc.invalidateQueries({ queryKey: ['regras'] }) }
  const erro = (e: Error) => setMsg(e.message)
  const salvar = useMutation({ mutationFn: () => enviar('/acompanhamento/configuracao/', cfg, 'PATCH'), onSuccess: pronto('Regras salvas.'), onError: erro })
  const freq = useMutation({ mutationFn: ({ id, dias }: { id: number; dias: number }) => enviar(`/frequencias-followup/${id}/`, { frequencia_dias: dias }, 'PATCH'), onSuccess: pronto('Frequência salva.'), onError: erro })
  const addFeriado = useMutation({ mutationFn: () => enviar('/feriados/', feriado), onSuccess: () => { setFeriado({ data: '', descricao: '' }); pronto('Feriado incluído.')() }, onError: erro })
  const delFeriado = useMutation({ mutationFn: (id: number) => api(`/feriados/${id}/`, { method: 'DELETE' }), onSuccess: pronto('Feriado removido.'), onError: erro })
  if (!q.data) return <p className="text-sm text-slate-500">Carregando…</p>

  return (
    <>
      <Link to="/followup" className="text-sm text-marca hover:underline">← Minha fila</Link>
      <Titulo sub="Todas as alterações ficam registradas no histórico.">Regras de acompanhamento</Titulo>
      {msg && <p className="mb-3 rounded bg-blue-50 p-2 text-sm text-blue-800">{msg}</p>}
      <div className="grid gap-4 lg:grid-cols-3">
        <Cartao titulo="Prazos e avisos">
          <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
            {CAMPOS.map(([k, r]) => (
              <Campo key={k} rotulo={r}><input type="number" min={0} step={k === 'tolerancia_preco_pct' ? '0.01' : '1'} className={classeInput} value={cfg[k] ?? ''} onChange={(e) => setCfg({ ...cfg, [k]: e.target.value })} /></Campo>
            ))}
            <Botao type="submit" disabled={salvar.isPending}>Salvar</Botao>
          </form>
        </Cartao>
        <Cartao titulo="Frequência de follow-up por criticidade">
          <ul className="space-y-3">
            {q.data.frequencias.map((f) => (
              <li key={f.id} className="flex items-center justify-between gap-3 text-sm">
                <span>{CRITICIDADE[f.nivel]?.[0] ?? f.nivel}</span>
                <span className="flex items-center gap-2">
                  a cada
                  <input type="number" min={1} className={`${classeInputLivre} w-20`} defaultValue={f.frequencia_dias}
                    onBlur={(e) => Number(e.target.value) !== f.frequencia_dias && freq.mutate({ id: f.id, dias: Number(e.target.value) })} />
                  dia(s) útil(eis)
                </span>
              </li>
            ))}
          </ul>
        </Cartao>
        <Cartao titulo="Feriados (não contam como dia útil)">
          <form className="mb-3 flex gap-2" onSubmit={(e) => { e.preventDefault(); addFeriado.mutate() }}>
            <input type="date" required className={`${classeInputLivre} w-40`} value={feriado.data} onChange={(e) => setFeriado({ ...feriado, data: e.target.value })} />
            <input required className={classeInput} placeholder="Descrição" value={feriado.descricao} onChange={(e) => setFeriado({ ...feriado, descricao: e.target.value })} />
            <Botao type="submit" variante="secundario">Incluir</Botao>
          </form>
          <ul className="divide-y divide-slate-100 text-sm">
            {q.data.feriados.map((f) => (
              <li key={f.id} className="flex justify-between py-1.5">
                <span>{data(f.data)} · {f.descricao}</span>
                <button className="text-xs text-red-600 hover:underline" onClick={() => delFeriado.mutate(f.id)}>Remover</button>
              </li>
            ))}
            {!q.data.feriados.length && <li className="py-1.5 text-slate-500">Nenhum feriado cadastrado.</li>}
          </ul>
        </Cartao>
      </div>
    </>
  )
}
