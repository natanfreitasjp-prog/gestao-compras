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

export default function Tarefas() {
  const { tem } = useAuth()
  const [params, setParams] = useSearchParams()
  const [situacao, setSituacao] = useState('abertas')
  const [responsavel, setResponsavel] = useState('')
  const pedidoInicial = params.get('pedido')
  const [nova, setNova] = useState(!!pedidoInicial)
  const [rotinas, setRotinas] = useState(false)
  const abrir = params.get('abrir')
  const lista = useQuery({
    queryKey: ['tarefas', situacao, responsavel],
    queryFn: () => api<Paginado<Tarefa>>(`/tarefas/?situacao=${situacao}&responsavel=${responsavel}`),
  })

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <Titulo sub="Tarefas direcionadas a cada comprador, com ciência, prazo, evidência e histórico.">Gestão de tarefas</Titulo>
        <div className="flex gap-2">
          <Botao variante="secundario" onClick={() => setRotinas(!rotinas)}>{rotinas ? 'Fechar rotinas' : 'Rotinas recorrentes'}</Botao>
          {tem('tarefas.criar') && <Botao onClick={() => setNova(!nova)}>{nova ? 'Fechar' : 'Nova tarefa'}</Botao>}
        </div>
      </div>
      {rotinas && <Rotinas />}
      {nova && <NovaTarefa pedido={pedidoInicial} numero={params.get('numero')} onCriada={() => { setNova(false); setParams({}) }} />}
      <div className="mb-3 flex flex-wrap gap-2">
        {SITUACOES.map(([v, r]) => (
          <button key={v} onClick={() => setSituacao(v)} className={`rounded-full px-3 py-1 text-sm ${situacao === v ? 'bg-marca text-white' : 'bg-white text-slate-600 ring-1 ring-slate-200'}`}>{r}</button>
        ))}
        {tem('tarefas.ver_todos') && (
          <select className={`${classeInputLivre} ml-auto w-48`} value={responsavel} onChange={(e) => setResponsavel(e.target.value)} aria-label="Responsável">
            <option value="">Todos os responsáveis</option>
            <option value="meus">Somente minhas</option>
          </select>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        <div className={abrir ? 'lg:col-span-3' : 'lg:col-span-5'}>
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
        </div>
        {abrir && <div className="lg:col-span-2"><DetalheTarefa id={abrir} onFechar={() => setParams({})} /></div>}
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
  const [resp, setResp] = useState<number[]>([])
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
              {Object.entries(CATEGORIAS).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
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
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.exige_followup} onChange={(e) => setF({ ...f, exige_followup: e.target.checked })} /> Só conclui com follow-up registrado no pedido</label>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.exige_aprovacao} onChange={(e) => setF({ ...f, exige_aprovacao: e.target.checked })} /> Coordenador aprova a conclusão</label>
          {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700 md:col-span-2">{erro}</p>}
          <div className="md:col-span-2"><Botao type="submit" disabled={criar.isPending || (podeAtribuir && !resp.length)}>Criar tarefa</Botao></div>
        </form>
      </Cartao>
    </div>
  )
}

function DetalheTarefa({ id, onFechar }: { id: string; onFechar: () => void }) {
  const { usuario, tem } = useAuth()
  const qc = useQueryClient()
  const [texto, setTexto] = useState('')
  const [erro, setErro] = useState('')
  const t = useQuery({ queryKey: ['tarefa', id], queryFn: () => api<Tarefa>(`/tarefas/${id}/`) })
  const acao = useMutation({
    mutationFn: ({ caminho, corpo }: { caminho: string; corpo?: object }) => enviar<Tarefa>(`/tarefas/${id}/${caminho}/`, corpo ?? {}),
    onSuccess: (n) => { setErro(''); setTexto(''); qc.setQueryData(['tarefa', id], n); qc.invalidateQueries({ queryKey: ['tarefas'] }); qc.invalidateQueries({ queryKey: ['fila'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  if (!t.data) return <Cartao><p className="text-sm text-slate-500">Carregando…</p></Cartao>
  const x = t.data
  const souResp = x.responsavel === usuario?.id
  const pedirTexto = (caminho: string, campo: string, pergunta: string) => {
    if (!texto.trim()) { setErro(`${pergunta}: escreva no campo abaixo e clique de novo.`); return }
    acao.mutate({ caminho, corpo: { [campo]: texto } })
  }

  return (
    <Cartao titulo={x.titulo} acoes={<button className="text-sm text-slate-400 hover:text-slate-700" onClick={onFechar} aria-label="Fechar">✕</button>}>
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
      {x.justificativa_conclusao && <p className="mt-2 text-sm"><strong>Conclusão:</strong> {x.justificativa_conclusao}</p>}

      {x.aberta && (
        <div className="mt-4 space-y-2">
          <textarea rows={2} className={classeInput} placeholder="Comentário, justificativa ou motivo" value={texto} onChange={(e) => setTexto(e.target.value)} />
          <div className="flex flex-wrap gap-2">
            {souResp && !x.ciente_em && <Botao onClick={() => acao.mutate({ caminho: 'ciente' })}>Dar ciência</Botao>}
            {souResp && x.status === 'NAO_INICIADA' && <Botao variante="secundario" onClick={() => acao.mutate({ caminho: 'status', corpo: { status: 'EM_ANDAMENTO', observacao: texto } })}>Iniciar</Botao>}
            {souResp && x.status === 'EM_ANDAMENTO' && <Botao variante="secundario" onClick={() => acao.mutate({ caminho: 'status', corpo: { status: 'AGUARDANDO_TERCEIROS', observacao: texto } })}>Aguardando terceiros</Botao>}
            {souResp && x.status === 'AGUARDANDO_TERCEIROS' && <Botao variante="secundario" onClick={() => acao.mutate({ caminho: 'status', corpo: { status: 'EM_ANDAMENTO', observacao: texto } })}>Retomar</Botao>}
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
