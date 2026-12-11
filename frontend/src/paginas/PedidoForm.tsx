import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, Titulo } from '../componentes/ui'
import { useOpcoes } from '../opcoes'
import { moeda } from '../status'
import type { PedidoDetalhe as Pedido, Produto } from '../tipos'

// Pedido de compra digitado à mão (modo sem Sankhya): cabeçalho e itens. Também edita um pedido manual
// enquanto ele aguarda aprovação.

interface Opcao { id: string; nome: string; ativo: boolean }
interface Fornecedor { id: string; razao_social: string; nome_fantasia: string; cnpj: string }
interface Linha { id?: string; produto: string | null; produtoNome: string; descricao: string; unidade: string; quantidade_pedida: string; valor_unitario: string }

const linhaVazia = (): Linha => ({ produto: null, produtoNome: '', descricao: '', unidade: '', quantidade_pedida: '', valor_unitario: '' })

function useLista(url: string) {
  return useQuery({ queryKey: ['cadastro-ativos', url], queryFn: () => api<Opcao[]>(`${url}?ativo=true`), staleTime: 60_000 })
}

export default function PedidoForm() {
  const { id } = useParams()
  const existente = useQuery({ queryKey: ['pedido', id], enabled: !!id, queryFn: () => api<Pedido>(`/pedidos/${id}/`) })
  if (id && !existente.data) return <p className="text-sm text-slate-500">Carregando…</p>
  return <Formulario key={id ?? 'novo'} id={id} p={existente.data} />
}

