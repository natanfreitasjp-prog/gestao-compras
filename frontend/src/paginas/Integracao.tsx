import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, enviar } from '../api'
import { useAuth } from '../auth'
import { Botao, Cartao, dataHora, Selo, Titulo } from '../componentes/ui'
import type { ExecucaoSync } from '../tipos'

interface Status {
  ambiente: string
  configurado: boolean
  execucoes: ExecucaoSync[]
}

const COR = { SUCESSO: 'verde', SUCESSO_COM_ERROS: 'laranja', FALHA: 'vermelho', EM_ANDAMENTO: 'azul' } as const
const ROTULO = { SUCESSO: 'Sucesso', SUCESSO_COM_ERROS: 'Com erros', FALHA: 'Falha', EM_ANDAMENTO: 'Em andamento' } as const

export default function Integracao() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const status = useQuery({ queryKey: ['sankhya-status'], queryFn: () => api<Status>('/sankhya/status/'), refetchInterval: 30000 })
  const testar = useMutation({
    mutationFn: () => enviar<ExecucaoSync>('/sankhya/testar-conexao/', {}),
    onSettled: () => qc.invalidateQueries({ queryKey: ['sankhya-status'] }),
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
          <p className="mt-3 text-xs text-slate-500">Importação de pedidos, itens e produtos: Fase 1.</p>
        </Cartao>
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
                    <td className="py-2 pr-4">{e.entidade}</td>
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
