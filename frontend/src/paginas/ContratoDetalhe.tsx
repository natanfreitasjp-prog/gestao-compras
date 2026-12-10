import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, enviar } from '../api'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, dataHora, Selo, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { data, moeda, PERIODICIDADE, SeloStatus, STATUS_CONTRATO } from '../status'
import type { ContratoDetalhe as C } from '../tipos'
import { Vigencia } from './Contratos'

const EVENTOS: Record<string, string> = { MEDICAO: 'Medição / faturamento', OCORRENCIA: 'Ocorrência' }

export default function ContratoDetalhe() {
  const { id } = useParams()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ['contrato', id], queryFn: () => api<C>(`/contratos/${id}/`) })
  const [painel, setPainel] = useState<'' | 'editar' | 'item' | 'evento' | 'renovar' | 'reajustar' | 'encerrar'>('')
  const atualizar = (c: C) => {
    qc.setQueryData(['contrato', id], c)
    qc.invalidateQueries({ queryKey: ['contratos'] }); qc.invalidateQueries({ queryKey: ['contratos-resumo'] }); qc.invalidateQueries({ queryKey: ['locacoes'] })
    setPainel('')
  }
  if (!q.data) return <p className="text-sm text-slate-500">{q.error ? (q.error as Error).message : 'Carregando…'}</p>
  const c = q.data
  const ativo = c.status === 'ATIVO'
  const pode = c.pode_editar && ativo
  const botao = (k: typeof painel, rotulo: string) => <Botao variante={painel === k ? 'primario' : 'secundario'} onClick={() => setPainel(painel === k ? '' : k)}>{rotulo}</Botao>

  return (
    <>
      <div className="mb-2 text-sm"><Link to="/contratos" className="text-marca hover:underline">← Contratos</Link></div>
      <Titulo sub={<>{c.tipo_nome} · {c.numero || 'sem número'} · {c.fornecedor_nome}{c.exemplo && <> · <Selo cor="amarelo">EXEMPLO</Selo></>}</>}>{c.objeto}</Titulo>
      {pode && (
        <div className="mb-4 flex flex-wrap gap-2">
          {botao('item', 'Adicionar equipamento')}{botao('evento', 'Registrar medição/ocorrência')}{botao('renovar', 'Renovar')}
          {botao('reajustar', 'Registrar reajuste')}{botao('editar', 'Editar dados')}{botao('encerrar', 'Encerrar')}
        </div>
      )}
      {painel && <div className="mb-4"><Painel tipo={painel} c={c} onFeito={atualizar} /></div>}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Cartao titulo={`Equipamentos e itens (${c.itens.length})`} acoes={c.custo.itens_em_uso ? <span className="text-xs text-slate-500">Custo mensal estimado em uso: <b>{moeda(c.custo.custo_mensal_estimado)}</b></span> : undefined}>
            {!c.itens.length ? <p className="text-sm text-slate-500">Nenhum equipamento cadastrado.</p> : (
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1 pr-3">Equipamento</th><th className="py-1 pr-3">Obra</th><th className="py-1 pr-3">Chegada</th><th className="py-1 pr-3">Devolução</th><th className="py-1 pr-3 text-right">Valor</th><th /></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {c.itens.map((i) => (
                    <tr key={i.id} className={i.devolucao ? 'text-slate-400' : ''}>
                      <td className="py-1.5 pr-3 font-medium">{i.descricao}{i.identificacao && <div className="text-xs font-normal text-slate-400">{i.identificacao}</div>}</td>
                      <td className="py-1.5 pr-3">{i.projeto_nome ?? '—'}</td>
                      <td className="py-1.5 pr-3">{data(i.entrada)}</td>
                      <td className="py-1.5 pr-3">{i.devolucao ? `Devolvido ${data(i.devolucao)}` : <>prev. {data(i.devolucao_prevista)}{i.devolucao_atrasada && <span className="ml-1"><Selo cor="vermelho">Atrasada</Selo></span>}</>}</td>
                      <td className="py-1.5 pr-3 text-right tabular-nums">{Number(i.quantidade) !== 1 && `${Number(i.quantidade)} × `}{moeda(i.valor_unitario)} <span className="text-xs text-slate-400">{PERIODICIDADE[i.periodicidade]}</span></td>
                      <td className="py-1.5 text-right">{pode && !i.devolucao && <Devolver id={i.id} contrato={c.id} onFeito={atualizar} />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Cartao>
          <Cartao titulo="Linha do tempo">
            {!c.eventos.length ? <p className="text-sm text-slate-500">Sem eventos ainda.</p> : (
              <ol className="space-y-2 border-l border-slate-200 pl-3 text-sm">
                {c.eventos.map((e) => (
                  <li key={e.id}>
                    <div className="text-xs text-slate-400">{data(e.data)} · {e.tipo_nome} · {e.usuario_nome} <span title={dataHora(e.registrado_em)}>(registrado {dataHora(e.registrado_em)})</span></div>
                    {e.descricao}{e.valor && <b className="ml-1">{moeda(e.valor)}</b>}
                  </li>
                ))}
              </ol>
            )}
          </Cartao>
        </div>
        <Cartao titulo="Dados do contrato">
          <dl className="space-y-2 text-sm">
            <Linha r="Situação"><SeloStatus mapa={STATUS_CONTRATO} valor={c.status} /></Linha>
            <Linha r="Responsável">{c.responsavel_nome}</Linha>
            <Linha r="Obra">{c.projeto_nome ?? '—'}</Linha>
            <Linha r="Início">{data(c.inicio)}</Linha>
            <Linha r="Fim"><Vigencia c={c} /></Linha>
            <Linha r="Valor mensal">{moeda(c.valor_mensal)}</Linha>
            {Number(c.valor_total) > 0 && <Linha r="Valor total">{moeda(c.valor_total)}</Linha>}
            <Linha r="Reajuste">{c.data_reajuste ? `${data(c.data_reajuste)} (${c.indice_reajuste || 'índice não informado'})` : '—'}</Linha>
            <Linha r="Aviso">{c.dias_aviso} dias antes</Linha>
            {c.pedido_numero && <Linha r="Pedido Sankhya"><Link to={`/pedidos/${c.pedido}`} className="text-marca hover:underline">{c.pedido_numero}</Link></Linha>}
            {c.observacoes && <Linha r="Observações"><span className="whitespace-pre-line">{c.observacoes}</span></Linha>}
          </dl>
          {!c.pode_editar && <p className="mt-3 text-xs text-slate-400">Somente o responsável ou o coordenador altera este contrato.</p>}
        </Cartao>
      </div>
    </>
  )
}

const Linha = ({ r, children }: { r: string; children: ReactNode }) => (
  <div className="flex justify-between gap-3"><dt className="text-slate-500">{r}</dt><dd className="text-right">{children}</dd></div>
)

function Devolver({ id, contrato, onFeito }: { id: string; contrato: string; onFeito: (c: C) => void }) {
  const [aberto, setAberto] = useState(false)
  const [d, setD] = useState(new Date().toISOString().slice(0, 10))
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: async () => { await enviar(`/locacoes/${id}/devolver/`, { data: d }); return api<C>(`/contratos/${contrato}/`) },
    onSuccess: onFeito, onError: (e: Error) => setErro(e.message),
  })
  if (!aberto) return <Botao variante="secundario" onClick={() => setAberto(true)}>Devolver</Botao>
  return (
    <span className="inline-flex items-center gap-1">
      <input type="date" className={`${classeInputLivre} w-36`} value={d} onChange={(e) => setD(e.target.value)} aria-label="Data da devolução" />
      <Botao onClick={() => m.mutate()} disabled={m.isPending}>OK</Botao>
      {erro && <span className="text-xs text-red-700">{erro}</span>}
    </span>
  )
}