function Formulario({ id, p }: { id?: string; p?: Pedido }) {
  const navegar = useNavigate()
  const qc = useQueryClient()
  const { tem, usuario } = useAuth()
  const empresas = useLista('/empresas/')
  const obras = useLista('/obras/')
  const centros = useLista('/centros-custo/')
  const condicoes = useLista('/condicoes-pagamento/')
  const opcoes = useOpcoes()

  const [cab, setCab] = useState(() => p ? {
    numero: p.numero, fornecedor: p.fornecedor ?? '', fornecedorNome: p.fornecedor_nome ?? '', empresa: p.empresa ?? '',
    projeto: p.projeto ?? '', centro_custo: p.centro_custo ?? '', condicao_pagamento: p.condicao_pagamento ?? '',
    comprador: p.comprador ? String(p.comprador) : '', data_emissao: p.data_emissao ?? '',
    data_prevista_erp: p.data_prevista_erp ?? '', observacoes_erp: p.observacoes_erp,
  } : {
    numero: '', fornecedor: '', fornecedorNome: '', empresa: '', projeto: '', centro_custo: '', condicao_pagamento: '',
    comprador: usuario ? String(usuario.id) : '', data_emissao: '', data_prevista_erp: '', observacoes_erp: '',
  })
  const [linhas, setLinhas] = useState<Linha[]>(() => p ? p.itens.filter((i) => !i.cancelado).map((i) => ({
    id: i.id, produto: i.produto, produtoNome: i.produto ? i.descricao : '', descricao: i.produto ? '' : i.descricao,
    unidade: i.unidade, quantidade_pedida: String(Number(i.quantidade_pedida)), valor_unitario: String(Number(i.valor_unitario)),
  })) : [linhaVazia()])
  const [erro, setErro] = useState('')

  const salvar = useMutation({
    mutationFn: () => {
      const corpo = {
        numero: cab.numero, fornecedor: cab.fornecedor || null, empresa: cab.empresa || null, projeto: cab.projeto || null,
        centro_custo: cab.centro_custo || null, condicao_pagamento: cab.condicao_pagamento || null,
        data_emissao: cab.data_emissao || null, data_prevista_erp: cab.data_prevista_erp || null, observacoes_erp: cab.observacoes_erp,
        ...(tem('pedidos.atribuir') && cab.comprador ? { comprador: Number(cab.comprador) } : {}),
        itens: linhas.filter((l) => l.produto || l.descricao.trim() || l.quantidade_pedida).map((l) => ({
          ...(l.id ? { id: l.id } : {}), produto: l.produto, descricao: l.descricao, unidade: l.unidade,
          quantidade_pedida: l.quantidade_pedida || '0', valor_unitario: l.valor_unitario || '0',
        })),
      }
      return id ? enviar<Pedido>(`/pedidos/${id}/manual/`, corpo, 'PUT') : enviar<Pedido>('/pedidos/', corpo)
    },
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ['pedidos'] })
      qc.setQueryData(['pedido', p.id], p)
      navegar(`/pedidos/${p.id}`)
    },
    onError: (e: Error) => setErro(e.message),
  })

  const total = linhas.reduce((s, l) => s + (Number(l.quantidade_pedida) || 0) * (Number(l.valor_unitario) || 0), 0)
  const mudar = (i: number, novo: Partial<Linha>) => setLinhas(linhas.map((l, j) => (j === i ? { ...l, ...novo } : l)))
  const sel = (rotulo: string, chave: 'empresa' | 'projeto' | 'centro_custo' | 'condicao_pagamento', lista: Opcao[] | undefined, cadastro: string) => (
    <Campo rotulo={rotulo}>
      <select className={classeInput} value={cab[chave]} onChange={(e) => setCab({ ...cab, [chave]: e.target.value })}>
        <option value="">—</option>
        {lista?.map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
      </select>
      {lista && lista.length === 0 && <span className="mt-1 block text-xs text-slate-500">Nada cadastrado. <Link className="text-marca hover:underline" to="/cadastros">{cadastro}</Link></span>}
    </Campo>
  )

  return (
    <>
      <Link to={id ? `/pedidos/${id}` : '/pedidos'} className="text-sm text-marca hover:underline">← Voltar</Link>
      <div className="mt-2"><Titulo sub="O pedido começa aguardando aprovação. Depois de aprovado, você lança as notas fiscais conforme o material chega.">{id ? `Editar pedido ${cab.numero}` : 'Novo pedido de compra'}</Titulo></div>
      <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); setErro(''); salvar.mutate() }}>
        <Cartao titulo="Dados do pedido">
          <div className="grid gap-3 md:grid-cols-4">
            <div className="md:col-span-2">
              <Campo rotulo="Fornecedor *">
                <BuscaFornecedor key={cab.fornecedorNome} valor={cab.fornecedorNome} onEscolher={(f) => setCab({ ...cab, fornecedor: f.id, fornecedorNome: f.nome_fantasia || f.razao_social })} />
              </Campo>
            </div>
            <Campo rotulo="Número do pedido">
              <input className={classeInput} value={cab.numero} onChange={(e) => setCab({ ...cab, numero: e.target.value })} placeholder="Em branco = número automático" />
            </Campo>
            <Campo rotulo="Data do pedido">
              <input type="date" className={classeInput} value={cab.data_emissao} onChange={(e) => setCab({ ...cab, data_emissao: e.target.value })} />
            </Campo>
            {sel('Obra / projeto', 'projeto', obras.data, 'Cadastrar obra')}
            {sel('Empresa', 'empresa', empresas.data, 'Cadastrar empresa')}
            {sel('Centro de custo', 'centro_custo', centros.data, 'Cadastrar centro de custo')}
            {sel('Condição de pagamento', 'condicao_pagamento', condicoes.data, 'Cadastrar condição')}
            <Campo rotulo="Previsão de entrega">
              <input type="date" className={classeInput} value={cab.data_prevista_erp} onChange={(e) => setCab({ ...cab, data_prevista_erp: e.target.value })} />
            </Campo>
            {tem('pedidos.atribuir') && (
              <Campo rotulo="Comprador responsável">
                <select className={classeInput} value={cab.comprador} onChange={(e) => setCab({ ...cab, comprador: e.target.value })}>
                  <option value="">—</option>
                  {opcoes.data?.pessoas.map((u) => <option key={u.id} value={u.id}>{u.nome}</option>)}
                </select>
              </Campo>
            )}
            <div className="md:col-span-4">
              <Campo rotulo="Observação">
                <textarea rows={2} className={classeInput} value={cab.observacoes_erp} onChange={(e) => setCab({ ...cab, observacoes_erp: e.target.value })} />
              </Campo>
            </div>
          </div>
        </Cartao>

        <Cartao titulo="Itens" acoes={<span className="text-sm font-medium">Total: {moeda(String(total))}</span>}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-2">#</th>
                  <th className="py-2 pr-2">Produto (do catálogo) ou descrição livre</th>
                  <th className="py-2 pr-2">Un.</th>
                  <th className="py-2 pr-2">Quantidade</th>
                  <th className="py-2 pr-2">Valor unitário (R$)</th>
                  <th className="py-2 pr-2 text-right">Total</th>
                  <th />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 align-top">
                {linhas.map((l, i) => (
                  <tr key={i}>
                    <td className="py-2 pr-2 text-slate-500">{i + 1}</td>
                    <td className="min-w-72 py-2 pr-2">
                      {l.produto ? (
                        <div className="flex items-center gap-2">
                          <span className="flex-1">{l.produtoNome}</span>
                          <button type="button" className="text-xs text-marca hover:underline" onClick={() => mudar(i, { produto: null, produtoNome: '' })}>trocar</button>
                        </div>
                      ) : (
                        <BuscaProduto texto={l.descricao} onTexto={(t) => mudar(i, { descricao: t })}
                          onEscolher={(p) => mudar(i, { produto: p.id, produtoNome: p.descricao, descricao: '', unidade: l.unidade || p.unidade })} />
                      )}
                    </td>
                    <td className="py-2 pr-2"><input className={`${classeInput} w-16`} maxLength={10} value={l.unidade} onChange={(e) => mudar(i, { unidade: e.target.value.toUpperCase() })} /></td>
                    <td className="py-2 pr-2"><input type="number" min="0" step="any" className={`${classeInput} w-28`} value={l.quantidade_pedida} onChange={(e) => mudar(i, { quantidade_pedida: e.target.value })} /></td>
                    <td className="py-2 pr-2"><input type="number" min="0" step="any" className={`${classeInput} w-32`} value={l.valor_unitario} onChange={(e) => mudar(i, { valor_unitario: e.target.value })} /></td>
                    <td className="py-2 pr-2 text-right tabular-nums">{moeda(String((Number(l.quantidade_pedida) || 0) * (Number(l.valor_unitario) || 0)))}</td>
                    <td className="py-2">
                      {linhas.length > 1 && <button type="button" className="text-xs text-red-600 hover:underline" onClick={() => setLinhas(linhas.filter((_, j) => j !== i))}>remover</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Botao type="button" variante="secundario" className="mt-3" onClick={() => setLinhas([...linhas, linhaVazia()])}>+ Adicionar item</Botao>
        </Cartao>

        {erro && <p className="rounded bg-red-50 p-3 text-sm text-red-700">{erro}</p>}
        <div className="flex gap-2">
          <Botao type="submit" disabled={salvar.isPending || !cab.fornecedor}>{id ? 'Salvar alterações' : 'Criar pedido'}</Botao>
          {!cab.fornecedor && <span className="self-center text-sm text-slate-500">Escolha o fornecedor para continuar.</span>}
        </div>
      </form>
    </>
  )
}

function useBusca<T>(url: string, termo: string) {
  return useQuery({
    queryKey: ['busca', url, termo], enabled: termo.trim().length >= 2,
    queryFn: () => api<Paginado<T>>(`${url}?ativo=true&busca=${encodeURIComponent(termo.trim())}`),
  })
}

function ListaSugestoes({ aberto, children }: { aberto: boolean; children: ReactNode }) {
  if (!aberto) return null
  return <ul className="absolute z-20 mt-1 max-h-64 w-full overflow-y-auto rounded-md border border-slate-200 bg-white text-sm shadow-lg">{children}</ul>
}

function useFecharAoClicarFora(fechar: () => void) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const f = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) fechar() }
    document.addEventListener('mousedown', f)
    return () => document.removeEventListener('mousedown', f)
  }, [fechar])
  return ref
}

