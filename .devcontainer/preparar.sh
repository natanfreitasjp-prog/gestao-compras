#!/usr/bin/env bash
# Roda uma vez, quando o Codespace é criado: banco, dependências e .env.
set -e
cd "$(dirname "$0")/.."

bash .devcontainer/servicos.sh
sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='compras'" | grep -q 1 \
  || sudo -u postgres psql -c "CREATE USER compras WITH PASSWORD 'compras' CREATEDB;"
sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='compras'" | grep -q 1 \
  || sudo -u postgres createdb -O compras compras

python -m pip install -q -r backend/requirements.txt -r backend/requirements-dev.txt
(cd frontend && npm ci --no-audit --no-fund)

[ -f .env ] || { cp .env.example .env; echo "Arquivo .env criado a partir do .env.example."; }
echo "Pronto. O sistema sobe sozinho em seguida."
