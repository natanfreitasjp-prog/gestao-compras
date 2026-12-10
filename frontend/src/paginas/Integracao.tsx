import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, enviar } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, classeInput, dataHora, Selo, Titulo } from '../componentes/ui'
import type { ExecucaoSync, Top } from '../tipos'
import Monitoramento from '../componentes/Monitoramento'
import { useState } from 'react'

interface Status {
  ambiente: string
  configurado: boolean
  execucoes: ExecucaoSync[]
}

const COR = { SUCESSO: 'verde', SUCESSO_COM_ERROS: 'laranja', FALHA: 'vermelho', EM_ANDAMENTO: 'azul' } as const
const ROTINAS: Record<string, string> = {
  conexao: 'Teste de conexão', empresas: 'Empresas', projetos: 'Projetos e obras', centros_custo: 'Centros de custo',
  condicoes_pagamento: 'Condições de pagamento', fornecedores: 'Fornecedores', produtos: 'Produtos', pedidos: 'Pedidos',
  notas_entrada: 'Notas de entrada', requisicoes: 'Requisições', financeiro: 'Financeiro', pedido_unico: 'Um pedido',
  conciliacao: 'Conciliação',
}
const ROTULO = { SUCESSO: 'Sucesso', SUCESSO_COM_ERROS: 'Com erros', FALHA: 'Falha', EM_ANDAMENTO: 'Em andamento' } as const

