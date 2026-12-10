import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, classeInputLivre, dataHora, Selo, Titulo } from '../componentes/ui'
import { data, SeloStatus, SITUACAO_DOCUMENTO, SITUACAO_FORNECEDOR } from '../status'
import type { Categoria, FornecedorDetalhe as Ficha, RegistroAuditoria, Usuario } from '../tipos'

interface Contato { id: number; usuario_nome: string; registrado_em: string; canal: string; assunto: string; descricao: string }
interface Avaliacao { id: number; usuario_nome: string; registrado_em: string; pedido_numero: string | null; nota_prazo: number; nota_qualidade: number; nota_atendimento: number; nota_preco: number; media: number; comentario: string }

const CANAIS: Record<string, string> = { TELEFONE: 'Telefone', EMAIL: 'E-mail', WHATSAPP: 'WhatsApp', REUNIAO: 'Reunião / visita', OUTRO: 'Outro' }

function useRecarregar(id: string) {
  const qc = useQueryClient()
  return () => { for (const k of [['fornecedor', id], ['fornecedores'], ['auditoria', 'fornecedor', id], ['contatos', id], ['avaliacoes', id]]) qc.invalidateQueries({ queryKey: k }) }
}

function Info({ rotulo, children, erp }: { rotulo: string; children: ReactNode; erp?: boolean }) {
  return (
    <div>
      <dt className="flex items-center gap-1 text-xs text-slate-500">{rotulo}{erp && <span className="rounded bg-slate-100 px-1 text-[10px] font-medium text-slate-500">Sankhya</span>}</dt>
      <dd className="text-sm text-slate-900">{children || '—'}</dd>
    </div>
  )
}

export default function FornecedorDetalhe() {
  const { id = '' } = useParams()
  const { tem } = useAuth()
  const [aba, setAba] = useState<'documentos' | 'contatos' | 'avaliacoes' | 'historico'>('documentos')
  const { data: f } = useQuery({ queryKey: ['fornecedor', id], queryFn: () => api<Ficha>(`/fornecedores/${id}/`) })
  if (!f) return <p className="text-sm text-slate-500">Carregando…</p>
  const erp = f.origem === 'ERP'
  const abas = { documentos: `Documentos (${f.progresso.aprovados}/${f.progresso.exigidos})`, contatos: 'Contatos', avaliacoes: 'Avaliações', historico: 'Histórico' }

  return (
    <>
      <Link to="/fornecedores" className="text-sm text-marca hover:underline">← Vendor List</Link>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-3">
        <Titulo sub={`${f.razao_social}${f.cnpj ? ` · ${f.cnpj}` : ''}${f.codigo_sankhya ? ` · cód. Sankhya ${f.codigo_sankhya}` : ' · ainda não está no Sankhya'}`}>
          {f.nome_fantasia || f.razao_social}
        </Titulo>
        <div className="flex flex-wrap items-center gap-2">
          <SeloStatus mapa={SITUACAO_FORNECEDOR} valor={f.situacao} />
          {f.homologacao_validade && <Selo cor={f.homologacao_validade < new Date().toISOString().slice(0, 10) ? 'vermelho' : 'cinza'}>Homologação até {data(f.homologacao_validade)}</Selo>}
          {f.nota_avaliacao && <Selo cor="azul">Nota {Number(f.nota_avaliacao).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}</Selo>}
        </div>
      </div>
      {f.restricao && <p className="mb-4 rounded bg-yellow-50 p-3 text-sm text-yellow-900"><strong>Restrição:</strong> {f.restricao}</p>}

      <div className="mb-4 rounded-lg border border-slate-200 bg-white p-4 shadow-sm">
        <div className="mb-1 flex justify-between text-sm"><span className="font-medium">Documentação obrigatória</span><span>{f.progresso.pct}%</span></div>
        <div className="h-2.5 overflow-hidden rounded-full bg-slate-100"><div className={`h-full ${f.progresso.pct === 100 ? 'bg-green-500' : 'bg-marca'}`} style={{ width: `${f.progresso.pct}%` }} /></div>
        {f.progresso.pendentes.length > 0 && <p className="mt-2 text-xs text-slate-500">Pendentes: {f.progresso.pendentes.join(' · ')}</p>}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <Cartao titulo="Dados cadastrais">
            <dl className="grid grid-cols-2 gap-4 md:grid-cols-3">
              <Info rotulo="Razão social" erp={erp}>{f.razao_social}</Info>
              <Info rotulo="CNPJ/CPF" erp={erp}>{f.cnpj}</Info>
              <Info rotulo="Inscrição estadual" erp={erp}>{f.inscricao_estadual}</Info>
              <Info rotulo="Cidade" erp={erp}>{f.cidade}{f.uf && `/${f.uf}`}</Info>
              <Info rotulo="E-mail" erp={erp}>{f.email}</Info>
              <Info rotulo="Telefone" erp={erp}>{f.telefone}</Info>
              <Info rotulo="Pedidos">{f.pedidos.total} no total · <Link className="text-marca hover:underline" to={`/pedidos?fornecedor=${f.id}`}>{f.pedidos.abertos} abertos</Link></Info>
              <Info rotulo="Entregas no prazo">{f.pedidos.no_prazo_pct === null ? '—' : `${f.pedidos.no_prazo_pct}% de ${f.pedidos.entregues}`}</Info>
              <Info rotulo="Homologado em">{data(f.homologado_em)}</Info>
            </dl>
          </Cartao>
          <div className="rounded-lg border border-slate-200 bg-white shadow-sm">
            <div className="flex gap-4 border-b border-slate-100 px-4">
              {(Object.keys(abas) as (keyof typeof abas)[]).map((a) => (
                <button key={a} onClick={() => setAba(a)} className={`py-3 text-sm ${aba === a ? 'border-b-2 border-marca font-medium text-marca' : 'text-slate-500'}`}>{abas[a]}</button>
              ))}
            </div>
            <div className="p-4">
              {aba === 'documentos' && <Documentos f={f} />}
              {aba === 'contatos' && <Contatos id={f.id} podeRegistrar={tem('fornecedores.editar')} />}
              {aba === 'avaliacoes' && <Avaliacoes id={f.id} podeAvaliar={tem('fornecedores.editar')} />}
              {aba === 'historico' && <Historico id={f.id} />}
            </div>
          </div>
        </div>
        <div className="space-y-4">
          <Homologacao f={f} />
          <DadosInternos f={f} />
        </div>
      </div>
    </>
  )
}

