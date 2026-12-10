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
| Hospedagem prevista | Google Cloud (Cloud Run, Cloud SQL, Cloud Storage) |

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

### Opção 1: Docker (recomendado)

1. Instale o Docker Desktop.
2. Copie `.env.example` para `.env` e preencha (pelo menos `GOOGLE_ALLOWED_DOMAINS`).
3. `docker compose up --build`
4. Crie o primeiro coordenador:
   `docker compose exec api python manage.py criar_coordenador seu.email@empresa.com.br --nome Seu --sobrenome Nome`
5. Abra http://localhost:5173

### Opção 2: sem Docker

Requer Python 3.12+, Node 22+, PostgreSQL 16 e Redis rodando localmente.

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

### Dados de exemplo

Para ver as telas sem o Sankhya (somente com `DEBUG=true`):

```bash
python manage.py carregar_exemplo
```

Tudo fica marcado como EXEMPLO (nomes, e-mails @exemplo.com.br e selo nas telas). O comando
também cria follow-ups, tarefas e avisos de EXEMPLO.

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
- [ ] Fase 4: requisições, contratos e locações, entregas, calendário
- [ ] Fase 5: indicadores, ranking, relatórios Excel/PDF
- [ ] Fase 6: requisições, aprovações e financeiro do Sankhya, conciliação, monitoramento

Dados de teste em homologação são sempre marcados como EXEMPLO.
