import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './componentes/Layout'
import { MODULOS } from './modulos'
import EmConstrucao from './paginas/EmConstrucao'
import Inicio from './paginas/Inicio'
import Integracao from './paginas/Integracao'
import Dashboard from './paginas/Dashboard'
import Desempenho from './paginas/Desempenho'
import Login from './paginas/Login'
import MinhaFila from './paginas/MinhaFila'
import Regras from './paginas/Regras'
import Tarefas from './paginas/Tarefas'
import PedidoDetalhe from './paginas/PedidoDetalhe'
import Pedidos from './paginas/Pedidos'
import Produtos from './paginas/Produtos'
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
        {tem('pedidos.ver') && <Route path="pedidos/:id" element={<PedidoDetalhe />} />}
        {tem('pedidos.ver') && <Route path="produtos" element={<Produtos />} />}
        {tem('followup.ver') && <Route path="followup" element={<MinhaFila />} />}
        {tem('followup.configurar') && <Route path="followup/regras" element={<Regras />} />}
        {tem('tarefas.ver') && <Route path="tarefas" element={<Tarefas />} />}
        {tem('indicadores.ver') && <Route path="indicadores" element={<Desempenho />} />}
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
