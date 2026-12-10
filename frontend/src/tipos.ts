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

export interface PedidoLista {
  id: string
  numero: string
  codigo_sankhya: string
  top_codigo: number | null
  data_emissao: string | null
  fornecedor: string | null
  fornecedor_nome: string | null
  fornecedor_cnpj: string | null
  projeto: string | null
  projeto_nome: string | null
  comprador: number | null
  comprador_nome: string | null
  valor_total: string
  status_aprovacao: string
  status_entrega: string
  status_nf: string
  data_prevista_erp: string | null
  previsao_interna: string | null
  previsao_vigente: string | null
  atrasado: boolean
  dias_atraso: number
  origem: string
  sincronizado_em: string | null
  atualizado_em: string
  exemplo: boolean
  fluxo: string
}

export interface ItemPedido {
  id: string
  sequencia: number
  produto: string | null
  produto_codigo: string | null
  descricao: string
  unidade: string
  quantidade_pedida: string
  quantidade_entregue: string
  saldo: string
  valor_unitario: string
  valor_total: string
  status_item: string
  cancelado: boolean
}

export interface PedidoDetalhe extends PedidoLista {
  itens: ItemPedido[]
  empresa_nome: string | null
  centro_custo_nome: string | null
  condicao_pagamento_nome: string | null
  observacoes_erp: string
  observacoes_internas: string
  data_aprovacao: string | null
  data_entrega_efetiva: string | null
  data_lancamento_nf: string | null
  codigo_comprador_sankhya: string
  comprador_definido_manualmente: boolean
  atualizado_por_nome: string | null
}

export interface Top {
  id: number
  codigo: number
  descricao: string
  tipo: string
  tipo_nome: string
  fluxo: string
  fluxo_nome: string
  ativo: boolean
}

export interface Produto {
  id: string
  codigo_sankhya: string | null
  descricao: string
  unidade: string
  grupo: string
  marca: string
  ncm: string
  referencia: string
  ativo: boolean
  essencial_obra: boolean
  observacoes_compras: string
  origem: string
  sincronizado_em: string | null
  pedidos_abertos: number
}
