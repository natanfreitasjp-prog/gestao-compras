import { useQuery } from '@tanstack/react-query'
import { api } from './api'

export interface Opcoes {
  pessoas: { id: number; nome: string; perfil: string }[]
  obras: { id: string; nome: string }[]
}

// Compradores/coordenadores ativos e obras ativas, para filtros e formulários.
export const useOpcoes = () =>
  useQuery({ queryKey: ['opcoes'], queryFn: () => api<Opcoes>('/opcoes/'), staleTime: 5 * 60_000 })
