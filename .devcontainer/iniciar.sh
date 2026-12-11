#!/usr/bin/env bash
# Sobe API, rotinas (Celery) e telas. Roda sempre que o Codespace é aberto.
cd "$(dirname "$0")/.."

# Endereço público (encaminhado) das telas neste Codespace.
if [ -n "$CODESPACE_NAME" ]; then
  ENDERECO="https://${CODESPACE_NAME}-5173.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  export ALLOWED_HOSTS="localhost,127.0.0.1,${CODESPACE_NAME}-5173.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  export CSRF_TRUSTED_ORIGINS="$ENDERECO,http://localhost:5173"
  export CORS_ALLOWED_ORIGINS="$ENDERECO,http://localhost:5173"
  export FRONTEND_URL="$ENDERECO"
else
  ENDERECO="http://localhost:5173"
fi

# Se já estiver rodando (outra aba do Codespace), não sobe de novo.
if curl -s -o /dev/null http://localhost:8000/api/saude/; then
  echo "O sistema já está rodando em $ENDERECO"
  exit 0
fi

mkdir -p /tmp/compras
falhou() { echo ""; echo "ERRO: $*"; echo "Mande um print desta tela."; exit 1; }

echo ">>> Ligando o banco e o Redis..."
bash .devcontainer/servicos.sh || falhou "o banco não ligou."
python -c "import django" 2>/dev/null \
  || falhou "as bibliotecas do Python não estão instaladas: este Codespace foi criado com uma versão antiga. Apague-o e crie um novo."
if [ ! -d frontend/node_modules/vite ] || [ ! -f .env ]; then
  bash .devcontainer/preparar.sh || falhou "a instalação das telas não terminou."
fi
cd backend
echo ">>> Atualizando o banco..."
python manage.py migrate --noinput > /tmp/compras/migrate.log 2>&1 \
  || { tail -20 /tmp/compras/migrate.log; falhou "a atualização do banco falhou."; }

nohup python manage.py runserver 0.0.0.0:8000 > /tmp/compras/api.log 2>&1 &
nohup celery -A config worker -l info > /tmp/compras/worker.log 2>&1 &
nohup celery -A config beat -l info --schedule /tmp/compras/beat > /tmp/compras/beat.log 2>&1 &
cd ../frontend

echo ""
echo "=============================================================="
echo " Sistema de Compras: $ENDERECO"
echo " Para criar o coordenador, abra outro terminal (+) e rode:"
echo "   ./criar-coordenador seu.email@empresa.com.br"
echo " Deixe este terminal aberto enquanto usa o sistema."
echo "=============================================================="
echo ""
exec npx --no-install vite --host 0.0.0.0 --port 5173
