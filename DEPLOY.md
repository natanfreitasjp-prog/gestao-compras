# Implantação em produção (Google Cloud)

Este guia descreve a virada para produção no Google Cloud, como previsto no
planejamento. A mesma imagem (o `Dockerfile` na raiz) roda quatro papéis:

| Papel | Onde roda | Comando |
| --- | --- | --- |
| API + telas | Cloud Run (serviço `compras-web`) | padrão da imagem (gunicorn) |
| Worker do Celery | Cloud Run worker pool `compras-worker`, 1 instância | `celery -A config worker -l info` |
| Agendador (beat) | Cloud Run worker pool `compras-beat`, exatamente 1 instância | `celery -A config beat -l info --schedule /tmp/beat` |
| Migrações | Cloud Run job `compras-migrar` | `python manage.py migrate` |

Serviços de apoio: Cloud SQL (PostgreSQL 16) com backup automático, Memorystore
(Redis), um bucket privado no Cloud Storage para os documentos de fornecedores,
Secret Manager para todas as chaves e Artifact Registry para a imagem.

> Segredos (chaves do Sankhya, senha do banco, `DJANGO_SECRET_KEY`, senha do
> e-mail) ficam **só no Secret Manager**. Nunca no chat, no Git ou em arquivos
> da imagem.

## 1. Pré-requisitos (feitos pela empresa)

- Conta Google Cloud da empresa com faturamento ativo e um projeto (ex.: `compras-tce`).
- Administrador do Google Workspace autorizando o app de login (tela de consentimento OAuth interna).
- Credenciais de **produção** do Sankhya geradas no Portal do Desenvolvedor
  (Client ID, Client Secret) e o X-Token em Configurações Gateway, com o
  usuário de integração somente leitura.
- Domínio do sistema (ex.: `compras.empresa.com.br`) e acesso ao DNS.

## 2. Infraestrutura (uma vez)

```bash
PROJETO=compras-tce
REGIAO=southamerica-east1          # São Paulo
gcloud config set project $PROJETO
gcloud services enable run.googleapis.com sqladmin.googleapis.com redis.googleapis.com \
  secretmanager.googleapis.com artifactregistry.googleapis.com storage.googleapis.com

# Conta de serviço que roda tudo
gcloud iam service-accounts create compras-app
SA=compras-app@$PROJETO.iam.gserviceaccount.com
for papel in roles/cloudsql.client roles/secretmanager.secretAccessor; do
  gcloud projects add-iam-policy-binding $PROJETO --member=serviceAccount:$SA --role=$papel
done

# Banco (backup diário + recuperação a um ponto no tempo)
gcloud sql instances create compras-db --database-version=POSTGRES_16 --region=$REGIAO \
  --tier=db-custom-1-3840 --backup-start-time=04:00 --enable-point-in-time-recovery
gcloud sql databases create compras --instance=compras-db
gcloud sql users create compras --instance=compras-db --password='<gere uma senha forte>'

# Redis (fila e agendamentos), acessível pela rede padrão
gcloud redis instances create compras-redis --size=1 --region=$REGIAO --network=default

# Bucket privado para documentos de fornecedores
gcloud storage buckets create gs://$PROJETO-documentos --location=$REGIAO --uniform-bucket-level-access
gcloud storage buckets add-iam-policy-binding gs://$PROJETO-documentos \
  --member=serviceAccount:$SA --role=roles/storage.objectAdmin

# Registro da imagem
gcloud artifacts repositories create compras --repository-format=docker --location=$REGIAO
```

## 3. Segredos

Crie um segredo para cada valor sensível (o valor é digitado no terminal, não fica em arquivo):

```bash
for s in DJANGO_SECRET_KEY DATABASE_URL SANKHYA_CLIENT_ID SANKHYA_CLIENT_SECRET SANKHYA_X_TOKEN EMAIL_HOST_PASSWORD; do
  printf "Valor de $s: "; read -rs v; echo
  printf '%s' "$v" | gcloud secrets create $s --data-file=-
done
```

- `DJANGO_SECRET_KEY`: gere com `python -c "import secrets; print(secrets.token_urlsafe(50))"`.
- `DATABASE_URL`: `postgres://compras:<senha>@/compras?host=/cloudsql/<PROJETO>:<REGIAO>:compras-db`.

## 4. Imagem

```bash
IMAGEM=$REGIAO-docker.pkg.dev/$PROJETO/compras/app:$(git rev-parse --short HEAD)
gcloud builds submit --tag $IMAGEM .
```

## 5. Variáveis comuns

