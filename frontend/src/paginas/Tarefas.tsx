import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, dataHora, Selo, Titulo } from '../componentes/ui'
import { data, PRIORIDADE, SeloStatus, STATUS_TAREFA } from '../status'
import { useOpcoes } from '../opcoes'
import type { Tarefa, TarefaRecorrente, Usuario } from '../tipos'

const SITUACOES = [['abertas', 'Abertas'], ['atrasadas', 'Atrasadas'], ['aprovar', 'Aguardando aprovação'], ['encerradas', 'Encerradas'], ['', 'Todas']]
const CATEGORIAS: Record<string, string> = {
  ACOMPANHAMENTO: 'Acompanhamento de pedido', COTACAO: 'Cotação / negociação', FORNECEDOR: 'Cadastro de fornecedor',
  DOCUMENTO: 'Documentação', ADMINISTRATIVA: 'Administrativa', OUTRA: 'Outra',
}

// Colunas do quadro (kanban). "Aguardando aprovação" só aparece quando há tarefa nela.
const COLUNAS: { status: string; titulo: string }[] = [
  { status: 'NAO_INICIADA', titulo: 'A fazer' },
  { status: 'EM_ANDAMENTO', titulo: 'Em andamento' },
  { status: 'AGUARDANDO_TERCEIROS', titulo: 'Aguardando terceiros' },
  { status: 'AGUARDANDO_APROVACAO', titulo: 'Aguardando aprovação' },
  { status: 'CONCLUIDA', titulo: 'Concluídas (30 dias)' },
]
const MOVIVEIS = ['NAO_INICIADA', 'EM_ANDAMENTO', 'AGUARDANDO_TERCEIROS']

const concluidaNoPrazo = (t: Tarefa) => t.status === 'CONCLUIDA' && !!t.concluida_em && t.concluida_em.slice(0, 10) <= t.prazo

