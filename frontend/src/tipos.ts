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
  criticidade_vigente: string
  proximo_followup: string | null
  ultimo_followup_em: string | null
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
  quantidade_recebida_fisica: string
  quantidade_atendida: string
  previsao_interna: string | null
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
  criticidade: string
  criticidade_manual: string
  empresa: string | null
  centro_custo: string | null
  condicao_pagamento: string | null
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

export interface Followup {
  id: number
  pedido: string
  usuario: number
  usuario_nome: string
  registrado_em: string
  canal: string
  canal_nome: string
  fornecedor_retornou: boolean
  retorno: string
  dificuldade: string
  previsao_anterior: string | null
  previsao_nova: string | null
  justificativa: string
  proxima_data: string | null
  criticidade_no_registro: string
  itens: string[]
  mudou_previsao: boolean
  completo: boolean
}

export interface Recebimento {
  id: number
  item: string
  item_sequencia: number
  item_descricao: string
  quantidade: string
  data_recebimento: string
  usuario_nome: string
  registrado_em: string
  observacao: string
}

export interface Divergencia {
  id: number
  tipo: string
  tipo_nome: string
  pedido: string
  pedido_numero: string
  item_sequencia: number | null
  item_descricao: string | null
  nota_numero: string | null
  esperado: string
  encontrado: string
  responsavel: number | null
  responsavel_nome: string | null
  status: 'ABERTA' | 'JUSTIFICADA' | 'RESOLVIDA'
  criada_em: string
  encerrada_em: string | null
  justificativa: string
}

export interface LinhaConferencia {
  item: string
  sequencia: number
  descricao: string
  unidade: string
  pedido: string
  valor_unitario: string
  recebido_fisico: string
  atendido_erp: string
  em_nf: string | number
  saldo: string
  status_item: string
  notas: { nota: string; top: number | null; data: string | null; confirmada: boolean; quantidade: string; valor_unitario: string; unidade: string }[]
}

export interface Aviso {
  id: number
  tipo: string
  tipo_nome: string
  titulo: string
  mensagem: string
  cor: 'VERMELHO' | 'LARANJA' | 'AMARELO' | 'AZUL'
  critico: boolean
  estado: 'ABERTO' | 'CIENTE' | 'ESCALADO' | 'RESOLVIDO'
  estado_nome: string
  responsavel: number | null
  responsavel_nome: string | null
  pedido: string | null
  tarefa: string | null
  link: string
  criado_em: string
  adiado_ate: string | null
  eventos?: { id: number; tipo: string; tipo_nome: string; registrado_em: string; usuario_nome: string | null; texto: string }[]
}

export interface Notificacao {
  id: number
  titulo: string
  texto: string
  link: string
  cor: string
  imediata: boolean
  criada_em: string
  lida_em: string | null
}

export interface Tarefa {
  id: string
  titulo: string
  descricao: string
  responsavel: number
  responsavel_nome: string
  solicitante: number
  solicitante_nome: string
  prazo: string
  prioridade: string
  criticidade: string
  status: string
  categoria: string
  pedido: string | null
  pedido_numero: string | null
  fornecedor_nome: string | null
  observacoes: string
  exige_aprovacao: boolean
  exige_followup: boolean
  ciente_em: string | null
  iniciada_em: string | null
  concluida_em: string | null
  atribuida_em: string
  followup_evidencia: number | null
  justificativa_conclusao: string
  atrasada: boolean
  aberta: boolean
  criado_em: string
  comentarios?: { id: number; usuario_nome: string; texto: string; registrado_em: string }[]
  atribuicoes?: { id: number; anterior_nome: string | null; novo_nome: string; usuario_nome: string; motivo: string; registrado_em: string }[]
}

export interface ItemCatalogo { chave: string; nome: string; tipo: 'pct' | 'qtd' | 'horas'; sentido: number; na_nota: boolean }

export interface IndicadoresComprador {
  usuario: number
  nome: string
  nota: number | null
  posicao: number | null
  [indicador: string]: number | string | null
}

export interface MetaProgresso {
  id: string
  usuario: number | null
  nome: string
  indicador: string
  indicador_nome: string
  tipo: string
  sentido: number
  alvo: string
  valor: number | null
  pct: number | null
  atingida: boolean | null
  observacao: string
}

export interface Categoria {
  id: number
  nome: string
  descricao: string
  ativo: boolean
}

export interface TipoDocumento {
  id: string
  nome: string
  descricao: string
  obrigatorio: boolean
  exige_validade: boolean
  dias_aviso: number
  categorias: number[]
  ordem: number
  ativo: boolean
}

export interface DocumentoFornecedor {
  id: string
  fornecedor: string
  fornecedor_nome: string
  tipo: string
  tipo_nome: string
  nome_arquivo: string
  numero: string
  emissao: string | null
  validade: string | null
  status: 'RECEBIDO' | 'APROVADO' | 'REPROVADO'
  situacao: string
  vigente: boolean
  criado_em: string
  enviado_por: string | null
  analisado_por_nome: string | null
  analisado_em: string | null
  motivo_reprovacao: string
}

