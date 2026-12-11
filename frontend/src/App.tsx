import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './componentes/Layout'
import { MODULOS } from './modulos'
import EmConstrucao from './paginas/EmConstrucao'
import Inicio from './paginas/Inicio'
import Integracao from './paginas/Integracao'
import Dashboard from './paginas/Dashboard'
import Calendario from './paginas/Calendario'
import Captacao from './paginas/Captacao'
import ContratoDetalhe from './paginas/ContratoDetalhe'
import Contratos from './paginas/Contratos'
import Entregas from './paginas/Entregas'
import RequisicaoDetalhe from './paginas/RequisicaoDetalhe'
import Requisicoes from './paginas/Requisicoes'
import Desempenho from './paginas/Desempenho'
import DesempenhoComprador from './paginas/DesempenhoComprador'
import Relatorios from './paginas/Relatorios'
import FornecedorDetalhe from './paginas/FornecedorDetalhe'
import Fornecedores from './paginas/Fornecedores'
import Homologacao from './paginas/Homologacao'
import Login from './paginas/Login'
import MinhaFila from './paginas/MinhaFila'
import Regras from './paginas/Regras'
import Tarefas from './paginas/Tarefas'
import PedidoDetalhe from './paginas/PedidoDetalhe'
import Pedidos from './paginas/Pedidos'
import Produtos from './paginas/Produtos'
import Cadastros from './paginas/Cadastros'
import PedidoForm from './paginas/PedidoForm'
import Usuarios from './paginas/Usuarios'

export default function App() {
  const { usuario, carregando, tem } = useAuth()
  if (carregando) return <div className="p-8 text-sm text-slate-500">Carregando…</div>
  if (!usuario) return <Login />

  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={tem('dashboard.ver') ? <Dashboard /> : <Inicio />} />
        {tem('pedidos.ver') && <Route path="pedidos" element={<Pedidos />} />}
        {tem('pedidos.criar') && <Route path="pedidos/novo" element={<PedidoForm />} />}
        {tem('pedidos.ver') && <Route path="pedidos/:id" element={<PedidoDetalhe />} />}
        {tem('pedidos.editar') && <Route path="pedidos/:id/editar" element={<PedidoForm />} />}
        {tem('cadastros.ver') && <Route path="cadastros" element={<Cadastros />} />}
        {tem('pedidos.ver') && <Route path="produtos" element={<Produtos />} />}
        {tem('followup.ver') && <Route path="followup" element={<MinhaFila />} />}
        {tem('followup.configurar') && <Route path="followup/regras" element={<Regras />} />}
        {tem('tarefas.ver') && <Route path="tarefas" element={<Tarefas />} />}
        {tem('indicadores.ver') && <Route path="indicadores" element={<Desempenho />} />}
        {tem('indicadores.ver') && <Route path="indicadores/:id" element={<DesempenhoComprador />} />}
        {tem('relatorios.ver') && <Route path="relatorios" element={<Relatorios />} />}
        {tem('fornecedores.ver') && <Route path="fornecedores" element={<Fornecedores />} />}
        {tem('fornecedores.ver') && <Route path="fornecedores/:id" element={<FornecedorDetalhe />} />}
        {tem('fornecedores.ver') && <Route path="homologacao" element={<Homologacao />} />}
        {tem('captacao.ver') && <Route path="captacao" element={<Captacao />} />}
        {tem('requisicoes.ver') && <Route path="requisicoes" element={<Requisicoes />} />}
        {tem('requisicoes.ver') && <Route path="requisicoes/:id" element={<RequisicaoDetalhe />} />}
        {tem('contratos.ver') && <Route path="contratos" element={<Contratos />} />}
        {tem('contratos.ver') && <Route path="contratos/:id" element={<ContratoDetalhe />} />}
        {tem('entregas.ver') && <Route path="entregas" element={<Entregas />} />}
        {tem('dashboard.ver') && <Route path="calendario" element={<Calendario />} />}
        {tem('sankhya.ver') && <Route path="integracao" element={<Integracao />} />}
        {tem('admin.ver') && <Route path="admin/usuarios" element={<Usuarios />} />}
        {MODULOS.filter((m) => !m.pronto && m.caminho !== '/' && tem(m.permissao)).map((m) => (
          <Route key={m.chave} path={m.caminho.slice(1)} element={<EmConstrucao modulo={m} />} />
        ))}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}
