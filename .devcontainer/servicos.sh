#!/usr/bin/env bash
# Liga o PostgreSQL e o Redis do próprio Codespace (eles param quando o Codespace dorme).
sudo service postgresql start || sudo pg_ctlcluster --skip-systemctl-redirect "$(ls /etc/postgresql | head -1)" main start || true
redis-cli ping > /dev/null 2>&1 || redis-server --daemonize yes > /dev/null
for i in $(seq 1 60); do
  pg_isready -h localhost -q && exit 0
  sleep 1
done
echo "ERRO: o PostgreSQL não ligou em 60 segundos. Situação:"
sudo service postgresql status
ls /etc/postgresql/*/ 2>/dev/null
sudo tail -20 /var/log/postgresql/*.log 2>/dev/null
exit 1
