#!/usr/bin/env bash
# Roda quando o Codespace é criado: instala as bibliotecas das telas e cria o .env.
# (Banco e bibliotecas do Python já vêm prontos na imagem.) Leva 1 a 2 minutos.
set -e
cd "$(dirname "$0")/.."
etapa() { echo ""; echo ">>> [$(date +%H:%M:%S)] $*"; }

etapa "1/2 Instalando as bibliotecas das telas (1 a 2 minutos)"
(cd frontend && npm ci --no-audit --no-fund)

etapa "2/2 Criando o arquivo de configuração .env"
[ -f .env ] || cp .env.example .env
etapa "Pronto. O sistema sobe sozinho em seguida."
