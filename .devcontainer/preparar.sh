#!/usr/bin/env bash
# Roda uma vez, quando o Codespace é criado: instala dependências e cria o .env.
set -e
cd /workspaces/gestao-compras

python -m pip install --upgrade pip -q
python -m pip install -q -r backend/requirements.txt -r backend/requirements-dev.txt
(cd frontend && npm ci --no-audit --no-fund)

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Arquivo .env criado a partir do .env.example."
fi
echo "Pronto. O sistema sobe sozinho em seguida."
