import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../auth'
import { Botao, classeInput } from '../componentes/ui'

declare global {
  interface Window {
    google?: {
      accounts: {
        id: {
          initialize: (o: { client_id: string; callback: (r: { credential: string }) => void; hd?: string }) => void
          renderButton: (el: HTMLElement, o: Record<string, unknown>) => void
        }
      }
    }
  }
}

export default function Login() {
  const { config, entrarComGoogle, entrarDesenvolvimento } = useAuth()
  const [erro, setErro] = useState('')
  const [email, setEmail] = useState('')
  const botao = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!config?.googleClientId) return
    let tentativas = 0
    const iniciar = () => {
      if (!window.google || !botao.current) {
        if (tentativas++ < 50) setTimeout(iniciar, 100)
        return
      }
      window.google.accounts.id.initialize({
        client_id: config.googleClientId,
        callback: (r) => entrarComGoogle(r.credential).catch((e) => setErro(e.message)),
      })
      window.google.accounts.id.renderButton(botao.current, { theme: 'outline', size: 'large', text: 'signin_with', locale: 'pt-BR' })
    }
    iniciar()
  }, [config?.googleClientId, entrarComGoogle])

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-sm rounded-xl border border-slate-200 bg-white p-8 shadow-sm">
        <h1 className="text-lg font-semibold text-slate-900">Gestão de Compras e Suprimentos</h1>
        <p className="mt-1 text-sm text-slate-500">Entre com a sua conta Google da empresa.</p>

        <div className="mt-6 flex justify-center">
          {config?.googleClientId ? (
            <div ref={botao} />
          ) : (
            <p className="text-sm text-orange-700">Login Google ainda não configurado (GOOGLE_CLIENT_ID).</p>
          )}
        </div>

        {config?.loginDesenvolvimento && (
          <form
            className="mt-6 space-y-2 border-t border-dashed border-slate-200 pt-4"
            onSubmit={(e) => {
              e.preventDefault()
              setErro('')
              entrarDesenvolvimento(email).catch((er) => setErro(er.message))
            }}
          >
            <p className="text-xs font-medium uppercase tracking-wide text-orange-600">Somente desenvolvimento local</p>
            <input className={classeInput} type="email" placeholder="e-mail cadastrado" value={email} onChange={(e) => setEmail(e.target.value)} />
            <Botao variante="secundario" className="w-full justify-center" type="submit">
              Entrar sem Google
            </Botao>
          </form>
        )}

        {erro && <p className="mt-4 rounded-md bg-red-50 p-3 text-sm text-red-700">{erro}</p>}
      </div>
    </div>
  )
}
