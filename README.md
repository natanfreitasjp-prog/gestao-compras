# Gestão de Compras e Suprimentos

Sistema web do departamento de Compras e Suprimentos: acompanhamento de pedidos
importados do Sankhya (somente leitura), follow-up, fornecedores, tarefas,
indicadores e relatórios.

O planejamento validado (arquitetura, banco, permissões, integração Sankhya,
telas e fases) está no documento de planejamento do projeto.

## Stack

| Camada | Tecnologia |
| --- | --- |
| Front-end | React + TypeScript (Vite), Tailwind, TanStack Query |
| API | Python 3.12, Django 5.2 LTS, Django REST Framework |
| Banco | PostgreSQL 16 |
| Filas e rotinas | Celery + Redis (Celery Beat para agendamentos) |
| Login | Google (Workspace da empresa), restrito ao domínio |
| Integração | API Gateway oficial do Sankhya, OAuth 2.0, somente leitura |
| Relatórios | Excel com openpyxl, PDF com WeasyPrint (no Docker a imagem já instala Pango e a fonte DejaVu) |
| Hospedagem prevista | Google Cloud (Cloud Run, Cloud SQL, Memorystore, Cloud Storage), veja [DEPLOY.md](DEPLOY.md) |

## Estrutura

```
backend/
  config/     configurações, URLs, Celery
  core/       modelos base, auditoria imutável, contexto da requisição
  contas/     usuários, perfis, permissões, login Google
  sankhya/    cliente da API Sankhya (leitura), execuções e erros de sincronização
  tests/      testes automatizados (pytest)
frontend/
  src/        telas React (login, layout com os 14 módulos, usuários, integração)
```

## Como rodar localmente

### No navegador, sem instalar nada (GitHub Codespaces)