function Documentos({ f }: { f: Ficha }) {
  const { tem } = useAuth()
  const recarregar = useRecarregar(f.id)
  const [enviando, setEnviando] = useState<string | null>(null)
  const [motivo, setMotivo] = useState<Record<string, string>>({})
  const [erro, setErro] = useState('')
  const analisar = useMutation({
    mutationFn: ({ id, acao }: { id: string; acao: 'aprovar' | 'reprovar' }) => enviar(`/documentos-fornecedor/${id}/${acao}/`, acao === 'reprovar' ? { motivo: motivo[id] ?? '' } : {}),
    onSuccess: () => { setErro(''); recarregar() },
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <>
      {erro && <p className="mb-2 rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}
      <ul className="divide-y divide-slate-100">
        {f.checklist.map(({ tipo, situacao, documento: d }) => (
          <li key={tipo.id} className="py-2.5 text-sm">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{tipo.nome}</span>
                  {!tipo.obrigatorio && <span className="text-xs text-slate-400">(opcional)</span>}
                  <SeloStatus mapa={SITUACAO_DOCUMENTO} valor={situacao} />
                </div>
                {d && (
                  <div className="text-xs text-slate-500">
                    <a className="text-marca hover:underline" href={`/api/documentos-fornecedor/${d.id}/arquivo/`} target="_blank" rel="noreferrer">{d.nome_arquivo}</a>
                    {d.validade && ` · validade ${data(d.validade)}`} · enviado {dataHora(d.criado_em)}{d.enviado_por && ` por ${d.enviado_por}`}
                    {d.analisado_por_nome && ` · analisado por ${d.analisado_por_nome}`}
                    {d.motivo_reprovacao && <div className="text-red-700">Motivo: {d.motivo_reprovacao}</div>}
                  </div>
                )}
              </div>
              <div className="flex flex-none flex-wrap gap-2">
                {tem('fornecedores.editar') && <Botao variante="secundario" onClick={() => setEnviando(enviando === tipo.id ? null : tipo.id)}>{d ? 'Novo envio' : 'Enviar'}</Botao>}
                {d?.status === 'RECEBIDO' && tem('fornecedores.aprovar') && <Botao onClick={() => analisar.mutate({ id: d.id, acao: 'aprovar' })}>Aprovar</Botao>}
              </div>
            </div>
            {d?.status === 'RECEBIDO' && tem('fornecedores.aprovar') && (
              <div className="mt-1 flex gap-2">
                <input className={`${classeInputLivre} flex-1`} placeholder="Motivo para reprovar" value={motivo[d.id] ?? ''} onChange={(e) => setMotivo({ ...motivo, [d.id]: e.target.value })} />
                <Botao variante="secundario" onClick={() => analisar.mutate({ id: d.id, acao: 'reprovar' })}>Reprovar</Botao>
              </div>
            )}
            {enviando === tipo.id && <EnvioDocumento fornecedor={f.id} tipoId={tipo.id} exigeValidade={tipo.exige_validade} onFeito={() => { setEnviando(null); recarregar() }} />}
          </li>
        ))}
      </ul>
    </>
  )
}

function EnvioDocumento({ fornecedor, tipoId, exigeValidade, onFeito }: { fornecedor: string; tipoId: string; exigeValidade: boolean; onFeito: () => void }) {
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [numero, setNumero] = useState('')
  const [emissao, setEmissao] = useState('')
  const [validade, setValidade] = useState('')
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: () => {
      const fd = new FormData()
      fd.append('tipo', tipoId)
      fd.append('arquivo', arquivo!)
      fd.append('numero', numero)
      if (emissao) fd.append('emissao', emissao)
      if (validade) fd.append('validade', validade)
      return api(`/fornecedores/${fornecedor}/documentos/`, { method: 'POST', body: fd })
    },
    onSuccess: onFeito,
    onError: (e: Error) => setErro(e.message),
  })
  return (
    <form className="mt-2 flex flex-wrap items-end gap-2 rounded-md bg-slate-50 p-3" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
      <input required type="file" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx,.xls,.xlsx,.zip" className="text-sm" onChange={(e) => setArquivo(e.target.files?.[0] ?? null)} />
      <input className={`${classeInputLivre} w-32`} placeholder="Número" value={numero} onChange={(e) => setNumero(e.target.value)} />
      <label className="text-xs text-slate-500">Emissão<input type="date" className={`${classeInputLivre} block w-40`} value={emissao} onChange={(e) => setEmissao(e.target.value)} /></label>
      <label className="text-xs text-slate-500">Validade{exigeValidade && ' *'}<input type="date" required={exigeValidade} className={`${classeInputLivre} block w-40`} value={validade} onChange={(e) => setValidade(e.target.value)} /></label>
      <Botao type="submit" disabled={m.isPending || !arquivo}>Enviar</Botao>
      <span className="w-full text-xs text-slate-400">PDF, imagem, Word, Excel ou ZIP, até 20 MB. O envio anterior fica no histórico.</span>
      {erro && <p className="w-full text-xs text-red-700">{erro}</p>}
    </form>
  )
}