function BuscaFornecedor({ valor, onEscolher }: { valor: string; onEscolher: (f: Fornecedor) => void }) {
  const [termo, setTermo] = useState(valor)
  const [aberto, setAberto] = useState(false)
  const ref = useFecharAoClicarFora(() => setAberto(false))
  const r = useBusca<Fornecedor>('/fornecedores/', termo)
  return (
    <div className="relative" ref={ref}>
      <input className={classeInput} value={termo} placeholder="Digite o nome ou CNPJ"
        onChange={(e) => { setTermo(e.target.value); setAberto(true) }} onFocus={() => setAberto(true)} />
      <ListaSugestoes aberto={aberto && termo.trim().length >= 2 && termo !== valor}>
        {r.data?.results.map((f) => (
          <li key={f.id}><button type="button" className="block w-full px-3 py-2 text-left hover:bg-slate-50" onClick={() => { onEscolher(f); setAberto(false) }}>
            {f.nome_fantasia || f.razao_social} <span className="text-xs text-slate-500">{f.cnpj}</span>
          </button></li>
        ))}
        {r.data && r.data.results.length === 0 && (
          <li className="px-3 py-2 text-slate-500">Nenhum fornecedor encontrado. <Link className="text-marca hover:underline" to="/fornecedores">Cadastrar na Vendor List</Link></li>
        )}
      </ListaSugestoes>
    </div>
  )
}

function BuscaProduto({ texto, onTexto, onEscolher }: { texto: string; onTexto: (t: string) => void; onEscolher: (p: Produto) => void }) {
  const [aberto, setAberto] = useState(false)
  const ref = useFecharAoClicarFora(() => setAberto(false))
  const r = useBusca<Produto>('/produtos/', texto)
  return (
    <div className="relative" ref={ref}>
      <input className={classeInput} value={texto} placeholder="Digite para buscar no catálogo"
        onChange={(e) => { onTexto(e.target.value); setAberto(true) }} onFocus={() => setAberto(true)} />
      <ListaSugestoes aberto={aberto && texto.trim().length >= 2 && !!r.data?.results.length}>
        {r.data?.results.map((p) => (
          <li key={p.id}><button type="button" className="block w-full px-3 py-2 text-left hover:bg-slate-50" onClick={() => { onEscolher(p); setAberto(false) }}>
            {p.descricao} <span className="text-xs text-slate-500">{p.unidade}</span>
          </button></li>
        ))}
      </ListaSugestoes>
    </div>
  )
}
