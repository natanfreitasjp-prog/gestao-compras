#!/usr/bin/env bash
# Liga o PostgreSQL e o Redis do próprio Codespace (eles param quando o Codespace dorme).
# Não usa sudo: o banco é do próprio usuário (criado na montagem do contêiner).
if ! pg_isready -h localhost -q; then
  /usr/local/pgbin/pg_ctl -D "$HOME/pgdata" -o "-k /tmp" -l /tmp/postgres.log -w start > /dev/null
fi
redis-cli ping > /dev/null 2>&1 || redis-server --daemonize yes --dir /tmp > /dev/null
for i in $(seq 1 30); do
  pg_isready -h localhost -q && exit 0
  sleep 1
done
echo "ERRO: o banco (PostgreSQL) não ligou. Últimas linhas do registro:"
tail -20 /tmp/postgres.log 2>/dev/null
exit 1