function Homologacao({ f }: { f: Ficha }) {
  const { tem } = useAuth()
  const recarregar = useRecarregar(f.id)
  const [texto, setTexto] = useState('')
  const [meses, setMeses] = useState('12')
  const [erro, setErro] = useState('')
  const m = useMutation({
    mutationFn: ({ acao, corpo }: { acao: string; corpo?: object }) => enviar(`/fornecedores/${f.id}/${acao}/`, corpo ?? {}),
    onSuccess: () => { setErro(''); setTexto(''); recarregar() },
    onError: (e: Error) => setErro(e.message),
  })
  const aprovar = tem('fornecedores.aprovar')
  return (
    <Cartao titulo="Homologação">
      <div className="space-y-2">
        {['EM_CADASTRO', 'REPROVADO'].includes(f.situacao) && tem('fornecedores.editar') && (
          <Botao className="w-full justify-center" onClick={() => m.mutate({ acao: 'enviar-para-analise' })}>Enviar para análise</Botao>
        )}
        {aprovar && f.situacao !== 'BLOQUEADO' && (
          <>
            <div className="flex items-center gap-2 text-sm">Validade
              <select className={`${classeInputLivre} w-28`} value={meses} onChange={(e) => setMeses(e.target.value)} aria-label="Validade da homologação">
                {[6, 12, 24].map((n) => <option key={n} value={n}>{n} meses</option>)}
              </select>
            </div>
            <textarea rows={2} className={classeInput} placeholder="Restrição ou motivo (obrigatório para homologar com restrição, reprovar ou bloquear)" value={texto} onChange={(e) => setTexto(e.target.value)} />
            <div className="flex flex-wrap gap-2">
              <Botao onClick={() => m.mutate({ acao: 'homologar', corpo: { meses: Number(meses), restricao: texto } })}>{texto.trim() ? 'Homologar com restrição' : 'Homologar'}</Botao>
              <Botao variante="secundario" onClick={() => m.mutate({ acao: 'reprovar', corpo: { motivo: texto } })}>Reprovar</Botao>
              <Botao variante="secundario" onClick={() => m.mutate({ acao: 'bloquear', corpo: { motivo: texto } })}>Bloquear</Botao>
            </div>
          </>
        )}
        {aprovar && f.situacao === 'BLOQUEADO' && (
          <>
            <input className={classeInput} placeholder="Motivo do desbloqueio" value={texto} onChange={(e) => setTexto(e.target.value)} />
            <Botao variante="secundario" onClick={() => m.mutate({ acao: 'desbloquear', corpo: { motivo: texto } })}>Desbloquear</Botao>
          </>
        )}
        {!aprovar && <p className="text-xs text-slate-500">O coordenador homologa depois de aprovar os documentos.</p>}
        {erro && <p className="rounded bg-red-50 p-2 text-sm text-red-700">{erro}</p>}
      </div>
    </Cartao>
  )
}

