import { Cartao, Titulo } from '../componentes/ui'
import type { Modulo } from '../modulos'

export default function EmConstrucao({ modulo }: { modulo: Modulo }) {
  return (
    <>
      <Titulo>{modulo.titulo}</Titulo>
      <Cartao>
        <p className="text-sm text-slate-600">
          Este módulo entra na <strong>Fase {modulo.fase}</strong> do planejamento. A estrutura de acesso e
          permissões já está pronta; as telas e regras serão construídas nessa fase.
        </p>
      </Cartao>
    </>
  )
}
