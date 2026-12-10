import { Selo } from './componentes/ui'

export const APROVACAO: Record<string, [string, 'amarelo' | 'verde' | 'vermelho' | 'cinza']> = {
  AGUARDANDO: ['Aguardando aprovação', 'amarelo'],
  APROVADO: ['Aprovado', 'verde'],
  REPROVADO: ['Reprovado', 'vermelho'],
  CANCELADO: ['Cancelado', 'cinza'],
}
export const ENTREGA: Record<string, [string, 'cinza' | 'laranja' | 'verde']> = {
  NAO_ENTREGUE: ['Não entregue', 'cinza'],
  PARCIAL: ['Parcial', 'laranja'],
  ENTREGUE: ['Entregue', 'verde'],
  CANCELADO: ['Cancelado', 'cinza'],
}
export const NF: Record<string, [string, 'cinza' | 'verde']> = {
  NAO_LANCADA: ['NF não lançada', 'cinza'],
  LANCADA: ['NF lançada', 'verde'],
}

export const CRITICIDADE: Record<string, [string, 'vermelho' | 'laranja' | 'amarelo' | 'cinza']> = {
  CRITICA: ['Crítica', 'vermelho'],
  ALTA: ['Alta', 'laranja'],
  MEDIA: ['Média', 'amarelo'],
  BAIXA: ['Baixa', 'cinza'],
}

export const COR_AVISO: Record<string, 'vermelho' | 'laranja' | 'amarelo' | 'azul'> = {
  VERMELHO: 'vermelho', LARANJA: 'laranja', AMARELO: 'amarelo', AZUL: 'azul',
}

export const STATUS_TAREFA: Record<string, [string, 'cinza' | 'azul' | 'amarelo' | 'laranja' | 'verde']> = {
  NAO_INICIADA: ['Não iniciada', 'cinza'],
  EM_ANDAMENTO: ['Em andamento', 'azul'],
  AGUARDANDO_TERCEIROS: ['Aguardando terceiros', 'amarelo'],
  AGUARDANDO_APROVACAO: ['Aguardando aprovação', 'laranja'],
  CONCLUIDA: ['Concluída', 'verde'],
  CANCELADA: ['Cancelada', 'cinza'],
}

export const PRIORIDADE: Record<string, [string, 'vermelho' | 'laranja' | 'azul' | 'cinza']> = {
  URGENTE: ['Urgente', 'vermelho'],
  ALTA: ['Alta', 'laranja'],
  NORMAL: ['Normal', 'azul'],
  BAIXA: ['Baixa', 'cinza'],
}

export const SITUACAO_FORNECEDOR: Record<string, [string, 'cinza' | 'azul' | 'verde' | 'amarelo' | 'vermelho']> = {
  EM_CADASTRO: ['Em cadastro', 'cinza'],
  EM_ANALISE: ['Em análise', 'azul'],
  HOMOLOGADO: ['Homologado', 'verde'],
  HOMOLOGADO_RESTRICAO: ['Homologado com restrição', 'amarelo'],
  REPROVADO: ['Reprovado', 'vermelho'],
  BLOQUEADO: ['Bloqueado', 'vermelho'],
}

export const SITUACAO_DOCUMENTO: Record<string, [string, 'cinza' | 'azul' | 'verde' | 'amarelo' | 'vermelho']> = {
  PENDENTE: ['Pendente', 'cinza'],
  RECEBIDO: ['Aguardando análise', 'azul'],
  APROVADO: ['Aprovado', 'verde'],
  VENCENDO: ['Vencendo', 'amarelo'],
  VENCIDO: ['Vencido', 'vermelho'],
  REPROVADO: ['Reprovado', 'vermelho'],
}

export function SeloCriticidade({ valor }: { valor: string }) {
  if (!valor) return <span className="text-slate-400">—</span>
  return <SeloStatus mapa={CRITICIDADE} valor={valor} />
}

export function SeloStatus({ mapa, valor }: { mapa: Record<string, [string, string]>; valor: string }) {
  const [rotulo, cor] = mapa[valor] ?? [valor, 'cinza']
  return <Selo cor={cor as never}>{rotulo}</Selo>
}

export function SeloPrazo({ atrasado, dias, previsao }: { atrasado: boolean; dias: number; previsao: string | null }) {
  if (atrasado) return <Selo cor="vermelho">Atrasado há {dias} {dias === 1 ? 'dia' : 'dias'}</Selo>
  if (!previsao) return <span className="text-slate-400">—</span>
  const faltam = Math.round((new Date(previsao + 'T00:00:00').getTime() - new Date().setHours(0, 0, 0, 0)) / 86400000)
  if (faltam <= 3 && faltam >= 0) return <Selo cor="amarelo">Vence em {faltam === 0 ? 'hoje' : `${faltam}d`}</Selo>
  return <span className="text-slate-600">{data(previsao)}</span>
}

export const data = (iso: string | null | undefined) =>
  iso ? new Date(iso.length === 10 ? iso + 'T00:00:00' : iso).toLocaleDateString('pt-BR') : '—'

export const moeda = (v: string | number | null | undefined) =>
  Number(v ?? 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

export const numero = (v: string | number) => Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 4 })

export const SITUACAO_REQUISICAO: Record<string, [string, 'amarelo' | 'azul' | 'laranja' | 'verde' | 'vermelho' | 'cinza']> = {
  AGUARDANDO_APROVACAO: ['Aguardando aprovação', 'amarelo'],
  APROVADA: ['Aprovada, aguardando compra', 'laranja'],
  EM_COMPRA: ['Em compra (parcial)', 'azul'],
  COMPRADA: ['Comprada, aguardando entrega', 'azul'],
  ENTREGUE: ['Entregue', 'verde'],
  REPROVADA: ['Reprovada', 'vermelho'],
  CANCELADA: ['Cancelada', 'cinza'],
}

export const STATUS_CONTRATO: Record<string, [string, 'verde' | 'cinza' | 'vermelho']> = {
  ATIVO: ['Ativo', 'verde'],
  ENCERRADO: ['Encerrado', 'cinza'],
  CANCELADO: ['Cancelado', 'vermelho'],
}

export const TIPO_CONTRATO: Record<string, string> = {
  LOCACAO: 'Locação de equipamento', SERVICO: 'Prestação de serviço', FORNECIMENTO: 'Fornecimento contínuo', OUTRO: 'Outro',
}

export const PERIODICIDADE: Record<string, string> = { DIA: 'por dia', SEMANA: 'por semana', MES: 'por mês' }