function DadosInternos({ f }: { f: Ficha }) {
  const { tem } = useAuth()
  const recarregar = useRecarregar(f.id)
  const cats = useQuery({ queryKey: ['categorias'], queryFn: () => api<Paginado<Categoria>>('/categorias-fornecimento/') })
  const usuarios = useQuery({ queryKey: ['usuarios', ''], queryFn: () => api<Paginado<Usuario>>('/usuarios/?busca='), enabled: tem('admin.ver') })
  const [v, setV] = useState({ contato_nome: f.contato_nome, contato_cargo: f.contato_cargo, contato_telefone: f.contato_telefone, contato_email: f.contato_email, site: f.site, observacoes_compras: f.observacoes_compras })
  const [categorias, setCategorias] = useState<number[]>(f.categorias)
  const [responsavel, setResponsavel] = useState(f.responsavel ? String(f.responsavel) : '')
  const [msg, setMsg] = useState('')
  const pode = tem('fornecedores.editar')
  const salvar = useMutation({
    mutationFn: () => enviar(`/fornecedores/${f.id}/editar/`, { ...v, categorias, ...(tem('fornecedores.atribuir') ? { responsavel: responsavel ? Number(responsavel) : null } : {}) }, 'PATCH'),
    onSuccess: () => { setMsg('Salvo.'); recarregar() },
    onError: (e: Error) => setMsg(e.message),
  })
  const campo = (k: keyof typeof v) => (e: { target: { value: string } }) => setV({ ...v, [k]: e.target.value })
  return (
    <Cartao titulo="Contato e categorias">
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); salvar.mutate() }}>
        <div className="grid grid-cols-2 gap-2">
          <Campo rotulo="Contato"><input disabled={!pode} className={classeInput} value={v.contato_nome} onChange={campo('contato_nome')} /></Campo>
          <Campo rotulo="Cargo"><input disabled={!pode} className={classeInput} value={v.contato_cargo} onChange={campo('contato_cargo')} /></Campo>
          <Campo rotulo="Telefone"><input disabled={!pode} className={classeInput} value={v.contato_telefone} onChange={campo('contato_telefone')} /></Campo>
          <Campo rotulo="E-mail"><input disabled={!pode} className={classeInput} value={v.contato_email} onChange={campo('contato_email')} /></Campo>
        </div>
        <div>
          <span className="mb-1 block text-sm font-medium text-slate-700">Categorias (definem os documentos exigidos)</span>
          <div className="flex flex-wrap gap-1.5">
            {cats.data?.results.filter((c) => c.ativo).map((c) => (
              <label key={c.id} className={`cursor-pointer rounded-full px-2.5 py-0.5 text-xs ring-1 ${categorias.includes(c.id) ? 'bg-blue-50 text-marca ring-marca' : 'ring-slate-200'}`}>
                <input type="checkbox" className="sr-only" disabled={!pode} checked={categorias.includes(c.id)} onChange={() => setCategorias(categorias.includes(c.id) ? categorias.filter((x) => x !== c.id) : [...categorias, c.id])} />
                {c.nome}
              </label>
            ))}
          </div>
        </div>
        {tem('fornecedores.atribuir') && usuarios.data && (
          <Campo rotulo="Comprador responsável">
            <select className={classeInput} value={responsavel} onChange={(e) => setResponsavel(e.target.value)}>
              <option value="">Nenhum</option>
              {usuarios.data.results.filter((u) => u.is_active).map((u) => <option key={u.id} value={u.id}>{u.nome || u.email}</option>)}
            </select>
          </Campo>
        )}
        {!tem('fornecedores.atribuir') && <p className="text-sm">Responsável: {f.responsavel_nome ?? '—'}</p>}
        <Campo rotulo="Observações de compras"><textarea disabled={!pode} rows={2} className={classeInput} value={v.observacoes_compras} onChange={campo('observacoes_compras')} /></Campo>
        {msg && <p className="text-xs text-slate-600">{msg}</p>}
        {pode && <Botao type="submit" variante="secundario" disabled={salvar.isPending}>Salvar</Botao>}
      </form>
    </Cartao>
  )
}

