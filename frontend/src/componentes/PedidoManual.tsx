import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { enviar } from '../api'
import type { PedidoDetalhe as Pedido } from '../tipos'
import { Botao, Campo, Cartao, classeInput } from './ui'

// Ações do pedido cadastrado à mão (sem o Sankhya): aprovação no próprio sistema e lançamento da nota.

const hoje = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const num = (v: string) => Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 4 })

export function AprovacaoManual({ p, onSalvo }: { p: Pedido; onSalvo: (x: Pedido) => void }) {
  const [acao, setAcao] = useState<'' | 'reprovar' | 'cancelar'>('')
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const enviarAcao = useMutation({
    mutationFn: (a: string) => enviar<Pedido>(`/pedidos/${p.id}/situacao/`, { acao: a, motivo }),
    onSuccess: (n) => { setAcao(''); setMotivo(''); setErro(''); onSalvo(n) },
    onError: (e: Error) => setErro(e.message),
  })
  const aguardando = p.status_aprovacao === 'AGUARDANDO'
  const recebido = p.itens.some((i) => Number(i.quantidade_atendida) > 0)
  return (
    <Cartao titulo="Aprovação">
      <div className="space-y-3 text-sm">
        {aguardando ? (
          <div className="flex flex-wrap gap-2">
            <Botao disabled={enviarAcao.isPending} onClick={() => enviarAcao.mutate('aprovar')}>Aprovar pedido</Botao>
            <Botao variante="secundario" onClick={() => setAcao('reprovar')}>Reprovar</Botao>
            <Botao variante="secundario" onClick={() => setAcao('cancelar')}>Cancelar</Botao>
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {p.status_aprovacao !== 'CANCELADO' && p.status_entrega !== 'ENTREGUE' && <Botao variante="secundario" onClick={() => setAcao('cancelar')}>Cancelar pedido</Botao>}
            {!recebido && <Botao variante="secundario" disabled={enviarAcao.isPending} onClick={() => enviarAcao.mutate('reabrir')}>Voltar para aprovação</Botao>}
            {recebido && p.status_entrega === 'ENTREGUE' && <p className="text-slate-500">Pedido aprovado e entregue.</p>}
          </div>
        )}
        {acao && (
          <form className="space-y-2" onSubmit={(e) => { e.preventDefault(); enviarAcao.mutate(acao) }}>
            <Campo rotulo={acao === 'reprovar' ? 'Motivo da reprovação' : 'Motivo do cancelamento'}>
              <input required autoFocus className={classeInput} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            </Campo>
            <div className="flex gap-2">
              <Botao type="submit" disabled={enviarAcao.isPending}>Confirmar</Botao>
              <Botao type="button" variante="secundario" onClick={() => setAcao('')}>Voltar</Botao>
            </div>
          </form>
        )}
        {erro && <p className="rounded bg-red-50 p-2 text-red-700">{erro}</p>}
      </div>
    </Cartao>
  )
}

export function LancarNota({ p, onSalvo }: { p: Pedido; onSalvo: (x: Pedido) => void }) {
  const qc = useQueryClient()
  const itens = p.itens.filter((i) => !i.cancelado && Number(i.quantidade_entregue) < Number(i.quantidade_pedida))
  const [aberto, setAberto] = useState(false)
  const [numero, setNumero] = useState('')
  const [dataEntrada, setDataEntrada] = useState(hoje())
  const [qtd, setQtd] = useState<Record<string, string>>({})
  const [erro, setErro] = useState('')
  const lancar = useMutation({
    mutationFn: () => enviar<Pedido>(`/pedidos/${p.id}/notas/`, {
      numero, data_entrada: dataEntrada,
      itens: Object.entries(qtd).filter(([, q]) => Number(q) > 0).map(([item, quantidade]) => ({ item, quantidade })),
    }),
    onSuccess: (n) => {
      setAberto(false); setNumero(''); setQtd({}); setErro('')
      qc.invalidateQueries({ queryKey: ['conferencia', p.id] })
      onSalvo(n)
    },
    onError: (e: Error) => setErro(e.message),
  })
  if (!itens.length) return null
  const tudo = () => setQtd(Object.fromEntries(itens.map((i) => [i.id, String(Number(i.quantidade_pedida) - Number(i.quantidade_entregue))])))
  return (
    <Cartao titulo="Nota fiscal de entrada">
      {!aberto ? (
        <div className="space-y-2 text-sm">
          <p className="text-slate-600">Quando a nota chegar, lance aqui o número e o que veio em cada item.</p>
          <Botao onClick={() => setAberto(true)}>Lançar nota fiscal</Botao>
        </div>
      ) : (
        <form className="space-y-3 text-sm" onSubmit={(e) => { e.preventDefault(); lancar.mutate() }}>
          <div className="grid grid-cols-2 gap-2">
            <Campo rotulo="Número da NF"><input required autoFocus className={classeInput} value={numero} onChange={(e) => setNumero(e.target.value)} /></Campo>
            <Campo rotulo="Data de entrada"><input required type="date" max={hoje()} className={classeInput} value={dataEntrada} onChange={(e) => setDataEntrada(e.target.value)} /></Campo>
          </div>
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-500">
              <span>Quantidade na nota</span>
              <button type="button" className="text-marca hover:underline" onClick={tudo}>Veio tudo</button>
            </div>
            {itens.map((i) => (
              <div key={i.id} className="flex items-center gap-2">
                <span className="flex-1 truncate" title={i.descricao}>{i.descricao}</span>
                <span className="text-xs text-slate-500">falta {num(String(Number(i.quantidade_pedida) - Number(i.quantidade_entregue)))} {i.unidade}</span>
                <input type="number" min="0" step="any" className={`${classeInput} w-24`} value={qtd[i.id] ?? ''}
                  onChange={(e) => setQtd({ ...qtd, [i.id]: e.target.value })} aria-label={`Quantidade de ${i.descricao}`} />
              </div>
            ))}
          </div>
          {erro && <p className="rounded bg-red-50 p-2 text-red-700">{erro}</p>}
          <div className="flex gap-2">
            <Botao type="submit" disabled={lancar.isPending}>Lançar</Botao>
            <Botao type="button" variante="secundario" onClick={() => setAberto(false)}>Cancelar</Botao>
          </div>
        </form>
      )}
    </Cartao>
  )
}
