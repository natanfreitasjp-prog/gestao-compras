import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, enviar } from '../api'
import { COR_AVISO } from '../status'
import type { Aviso } from '../tipos'
import { Botao, classeInputLivre, dataHora, Selo } from './ui'

// Lista de avisos com "ciente" e "adiar" (com motivo).
export default function ListaAvisos({ avisos, mostrarResponsavel = false }: { avisos: Aviso[]; mostrarResponsavel?: boolean }) {
  if (!avisos.length) return <p className="text-sm text-slate-500">Nenhum aviso em aberto.</p>
  return (
    <ul className="divide-y divide-slate-100">
      {avisos.map((a) => <LinhaAviso key={a.id} a={a} mostrarResponsavel={mostrarResponsavel} />)}
    </ul>
  )
}

function LinhaAviso({ a, mostrarResponsavel }: { a: Aviso; mostrarResponsavel: boolean }) {
  const qc = useQueryClient()
  const [adiando, setAdiando] = useState(false)
  const [ate, setAte] = useState('')
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const pronto = () => { setErro(''); setAdiando(false); qc.invalidateQueries({ queryKey: ['fila'] }); qc.invalidateQueries({ queryKey: ['avisos'] }) }
  const ciente = useMutation({ mutationFn: () => api(`/avisos/${a.id}/ciente/`, { method: 'POST' }), onSuccess: pronto, onError: (e: Error) => setErro(e.message) })
  const adiar = useMutation({ mutationFn: () => enviar(`/avisos/${a.id}/adiar/`, { ate, motivo }), onSuccess: pronto, onError: (e: Error) => setErro(e.message) })
  return (
    <li className="py-2.5 text-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <Selo cor={COR_AVISO[a.cor]}>{a.tipo_nome}</Selo>
            {a.estado === 'ESCALADO' && <Selo cor="vermelho">Escalado ao coordenador</Selo>}
            {a.estado === 'CIENTE' && <Selo>Ciente</Selo>}
            {a.adiado_ate && <Selo>Adiado até {new Date(a.adiado_ate + 'T00:00').toLocaleDateString('pt-BR')}</Selo>}
          </div>
          <Link to={a.link} className="mt-1 block font-medium text-slate-900 hover:text-marca">{a.titulo}</Link>
          <div className="text-xs text-slate-500">
            {a.mensagem} · desde {dataHora(a.criado_em)}{mostrarResponsavel && ` · ${a.responsavel_nome ?? 'sem responsável'}`}
          </div>
        </div>
        <div className="flex flex-none gap-2">
          {a.estado === 'ABERTO' && <Botao variante="secundario" onClick={() => ciente.mutate()}>Ciente</Botao>}
          <Botao variante="secundario" onClick={() => setAdiando(!adiando)}>Adiar</Botao>
        </div>
      </div>
      {adiando && (
        <form className="mt-2 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); adiar.mutate() }}>
          <input type="date" required className={`${classeInputLivre} w-40`} value={ate} onChange={(e) => setAte(e.target.value)} />
          <input required className={`${classeInputLivre} flex-1`} placeholder="Motivo (obrigatório)" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
          <Botao type="submit" disabled={adiar.isPending}>Confirmar</Botao>
        </form>
      )}
      {erro && <p className="mt-1 text-xs text-red-700">{erro}</p>}
    </li>
  )
}