function Contatos({ id, podeRegistrar }: { id: string; podeRegistrar: boolean }) {
  const recarregar = useRecarregar(id)
  const q = useQuery({ queryKey: ['contatos', id], queryFn: () => api<Contato[]>(`/fornecedores/${id}/contatos/`) })
  const [c, setC] = useState({ canal: 'TELEFONE', assunto: '', descricao: '' })
  const [erro, setErro] = useState('')
  const m = useMutation({ mutationFn: () => enviar(`/fornecedores/${id}/contatos/`, c), onSuccess: () => { setC({ canal: 'TELEFONE', assunto: '', descricao: '' }); setErro(''); recarregar() }, onError: (e: Error) => setErro(e.message) })
  return (
    <>
      {podeRegistrar && (
        <form className="mb-4 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
          <select className={`${classeInputLivre} w-40`} value={c.canal} onChange={(e) => setC({ ...c, canal: e.target.value })} aria-label="Canal">{Object.entries(CANAIS).map(([k, r]) => <option key={k} value={k}>{r}</option>)}</select>
          <input required className={`${classeInputLivre} flex-1`} placeholder="Assunto" value={c.assunto} onChange={(e) => setC({ ...c, assunto: e.target.value })} />
          <textarea rows={2} className={classeInput} placeholder="Descrição (opcional)" value={c.descricao} onChange={(e) => setC({ ...c, descricao: e.target.value })} />
          <Botao type="submit" disabled={m.isPending}>Registrar contato</Botao>
          {erro && <p className="w-full text-xs text-red-700">{erro}</p>}
        </form>
      )}
      {!q.data?.length ? <p className="text-sm text-slate-500">Nenhum contato registrado.</p> : (
        <ol className="space-y-2 border-l border-slate-200 pl-4 text-sm">
          {q.data.map((x) => <li key={x.id}><div className="text-xs text-slate-400">{dataHora(x.registrado_em)} · {x.usuario_nome} · {CANAIS[x.canal]}</div><div className="font-medium">{x.assunto}</div>{x.descricao && <div className="text-slate-600">{x.descricao}</div>}</li>)}
        </ol>
      )}
    </>
  )
}