function Painel({ tipo, c, onFeito }: { tipo: string; c: C; onFeito: (c: C) => void }) {
  const opcoes = useOpcoes()
  const [f, setF] = useState<Record<string, string | boolean>>((): Record<string, string | boolean> => tipo === 'editar'
    ? { objeto: c.objeto, numero: c.numero, projeto: c.projeto ?? '', fim: c.fim ?? '', valor_mensal: c.valor_mensal, valor_total: c.valor_total, indice_reajuste: c.indice_reajuste, data_reajuste: c.data_reajuste ?? '', dias_aviso: String(c.dias_aviso), renovacao_automatica: c.renovacao_automatica, observacoes: c.observacoes, motivo: '' }
    : tipo === 'item' ? { descricao: '', identificacao: '', quantidade: '1', valor_unitario: '', periodicidade: 'MES', projeto: c.projeto ?? '', entrada: '', devolucao_prevista: '' }
    : tipo === 'evento' ? { tipo: 'MEDICAO', data: new Date().toISOString().slice(0, 10), valor: '', descricao: '' }
    : tipo === 'renovar' ? { fim: '', valor_mensal: '', descricao: '' }
    : tipo === 'reajustar' ? { valor_mensal: '', proximo_reajuste: '', descricao: '' }
    : { motivo: '', cancelar: false })
  const [erro, setErro] = useState('')
  const v = (k: string) => String(f[k] ?? '')
  const campo = (k: string) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const nulos = (o: Record<string, string | boolean>) => Object.fromEntries(Object.entries(o).map(([k, x]) => [k, x === '' && !['descricao', 'identificacao', 'observacoes', 'numero', 'indice_reajuste', 'motivo'].includes(k) ? null : x]))
  const m = useMutation({
    mutationFn: () => {
      if (tipo === 'editar') return enviar<C>(`/contratos/${c.id}/editar/`, nulos({ ...f, dias_aviso: v('dias_aviso') }), 'PATCH')
      if (tipo === 'item') return enviar<C>(`/contratos/${c.id}/itens/`, nulos({ ...f, valor_unitario: v('valor_unitario') || '0' }))
      if (tipo === 'evento') return enviar<C>(`/contratos/${c.id}/eventos/`, f)
      if (tipo === 'renovar') return enviar<C>(`/contratos/${c.id}/renovar/`, f)
      if (tipo === 'reajustar') return enviar<C>(`/contratos/${c.id}/reajustar/`, f)
      return enviar<C>(`/contratos/${c.id}/encerrar/`, f)
    },
    onSuccess: onFeito, onError: (e: Error) => setErro(e.message),
  })
  const obra = (
    <Campo rotulo="Obra"><select className={classeInput} value={v('projeto')} onChange={campo('projeto')}><option value="">—</option>{opcoes.data?.obras.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}</select></Campo>
  )
  const titulos: Record<string, string> = { editar: 'Editar dados', item: 'Adicionar equipamento ou item', evento: 'Registrar medição ou ocorrência', renovar: 'Renovar contrato', reajustar: 'Registrar reajuste', encerrar: 'Encerrar contrato' }
  return (
    <Cartao titulo={titulos[tipo]}>
      <form className="grid gap-3 md:grid-cols-4" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
        {tipo === 'editar' && <>
          <div className="md:col-span-2"><Campo rotulo="Objeto"><input required className={classeInput} value={v('objeto')} onChange={campo('objeto')} /></Campo></div>
          <Campo rotulo="Número"><input className={classeInput} value={v('numero')} onChange={campo('numero')} /></Campo>{obra}
          <Campo rotulo="Fim"><input type="date" className={classeInput} value={v('fim')} onChange={campo('fim')} /></Campo>
          <Campo rotulo="Valor mensal"><input className={classeInput} value={v('valor_mensal')} onChange={campo('valor_mensal')} /></Campo>
          <Campo rotulo="Índice de reajuste"><input className={classeInput} value={v('indice_reajuste')} onChange={campo('indice_reajuste')} /></Campo>
          <Campo rotulo="Próximo reajuste"><input type="date" className={classeInput} value={v('data_reajuste')} onChange={campo('data_reajuste')} /></Campo>
          <Campo rotulo="Avisar com (dias)"><input type="number" className={classeInput} value={v('dias_aviso')} onChange={campo('dias_aviso')} /></Campo>
          <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={!!f.renovacao_automatica} onChange={(e) => setF({ ...f, renovacao_automatica: e.target.checked })} /> Renovação automática</label>
          <div className="md:col-span-2"><Campo rotulo="Observações"><input className={classeInput} value={v('observacoes')} onChange={campo('observacoes')} /></Campo></div>
          <div className="md:col-span-4"><Campo rotulo="Motivo da alteração (fica no histórico)"><input className={classeInput} value={v('motivo')} onChange={campo('motivo')} /></Campo></div>
        </>}
        {tipo === 'item' && <>
          <div className="md:col-span-2"><Campo rotulo="Descrição"><input required className={classeInput} value={v('descricao')} onChange={campo('descricao')} placeholder="Ex.: Escavadeira hidráulica 20t" /></Campo></div>
          <Campo rotulo="Placa, patrimônio ou série"><input className={classeInput} value={v('identificacao')} onChange={campo('identificacao')} /></Campo>{obra}
          <Campo rotulo="Quantidade"><input className={classeInput} value={v('quantidade')} onChange={campo('quantidade')} /></Campo>
          <Campo rotulo="Valor unitário (R$)"><input className={classeInput} value={v('valor_unitario')} onChange={campo('valor_unitario')} /></Campo>
          <Campo rotulo="Cobrança"><select className={classeInput} value={v('periodicidade')} onChange={campo('periodicidade')}>{Object.entries(PERIODICIDADE).map(([k, r]) => <option key={k} value={k}>{r}</option>)}</select></Campo>
          <Campo rotulo="Chegada na obra"><input type="date" className={classeInput} value={v('entrada')} onChange={campo('entrada')} /></Campo>
          <Campo rotulo="Devolução prevista"><input type="date" className={classeInput} value={v('devolucao_prevista')} onChange={campo('devolucao_prevista')} /></Campo>
        </>}
        {tipo === 'evento' && <>
          <Campo rotulo="Tipo"><select className={classeInput} value={v('tipo')} onChange={campo('tipo')}>{Object.entries(EVENTOS).map(([k, r]) => <option key={k} value={k}>{r}</option>)}</select></Campo>
          <Campo rotulo="Data"><input type="date" className={classeInput} value={v('data')} onChange={campo('data')} /></Campo>
          <Campo rotulo="Valor (R$)"><input className={classeInput} value={v('valor')} onChange={campo('valor')} /></Campo>
          <div className="md:col-span-4"><Campo rotulo="Descrição"><textarea rows={2} className={classeInput} value={v('descricao')} onChange={campo('descricao')} /></Campo></div>
        </>}
        {tipo === 'renovar' && <>
          <Campo rotulo="Novo fim"><input required type="date" className={classeInput} value={v('fim')} onChange={campo('fim')} /></Campo>
          <Campo rotulo="Novo valor mensal (opcional)"><input className={classeInput} value={v('valor_mensal')} onChange={campo('valor_mensal')} /></Campo>
          <div className="md:col-span-2"><Campo rotulo="Aditivo / observação"><input className={classeInput} value={v('descricao')} onChange={campo('descricao')} /></Campo></div>
        </>}
        {tipo === 'reajustar' && <>
          <Campo rotulo={`Novo valor mensal (atual ${moeda(c.valor_mensal)})`}><input required className={classeInput} value={v('valor_mensal')} onChange={campo('valor_mensal')} /></Campo>
          <Campo rotulo="Próximo reajuste"><input type="date" className={classeInput} value={v('proximo_reajuste')} onChange={campo('proximo_reajuste')} /></Campo>
          <div className="md:col-span-2"><Campo rotulo="Observação"><input className={classeInput} value={v('descricao')} onChange={campo('descricao')} placeholder={`Ex.: ${c.indice_reajuste || 'IPCA'} acumulado 4,8%`} /></Campo></div>
        </>}
        {tipo === 'encerrar' && <>
          <div className="md:col-span-3"><Campo rotulo="Motivo"><input required className={classeInput} value={v('motivo')} onChange={campo('motivo')} /></Campo></div>
          <label className="flex items-center gap-2 self-end pb-2 text-sm"><input type="checkbox" checked={!!f.cancelar} onChange={(e) => setF({ ...f, cancelar: e.target.checked })} /> Cancelamento</label>
          <p className="text-xs text-slate-500 md:col-span-4">Para encerrar, todos os equipamentos precisam estar devolvidos.</p>
        </>}
        {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-4">{erro}</p>}
        <div className="md:col-span-4"><Botao type="submit" disabled={m.isPending}>Salvar</Botao></div>
      </form>
    </Cartao>
  )
}