export default function Integracao() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const status = useQuery({ queryKey: ['sankhya-status'], queryFn: () => api<Status>('/sankhya/status/'), refetchInterval: 30000 })
  const testar = useMutation({
    mutationFn: () => enviar<ExecucaoSync>('/sankhya/testar-conexao/', {}),
    onSettled: () => qc.invalidateQueries({ queryKey: ['sankhya-status'] }),
  })
  const sincronizar = useMutation({
    mutationFn: (entidades: string[] | null) => enviar('/sankhya/sincronizar/', entidades ? { entidades } : {}),
    onSettled: () => setTimeout(() => qc.invalidateQueries({ queryKey: ['sankhya-status'] }), 1500),
  })
  const s = status.data
  const ultima = s?.execucoes.find((e) => e.entidade === 'conexao')

  return (
    <>
      <Titulo sub="Leitura de dados do ERP pela API oficial (Gateway com OAuth 2.0). Nada é gravado no Sankhya.">
        Integração Sankhya
      </Titulo>
      <div className="grid gap-4 md:grid-cols-3">
        <Cartao titulo="Ambiente">
          <p className="text-2xl font-semibold capitalize">{s?.ambiente ?? '—'}</p>
          <p className="mt-1 text-sm">
            {s?.configurado ? <Selo cor="verde">Credenciais configuradas</Selo> : <Selo cor="laranja">Credenciais pendentes</Selo>}
          </p>
        </Cartao>
        <Cartao titulo="Última verificação de conexão">
          {ultima ? (
            <>
              <Selo cor={COR[ultima.situacao]}>{ROTULO[ultima.situacao]}</Selo>
              <p className="mt-2 text-sm text-slate-600">{ultima.mensagem}</p>
              <p className="mt-1 text-xs text-slate-400">{dataHora(ultima.iniciado_em)}</p>
            </>
          ) : (
            <p className="text-sm text-slate-500">Nenhuma verificação ainda.</p>
          )}
        </Cartao>
        <Cartao titulo="Ações">
          {tem('sankhya.sincronizar') ? (
            <Botao onClick={() => testar.mutate()} disabled={testar.isPending}>
              {testar.isPending ? 'Testando…' : 'Testar conexão agora'}
            </Botao>
          ) : (
            <p className="text-sm text-slate-500">Somente o coordenador dispara sincronizações.</p>
          )}
          {tem('sankhya.sincronizar') && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Botao variante="secundario" disabled={sincronizar.isPending} onClick={() => sincronizar.mutate(['pedidos', 'notas_entrada', 'requisicoes'])}>Sincronizar pedidos, notas e requisições</Botao>
              <Botao variante="secundario" disabled={sincronizar.isPending} onClick={() => sincronizar.mutate(null)}>Sincronizar tudo</Botao>
            </div>
          )}
          {sincronizar.isSuccess && <p className="mt-2 text-xs text-green-700">Sincronização iniciada. O histórico abaixo se atualiza sozinho.</p>}
          <p className="mt-3 text-xs text-slate-500">Automático: cadastros a cada hora; pedidos, notas de entrada e requisições a cada 15 min e financeiro a cada hora (6h às 21h, seg a sáb); conciliação toda noite às 2h30.</p>
        </Cartao>
      </div>

      <div className="mt-4">
        <Monitoramento />
      </div>

      <div className="mt-4">
        <Tops />
      </div>

      <div className="mt-4">
        <Cartao titulo="Histórico de execuções">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-xs uppercase text-slate-500">
                <tr>
                  <th className="py-2 pr-4">Início</th>
                  <th className="py-2 pr-4">Rotina</th>
                  <th className="py-2 pr-4">Gatilho</th>
                  <th className="py-2 pr-4">Situação</th>
                  <th className="py-2 pr-4">Lidos / novos / alterados / erros</th>
                  <th className="py-2 pr-4">Mensagem</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {s?.execucoes.map((e) => (
                  <tr key={e.id}>
                    <td className="py-2 pr-4 whitespace-nowrap">{dataHora(e.iniciado_em)}</td>
                    <td className="py-2 pr-4">{ROTINAS[e.entidade] ?? e.entidade}</td>
                    <td className="py-2 pr-4">{e.gatilho === 'MANUAL' ? `Manual (${e.disparado_por_nome ?? '—'})` : 'Agendado'}</td>
                    <td className="py-2 pr-4"><Selo cor={COR[e.situacao]}>{ROTULO[e.situacao]}</Selo></td>
                    <td className="py-2 pr-4">{e.lidos} / {e.novos} / {e.alterados} / {e.erros}</td>
                    <td className="py-2 pr-4 text-slate-600">{e.mensagem}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Cartao>
      </div>
    </>
  )
}

function Tops() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const tops = useQuery({ queryKey: ['tops'], queryFn: () => api<Top[]>('/tops/') })
  const [novo, setNovo] = useState({ codigo: '', descricao: '', tipo: 'PEDIDO_COMPRA', fluxo: '' })
  const [erro, setErro] = useState('')
  const alternar = useMutation({
    mutationFn: (t: Top) => enviar(`/tops/${t.id}/`, { ativo: !t.ativo }, 'PATCH'),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tops'] }),
  })
  const criar = useMutation({
    mutationFn: () => enviar('/tops/', { ...novo, codigo: Number(novo.codigo) }),
    onSuccess: () => { setNovo({ codigo: '', descricao: '', tipo: 'PEDIDO_COMPRA', fluxo: '' }); setErro(''); qc.invalidateQueries({ queryKey: ['tops'] }) },
    onError: (e: Error) => setErro(e.message),
  })
  const pode = tem('sankhya.configurar')
  const TIPOS: Record<string, string> = {
    PEDIDO_COMPRA: 'Pedido de compra', NOTA_ENTRADA: 'Nota de entrada', REQUISICAO: 'Requisição',
    PEDIDO_REMESSA: 'Pedido de remessa', RESERVA: 'Reserva', REMESSA: 'Remessa', RETORNO: 'Retorno',
  }
  const FLUXOS: Record<string, string> = {
    '': '—', CONSUMO_INTERNO: 'Consumo interno', SEGURANCA_FERRAMENTAS: 'EPI e ferramentas', ATIVOS: 'Ativos',
    OBRAS: 'Obras', PRODUCAO: 'Produção', VARIOS: 'Mais de um fluxo (decide pelo grupo do produto)',
  }
  return (
    <Cartao titulo="TOPs do Sankhya">
      <p className="mb-3 text-sm text-slate-600">Só as TOPs ativas do tipo <strong>Pedido de compra</strong> são importadas e acompanhadas. As de nota de entrada serão usadas na conferência da Fase 2.</p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs uppercase text-slate-500">
            <tr><th className="py-1 pr-3">TOP</th><th className="py-1 pr-3">Descrição</th><th className="py-1 pr-3">Tipo</th><th className="py-1 pr-3">Fluxo</th><th className="py-1">Ativa</th></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {tops.data?.map((t) => (
              <tr key={t.id} className={t.tipo === 'PEDIDO_COMPRA' ? 'bg-blue-50/40' : ''}>
                <td className="py-1.5 pr-3 font-medium tabular-nums">{t.codigo}</td>
                <td className="py-1.5 pr-3">{t.descricao}</td>
                <td className="py-1.5 pr-3">{t.tipo_nome}</td>
                <td className="py-1.5 pr-3">{t.fluxo_nome}</td>
                <td className="py-1.5"><input type="checkbox" checked={t.ativo} disabled={!pode} onChange={() => alternar.mutate(t)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pode && (
        <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); criar.mutate() }}>
          <input className={`${classeInput} w-24`} placeholder="Código" required value={novo.codigo} onChange={(e) => setNovo({ ...novo, codigo: e.target.value })} />
          <input className={`${classeInput} w-64`} placeholder="Descrição" required value={novo.descricao} onChange={(e) => setNovo({ ...novo, descricao: e.target.value })} />
          <select className={`${classeInput} w-auto`} value={novo.tipo} onChange={(e) => setNovo({ ...novo, tipo: e.target.value })}>
            {Object.entries(TIPOS).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
          </select>
          <select className={`${classeInput} w-auto`} value={novo.fluxo} onChange={(e) => setNovo({ ...novo, fluxo: e.target.value })}>
            {Object.entries(FLUXOS).map(([v, r]) => <option key={v} value={v}>{r}</option>)}
          </select>
          <Botao type="submit" variante="secundario">Adicionar TOP</Botao>
          {erro && <span className="text-sm text-red-700">{erro}</span>}
        </form>
      )}
    </Cartao>
  )
}
