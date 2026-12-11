# Ambiente do GitHub Codespaces num contêiner só: Python 3.12, PostgreSQL, Redis
# e as bibliotecas do PDF. (Node 22 vem pela "feature" do devcontainer.json.)
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# A imagem base traz o repositório apt do Yarn, cuja chave de assinatura venceu
# em 23/01/2026; com ele, o "apt-get update" falha e o Codespace cai no modo de
# recuperação. O projeto não usa Yarn (usa npm), então o repositório sai.
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update && apt-get install -y --no-install-recommends \
      postgresql redis-server \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
