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
