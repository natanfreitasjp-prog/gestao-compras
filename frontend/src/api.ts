// Cliente HTTP da API. Usa a sessão (cookie) e o token CSRF do Django.

export class ErroApi extends Error {
  status: number
  dados: unknown
  constructor(status: number, mensagem: string, dados: unknown) {
    super(mensagem)
    this.status = status
    this.dados = dados
  }
}

function cookie(nome: string): string {
  const m = document.cookie.match(new RegExp('(^|;\\s*)' + nome + '=([^;]*)'))
  return m ? decodeURIComponent(m[2]) : ''
}

function mensagemDeErro(dados: unknown, status: number): string {
  if (dados && typeof dados === 'object') {
    const d = dados as Record<string, unknown>
    if (typeof d.detail === 'string') return d.detail
    const primeiro = Object.entries(d)[0]
    if (primeiro) {
      const [campo, v] = primeiro
      return `${campo}: ${Array.isArray(v) ? v.join(' ') : String(v)}`
    }
  }
  return `Erro ${status}`
}

export async function api<T = unknown>(caminho: string, opcoes: RequestInit = {}): Promise<T> {
  const metodo = (opcoes.method ?? 'GET').toUpperCase()
  const headers = new Headers(opcoes.headers)
  headers.set('Accept', 'application/json')
  if (opcoes.body && !(opcoes.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  if (metodo !== 'GET') headers.set('X-CSRFToken', cookie('csrftoken'))
  const r = await fetch(`/api${caminho}`, { ...opcoes, headers, credentials: 'include' })
  if (r.status === 204) return undefined as T
  const dados = r.headers.get('content-type')?.includes('json') ? await r.json() : null
  if (!r.ok) throw new ErroApi(r.status, mensagemDeErro(dados, r.status), dados)
  return dados as T
}

export const enviar = <T = unknown>(caminho: string, corpo: unknown, method = 'POST') =>
  api<T>(caminho, { method, body: JSON.stringify(corpo) })

export interface Paginado<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}
