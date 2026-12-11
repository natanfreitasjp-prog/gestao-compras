// Menu lateral: os 14 módulos do escopo + catálogo de produtos do sistema, com a permissão para ver e a fase
// em que cada um fica pronto (conforme o planejamento validado).

export interface Modulo {
  chave: string
  titulo: string
  caminho: string
  permissao: string
  fase: number
  pronto: boolean
}

export const MODULOS: Modulo[] = [
  { chave: 'dashboard', titulo: 'Dashboard gerencial', caminho: '/', permissao: 'dashboard.ver', fase: 1, pronto: true },
  { chave: 'pedidos', titulo: 'Pedidos de compra', caminho: '/pedidos', permissao: 'pedidos.ver', fase: 1, pronto: true },
  { chave: 'cadastros', titulo: 'Cadastros básicos', caminho: '/cadastros', permissao: 'cadastros.ver', fase: 6, pronto: true },
  { chave: 'produtos', titulo: 'Catálogo de produtos', caminho: '/produtos', permissao: 'pedidos.ver', fase: 1, pronto: true },
  { chave: 'followup', titulo: 'Minha fila (follow-up)', caminho: '/followup', permissao: 'followup.ver', fase: 2, pronto: true },
  { chave: 'requisicoes', titulo: 'Requisições de compra', caminho: '/requisicoes', permissao: 'requisicoes.ver', fase: 4, pronto: true },
  { chave: 'vendor', titulo: 'Vendor List', caminho: '/fornecedores', permissao: 'fornecedores.ver', fase: 3, pronto: true },
  { chave: 'homologacao', titulo: 'Homologação e cadastro', caminho: '/homologacao', permissao: 'fornecedores.ver', fase: 3, pronto: true },
  { chave: 'captacao', titulo: 'Captação de fornecedores', caminho: '/captacao', permissao: 'captacao.ver', fase: 3, pronto: true },
  { chave: 'contratos', titulo: 'Contratos e locações', caminho: '/contratos', permissao: 'contratos.ver', fase: 4, pronto: true },
  { chave: 'entregas', titulo: 'Controle de entregas', caminho: '/entregas', permissao: 'entregas.ver', fase: 4, pronto: true },
  { chave: 'calendario', titulo: 'Calendário de prazos', caminho: '/calendario', permissao: 'dashboard.ver', fase: 4, pronto: true },
  { chave: 'tarefas', titulo: 'Gestão de tarefas', caminho: '/tarefas', permissao: 'tarefas.ver', fase: 2, pronto: true },
  { chave: 'indicadores', titulo: 'Desempenho dos compradores', caminho: '/indicadores', permissao: 'indicadores.ver', fase: 2, pronto: true },
  { chave: 'relatorios', titulo: 'Relatórios', caminho: '/relatorios', permissao: 'relatorios.ver', fase: 5, pronto: true },
  { chave: 'sankhya', titulo: 'Integração Sankhya', caminho: '/integracao', permissao: 'sankhya.ver', fase: 0, pronto: true },
  { chave: 'admin', titulo: 'Administração e usuários', caminho: '/admin/usuarios', permissao: 'admin.ver', fase: 0, pronto: true },
]
