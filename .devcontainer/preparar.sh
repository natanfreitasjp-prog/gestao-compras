#!/usr/bin/env bash
# Roda uma vez, quando o Codespace é criado: banco, dependências e .env.
# Leva uns 3 a 6 minutos. Cada etapa avisa quando começa.
set -e
cd "$(dirname "$0")/.."
etapa() { echo ""; echo ">>> [$(date +%H:%M:%S)] $*"; }

etapa "1/4 Ligando o banco (PostgreSQL) e o Redis"
bash .devcontainer/servicos.sh
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='compras'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE USER compras WITH PASSWORD 'compras' CREATEDB;"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='compras'" | grep -q 1 \
  || sudo -u postgres createdb -O compras compras

etapa "2/4 Instalando as bibliotecas do Python (2 a 4 minutos)"
python -m pip install --progress-bar off -r backend/requirements.txt -r backend/requirements-dev.txt

etapa "3/4 Instalando as bibliotecas das telas (1 a 2 minutos)"
(cd frontend && npm ci --no-audit --no-fund)

etapa "4/4 Criando o arquivo de configuração .env"
[ -f .env ] || cp .env.example .env
etapa "Pronto. O sistema sobe sozinho em seguida."