function Avaliacoes({ id, podeAvaliar }: { id: string; podeAvaliar: boolean }) {
  const recarregar = useRecarregar(id)
  const q = useQuery({ queryKey: ['avaliacoes', id], queryFn: () => api<Avaliacao[]>(`/fornecedores/${id}/avaliacoes/`) })
  const [n, setN] = useState({ nota_prazo: 0, nota_qualidade: 0, nota_atendimento: 0, nota_preco: 0, comentario: '' })
  const [erro, setErro] = useState('')
  const m = useMutation({ mutationFn: () => enviar(`/fornecedores/${id}/avaliacoes/`, n), onSuccess: () => { setN({ nota_prazo: 0, nota_qualidade: 0, nota_atendimento: 0, nota_preco: 0, comentario: '' }); setErro(''); recarregar() }, onError: (e: Error) => setErro(e.message) })
  const criterios: [keyof typeof n, string][] = [['nota_prazo', 'Prazo'], ['nota_qualidade', 'Qualidade'], ['nota_atendimento', 'Atendimento'], ['nota_preco', 'Preço']]
  return (
    <>
      {podeAvaliar && (
        <form className="mb-4 space-y-2 rounded-md bg-slate-50 p-3" onSubmit={(e) => { e.preventDefault(); m.mutate() }}>
          <div className="grid gap-2 sm:grid-cols-2">
            {criterios.map(([k, r]) => (
              <div key={k} className="flex items-center justify-between text-sm">
                <span>{r}</span>
                <span className="flex gap-1" role="radiogroup" aria-label={r}>
                  {[1, 2, 3, 4, 5].map((v) => (
                    <button key={v} type="button" aria-label={`${r} ${v}`} onClick={() => setN({ ...n, [k]: v })} className={`h-7 w-7 rounded text-xs ${Number(n[k]) >= v ? 'bg-marca text-white' : 'bg-white ring-1 ring-slate-200'}`}>{v}</button>
                  ))}
                </span>
              </div>
            ))}
          </div>
          <input className={classeInput} placeholder="Comentário (opcional)" value={n.comentario} onChange={(e) => setN({ ...n, comentario: e.target.value })} />
          <Botao type="submit" disabled={m.isPending || criterios.some(([k]) => !n[k])}>Registrar avaliação</Botao>
          {erro && <p className="text-xs text-red-700">{erro}</p>}
        </form>
      )}
      {!q.data?.length ? <p className="text-sm text-slate-500">Nenhuma avaliação.</p> : (
        <ul className="divide-y divide-slate-100 text-sm">
          {q.data.map((a) => (
            <li key={a.id} className="py-2">
              <div className="text-xs text-slate-400">{dataHora(a.registrado_em)} · {a.usuario_nome}{a.pedido_numero && ` · pedido ${a.pedido_numero}`}</div>
              <div><strong>{a.media.toLocaleString('pt-BR')}</strong> · prazo {a.nota_prazo} · qualidade {a.nota_qualidade} · atendimento {a.nota_atendimento} · preço {a.nota_preco}</div>
              {a.comentario && <div className="text-slate-600">{a.comentario}</div>}
            </li>
          ))}
        </ul>
      )}
    </>
  )
}

const ROTULOS: Record<string, string> = { situacao: 'Situação', responsavel: 'Responsável', homologado_em: 'Homologado em', homologacao_validade: 'Validade da homologação', restricao: 'Restrição', contato_nome: 'Contato', observacoes_compras: 'Observações' }

function Historico({ id }: { id: string }) {
  const h = useQuery({ queryKey: ['auditoria', 'fornecedor', id], queryFn: () => api<Paginado<RegistroAuditoria>>(`/auditoria/?entidade=fornecedor&registro_id=${id}`) })
  if (!h.data?.results.length) return <p className="text-sm text-slate-500">Sem registros.</p>
  return (
    <ol className="space-y-2 border-l border-slate-200 pl-4 text-sm">
      {h.data.results.map((r) => (
        <li key={r.id}>
          <div className="text-xs text-slate-400">{dataHora(r.registrado_em)} · {r.usuario_nome}</div>
          {r.acao === 'CRIACAO' ? <div>Fornecedor registrado</div> : <div><span className="font-medium">{ROTULOS[r.campo] ?? r.campo}</span>: {String(r.valor_anterior ?? '—')} → <strong>{String(r.valor_novo ?? '—')}</strong></div>}
          {r.motivo && <div className="text-slate-600">Motivo: {r.motivo}</div>}
        </li>
      ))}
    </ol>
  )
}
