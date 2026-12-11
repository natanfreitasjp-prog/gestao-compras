#!/usr/bin/env bash
# Sobe API, rotinas (Celery) e telas. Roda sempre que o Codespace é aberto.
cd "$(dirname "$0")/.."

# Endereço público (encaminhado) das telas neste Codespace.
# 5173 = sistema real; 5174 = base de TESTES (banco separado, faixa vermelha "TESTE").
if [ -n "$CODESPACE_NAME" ]; then
  DOMINIO="${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}"
  ENDERECO="https://${CODESPACE_NAME}-5173.${DOMINIO}"
  ENDERECO_TESTE="https://${CODESPACE_NAME}-5174.${DOMINIO}"
  export ALLOWED_HOSTS="localhost,127.0.0.1,${CODESPACE_NAME}-5173.${DOMINIO},${CODESPACE_NAME}-5174.${DOMINIO}"
else
  ENDERECO="http://localhost:5173"
  ENDERECO_TESTE="http://localhost:5174"
fi
export CSRF_TRUSTED_ORIGINS="$ENDERECO,$ENDERECO_TESTE,http://localhost:5173,http://localhost:5174"
export CORS_ALLOWED_ORIGINS="$CSRF_TRUSTED_ORIGINS"
export FRONTEND_URL="$ENDERECO"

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
( source ../.devcontainer/ambiente-teste.sh && python manage.py migrate --noinput ) > /tmp/compras/migrate-teste.log 2>&1 \
  || { tail -20 /tmp/compras/migrate-teste.log; falhou "a atualização da base de testes falhou."; }

# Sistema real
nohup python manage.py runserver 0.0.0.0:8000 > /tmp/compras/api.log 2>&1 &
nohup celery -A config worker -l info -n real@%h > /tmp/compras/worker.log 2>&1 &
nohup celery -A config beat -l info --schedule /tmp/compras/beat > /tmp/compras/beat.log 2>&1 &
# Base de testes (banco e Redis próprios)
(
  source ../.devcontainer/ambiente-teste.sh
  export FRONTEND_URL="$ENDERECO_TESTE"
  nohup python manage.py runserver 0.0.0.0:8001 > /tmp/compras/api-teste.log 2>&1 &
  nohup celery -A config worker -l info -n teste@%h > /tmp/compras/worker-teste.log 2>&1 &
  nohup celery -A config beat -l info --schedule /tmp/compras/beat-teste > /tmp/compras/beat-teste.log 2>&1 &
)
cd ../frontend
VITE_API_PROXY=http://localhost:8001 nohup npx --no-install vite --host 0.0.0.0 --port 5174 --strictPort \
  > /tmp/compras/telas-teste.log 2>&1 &

echo ""
echo "=============================================================="
echo " Sistema REAL:      $ENDERECO"
echo " Base de TESTES:    $ENDERECO_TESTE  (faixa vermelha, dados fictícios)"
echo " Para criar o coordenador, abra outro terminal (+) e rode:"
echo "   ./criar-coordenador seu.email@empresa.com.br"
echo " Dados de teste (só na base de testes): ./carregar-dados-teste"
echo " Deixe este terminal aberto enquanto usa o sistema."
echo "=============================================================="
echo ""
exec npx --no-install vite --host 0.0.0.0 --port 5173
