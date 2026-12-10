# Onde paramos (10/12/2026)

## Fases
- [x] **Fase 0**: estrutura, login Google, perfis e permissões, auditoria, cliente Sankhya (PR 1, na main)
- [x] **Fase 1**: importação de pedidos, catálogo de produtos, fornecedores, Dashboard (PR 2, na main)
- [x] **Fase 2**: follow-up, pedido × recebimento × NF, criticidade, avisos, tarefas direcionadas (PR 3, na main)
- [x] **Fase 3**: Vendor List, homologação, documentos, captação e metas (PR 4, na main)
- [x] **Fase 4**: requisições, contratos e locações, entregas, calendário, rotinas recorrentes (PR 5, na main)
- [ ] **Fase 5**: nota e ranking dos compradores com pesos configuráveis, metas individuais e coletivas,
  evolução semanal, os 13 relatórios com prévia na tela e exportação em Excel e PDF.
  Pronta e **em revisão** (branch `fase-5-indicadores`, base `main`).
- [ ] **Fase 6**: requisições, aprovações e financeiro do Sankhya, conciliação noturna, monitoramento, virada para produção.

## Decisões registradas
- **Requisições "da obra" do comprador**: mantida a regra atual. O comprador vê as requisições atribuídas
  a ele e as das obras em que é comprador de algum pedido.
- **Nota de desempenho**: pesos padrão follow-ups em dia 25, tarefas no prazo 20, qualidade do follow-up 15,
  entregas no prazo 15, atrasos tratados 15, previsão confiável 10. O coordenador muda em Desempenho > Pesos da nota.

## Pendências de configuração (no `.env` do servidor, nunca no chat nem no Git)
- **Sankhya**: preencher `SANKHYA_CLIENT_ID`, `SANKHYA_CLIENT_SECRET` e `SANKHYA_X_TOKEN`, testar em
  Integração Sankhya > Testar conexão e rodar a primeira sincronização. Até lá as telas usam dados de EXEMPLO.
- **E-mail dos avisos**: preencher `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (SMTP da empresa).
  Sem isso os e-mails só aparecem no console.
- Login Google: `GOOGLE_CLIENT_ID` e `GOOGLE_ALLOWED_DOMAINS`.

## Para retomar
1. Revisar o PR da Fase 5. Se estiver de acordo, juntar na main.
2. Começar a Fase 6.
