#!/usr/bin/env bash
# Liga o PostgreSQL e o Redis do próprio Codespace (eles param quando o Codespace dorme).
sudo service postgresql start > /dev/null
redis-cli ping > /dev/null 2>&1 || redis-server --daemonize yes > /dev/null
until pg_isready -h localhost -q; do sleep 1; done
