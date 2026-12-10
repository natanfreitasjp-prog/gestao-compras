import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, enviar, type Paginado } from '../api'
import { useAuth } from '../auth'
import { Botao, Campo, Cartao, classeInput, dataHora, Selo, Titulo } from '../componentes/ui'
import type { Perfil, Usuario } from '../tipos'

type Form = Pick<Usuario, 'email' | 'first_name' | 'last_name' | 'codigo_sankhya' | 'is_active'> & { perfil: number | '' ; id?: number }
const VAZIO: Form = { email: '', first_name: '', last_name: '', codigo_sankhya: '', is_active: true, perfil: '' }

export default function Usuarios() {
  const { tem } = useAuth()
  const qc = useQueryClient()
  const [busca, setBusca] = useState('')
  const [form, setForm] = useState<Form | null>(null)
  const [erro, setErro] = useState('')

  const usuarios = useQuery({
    queryKey: ['usuarios', busca],
    queryFn: () => api<Paginado<Usuario>>(`/usuarios/?busca=${encodeURIComponent(busca)}`),
  })
  const perfis = useQuery({ queryKey: ['perfis'], queryFn: () => api<Paginado<Perfil>>('/perfis/') })

  const salvar = useMutation({
    mutationFn: (f: Form) => (f.id ? enviar(`/usuarios/${f.id}/`, f, 'PATCH') : enviar('/usuarios/', f)),
    onSuccess: () => {
      setForm(null)
      qc.invalidateQueries({ queryKey: ['usuarios'] })
    },
    onError: (e: Error) => setErro(e.message),
  })

  const podeEditar = tem('admin.editar')

  return (
    <>
      <Titulo sub="Só entram no sistema os e-mails cadastrados aqui. Usuários não são apagados: desative o acesso.">
        Usuários
      </Titulo>
      <Cartao
        acoes={podeEditar && <Botao onClick={() => { setErro(''); setForm({ ...VAZIO }) }}>Novo usuário</Botao>}
        titulo="Equipe"
      >
        <input className={`${classeInput} mb-3 max-w-xs`} placeholder="Buscar por nome ou e-mail" value={busca} onChange={(e) => setBusca(e.target.value)} />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs uppercase text-slate-500">
              <tr>
                <th className="py-2 pr-4">Nome</th>
                <th className="py-2 pr-4">E-mail</th>
                <th className="py-2 pr-4">Perfil</th>
                <th className="py-2 pr-4">Cód. Sankhya</th>
                <th className="py-2 pr-4">Situação</th>
                <th className="py-2 pr-4">Último acesso</th>
                <th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {usuarios.data?.results.map((u) => (
                <tr key={u.id}>
                  <td className="py-2 pr-4 font-medium">{u.nome || '—'}</td>
                  <td className="py-2 pr-4">{u.email}</td>
                  <td className="py-2 pr-4">{u.perfil_nome ?? '—'}</td>
                  <td className="py-2 pr-4">{u.codigo_sankhya || '—'}</td>
                  <td className="py-2 pr-4">{u.is_active ? <Selo cor="verde">Ativo</Selo> : <Selo>Inativo</Selo>}</td>
                  <td className="py-2 pr-4">{dataHora(u.last_login)}</td>
                  <td className="py-2 text-right">
                    {podeEditar && (
                      <button className="text-marca hover:underline" onClick={() => { setErro(''); setForm({ ...u, perfil: u.perfil ?? '' }) }}>
                        Editar
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Cartao>

      {form && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/20" onClick={() => setForm(null)}>
          <form
            className="h-full w-full max-w-md space-y-4 overflow-y-auto bg-white p-6 shadow-xl"
            onClick={(e) => e.stopPropagation()}
            onSubmit={(e) => {
              e.preventDefault()
              salvar.mutate(form)
            }}
          >
            <h2 className="text-lg font-semibold">{form.id ? 'Editar usuário' : 'Novo usuário'}</h2>
            <Campo rotulo="E-mail Google da empresa">
              <input className={classeInput} type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            </Campo>
            <div className="grid grid-cols-2 gap-3">
              <Campo rotulo="Nome">
                <input className={classeInput} value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />
              </Campo>
              <Campo rotulo="Sobrenome">
                <input className={classeInput} value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />
              </Campo>
            </div>
            <Campo rotulo="Perfil">
              <select className={classeInput} required value={form.perfil} onChange={(e) => setForm({ ...form, perfil: Number(e.target.value) })}>
                <option value="">Selecione</option>
                {perfis.data?.results.map((p) => (
                  <option key={p.id} value={p.id}>{p.nome}</option>
                ))}
              </select>
            </Campo>
            <Campo rotulo="Código do comprador no Sankhya">
              <input className={classeInput} value={form.codigo_sankhya} onChange={(e) => setForm({ ...form, codigo_sankhya: e.target.value })} />
            </Campo>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
              Acesso ativo
            </label>
            {erro && <p className="rounded-md bg-red-50 p-3 text-sm text-red-700">{erro}</p>}
            <div className="flex gap-2">
              <Botao type="submit" disabled={salvar.isPending}>Salvar</Botao>
              <Botao type="button" variante="secundario" onClick={() => setForm(null)}>Cancelar</Botao>
            </div>
            {form.id && <HistoricoUsuario id={form.id} />}
          </form>
        </div>
      )}
    </>
  )
}

function HistoricoUsuario({ id }: { id: number }) {
  const h = useQuery({
    queryKey: ['auditoria', 'usuario', id],
    queryFn: () => api<Paginado<import('../tipos').RegistroAuditoria>>(`/auditoria/?entidade=usuario&registro_id=${id}`),
  })
  return (
    <div className="border-t border-slate-100 pt-4">
      <h3 className="mb-2 text-sm font-semibold">Histórico</h3>
      <ul className="space-y-2 text-xs text-slate-600">
        {h.data?.results.map((r) => (
          <li key={r.id}>
            <span className="text-slate-400">{dataHora(r.registrado_em)}</span> · {r.usuario_nome} · {r.acao}
            {r.campo && <> · {r.campo}: {String(r.valor_anterior ?? '—')} → {String(r.valor_novo ?? '—')}</>}
          </li>
        ))}
      </ul>
    </div>
  )
}
