# Onde paramos (10/12/2026)

## Fases
- [x] **Fase 0**: estrutura, login Google, perfis e permissões, auditoria, cliente Sankhya (PR 1, na main)
- [x] **Fase 1**: importação de pedidos, catálogo de produtos, fornecedores, Dashboard (PR 2, na main)
- [x] **Fase 2**: follow-up, pedido × recebimento × NF, criticidade, avisos, tarefas direcionadas (PR 3, na main)
- [x] **Fase 3**: Vendor List, homologação, documentos, captação e metas (PR 4, na main)
- [ ] **Fase 4**: requisições, contratos e locações, entregas, calendário, rotinas recorrentes.
  Pronta e **em revisão no [PR 5](https://github.com/natanfreitasjp-prog/gestao-compras/pull/5)**
  (branch `fase-4-complementar`, base `main`, sem conflitos, 104 testes passando).
- [ ] **Fase 5**: indicadores por colaborador, ranking, metas, 13 relatórios Excel/PDF. **Próximo passo**, ainda não iniciada.
- [ ] **Fase 6**: requisições, aprovações e financeiro do Sankhya, conciliação noturna, monitoramento, virada para produção.

## Pergunta em aberto
- **Requisições "da obra" do comprador**: o cadastro ainda não liga comprador a obra. Por enquanto o
  comprador vê as requisições atribuídas a ele e as das obras em que já é comprador de algum pedido.
  Confirmar se está bom ou se é melhor cadastrar as obras de cada comprador.

## Pendências de configuração (no `.env` do servidor, nunca no chat nem no Git)
- **Sankhya**: preencher `SANKHYA_CLIENT_ID`, `SANKHYA_CLIENT_SECRET` e `SANKHYA_X_TOKEN`, testar em
  Integração Sankhya > Testar conexão e rodar a primeira sincronização. Até lá as telas usam dados de EXEMPLO.
- **E-mail dos avisos**: preencher `EMAIL_HOST`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (SMTP da empresa).
  Sem isso os e-mails só aparecem no console.
- Login Google: `GOOGLE_CLIENT_ID` e `GOOGLE_ALLOWED_DOMAINS`.

## Para retomar
1. Revisar o PR 5. Se estiver de acordo, juntar na main.
2. Responder a pergunta sobre requisições por obra.
3. Começar a Fase 5.
