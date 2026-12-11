# Ambiente do GitHub Codespaces num contêiner só: Python 3.12, PostgreSQL, Redis
# e as bibliotecas do PDF. (Node 22 vem pela "feature" do devcontainer.json.)
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
      postgresql redis-server \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
