import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { MODULOS } from '../modulos'
import Sino from './Sino'

export default function Layout() {
  const { usuario, tem, sair, sankhyaAtivo } = useAuth()
  const [aberto, setAberto] = useState(false)
  const navegar = useNavigate()
  // Com a integração desligada (modo manual), a tela do Sankhya sai do menu.
  const visiveis = MODULOS.filter((m) => tem(m.permissao) && (m.chave !== 'sankhya' || sankhyaAtivo))

  return (
    <div className="min-h-screen md:flex">
      <aside
        className={`fixed inset-y-0 left-0 z-30 w-64 transform border-r border-slate-200 bg-white transition md:static md:translate-x-0 ${
          aberto ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-14 items-center border-b border-slate-100 px-4">
          <span className="font-semibold text-marca">Gestão de Compras</span>
        </div>
        <nav className="space-y-0.5 overflow-y-auto p-2" aria-label="Módulos">
          {visiveis.map((m) => (
            <NavLink
              key={m.chave}
              to={m.caminho}
              end={m.caminho === '/'}
              onClick={() => setAberto(false)}
              className={({ isActive }) =>
                `flex items-center justify-between rounded-md px-3 py-2 text-sm ${
                  isActive ? 'bg-blue-50 font-medium text-marca' : 'text-slate-600 hover:bg-slate-50'
                }`
              }
            >
              <span>{m.titulo}</span>
              {!m.pronto && <span className="text-[10px] text-slate-400">Fase {m.fase}</span>}
            </NavLink>
          ))}
        </nav>
      </aside>
      {aberto && <div className="fixed inset-0 z-20 bg-black/20 md:hidden" onClick={() => setAberto(false)} />}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-3 border-b border-slate-200 bg-white px-4">
          <button className="rounded p-1 text-slate-600 md:hidden" onClick={() => setAberto(true)} aria-label="Abrir menu">
            ☰
          </button>
          <input
            type="search"
            placeholder="Pesquisar pedido, fornecedor, CNPJ ou produto (Enter)"
            onKeyDown={(e) => {
              if (e.key === 'Enter') navegar(`/pedidos?busca=${encodeURIComponent((e.target as HTMLInputElement).value)}`)
            }}
            className="hidden w-96 rounded-md border border-slate-200 bg-slate-50 px-3 py-1.5 text-sm focus:bg-white md:block"
          />
          <div className="ml-auto flex items-center gap-3 text-sm">
            <Sino />
            <div className="text-right leading-tight">
              <div className="font-medium">{usuario?.nome || usuario?.email}</div>
              <div className="text-xs text-slate-500">{usuario?.perfil_nome}</div>
            </div>
            {usuario?.foto_url && <img src={usuario.foto_url} alt="" className="h-8 w-8 rounded-full" />}
            <button onClick={sair} className="text-slate-500 hover:text-slate-800">
              Sair
            </button>
          </div>
        </header>
        <main className="flex-1 p-4 md:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
