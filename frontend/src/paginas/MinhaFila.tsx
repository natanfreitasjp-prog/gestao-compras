import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api, type Paginado } from '../api'
import { useAuth } from '../auth'
import ListaAvisos from '../componentes/Avisos'
import { Cartao, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { data, PRIORIDADE, SeloCriticidade, SeloPrazo, SeloStatus, STATUS_TAREFA } from '../status'
import type { Aviso, PedidoLista, Tarefa, Usuario } from '../tipos'

interface Fila {
  usuario: { id: number; nome: string }
  followups_hoje: PedidoLista[]
  proximos_7_dias: number
  tarefas: Tarefa[]
  avisos: Aviso[]
}

// Minha fila: o que o comprador precisa tratar hoje, por ordem de criticidade.
export default function MinhaFila() {
  const { usuario, tem } = useAuth()
  const [comprador, setComprador] = useState('')
  const todos = tem('followup.ver_todos')
  const fila = useQuery({
    queryKey: ['fila', comprador],
    queryFn: () => api<Fila>(`/minha-fila/${comprador ? `?comprador=${comprador}` : ''}`),
  })
  const usuarios = useQuery({ queryKey: ['usuarios', ''], queryFn: () => api<Paginado<Usuario>>('/usuarios/?busca='), enabled: todos && tem('admin.ver') })
  const f = fila.data
  const hoje = new Date().toISOString().slice(0, 10)

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Follow-ups vencidos e de hoje, tarefas e avisos sob sua responsabilidade.">
          {comprador && f ? `Fila de ${f.usuario.nome}` : 'Minha fila'}
        </Titulo>
        <div className="flex items-center gap-3">
          {todos && usuarios.data && (
            <select className={`${classeInputLivre} w-56`} value={comprador} onChange={(e) => setComprador(e.target.value)} aria-label="Ver a fila de">
              <option value="">Minha fila</option>
              {usuarios.data.results.filter((u) => u.is_active && u.id !== usuario?.id).map((u) => <option key={u.id} value={u.id}>{u.nome || u.email}</option>)}
            </select>
          )}
          {tem('followup.configurar') && <Link to="/followup/regras" className="text-sm text-marca hover:underline">Regras e prazos</Link>}
        </div>
      </div>
      {fila.isLoading || !f ? <p className="text-sm text-slate-500">Carregando…</p> : (
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="xl:col-span-2">
            <Cartao titulo={`Follow-ups para hoje (${f.followups_hoje.length})`} acoes={<span className="text-xs text-slate-500">+{f.proximos_7_dias} nos próximos 7 dias</span>}>
              {f.followups_hoje.length === 0 ? <p className="text-sm text-slate-500">Tudo em dia. 🎉</p> : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="text-xs uppercase text-slate-500">
                      <tr><th className="py-1 pr-3">Criticidade</th><th className="py-1 pr-3">Pedido</th><th className="py-1 pr-3">Fornecedor</th><th className="py-1 pr-3">Entrega</th><th className="py-1">Follow-up</th></tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {f.followups_hoje.map((p) => (
                        <tr key={p.id} className="hover:bg-slate-50">
                          <td className="py-1.5 pr-3"><SeloCriticidade valor={p.criticidade_vigente} /></td>
                          <td className="py-1.5 pr-3"><Link className="font-medium text-marca hover:underline" to={`/pedidos/${p.id}`}>{p.numero}</Link> {p.exemplo && <Selo cor="azul">EXEMPLO</Selo>}</td>
                          <td className="py-1.5 pr-3">{p.fornecedor_nome ?? '—'}<div className="text-xs text-slate-400">{p.projeto_nome ?? ''}</div></td>
                          <td className="py-1.5 pr-3"><SeloPrazo atrasado={p.atrasado} dias={p.dias_atraso} previsao={p.previsao_vigente} /></td>
                          <td className={`py-1.5 ${p.proximo_followup && p.proximo_followup < hoje ? 'font-medium text-red-700' : ''}`}>
                            {p.proximo_followup && p.proximo_followup < hoje ? `Vencido ${data(p.proximo_followup)}` : 'Hoje'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Cartao>
            <div className="mt-4">
              <Cartao titulo={`Avisos (${f.avisos.length})`}><ListaAvisos avisos={f.avisos} /></Cartao>
            </div>
          </div>
          <Cartao titulo={`Tarefas abertas (${f.tarefas.length})`} acoes={<Link to="/tarefas" className="text-xs text-marca hover:underline">Ver todas</Link>}>
            {f.tarefas.length === 0 ? <p className="text-sm text-slate-500">Nenhuma tarefa aberta.</p> : (
              <ul className="divide-y divide-slate-100">
                {f.tarefas.map((t) => (
                  <li key={t.id} className="py-2 text-sm">
                    <Link to={`/tarefas?abrir=${t.id}`} className="font-medium text-slate-900 hover:text-marca">{t.titulo}</Link>
                    <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs">
                      <SeloStatus mapa={STATUS_TAREFA} valor={t.status} />
                      <SeloStatus mapa={PRIORIDADE} valor={t.prioridade} />
                      <span className={t.atrasada ? 'font-medium text-red-700' : 'text-slate-500'}>Prazo {data(t.prazo)}</span>
                      {!t.ciente_em && <Selo cor="amarelo">Nova</Selo>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Cartao>
        </div>
      )}
    </>
  )
}