export interface FornecedorLista {
  id: string
  codigo_sankhya: string | null
  razao_social: string
  nome_fantasia: string
  cnpj: string
  cidade: string
  uf: string
  ativo: boolean
  origem: string
  situacao: string
  situacao_nome: string
  responsavel: number | null
  responsavel_nome: string | null
  categorias: number[]
  categorias_nomes: string[]
  nota_avaliacao: string | null
  homologacao_validade: string | null
  pedidos_abertos: number
  docs_vencidos: boolean
}

export interface FornecedorDetalhe extends FornecedorLista {
  inscricao_estadual: string
  email: string
  telefone: string
  contato_nome: string
  contato_cargo: string
  contato_telefone: string
  contato_email: string
  site: string
  observacoes_compras: string
  homologado_em: string | null
  restricao: string
  sincronizado_em: string | null
  checklist: { tipo: TipoDocumento; situacao: string; documento: DocumentoFornecedor | null }[]
  progresso: { exigidos: number; aprovados: number; pct: number; pendentes: string[] }
  pedidos: { total: number; abertos: number; entregues: number; no_prazo_pct: number | null }
}

export interface Oportunidade {
  id: string
  nome: string
  cnpj: string
  categoria: number | null
  categoria_nome: string | null
  contato_nome: string
  telefone: string
  email: string
  cidade: string
  uf: string
  origem: string
  etapa: string
  etapa_nome: string
  responsavel: number
  responsavel_nome: string
  observacoes: string
  fornecedor: string | null
  fornecedor_situacao: string | null
  cadastrado_em: string | null
  motivo_descarte: string
  criado_em: string
}

// ---------- Fase 4 ----------
export interface Etapa {
  etapa: string
  nome: string
  inicio: string | null
  fim: string | null
  dias: number | null
  em_andamento: boolean
}

export interface RequisicaoLista {
  id: string
  numero: string
  codigo_sankhya: string | null
  top_codigo: number | null
  projeto: string | null
  projeto_nome: string | null
  centro_custo_nome: string | null
  solicitante_sankhya: string
  data_emissao: string | null
  data_necessidade: string | null
  valor_total: string
  status_aprovacao: string
  data_aprovacao: string | null
  situacao: string
  situacao_nome: string
  data_primeiro_pedido: string | null
  data_comprada: string | null
  data_entregue: string | null
  comprador: number | null
  comprador_nome: string | null
  exemplo: boolean
  qtd_itens: number | null
  origem: string
}

export interface RequisicaoDetalhe extends RequisicaoLista {
  itens: {
    id: string; sequencia: number; produto_codigo: string | null; descricao: string; unidade: string; quantidade: string
    cancelado: boolean; pedidos: { pedido: string; numero: string; sequencia: number; quantidade: string; status_entrega: string }[]
  }[]
  etapas: Etapa[]
  pedidos: { id: string; numero: string; fornecedor: string; data_emissao: string | null; status_aprovacao: string
    status_entrega: string; previsao_vigente: string | null; comprador_nome: string }[]
  observacoes_erp: string
  observacoes_internas: string
}

export interface LocacaoItem {
  id: string
  contrato: string
  contrato_numero: string
  contrato_objeto: string
  fornecedor_nome: string
  responsavel_nome: string
  descricao: string
  identificacao: string
  quantidade: string
  valor_unitario: string
  periodicidade: 'DIA' | 'SEMANA' | 'MES'
  projeto: string | null
  projeto_nome: string | null
  entrada: string | null
  devolucao_prevista: string | null
  devolucao: string | null
  em_uso: boolean
  devolucao_atrasada: boolean
}

export interface Contrato {
  id: string
  tipo: string
  tipo_nome: string
  numero: string
  objeto: string
  fornecedor: string
  fornecedor_nome: string
  projeto: string | null
  projeto_nome: string | null
  responsavel: number
  responsavel_nome: string
  pedido: string | null
  pedido_numero: string | null
  inicio: string
  fim: string | null
  valor_mensal: string
  valor_total: string
  indice_reajuste: string
  data_reajuste: string | null
  renovacao_automatica: boolean
  dias_aviso: number
  status: string
  observacoes: string
  exemplo: boolean
  vencido: boolean
  dias_para_fim: number | null
  itens_em_uso: number | null
  devolucoes_atrasadas: number | null
}

export interface ContratoDetalhe extends Contrato {
  itens: LocacaoItem[]
  eventos: { id: string; tipo: string; tipo_nome: string; data: string; valor: string | null; descricao: string
    item: string | null; usuario_nome: string; registrado_em: string }[]
  custo: { itens_em_uso: number; custo_mensal_estimado: string }
  pode_editar: boolean
}

export interface TarefaRecorrente {
  id: string
  titulo: string
  descricao: string
  responsavel: number
  responsavel_nome: string
  solicitante_nome: string
  frequencia: 'DIARIA' | 'SEMANAL' | 'MENSAL'
  frequencia_nome: string
  dia_semana: number | null
  dia_mes: number | null
  prazo_dias: number
  prioridade: string
  categoria: string
  exige_aprovacao: boolean
  ativo: boolean
  ultima_geracao: string | null
  abertas: number
}
