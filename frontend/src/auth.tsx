import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useContext, type ReactNode } from 'react'
import { api, enviar, ErroApi } from './api'
import type { Eu } from './tipos'

interface ConfigLogin {
  csrfToken: string
  googleClientId: string
  loginDesenvolvimento: boolean
  sankhyaAtivo?: boolean
  ambienteTeste?: boolean
}

interface Auth {
  usuario: Eu | null
  carregando: boolean
  config: ConfigLogin | undefined
  tem: (permissao: string) => boolean
  sankhyaAtivo: boolean
  entrarComGoogle: (credential: string) => Promise<void>
  entrarDesenvolvimento: (email: string) => Promise<void>
  sair: () => Promise<void>
}

const Contexto = createContext<Auth | null>(null)

export function ProvedorAuth({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const config = useQuery({ queryKey: ['config-login'], queryFn: () => api<ConfigLogin>('/auth/csrf/') })
  const eu = useQuery({
    queryKey: ['eu'],
    enabled: config.isSuccess,
    retry: false,
    queryFn: async () => {
      try {
        return await api<Eu>('/auth/eu/')
      } catch (e) {
        if (e instanceof ErroApi && (e.status === 401 || e.status === 403)) return null
        throw e
      }
    },
  })

  const aposLogin = async (u: Eu) => {
    await qc.invalidateQueries({ queryKey: ['config-login'] }) // novo cookie CSRF após login
    qc.setQueryData(['eu'], u)
  }

  const valor: Auth = {
    usuario: eu.data ?? null,
    carregando: config.isLoading || eu.isLoading,
    config: config.data,
    tem: (p) => !!eu.data?.permissoes.includes(p),
    sankhyaAtivo: !!config.data?.sankhyaAtivo,
    entrarComGoogle: async (credential) => aposLogin(await enviar<Eu>('/auth/google/', { credential })),
    entrarDesenvolvimento: async (email) => aposLogin(await enviar<Eu>('/auth/dev-login/', { email })),
    sair: async () => {
      await enviar('/auth/sair/', {})
      qc.clear()
      window.location.href = '/'
    },
  }
  return <Contexto.Provider value={valor}>{children}</Contexto.Provider>
}

export function useAuth() {
  const c = useContext(Contexto)
  if (!c) throw new Error('useAuth fora do ProvedorAuth')
  return c
}
