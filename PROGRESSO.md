# Onde paramos (11/12/2026)

## Fases
- [x] **Fase 0**: estrutura, login Google, perfis e permissões, auditoria, cliente Sankhya (PR 1, na main)
- [x] **Fase 1**: importação de pedidos, catálogo de produtos, fornecedores, Dashboard (PR 2, na main)
- [x] **Fase 2**: follow-up, pedido × recebimento × NF, criticidade, avisos, tarefas direcionadas (PR 3, na main)
- [x] **Fase 3**: Vendor List, homologação, documentos, captação e metas (PR 4, na main)
- [x] **Fase 4**: requisições, contratos e locações, entregas, calendário, rotinas recorrentes (PR 5, na main)
- [x] **Fase 5**: indicadores, ranking, metas, 13 relatórios Excel/PDF (PR 6, na main)
- [x] **Fase 6**: liberações e financeiro do Sankhya, reimportação de um pedido, conciliação noturna,
  monitoramento com avisos, imagem de produção e guia de implantação (DEPLOY.md) (PR 7, na main).
- [x] **Codespaces**: o sistema roda no navegador pelo GitHub Codespaces (PRs 8 a 13), com
  `./criar-coordenador` e `./carregar-dados-teste`.
- [ ] **Modo manual (sem Sankhya)**: integração desligada (`SANKHYA_ATIVO=false`), cadastros básicos,
  produtos e pedidos digitados à mão, com aprovação e nota fiscal no próprio sistema. Em revisão.

## Decisões registradas
- **Por enquanto sem Sankhya** (11/12/2026): tudo é cadastrado à mão. A integração continua no código e
  volta com `SANKHYA_ATIVO=true`; até lá não roda nenhuma importação.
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
- **Financeiro**: liberar o acesso do usuário de integração ao TGFFIN e então `SANKHYA_LER_FINANCEIRO=true`.
- **Produção** (passo a passo em DEPLOY.md): conta Google Cloud com faturamento, domínio, credenciais
  de produção do Sankhya no Secret Manager, e o administrador do Workspace autorizar o login.

## Para retomar
1. Revisar o PR do modo manual e testar no Codespace (git pull e reiniciar o iniciar.sh).
2. Quando for usar o Sankhya: `SANKHYA_ATIVO=true` e testar no sandbox com as credenciais reais (`python manage.py verificar_implantacao --sankhya`).
3. Criar o ambiente no Google Cloud e fazer a virada (DEPLOY.md, seção 7).
