import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { Cartao, classeInputLivre, Selo, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { data, numero, SeloCriticidade } from '../status'

interface Item {
  id: string; pedido: string; pedido_numero: string; sequencia: number; descricao: string; unidade: string
  quantidade_pedida: string; saldo: string; previsao: string | null; atrasado: boolean; dias_atraso: number
  fornecedor_nome: string | null; projeto: string | null; projeto_nome: string; comprador_nome: string | null
  status_item: string; criticidade: string; exemplo: boolean
}
interface Resposta {
  contagem: { atrasadas: number; hoje: number; proximos_7: number; sem_previsao: number }
  por_obra: { obra: string; projeto: string | null; itens: number; atrasados: number }[]
  itens: Item[]
  truncado: boolean
}

const JANELAS = [['atrasadas', 'Atrasadas'], ['hoje', 'Hoje'], ['7', 'Até 7 dias'], ['30', 'Até 30 dias'], ['sem_previsao', 'Sem previsão'], ['todas', 'Todas']]

// O que está para chegar em cada obra: itens com saldo, pela previsão vigente.
export default function Entregas() {
  const opcoes = useOpcoes()
  const [params, setParams] = useSearchParams()
  const filtro = (k: string, p = '') => params.get(k) ?? p
  const mudar = (k: string, v: string) => { const p = new URLSearchParams(params); if (v) p.set(k, v); else p.delete(k); setParams(p) }
  const q = new URLSearchParams({ janela: filtro('janela', '7'), projeto: filtro('projeto'), comprador: filtro('comprador'), busca: filtro('busca') }).toString()
  const r = useQuery({ queryKey: ['entregas', q], queryFn: () => api<Resposta>(`/entregas/?${q}`) })
  const c = r.data?.contagem
  const janela = filtro('janela', '7')

  return (
    <>
      <Titulo sub="Itens de pedidos aprovados ainda com saldo a receber, pela previsão do follow-up (do item ou do pedido) ou do Sankhya.">Controle de entregas</Titulo>
      <div className="mb-3 flex flex-wrap gap-2">
        {JANELAS.map(([v, rot]) => {
          const n = v === 'atrasadas' ? c?.atrasadas : v === 'hoje' ? c?.hoje : v === 'sem_previsao' ? c?.sem_previsao : undefined
          return (
            <button key={v} onClick={() => mudar('janela', v)} className={`rounded-full px-3 py-1 text-sm ${janela === v ? 'bg-marca text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>
              {rot}{n !== undefined && <span className={`ml-1 font-semibold ${janela !== v && v === 'atrasadas' && n ? 'text-red-700' : ''}`}>{n}</span>}
            </button>
          )
        })}
      </div>
      <div className="mb-3 flex flex-wrap gap-2">
        <input className={`${classeInputLivre} w-64`} placeholder="Item, pedido ou fornecedor" defaultValue={filtro('busca')}
          onKeyDown={(e) => e.key === 'Enter' && mudar('busca', (e.target as HTMLInputElement).value)} aria-label="Buscar" />
        <select className={`${classeInputLivre} w-56`} value={filtro('projeto')} onChange={(e) => mudar('projeto', e.target.value)} aria-label="Obra">
          <option value="">Todas as obras</option>
          {opcoes.data?.obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
        </select>
        <select className={`${classeInputLivre} w-48`} value={filtro('comprador')} onChange={(e) => mudar('comprador', e.target.value)} aria-label="Comprador">
          <option value="">Todos os compradores</option>
          <option value="meus">Meus pedidos</option>
          {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
        </select>
      </div>
      {r.data && r.data.por_obra.length > 1 && (
        <div className="mb-3 flex flex-wrap gap-2">
          {r.data.por_obra.map((o) => (
            <button key={o.obra} onClick={() => mudar('projeto', o.projeto ?? '')} className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-left text-sm shadow-sm hover:border-marca">
              <div className="font-medium">{o.obra}</div>
              <div className="text-xs text-slate-500">{o.itens} {o.itens === 1 ? 'item' : 'itens'}{o.atrasados > 0 && <span className="ml-1 text-red-700">· {o.atrasados} atrasado(s)</span>}</div>
            </button>
          ))}
        </div>
      )}
      <Cartao>
        {!r.data ? <p className="text-sm text-slate-500">Carregando…</p> : !r.data.itens.length ? <p className="text-sm text-slate-500">Nada previsto nesta janela.</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr><th className="py-1 pr-3">Previsão</th><th className="py-1 pr-3">Item</th><th className="py-1 pr-3 text-right">Saldo</th><th className="py-1 pr-3">Pedido</th><th className="py-1 pr-3">Fornecedor</th><th className="py-1 pr-3">Obra</th><th className="py-1 pr-3">Criticidade</th><th className="py-1">Comprador</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {r.data.itens.map((i) => (
                  <tr key={i.id} className="hover:bg-slate-50">
                    <td className="py-1.5 pr-3">{i.atrasado ? <Selo cor="vermelho">{data(i.previsao)} · {i.dias_atraso}d</Selo> : i.previsao ? data(i.previsao) : <span className="text-orange-700">sem previsão</span>}</td>
                    <td className="py-1.5 pr-3">{i.descricao}{i.status_item === 'PARCIAL' && <span className="ml-1"><Selo cor="laranja">Parcial</Selo></span>}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums">{numero(i.saldo)} {i.unidade}</td>
                    <td className="py-1.5 pr-3"><Link to={`/pedidos/${i.pedido}`} className="text-marca hover:underline">{i.pedido_numero}</Link>{i.exemplo && <span className="ml-1"><Selo cor="amarelo">EXEMPLO</Selo></span>}</td>
                    <td className="py-1.5 pr-3">{i.fornecedor_nome ?? '—'}</td>
                    <td className="py-1.5 pr-3">{i.projeto_nome}</td>
                    <td className="py-1.5 pr-3"><SeloCriticidade valor={i.criticidade} /></td>
                    <td className="py-1.5">{i.comprador_nome ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.data.truncado && <p className="mt-2 text-xs text-slate-500">Mostrando os primeiros 1.000 itens. Use os filtros para refinar.</p>}
          </div>
        )}
      </Cartao>
      <p className="mt-2 text-xs text-slate-500">Para mudar a previsão ou registrar o recebimento, abra o pedido e use o follow-up.</p>
    </>
  )
}
