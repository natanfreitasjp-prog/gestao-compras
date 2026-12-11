import { useEffect } from 'react'
import { useAuth } from '../auth'

// Faixa fixa no topo quando esta é a base de TESTES (dados fictícios, separados dos reais).
export default function FaixaTeste() {
  const { config } = useAuth()
  const teste = !!config?.ambienteTeste
  useEffect(() => {
    document.title = teste ? 'TESTE · Gestão de Compras' : 'Gestão de Compras'
  }, [teste])
  if (!teste) return null
  return (
    <div role="status" className="sticky top-0 z-50 bg-red-600 px-4 py-1.5 text-center text-sm font-semibold text-white">
      AMBIENTE DE TESTES · dados fictícios, separados da base real. Nada daqui vale para decisões.
    </div>
  )
}
