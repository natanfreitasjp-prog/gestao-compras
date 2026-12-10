import type { ButtonHTMLAttributes, ReactNode } from 'react'

export function Botao({
  variante = 'primario',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variante?: 'primario' | 'secundario' }) {
  const estilos =
    variante === 'primario'
      ? 'bg-marca text-white hover:bg-blue-800 disabled:bg-blue-300'
      : 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:text-slate-400'
  return (
    <button
      className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 text-sm font-medium transition ${estilos} ${className}`}
      {...props}
    />
  )
}

export function Cartao({ titulo, acoes, children }: { titulo?: string; acoes?: ReactNode; children: ReactNode }) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white shadow-sm">
      {titulo && (
        <header className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
          <h2 className="text-sm font-semibold text-slate-800">{titulo}</h2>
          {acoes}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  )
}

const CORES: Record<string, string> = {
  vermelho: 'bg-red-50 text-red-700 ring-red-200',
  laranja: 'bg-orange-50 text-orange-700 ring-orange-200',
  amarelo: 'bg-yellow-50 text-yellow-800 ring-yellow-200',
  verde: 'bg-green-50 text-green-700 ring-green-200',
  azul: 'bg-blue-50 text-blue-700 ring-blue-200',
  cinza: 'bg-slate-100 text-slate-600 ring-slate-200',
}

export function Selo({ cor = 'cinza', children }: { cor?: keyof typeof CORES; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${CORES[cor]}`}>
      {children}
    </span>
  )
}

export function Titulo({ children, sub }: { children: ReactNode; sub?: ReactNode }) {
  return (
    <div className="mb-5">
      <h1 className="text-xl font-semibold text-slate-900">{children}</h1>
      {sub && <p className="mt-1 text-sm text-slate-500">{sub}</p>}
    </div>
  )
}

export function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700">{rotulo}</span>
      {children}
    </label>
  )
}

export const classeInput =
  'w-full rounded-md border border-slate-300 px-3 py-1.5 text-sm focus:border-marca focus:outline-none focus:ring-1 focus:ring-marca'

export function dataHora(iso: string | null | undefined) {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

// Mesmo estilo do campo, sem largura fixa (para usar com w-40, flex-1 etc.).
export const classeInputLivre = classeInput.replace('w-full ', '')
