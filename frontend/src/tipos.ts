export interface Eu {
  id: number
  email: string
  nome: string
  foto_url: string
  perfil: string | null
  perfil_nome: string | null
  permissoes: string[]
}

export interface Perfil {
  id: number
  codigo: string
  nome: string
  descricao: string
  permissoes: string[]
  padrao: boolean
}

export interface Usuario {
  id: number
  email: string
  first_name: string
  last_name: string
  nome: string
  perfil: number | null
  perfil_nome: string | null
  codigo_sankhya: string
  is_active: boolean
  last_login: string | null
}

export interface RegistroAuditoria {
  id: number
  registrado_em: string
  usuario_nome: string
  ip: string | null
  modulo: string
  entidade: string
  registro_id: string
  registro_descricao: string
  acao: string
  campo: string
  valor_anterior: unknown
  valor_novo: unknown
  motivo: string
}

export interface ExecucaoSync {
  id: string
  entidade: string
  gatilho: string
  disparado_por_nome: string | null
  ambiente: string
  iniciado_em: string
  finalizado_em: string | null
  duracao_ms: number | null
  situacao: 'EM_ANDAMENTO' | 'SUCESSO' | 'SUCESSO_COM_ERROS' | 'FALHA'
  lidos: number
  novos: number
  alterados: number
  erros: number
  mensagem: string
}