```bash
REDIS_IP=$(gcloud redis instances describe compras-redis --region=$REGIAO --format='value(host)')
DOMINIO=compras.empresa.com.br
ENV="DEBUG=false,SANKHYA_ENV=producao,SANKHYA_LER_FINANCEIRO=false,\
ALLOWED_HOSTS=$DOMINIO,CSRF_TRUSTED_ORIGINS=https://$DOMINIO,CORS_ALLOWED_ORIGINS=https://$DOMINIO,\
FRONTEND_URL=https://$DOMINIO,GOOGLE_CLIENT_ID=<id do cliente OAuth>,GOOGLE_ALLOWED_DOMAINS=empresa.com.br,\
GS_BUCKET_NAME=$PROJETO-documentos,REDIS_URL=redis://$REDIS_IP:6379/0,\
EMAIL_HOST=<smtp>,EMAIL_HOST_USER=<usuário>,DEFAULT_FROM_EMAIL=Compras <nao-responda@empresa.com.br>"
SEGREDOS="DJANGO_SECRET_KEY=DJANGO_SECRET_KEY:latest,DATABASE_URL=DATABASE_URL:latest,\
SANKHYA_CLIENT_ID=SANKHYA_CLIENT_ID:latest,SANKHYA_CLIENT_SECRET=SANKHYA_CLIENT_SECRET:latest,\
SANKHYA_X_TOKEN=SANKHYA_X_TOKEN:latest,EMAIL_HOST_PASSWORD=EMAIL_HOST_PASSWORD:latest"
COMUM="--region=$REGIAO --service-account=$SA --set-cloudsql-instances=$PROJETO:$REGIAO:compras-db \
--network=default --subnet=default --vpc-egress=private-ranges-only"
```

## 6. Migrações, API e rotinas

```bash
# Migrações (rode a cada nova versão, antes de atualizar a API)
gcloud run jobs deploy compras-migrar --image=$IMAGEM $COMUM --set-env-vars="$ENV" --set-secrets="$SEGREDOS" \
  --command=python --args=manage.py,migrate
gcloud run jobs execute compras-migrar --region=$REGIAO --wait

# API + telas
gcloud run deploy compras-web --image=$IMAGEM $COMUM --set-env-vars="$ENV" --set-secrets="$SEGREDOS" \
  --allow-unauthenticated --min-instances=1 --memory=1Gi

# Worker e agendador (uma instância cada; o beat NUNCA pode ter duas)
gcloud run worker-pools deploy compras-worker --image=$IMAGEM $COMUM --set-env-vars="$ENV" --set-secrets="$SEGREDOS" \
  --instances=1 --command=celery --args=-A,config,worker,-l,info
gcloud run worker-pools deploy compras-beat --image=$IMAGEM $COMUM --set-env-vars="$ENV" --set-secrets="$SEGREDOS" \
  --instances=1 --command=celery --args=-A,config,beat,-l,info,--schedule,/tmp/beat
```

Depois, mapeie o domínio para o serviço `compras-web` (Cloud Run > Gerenciar domínios
personalizados ou um balanceador HTTPS) e, no cliente OAuth do Google, cadastre
`https://compras.empresa.com.br` em "Origens JavaScript autorizadas".

## 7. Virada (checklist)

1. **Verificação**: rode o job com o comando de verificação e corrija tudo que
   aparecer com ✖:
   ```bash
   gcloud run jobs deploy compras-verificar --image=$IMAGEM $COMUM --set-env-vars="$ENV" --set-secrets="$SEGREDOS" \
     --command=python --args=manage.py,verificar_implantacao,--sankhya
   gcloud run jobs execute compras-verificar --region=$REGIAO --wait   # veja o resultado nos logs do job
   ```
2. **Coordenador**: `python manage.py criar_coordenador seu.email@empresa.com.br` (pelo mesmo tipo de job).
3. **TOPs**: confira em Integração Sankhya > TOPs as TOPs de pedido, nota de entrada e requisição.
4. **Primeira carga**: em Integração Sankhya, "Sincronizar tudo" (completa). Acompanhe no monitoramento.
5. **Conciliação**: clique em "Conciliar agora" e confira se termina "Sem divergências".
6. **Usuários**: cadastre os compradores com o código de vendedor/comprador do Sankhya.
7. **Financeiro**: depois de liberar o acesso do usuário de integração ao TGFFIN,
   mude `SANKHYA_LER_FINANCEIRO=true` e reimplante.
8. **Critério de aceite da Fase 6**: uma semana de sincronização em produção sem
   divergências, conferida no histórico de conciliações da tela de Integração.

## 8. Operação

- **Saúde**: `https://<domínio>/api/saude/` responde 200 com o banco acessível.
  A tela Integração Sankhya mostra banco, Redis, o sinal das rotinas agendadas
  (a cada 5 min) e a situação de cada rotina de sincronização.
- **Avisos**: depois de 3 falhas seguidas de uma rotina, ou se a conciliação
  terminar com divergência ou falhar, os coordenadores recebem aviso no sino e por e-mail.
- **Backup**: automático no Cloud SQL (diário, com recuperação a um ponto no tempo).
  Os documentos ficam no bucket; ative o versionamento do bucket se quiser
  proteção contra exclusão acidental.
- **Nova versão**: gere a imagem, rode `compras-migrar` e atualize `compras-web`,
  `compras-worker` e `compras-beat` com a nova imagem.
- **Voltar uma versão**: no Cloud Run, direcione o tráfego de `compras-web` para a
  revisão anterior (migrações do sistema só adicionam colunas e tabelas, então a
  versão anterior continua funcionando).