[![Abrir no GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/natanfreitasjp-prog/gestao-compras?quickstart=1)

Banco, Redis, API, rotinas e telas sobem sozinhos. Passo a passo em [CODESPACES.md](CODESPACES.md).

### Opção 1: Docker (recomendado)

1. Instale o Docker Desktop.
2. Copie `.env.example` para `.env` e preencha (pelo menos `GOOGLE_ALLOWED_DOMAINS`).
3. `docker compose up --build`
4. Crie o primeiro coordenador:
   `docker compose exec api python manage.py criar_coordenador seu.email@empresa.com.br --nome Seu --sobrenome Nome`
5. Abra http://localhost:5173

### Opção 2: sem Docker

Requer Python 3.12+, Node 22+, PostgreSQL 16 e Redis rodando localmente. Para o PDF dos
relatórios, o WeasyPrint precisa do Pango (no Ubuntu: `apt install libpango-1.0-0 libpangoft2-1.0-0`;
no Windows, veja a documentação do WeasyPrint).

```bash
cp .env.example .env            # e preencha
python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt -r backend/requirements-dev.txt
cd backend
python manage.py migrate
python manage.py criar_coordenador seu.email@empresa.com.br
python manage.py runserver                 # API em :8000
celery -A config worker -l info            # em outro terminal
celery -A config beat -l info              # em outro terminal (rotinas agendadas)
cd ../frontend && npm install && npm run dev   # front em :5173
```

### Testes

```bash
cd backend && pytest
```

## Login

- Produção: botão "Entrar com Google". Só passam e-mails verificados do(s)
  domínio(s) em `GOOGLE_ALLOWED_DOMAINS` **e** cadastrados pelo coordenador em
  Administração > Usuários.
- Desenvolvimento: com `DEBUG=true` e `LOGIN_DESENVOLVIMENTO=true` aparece
  "Entrar sem Google" (só e-mail). Essa rota responde 404 em produção.

Para criar o `GOOGLE_CLIENT_ID`: Google Cloud Console > APIs e serviços >
Credenciais > Criar credenciais > ID do cliente OAuth > Aplicativo da Web, com
origem autorizada `http://localhost:5173` (e o domínio de produção depois).

## Modo manual (sem Sankhya)

Por padrão a integração fica desligada (`SANKHYA_ATIVO=false`): nenhuma importação roda e a tela
"Integração Sankhya" sai do menu. Tudo é cadastrado no sistema:

- **Cadastros básicos** (`/cadastros`): obras, empresas, centros de custo e condições de pagamento
  (`/api/obras/`, `/api/empresas/`, `/api/centros-custo/`, `/api/condicoes-pagamento/`). Não há exclusão: desative.
- **Produtos** (`/produtos`) e **fornecedores** (Vendor List): botão de novo e edição.
- **Pedidos** (`/pedidos/novo`): cabeçalho e itens (`POST /api/pedidos/`). O pedido começa aguardando
  aprovação e pode ser editado até ser aprovado (`PUT /api/pedidos/<id>/manual/`). Quem tem `pedidos.aprovar`
  aprova, reprova, cancela ou reabre (`POST /api/pedidos/<id>/situacao/`). Depois de aprovado, a nota fiscal
  é lançada com a quantidade de cada item (`POST /api/pedidos/<id>/notas/`), o que atualiza entrega, NF,
  conferência e criticidade.
- Registros que vieram do Sankhya continuam com os campos do ERP bloqueados.

Permissões novas: `cadastros.ver/criar/editar` (coordenador e comprador) e `pedidos.criar` (comprador),
acrescentadas aos perfis padrão pela migração `contas/0003`.

## Integração Sankhya

Somente leitura. O cliente (`backend/sankhya/cliente.py`) só aceita serviços de
consulta (`loadRecords`, `loadRecord`, `loadView`) e recusa qualquer gravação.

Credenciais no `.env`:

- `SANKHYA_CLIENT_ID` e `SANKHYA_CLIENT_SECRET`: Portal do Desenvolvedor >
  solução privada > componente do tipo Integrações (sandbox e produção).
- `SANKHYA_X_TOKEN`: Sankhya Om > Configurações Gateway > Cadastrar aplicação.
- `SANKHYA_ENV`: `sandbox` ou `producao` (as credenciais precisam ser do mesmo ambiente).

A tela Integração Sankhya tem o botão "Testar conexão agora", e o worker
verifica a conexão a cada hora.

## Importação do Sankhya (Fase 1)

- Ordem: empresas, obras/projetos, centros de custo, condições de pagamento,
  fornecedores, produtos e, por último, pedidos com itens e aprovações.
- Só entram pedidos das TOPs ativas do tipo "Pedido de compra" (tela
  Integração Sankhya > TOPs). As TOPs da empresa já vêm cadastradas a partir do
  mapa de fluxos (110, 101, 106, 107; notas de entrada 201, 205, 209, 214).
- O fluxo do pedido vem da TOP; na TOP 101 (usada em dois fluxos) vem do grupo
  macro dos produtos (05/06 = EPI e ferramentas, 08 = obras).
- Incremental pela data de alteração (DTALTER), com sincronização manual
  pela tela. Os nomes de entidades e campos estão em `backend/sankhya/mapeamento.py`
  e devem ser confirmados no sandbox da empresa.
- Aprovação: liberações (TSILIB); sem liberação, usa a situação do pedido
  (STATUSNOTA = L). Entrega: pela quantidade entregue de cada item.
- O comprador do pedido é ligado pelo campo "Código do comprador no Sankhya"
  do usuário (CODVEND do pedido). O coordenador pode reatribuir, com motivo,
  e a sincronização não desfaz.

## Acompanhamento (Fase 2)

- **Notas de entrada**: importadas das TOPs do tipo "Nota de entrada" junto com o
  vínculo item a item com o pedido de origem (TGFVAR). Depois de cada importação
  o sistema recalcula entrega, NF e criticidade, confere pedido × recebimento × NF
  e atualiza os avisos.
- **Recebimento físico**: o material que chegou sem NF lançada é registrado no
  pedido (aba Itens). Entrega e NF continuam sendo status separados.
- **Conferência**: divergências de quantidade (NF maior que o pedido), preço
  (acima da tolerância), unidade, produto fora do pedido e recebido sem NF há mais
  de N dias úteis. Corrigida no Sankhya, a divergência fecha sozinha; senão, o
  comprador justifica.
- **Criticidade**: calculada pelo prazo, material essencial para obra, aprovação
  parada e fornecedor sem retorno. O coordenador pode fixar, com motivo.
- **Follow-up**: registro por pedido ou por item, com canal, retorno, dificuldade,
  nova previsão (justificativa obrigatória) e próxima data. Sem próxima data, o
  sistema agenda pela frequência da criticidade (padrão: crítica 1, alta 2, média
  5, baixa 10 dias úteis). O histórico de follow-up não pode ser alterado.
- **Avisos**: pedido vencendo, pedido atrasado, follow-up vencido, tarefa perto
  do prazo ou atrasada, divergência. Vão para o comprador responsável (sem
  comprador, para o coordenador), com lembrete após 1 dia útil e escalonamento ao
  coordenador após 2 dias úteis. "Ciente" para os lembretes; "Adiar" exige motivo.
- **Notificações e e-mail**: sino no topo; e-mail na hora para o que é crítico e
  resumo diário às 8h. Sem `EMAIL_HOST` no `.env`, o e-mail só aparece no console.
- **Tarefas**: o coordenador direciona a um ou vários compradores (uma tarefa
  para cada), com prazo, prioridade, exigência de follow-up no pedido e de
  aprovação. Troca de responsável exige motivo e fica no histórico.
- **Desempenho**: follow-ups registrados, em dia e vencidos, qualidade do
  registro, pedidos atrasados, entregas e tarefas no prazo, tempo até a ciência,
  avisos escalados e mudanças de previsão, por comprador e período.
- Prazos, frequências e feriados são ajustados pelo coordenador em Minha fila >
  Regras e prazos.

Rotinas agendadas (Celery Beat): avisos de hora em hora (7h às 19h, seg a sáb),
e-mails imediatos a cada 5 minutos e resumo diário às 8h (dias úteis).

## Fornecedores (Fase 3)

- **Vendor List** (`/fornecedores`): fornecedores do Sankhya e os captados que
  ainda não estão no ERP (origem manual), com situação de homologação,
  categorias, responsável, pedidos abertos, nota de avaliação e alerta de
  documento vencido. Dados cadastrais do Sankhya não são editados aqui.
- **Ficha do fornecedor**: barra de documentação obrigatória, checklist de
  documentos (pendente, aguardando análise, aprovado, vencendo, vencido,
  reprovado) com envio de arquivo (PDF, imagem, Word, Excel ou ZIP até 20 MB),
  histórico de contatos, avaliações (prazo, qualidade, atendimento, preço) e
  histórico de alterações. Um novo envio substitui o anterior, que fica guardado.
- **Homologação** (`/homologacao`): fila de documentos para o coordenador
  aprovar ou reprovar (com motivo), vencidos e a vencer, fornecedores em
  análise. Homologar exige toda a documentação obrigatória aprovada, ou uma
  restrição escrita. Reprovar, bloquear e desbloquear exigem motivo.
- **Documentos exigidos** são configuráveis: obrigatório, com validade, dias de
  aviso e categorias a que se aplicam (sem categoria = todos). O sistema já vem
  com os documentos comuns (cartão CNPJ, contrato social, CND federal, CRF do
  FGTS, CNDT, certidões estadual e municipal, dados bancários) e alguns por
  categoria (CA de EPI, documentação de equipamentos, licença de transporte).
- **Avisos**: documento perto do vencimento ou vencido vai para o comprador
  responsável pelo fornecedor, com o mesmo lembrete e escalonamento da Fase 2.
- **Captação** (`/captacao`): funil prospecção → contato → documentação →
  homologação → cadastrado, com bloqueio de CNPJ duplicado. "Levar para a Vendor
  List" cria a ficha; a oportunidade conta como cadastrada quando o fornecedor é
  homologado. Metas mensais por comprador, definidas pelo coordenador.
- Quando um fornecedor captado aparece no Sankhya, a importação o liga pelo
  CNPJ em vez de criar outro.
- Arquivos ficam em `backend/media/` (fora do Git). Na nuvem, usar um bucket.

## Gestão complementar (Fase 4)

- **Requisições** (`/requisicoes`): lidas do Sankhya pelas TOPs do tipo
  requisição (1213, 401, 403, configuráveis em Integração > TOPs), com itens e
  aprovação (TSILIB). O vínculo com os pedidos gerados vem da TGFVAR
  (NUNOTAORIG = requisição). A situação é calculada: aguardando aprovação,
  aprovada, em compra (parcial), comprada, entregue, reprovada ou cancelada.
  O tempo em dias úteis de cada etapa (aprovação, até o primeiro pedido, compra
  de todos os itens, entrega) aparece na requisição e em média no painel.
  O comprador é assumido do pedido gerado, e o coordenador pode atribuir.
  O coordenador vê todas. O comprador vê as suas e as das obras onde compra
  (obras dos pedidos em que ele é o comprador). Perfil só de consulta vê todas.
- **Contratos e locações** (`/contratos`): locação, serviço, fornecimento
  contínuo; vigência, valor mensal, índice e data de reajuste, renovação
  automática e dias de aviso. Equipamentos locados com placa ou patrimônio,
  obra, chegada, devolução prevista e cobrança por dia, semana ou mês (custo
  mensal estimado). Linha do tempo imutável com medições, ocorrências,
  renovações, reajustes, devoluções e encerramento. Para encerrar, tudo precisa
  estar devolvido. Todos com acesso veem os contratos; o comprador altera os
  seus, o coordenador altera todos. A aba "Equipamentos por obra" mostra o que
  está em cada canteiro.
- **Avisos de contrato**: fim próximo e vencido (exceto renovação automática),
  reajuste próximo e devolução atrasada, para o responsável, com o mesmo
  lembrete e escalonamento da Fase 2.
- **Entregas** (`/entregas`): itens de pedidos aprovados ainda com saldo, pela
  previsão do follow-up do item, do pedido ou do Sankhya. Atrasadas, hoje, 7 e
  30 dias, sem previsão, e total por obra.
- **Calendário** (`/calendario`): entregas, follow-ups, tarefas, documentos de
  fornecedor, fim e reajuste de contratos, devoluções e necessidade das obras.
  O comprador vê os seus prazos; o coordenador vê a equipe ou uma pessoa.
- **Rotinas recorrentes** (em Tarefas): o coordenador define a rotina (todo dia
  útil, semanal ou mensal, com prazo em dias úteis) e o sistema cria a tarefa
  às 6h30 dos dias úteis. Se o dia cair em feriado ou fim de semana, a tarefa
  sai no próximo dia útil.

## Gestão gerencial (Fase 5)

- **Desempenho dos compradores** (`/indicadores`): nota de 0 a 100 por período,
  média ponderada de follow-ups em dia, qualidade do follow-up, tarefas no prazo,
  entregas no prazo, previsão confiável e atrasos tratados em até 1 dia útil.
  Quantidade de registros sozinha não entra na nota. Indicador sem base no
  período (por exemplo, nenhuma entrega) fica de fora e os pesos dos outros são
  redistribuídos. O coordenador ajusta os pesos na aba "Pesos da nota".
- **Ranking e comparativo**: o coordenador vê a equipe toda; o comprador vê só
  os próprios números e a sua posição no ranking da equipe.
- **Detalhe do comprador** (`/indicadores/<id>`): nota, evolução semanal das
  últimas 8 semanas (foto gravada toda segunda à 1h, imutável), indicadores
  agrupados e os registros que explicam os números (pedidos sem follow-up,
  atrasados, tarefas abertas, últimos follow-ups).
- **Metas** individuais e coletivas por mês, com progresso. Para indicadores em
  que menos é melhor (pedidos atrasados), o alvo é um máximo.
- **Relatórios** (`/relatorios`): os 13 relatórios do escopo, com filtros por
  período, responsável, fornecedor, obra, situação e busca. A tela mostra a
  prévia (até 200 linhas) e o Excel/PDF traz todas as linhas com os mesmos
  filtros, o texto dos filtros, quem gerou e quando. O perfil Consulta vê a
  prévia mas não exporta. Cada relatório só aparece para quem vê o módulo dele.

## Integração completa (Fase 6)

- **Liberações** (aba "Aprovação e financeiro" do pedido): cada liberação do
  Sankhya (TSILIB) com quem libera, quando foi pedida e há quantos dias espera.
  Vale para pedidos e requisições.
- **Financeiro do pedido** (TGFFIN): parcelas a pagar do pedido e das notas
  ligadas a ele, com vencimento, baixa e totais pago, a vencer e vencido. Só é
  lido com `SANKHYA_LER_FINANCEIRO=true`, depois de liberar o acesso do
  usuário de integração ao financeiro. Atualiza a cada hora.
- **Reimportar um pedido**: o coordenador busca de novo no Sankhya um pedido,
  as notas de entrada ligadas e o financeiro, direto da tela do pedido.
- **Conciliação noturna** (2h30): compara pedidos, notas de entrada e
  requisições dos últimos 90 dias (`SANKHYA_CONCILIACAO_DIAS`) e os
  fornecedores ativos. O que falta ou tem valor diferente é reimportado na
  hora. O que existe só no sistema fica apontado, porque nada é apagado.
- **Monitoramento** (Integração Sankhya): banco, Redis, sinal das rotinas
  agendadas, situação de cada rotina (em dia, atrasada, falhando), falhas e
  erros nas últimas 24h e o histórico das conciliações.
- **Avisos ao coordenador**: 3 falhas seguidas da mesma rotina, ou conciliação
  com divergência ou falha, geram aviso no sino e por e-mail (uma vez por
  ocorrência).
- **Produção**: o `Dockerfile` da raiz gera uma imagem única (telas + API) que
  também roda o worker, o beat e as migrações. Documentos vão para um bucket
  privado do Cloud Storage (`GS_BUCKET_NAME`). Antes da virada, rode
  `python manage.py verificar_implantacao --sankhya`. O passo a passo está em
  [DEPLOY.md](DEPLOY.md).

### Dados de exemplo

Os dados de exemplo só entram numa **base de testes separada** (`DEBUG=true` e `AMBIENTE_TESTE=true`,
com um `DATABASE_URL` próprio). Assim nunca se misturam com os dados reais. A base de testes mostra
uma faixa vermelha "TESTE" em todas as telas.

```bash
DATABASE_URL=postgres://compras:compras@localhost:5432/compras_teste AMBIENTE_TESTE=true \
  python manage.py carregar_exemplo
```

No Codespace a base de testes sobe sozinha num endereço próprio (porta 5174), e os atalhos são
`./carregar-dados-teste` e `./apagar-dados-teste`.

Tudo fica marcado como EXEMPLO (nomes, e-mails @exemplo.com.br e selo nas telas). O comando
também cria follow-ups, tarefas, avisos, requisições, contratos, locações, rotinas, metas, liberações e parcelas de EXEMPLO.

## Regras que o código garante

- **Histórico imutável**: a tabela de auditoria tem gatilho no PostgreSQL que
  recusa UPDATE, DELETE e TRUNCATE.
- **Quem fez o quê**: toda alteração de modelos auditados grava usuário, IP,
  data/hora, campo, valor anterior, valor novo e motivo.
- **Nada é apagado**: usuários e registros são desativados ou cancelados.
- **Dado do ERP protegido**: campos de origem Sankhya só mudam pela sincronização.
- **Permissões no servidor**: cada rota exige a permissão do módulo/ação; ação
  não mapeada é negada.

## Fases

- [x] Fase 0: estrutura, login Google, perfis e permissões, auditoria, cliente Sankhya
- [x] Fase 1: importação de pedidos com itens, catálogo de produtos, fornecedores, Dashboard
- [x] Fase 2: follow-up, confronto pedido × recebimento × NF, criticidade, avisos, tarefas direcionadas
- [x] Fase 3: Vendor List, homologação, documentos, captação e metas
- [x] Fase 4: requisições, contratos e locações, entregas, calendário, rotinas
- [x] Fase 5: indicadores, ranking, metas, relatórios Excel/PDF
- [x] Fase 6: liberações e financeiro do Sankhya, conciliação, monitoramento, preparação para produção
  (falta a virada: uma semana de sincronização em produção sem divergências)

Dados de teste em homologação são sempre marcados como EXEMPLO.
