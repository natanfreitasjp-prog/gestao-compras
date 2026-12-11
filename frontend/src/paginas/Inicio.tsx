import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { Cartao, Titulo } from '../componentes/ui'

export default function Inicio() {
  const { usuario, tem, sankhyaAtivo } = useAuth()
  return (
    <>
      <Titulo sub="Os indicadores de pedidos aparecem aqui a partir da Fase 1, com os dados importados do Sankhya.">
        Olá, {usuario?.nome?.split(' ')[0] || usuario?.email}
      </Titulo>
      <div className="grid gap-4 md:grid-cols-2">
        <Cartao titulo="Fase 0 concluída">
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-600">
            <li>Login com a conta Google da empresa</li>
            <li>Perfis Coordenador, Comprador e Consulta com permissões por módulo</li>
            <li>Histórico imutável de todas as alterações</li>
            <li>Conexão com o Sankhya (somente leitura)</li>
          </ul>
        </Cartao>
        <Cartao titulo="Próximos passos">
          <ul className="space-y-2 text-sm">
            {tem('sankhya.ver') && sankhyaAtivo && (
              <li>
                <Link className="text-marca hover:underline" to="/integracao">Testar a conexão com o Sankhya</Link>
              </li>
            )}
            {tem('admin.ver') && (
              <li>
                <Link className="text-marca hover:underline" to="/admin/usuarios">Cadastrar os compradores</Link>
              </li>
            )}
          </ul>
        </Cartao>
      </div>
    </>
  )
}