export default function Tarefas() {
  const { tem } = useAuth()
  const [params, setParams] = useSearchParams()
  const [visao, setVisao] = useState<'quadro' | 'lista'>(() => (localStorage.getItem('tarefas.visao') === 'lista' ? 'lista' : 'quadro'))
  const [situacao, setSituacao] = useState('abertas')
  const [responsavel, setResponsavel] = useState('')
  const pedidoInicial = params.get('pedido')
  const [nova, setNova] = useState(!!pedidoInicial)
  const [rotinas, setRotinas] = useState(false)
  const abrir = params.get('abrir')
  const trocarVisao = (v: 'quadro' | 'lista') => { setVisao(v); localStorage.setItem('tarefas.visao', v) }
  const lista = useQuery({
    queryKey: ['tarefas', visao === 'quadro' ? 'quadro' : situacao, responsavel],
    queryFn: () => api<Paginado<Tarefa>>(visao === 'quadro'
      ? `/tarefas/?situacao=quadro&tamanho=500&responsavel=${responsavel}`
      : `/tarefas/?situacao=${situacao}&responsavel=${responsavel}`),
  })

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Quadro de tarefas internas: cadastre cada tarefa, arraste entre as colunas e registre o resultado ao concluir.">Gestão de tarefas</Titulo>
        <div className="flex gap-2">
          <Botao variante="secundario" onClick={() => setRotinas(!rotinas)}>{rotinas ? 'Fechar rotinas' : 'Rotinas recorrentes'}</Botao>
          {tem('tarefas.criar') && <Botao onClick={() => setNova(!nova)}>{nova ? 'Fechar' : 'Nova tarefa'}</Botao>}
        </div>
      </div>
      {rotinas && <Rotinas />}
      {nova && <NovaTarefa pedido={pedidoInicial} numero={params.get('numero')} onCriada={() => { setNova(false); setParams({}) }} />}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="mr-2 inline-flex overflow-hidden rounded-md ring-1 ring-slate-200">
          {(['quadro', 'lista'] as const).map((v) => (
            <button key={v} onClick={() => trocarVisao(v)} className={`px-3 py-1 text-sm ${visao === v ? 'bg-marca text-white' : 'bg-white text-slate-600'}`}>{v === 'quadro' ? 'Quadro' : 'Lista'}</button>
          ))}
        </div>
        {visao === 'lista' && SITUACOES.map(([v, r]) => (
          <button key={v} onClick={() => setSituacao(v)} className={`rounded-full px-3 py-1 text-sm ${situacao === v ? 'bg-marca text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{r}</button>
        ))}
        {tem('tarefas.ver_todos') && (
          <select className={`${classeInputLivre} ml-auto w-48`} value={responsavel} onChange={(e) => setResponsavel(e.target.value)} aria-label="Responsável">
            <option value="">Todos os responsáveis</option>
            <option value="meus">Somente minhas</option>
          </select>
        )}
      </div>
      {visao === 'quadro' && lista.data && <Resumo tarefas={lista.data.results} />}
      <div className="grid gap-4 lg:grid-cols-5">
        <div className={abrir ? 'min-w-0 lg:col-span-3' : 'min-w-0 lg:col-span-5'}>
          {visao === 'quadro' ? (
            lista.isLoading ? <Cartao><p className="text-sm text-slate-500">Carregando…</p></Cartao>
              : <Quadro tarefas={lista.data?.results ?? []} aberta={abrir} onAbrir={(id, concluir) => setParams(concluir ? { abrir: id, concluir: '1' } : { abrir: id })} />
          ) : (
          <Cartao>
            {lista.isLoading ? <p className="text-sm text-slate-500">Carregando…</p> : !lista.data?.results.length ? <p className="text-sm text-slate-500">Nenhuma tarefa.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="text-xs uppercase text-slate-500">
                    <tr><th className="py-1 pr-3">Tarefa</th><th className="py-1 pr-3">Responsável</th><th className="py-1 pr-3">Prazo</th><th className="py-1 pr-3">Prioridade</th><th className="py-1">Situação</th></tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {lista.data.results.map((t) => (
                      <tr key={t.id} onClick={() => setParams({ abrir: t.id })} className={`cursor-pointer hover:bg-slate-50 ${abrir === t.id ? 'bg-blue-50' : ''}`}>
                        <td className="py-1.5 pr-3">
                          <div className="font-medium text-slate-900">{t.titulo}</div>
                          <div className="text-xs text-slate-400">{CATEGORIAS[t.categoria]}{t.pedido_numero && ` · pedido ${t.pedido_numero}`}</div>
                        </td>
                        <td className="py-1.5 pr-3">{t.responsavel_nome}{!t.ciente_em && t.aberta && <span className="ml-1 text-xs text-orange-600">(sem ciência)</span>}</td>
                        <td className={`py-1.5 pr-3 ${t.atrasada ? 'font-medium text-red-700' : ''}`}>{data(t.prazo)}</td>
                        <td className="py-1.5 pr-3"><SeloStatus mapa={PRIORIDADE} valor={t.prioridade} /></td>
                        <td className="py-1.5"><SeloStatus mapa={STATUS_TAREFA} valor={t.status} /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Cartao>
          )}
        </div>
        {abrir && <div className="lg:col-span-2"><DetalheTarefa key={abrir} id={abrir} pedirConclusao={params.get('concluir') === '1'} onFechar={() => setParams({})} /></div>}
      </div>
    </>
  )
}

// Números para acompanhar os resultados do quadro.
function Resumo({ tarefas }: { tarefas: Tarefa[] }) {
  const abertas = tarefas.filter((t) => t.aberta)
  const concluidas = tarefas.filter((t) => t.status === 'CONCLUIDA')
  const noPrazo = concluidas.filter(concluidaNoPrazo).length
  const itens: [string, string | number, string][] = [
    ['Abertas', abertas.length, 'text-slate-900'],
    ['Atrasadas', abertas.filter((t) => t.atrasada).length, abertas.some((t) => t.atrasada) ? 'text-red-700' : 'text-slate-900'],
    ['Concluídas em 30 dias', concluidas.length, 'text-slate-900'],
    ['Concluídas no prazo', concluidas.length ? `${Math.round((100 * noPrazo) / concluidas.length)}%` : '—', 'text-slate-900'],
  ]
  return (
    <div className="mb-3 grid grid-cols-2 gap-3 md:grid-cols-4">
      {itens.map(([r, v, cor]) => (
        <div key={r} className="rounded-lg border border-slate-200 bg-white px-4 py-2 shadow-sm">
          <div className="text-xs text-slate-500">{r}</div>
          <div className={`text-xl font-semibold ${cor}`}>{v}</div>
        </div>
      ))}
    </div>
  )
}

// Quadro (kanban): arraste o cartão para outra coluna. Soltar em "Concluídas" abre a tarefa para registrar o resultado.
function Quadro({ tarefas, aberta, onAbrir }: { tarefas: Tarefa[]; aberta: string | null; onAbrir: (id: string, concluir?: boolean) => void }) {
  const qc = useQueryClient()
  const [arrastando, setArrastando] = useState<string | null>(null)
  const [alvo, setAlvo] = useState<string | null>(null)
  const [erro, setErro] = useState('')
  const mover = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => enviar<Tarefa>(`/tarefas/${id}/status/`, { status }),
    onMutate: async ({ id, status }) => {
      // atualiza o quadro na hora; se der erro, recarrega
      qc.setQueriesData<Paginado<Tarefa>>({ queryKey: ['tarefas', 'quadro'] }, (d) => d && { ...d, results: d.results.map((t) => (t.id === id ? { ...t, status } : t)) })
    },
    onSuccess: (t) => { setErro(''); qc.setQueryData(['tarefa', t.id], t) },
    onError: (e: Error) => setErro(e.message),
    onSettled: () => qc.invalidateQueries({ queryKey: ['tarefas'] }),
  })
  const soltar = (status: string) => {
    const t = tarefas.find((x) => x.id === arrastando)
    setArrastando(null); setAlvo(null)
    if (!t || t.status === status) return
    if (!t.aberta) { setErro('Tarefa encerrada não volta para o quadro.'); return }
    if (status === 'CONCLUIDA') { setErro(''); onAbrir(t.id, true); return }
    if (status === 'AGUARDANDO_APROVACAO') { setErro('Para enviar à aprovação, abra a tarefa e clique em Concluir.'); return }
    if (t.status === 'AGUARDANDO_APROVACAO') { setErro('Abra a tarefa para aprovar ou devolver.'); return }
    if (MOVIVEIS.includes(status)) mover.mutate({ id: t.id, status })
  }
  const colunas = COLUNAS.filter((c) => c.status !== 'AGUARDANDO_APROVACAO' || tarefas.some((t) => t.status === c.status))
  return (
    <>
      {erro && <p className="mb-2 rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}
      <div className="flex gap-3 overflow-x-auto pb-2">
        {colunas.map((c) => {
          const cartoes = tarefas.filter((t) => t.status === c.status)
          return (
            <div key={c.status}
              onDragOver={(e) => { if (arrastando) { e.preventDefault(); setAlvo(c.status) } }}
              onDragLeave={() => setAlvo((a) => (a === c.status ? null : a))}
              onDrop={(e) => { e.preventDefault(); soltar(c.status) }}
              className={`flex w-64 shrink-0 flex-col rounded-lg p-2 ${alvo === c.status ? 'bg-blue-50 ring-2 ring-marca' : 'bg-slate-100'}`}>
              <h3 className="mb-2 flex items-center justify-between px-1 text-xs font-semibold uppercase text-slate-600">
                {c.titulo}<span className="rounded-full bg-white px-2 text-slate-500">{cartoes.length}</span>
              </h3>
              <div className="flex min-h-24 flex-col gap-2">
                {cartoes.map((t) => (
                  <div key={t.id} draggable={t.aberta}
                    onDragStart={(e) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', t.id); setArrastando(t.id) }}
                    onDragEnd={() => { setArrastando(null); setAlvo(null) }}
                    onClick={() => onAbrir(t.id)}
                    className={`cursor-pointer rounded-md border bg-white p-2 text-sm shadow-sm hover:border-marca ${aberta === t.id ? 'border-marca' : 'border-slate-200'} ${t.aberta ? 'active:cursor-grabbing' : 'opacity-80'}`}>
                    <div className="font-medium text-slate-900">{t.titulo}</div>
                    <div className="mt-1 flex flex-wrap items-center gap-1 text-xs text-slate-500">
                      <SeloStatus mapa={PRIORIDADE} valor={t.prioridade} />
                      <span className={t.atrasada ? 'font-medium text-red-700' : ''}>{data(t.prazo)}</span>
                      <span>· {t.responsavel_nome}</span>
                    </div>
                    {t.status === 'CONCLUIDA' && (
                      <div className="mt-1 text-xs">
                        <span className={concluidaNoPrazo(t) ? 'text-green-700' : 'text-orange-700'}>{concluidaNoPrazo(t) ? 'No prazo' : 'Fora do prazo'}</span>
                        {t.justificativa_conclusao && <p className="mt-0.5 line-clamp-2 text-slate-600">{t.justificativa_conclusao}</p>}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )
        })}
      </div>
    </>
  )
}

function NovaTarefa({ onCriada, pedido, numero }: { onCriada: () => void; pedido: string | null; numero: string | null }) {
  const { usuario, tem } = useAuth()
  const qc = useQueryClient()
  const podeAtribuir = tem('tarefas.atribuir')
  const usuarios = useQuery({ queryKey: ['usuarios', ''], queryFn: () => api<Paginado<Usuario>>('/usuarios/?busca='), enabled: podeAtribuir && tem('admin.ver') })
  const [f, setF] = useState({ titulo: '', descricao: '', prazo: '', prioridade: 'NORMAL', categoria: pedido ? 'ACOMPANHAMENTO' : 'OUTRA', pedido: pedido ?? '', exige_aprovacao: false, exige_followup: !!pedido,
    ...(numero ? { titulo: `Acompanhar pedido ${numero}` } : {}) })
  const [resp, setResp] = useState<number[]>(usuario ? [usuario.id] : [])
  const [erro, setErro] = useState('')
  const campo = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const criar = useMutation({
    mutationFn: () => enviar('/tarefas/', { ...f, pedido: f.pedido || null, responsaveis: podeAtribuir ? resp : [usuario!.id] }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['tarefas'] }); onCriada() },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <div className="mb-4">
      <Cartao titulo="Nova tarefa">
        <form className="grid gap-3 md:grid-cols-2" onSubmit={(e) => { e.preventDefault(); criar.mutate() }}>
          <Campo rotulo="Título"><input required className={classeInput} value={f.titulo} onChange={campo('titulo')} /></Campo>
          <Campo rotulo="Prazo"><input required type="date" className={classeInput} value={f.prazo} onChange={campo('prazo')} /></Campo>
          <Campo rotulo="Categoria">
            <select className={classeInput} value={f.categoria} onChange={campo('categoria')}>
              {Object.entries(CATEGORIAS).filter(([v]) => v !== 'ACOMPANHAMENTO' || pedido).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </Campo>
          <Campo rotulo="Prioridade">
            <select className={classeInput} value={f.prioridade} onChange={campo('prioridade')}>
              {Object.entries(PRIORIDADE).map(([v, [r]]) => <option key={v} value={v}>{r}</option>)}
            </select>
          </Campo>
          {f.categoria === 'ACOMPANHAMENTO' && (
            <Campo rotulo="Pedido">
              {f.pedido ? <p className="py-1.5 text-sm">Pedido {numero ?? f.pedido}</p> : <p className="py-1.5 text-sm text-orange-700">Abra o pedido e use “Direcionar tarefa” para ligar a tarefa a ele.</p>}
            </Campo>
          )}
          <div className="md:col-span-2"><Campo rotulo="Descrição"><textarea rows={2} className={classeInput} value={f.descricao} onChange={campo('descricao')} /></Campo></div>
          {podeAtribuir && (
            <div className="md:col-span-2">
              <span className="mb-1 block text-sm font-medium text-slate-700">Responsáveis (uma tarefa para cada)</span>
              <div className="flex flex-wrap gap-2">
                {usuarios.data?.results.filter((u) => u.is_active).map((u) => (
                  <label key={u.id} className={`cursor-pointer rounded-full px-3 py-1 text-sm ring-1 ${resp.includes(u.id) ? 'bg-blue-50 text-marca ring-marca' : 'ring-slate-200'}`}>
                    <input type="checkbox" className="sr-only" checked={resp.includes(u.id)} onChange={() => setResp(resp.includes(u.id) ? resp.filter((x) => x !== u.id) : [...resp, u.id])} />
                    {u.nome || u.email}
                  </label>
                ))}
              </div>
            </div>
          )}
          {pedido && <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.exige_followup} onChange={(e) => setF({ ...f, exige_followup: e.target.checked })} /> Só conclui com follow-up registrado no pedido</label>}
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.exige_aprovacao} onChange={(e) => setF({ ...f, exige_aprovacao: e.target.checked })} /> Coordenador aprova a conclusão</label>
          {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-2">{erro}</p>}
          <div className="md:col-span-2"><Botao type="submit" disabled={criar.isPending || (podeAtribuir && !resp.length)}>Criar tarefa</Botao></div>
        </form>
      </Cartao>
    </div>
  )
}

function DetalheTarefa({ id, onFechar, pedirConclusao }: { id: string; onFechar: () => void; pedirConclusao?: boolean }) {
  const { usuario, tem } = useAuth()
  const qc = useQueryClient()
  const [texto, setTexto] = useState('')
  const [erro, setErro] = useState('')
  const [editando, setEditando] = useState(false)
  const t = useQuery({ queryKey: ['tarefa', id], queryFn: () => api<Tarefa>(`/tarefas/${id}/`) })
  const acao = useMutation({
    mutationFn: ({ caminho, corpo }: { caminho: string; corpo?: object }) => enviar<Tarefa>(`/tarefas/${id}/${caminho}/`, corpo ?? {}),
    onSuccess: (n) => { setErro(''); setTexto(''); qc.setQueryData(['tarefa', id], n); qc.invalidateQueries({ queryKey: ['tarefas'] }); qc.invalidateQueries({ queryKey: ['fila'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  if (!t.data) return <Cartao><p className="text-sm text-slate-500">Carregando…</p></Cartao>
  const x = t.data
  const souResp = x.responsavel === usuario?.id
  const podeEditar = x.solicitante === usuario?.id || tem('tarefas.atribuir')
  const pedirTexto = (caminho: string, campo: string, pergunta: string) => {
    if (!texto.trim()) { setErro(`${pergunta}: escreva no campo abaixo e clique de novo.`); return }
    acao.mutate({ caminho, corpo: { [campo]: texto } })
  }

  return (
    <Cartao titulo={x.titulo} acoes={<div className="flex items-center gap-3">
      {podeEditar && x.status !== 'CANCELADA' && <button className="text-sm text-marca hover:underline" onClick={() => setEditando(!editando)}>{editando ? 'Fechar edição' : 'Editar'}</button>}
      <button className="text-sm text-slate-400 hover:text-slate-700" onClick={onFechar} aria-label="Fechar">✕</button></div>}>
      {editando && <EditarTarefa t={x} onFeito={(n) => { setEditando(false); qc.setQueryData(['tarefa', id], n); qc.invalidateQueries({ queryKey: ['tarefas'] }) }} />}
      <div className="flex flex-wrap gap-1.5">
        <SeloStatus mapa={STATUS_TAREFA} valor={x.status} />
        <SeloStatus mapa={PRIORIDADE} valor={x.prioridade} />
        {x.atrasada && <Selo cor="vermelho">Atrasada</Selo>}
        {x.exige_followup && <Selo cor="azul">Exige follow-up</Selo>}
        {x.exige_aprovacao && <Selo cor="azul">Exige aprovação</Selo>}
      </div>
      {x.descricao && <p className="mt-3 whitespace-pre-line text-sm text-slate-700">{x.descricao}</p>}
      <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
        <div><dt className="text-xs text-slate-500">Responsável</dt><dd>{x.responsavel_nome}</dd></div>
        <div><dt className="text-xs text-slate-500">Solicitante</dt><dd>{x.solicitante_nome}</dd></div>
        <div><dt className="text-xs text-slate-500">Prazo</dt><dd>{data(x.prazo)}</dd></div>
        <div><dt className="text-xs text-slate-500">Pedido</dt><dd>{x.pedido ? <Link className="text-marca hover:underline" to={`/pedidos/${x.pedido}`}>{x.pedido_numero}</Link> : '—'}</dd></div>
        <div><dt className="text-xs text-slate-500">Ciência</dt><dd>{dataHora(x.ciente_em)}</dd></div>
        <div><dt className="text-xs text-slate-500">Concluída</dt><dd>{dataHora(x.concluida_em)}</dd></div>
      </dl>
      {x.justificativa_conclusao && <p className="mt-2 whitespace-pre-line text-sm"><strong>Resultado:</strong> {x.justificativa_conclusao}</p>}
      {x.observacoes && <p className="mt-2 whitespace-pre-line text-sm"><strong>Observações:</strong> {x.observacoes}</p>}

      {x.aberta && (
        <div className="mt-4 space-y-2">
          {pedirConclusao && x.status !== 'AGUARDANDO_APROVACAO' && <p className="rounded bg-blue-50 p-2 text-sm text-marca">Escreva o resultado da tarefa abaixo e clique em Concluir.</p>}
          <textarea rows={3} autoFocus={pedirConclusao} className={classeInput} placeholder="Resultado (ao concluir), comentário ou motivo" value={texto} onChange={(e) => setTexto(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            {souResp && !x.ciente_em && <Botao onClick={() => acao.mutate({ caminho: 'ciente' })}>Dar ciência</Botao>}
            {(souResp || tem('tarefas.atribuir')) && x.status === 'NAO_INICIADA' && <Botao variante="secundario" onClick={() => acao.mutate({ caminho: 'status', corpo: { status: 'EM_ANDAMENTO', observacao: texto } })}>Iniciar</Botao>}
            {(souResp || tem('tarefas.atribuir')) && x.status === 'EM_ANDAMENTO' && <Botao variante="secundario" onClick={() => acao.mutate({ caminho: 'status', corpo: { status: 'AGUARDANDO_TERCEIROS', observacao: texto } })}>Aguardando terceiros</Botao>}
            {(souResp || tem('tarefas.atribuir')) && x.status === 'AGUARDANDO_TERCEIROS' && <Botao variante="secundario" onClick={() => acao.mutate({ caminho: 'status', corpo: { status: 'EM_ANDAMENTO', observacao: texto } })}>Retomar</Botao>}
            {(souResp || tem('tarefas.atribuir')) && x.status !== 'AGUARDANDO_APROVACAO' && <Botao onClick={() => acao.mutate({ caminho: 'concluir', corpo: { justificativa: texto } })}>Concluir</Botao>}
            {tem('tarefas.aprovar') && x.status === 'AGUARDANDO_APROVACAO' && <Botao onClick={() => acao.mutate({ caminho: 'aprovar' })}>Aprovar</Botao>}
            {tem('tarefas.aprovar') && x.status === 'AGUARDANDO_APROVACAO' && <Botao variante="secundario" onClick={() => pedirTexto('devolver', 'motivo', 'Informe o motivo')}>Devolver</Botao>}
            <Botao variante="secundario" onClick={() => pedirTexto('comentar', 'texto', 'Escreva o comentário')}>Comentar</Botao>
            {tem('tarefas.atribuir') && <Botao variante="secundario" onClick={() => pedirTexto('cancelar', 'motivo', 'Informe o motivo do cancelamento')}>Cancelar</Botao>}
          </div>
          {tem('tarefas.atribuir') && <Reatribuir id={id} onFeito={(n) => qc.setQueryData(['tarefa', id], n)} />}
        </div>
      )}
      {erro && <p className="mt-2 rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}

      <h3 className="mt-5 text-xs font-semibold uppercase text-slate-500">Histórico</h3>
      <ol className="mt-2 space-y-2 border-l border-slate-200 pl-3 text-sm">
        {x.atribuicoes?.map((a) => (
          <li key={`a${a.id}`}><div className="text-xs text-slate-400">{dataHora(a.registrado_em)} · {a.usuario_nome}</div>
            {a.anterior_nome ? `Responsável: ${a.anterior_nome} → ${a.novo_nome}` : `Atribuída a ${a.novo_nome}`}{a.motivo && a.motivo !== 'Criação' && ` (motivo: ${a.motivo})`}</li>
        ))}
        {x.comentarios?.map((c) => (
          <li key={`c${c.id}`}><div className="text-xs text-slate-400">{dataHora(c.registrado_em)} · {c.usuario_nome}</div>{c.texto}</li>
        ))}
      </ol>
    </Cartao>
  )
}

// Edição manual da tarefa. Encerrada: só resultado e observações.
function EditarTarefa({ t, onFeito }: { t: Tarefa; onFeito: (t: Tarefa) => void }) {
  const [f, setF] = useState({ titulo: t.titulo, descricao: t.descricao, prazo: t.prazo, prioridade: t.prioridade, categoria: t.categoria,
    observacoes: t.observacoes, justificativa_conclusao: t.justificativa_conclusao })
  const [erro, setErro] = useState('')
  const campo = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const salvar = useMutation({
    mutationFn: () => {
      const { justificativa_conclusao, ...abertos } = f
      const corpo = t.aberta ? abertos : { observacoes: f.observacoes, justificativa_conclusao }
      return enviar<Tarefa>(`/tarefas/${t.id}/editar/`, corpo)
    },
    onSuccess: onFeito,
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <form className="mb-4 grid gap-3 rounded-md border border-slate-200 bg-slate-50 p-3 md:grid-cols-2" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
      {t.aberta && <>
        <div className="md:col-span-2"><Campo rotulo="Título"><input required className={classeInput} value={f.titulo} onChange={campo('titulo')} /></Campo></div>
        <Campo rotulo="Prazo"><input required type="date" className={classeInput} value={f.prazo} onChange={campo('prazo')} /></Campo>
        <Campo rotulo="Prioridade">
          <select className={classeInput} value={f.prioridade} onChange={campo('prioridade')}>
            {Object.entries(PRIORIDADE).map(([v, [r]]) => <option key={v} value={v}>{r}</option>)}
          </select>
        </Campo>
        <Campo rotulo="Categoria">
          <select className={classeInput} value={f.categoria} onChange={campo('categoria')}>
            {Object.entries(CATEGORIAS).filter(([v]) => v !== 'ACOMPANHAMENTO' || t.pedido).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
          </select>
        </Campo>
        <div className="md:col-span-2"><Campo rotulo="Descrição"><textarea rows={2} className={classeInput} value={f.descricao} onChange={campo('descricao')} /></Campo></div>
      </>}
      {!t.aberta && <div className="md:col-span-2"><Campo rotulo="Resultado"><textarea rows={3} className={classeInput} value={f.justificativa_conclusao} onChange={campo('justificativa_conclusao')} /></Campo></div>}
      <div className="md:col-span-2"><Campo rotulo="Observações"><textarea rows={2} className={classeInput} value={f.observacoes} onChange={campo('observacoes')} /></Campo></div>
      {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-2">{erro}</p>}
      <div className="md:col-span-2"><Botao type="submit" disabled={salvar.isPending}>Salvar</Botao></div>
    </form>
  )
}

function Reatribuir({ id, onFeito }: { id: string; onFeito: (t: Tarefa) => void }) {
  const qc = useQueryClient()
  const usuarios = useQuery({ queryKey: ['usuarios', ''], queryFn: () => api<Paginado<Usuario>>('/usuarios/?busca=') })
  const [novo, setNovo] = useState('')
  const [motivo, setMotivo] = useState('')
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: () => enviar<Tarefa>(`/tarefas/${id}/reatribuir/`, { responsavel: Number(novo), motivo }),
    onSuccess: (t) => { setNovo(''); setMotivo(''); setErro(''); onFeito(t); qc.invalidateQueries({ queryKey: ['tarefas'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <form className="flex flex-wrap gap-2 border-t border-slate-100 pt-2" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      <select required className={`${classeInputLivre} w-44`} value={novo} onChange={(e) => setNovo(e.target.value)} aria-label="Novo responsável">
        <option value="">Trocar responsável</option>
        {usuarios.data?.results.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.nome || u.email}</option>)}
      </select>
      <input required className={`${classeInputLivre} flex-1`} placeholder="Motivo" value={motivo} onChange={(e) => setMotivo(e.target.value)} />
      <Botao type="submit" variante="secundario" disabled={m.isPending}>Trocar</Botao>
      {erro && <p className="w-full text-xs text-red-700">{erro}</p>}
    </form>
  )
}

const DIAS_SEMANA = ['segunda', 'terça', 'quarta', 'quinta', 'sexta']

function quando(r: TarefaRecorrente) {
  if (r.frequencia === 'DIARIA') return 'Todo dia útil'
  if (r.frequencia === 'SEMANAL') return `Toda ${DIAS_SEMANA[r.dia_semana ?? 0]}`
  return `Todo dia ${r.dia_mes}`
}

// Rotinas: o coordenador define uma vez; o sistema cria a tarefa no dia certo (6h30, dias úteis).
function Rotinas() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const opcoes = useOpcoes()
  const podeEditar = tem('tarefas.atribuir')
  const lista = useQuery({ queryKey: ['recorrentes'], queryFn: () => api<Paginado<TarefaRecorrente>>('/tarefas-recorrentes/') })
  const vazio = { titulo: '', descricao: '', responsavel: '', frequencia: 'SEMANAL', dia_semana: '0', dia_mes: '1', prazo_dias: '1', prioridade: 'NORMAL', categoria: 'ADMINISTRATIVA', exige_aprovacao: false }
  const [f, setF] = useState(vazio)
  const [erro, setErro] = useState('')
  const campo = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value })
  const criar = useMutation({
    mutationFn: () => enviar('/tarefas-recorrentes/', {
      ...f, responsavel: Number(f.responsavel), prazo_dias: Number(f.prazo_dias),
      dia_semana: f.frequencia === 'SEMANAL' ? Number(f.dia_semana) : null, dia_mes: f.frequencia === 'MENSAL' ? Number(f.dia_mes) : null,
    }),
    onSuccess: () => { setF(vazio); setErro(''); qc.invalidateQueries({ queryKey: ['recorrentes'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  const alternar = useMutation({
    mutationFn: (r: TarefaRecorrente) => enviar(`/tarefas-recorrentes/${r.id}/`, { ativo: !r.ativo }, 'PATCH'),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['recorrentes'] }),
  })
  return (
    <div className="mb-4">
      <Cartao titulo="Rotinas recorrentes">
        {!lista.data?.results.length ? <p className="text-sm text-slate-500">Nenhuma rotina cadastrada.</p> : (
          <table className="mb-3 w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1 pr-3">Rotina</th><th className="py-1 pr-3">Quando</th><th className="py-1 pr-3">Responsável</th><th className="py-1 pr-3">Prazo</th><th className="py-1 pr-3">Abertas</th><th /></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {lista.data.results.map((r) => (
                <tr key={r.id} className={r.ativo ? '' : 'text-slate-400'}>
                  <td className="py-1.5 pr-3 font-medium">{r.titulo}<div className="text-xs font-normal text-slate-400">{CATEGORIAS[r.categoria]}{r.ultima_geracao && ` · última verificação ${data(r.ultima_geracao)}`}</div></td>
                  <td className="py-1.5 pr-3">{quando(r)}</td>
                  <td className="py-1.5 pr-3">{r.responsavel_nome}</td>
                  <td className="py-1.5 pr-3">{r.prazo_dias ? `${r.prazo_dias} dia(s) útil(eis)` : 'No mesmo dia'}</td>
                  <td className="py-1.5 pr-3">{r.abertas}</td>
                  <td className="py-1.5 text-right">{podeEditar && <Botao variante="secundario" onClick={() => alternar.mutate(r)}>{r.ativo ? 'Pausar' : 'Reativar'}</Botao>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {podeEditar && (
          <form className="grid gap-3 border-t border-slate-100 pt-3 md:grid-cols-6" onSubmit={(e) => { e.preventDefault(); criar.mutate() }}>
            <div className="md:col-span-2"><Campo rotulo="Nova rotina"><input required className={classeInput} value={f.titulo} onChange={campo('titulo')} placeholder="Ex.: Atualizar planilha de saldo de contratos" /></Campo></div>
            <Campo rotulo="Responsável">
              <select required className={classeInput} value={f.responsavel} onChange={campo('responsavel')}>
                <option value="">Escolha</option>
                {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
              </select>
            </Campo>
            <Campo rotulo="Frequência">
              <select className={classeInput} value={f.frequencia} onChange={campo('frequencia')}>
                <option value="DIARIA">Todo dia útil</option><option value="SEMANAL">Semanal</option><option value="MENSAL">Mensal</option>
              </select>
            </Campo>
            {f.frequencia === 'SEMANAL' && <Campo rotulo="Dia"><select className={classeInput} value={f.dia_semana} onChange={campo('dia_semana')}>{DIAS_SEMANA.map((d, i) => <option key={d} value={i}>{d}</option>)}</select></Campo>}
            {f.frequencia === 'MENSAL' && <Campo rotulo="Dia do mês"><input type="number" min={1} max={28} className={classeInput} value={f.dia_mes} onChange={campo('dia_mes')} /></Campo>}
            <Campo rotulo="Prazo (dias úteis)"><input type="number" min={0} className={classeInput} value={f.prazo_dias} onChange={campo('prazo_dias')} /></Campo>
            {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-6">{erro}</p>}
            <div className="md:col-span-6"><Botao type="submit" disabled={criar.isPending}>Adicionar rotina</Botao></div>
          </form>
        )}
      </Cartao>
    </div>
  )
}
