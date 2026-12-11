#!/usr/bin/env bash
# Liga o PostgreSQL e o Redis do próprio Codespace (eles param quando o Codespace dorme).
# Não usa sudo: o banco é do próprio usuário (criado na montagem do contêiner).
if ! pg_isready -h localhost -q; then
  /usr/local/pgbin/pg_ctl -D "$HOME/pgdata" -o "-k /tmp" -l /tmp/postgres.log -w start > /dev/null
fi
redis-cli ping > /dev/null 2>&1 || redis-server --daemonize yes --dir /tmp > /dev/null
for i in $(seq 1 30); do
  if pg_isready -h localhost -q; then
    # Base de TESTES (separada da real): cria na primeira vez.
    psql -h localhost -U compras -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='compras_teste'" | grep -q 1 \
      || createdb -h localhost -U compras compras_teste
    exit 0
  fi
  sleep 1
done
echo "ERRO: o banco (PostgreSQL) não ligou. Últimas linhas do registro:"
tail -20 /tmp/postgres.log 2>/dev/null
exit 1
