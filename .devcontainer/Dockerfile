# Ambiente do GitHub Codespaces num contêiner só: Python 3.12 com as bibliotecas
# do projeto, PostgreSQL, Redis e as bibliotecas do PDF. Tudo que precisa de
# administrador é feito aqui, na montagem; depois nada usa sudo.
# (Node 22 vem pela "feature" do devcontainer.json.)
FROM mcr.microsoft.com/devcontainers/python:1-3.12-bookworm

# A imagem base traz o repositório apt do Yarn, cuja chave de assinatura venceu
# em 23/01/2026; com ele, o "apt-get update" falha. O projeto usa npm, não Yarn.
RUN rm -f /etc/apt/sources.list.d/yarn.list \
    && apt-get update && apt-get install -y --no-install-recommends \
      postgresql redis-server \
      libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Bibliotecas do Python já instaladas na imagem.
COPY backend/requirements.txt backend/requirements-dev.txt /tmp/requisitos/
RUN pip install --no-cache-dir -r /tmp/requisitos/requirements.txt -r /tmp/requisitos/requirements-dev.txt

# Banco próprio do usuário vscode (sem senha, só acessível de dentro do Codespace),
# já com o banco "compras" criado.
RUN set -e; PGBIN="$(ls -d /usr/lib/postgresql/*/bin | head -1)"; \
    ln -s "$PGBIN" /usr/local/pgbin; \
    install -d -o vscode -g vscode /home/vscode/pgdata; \
    su vscode -c "/usr/local/pgbin/initdb -D /home/vscode/pgdata -U compras --auth=trust -E UTF8 --locale=C.UTF-8" > /dev/null; \
    su vscode -c "/usr/local/pgbin/pg_ctl -D /home/vscode/pgdata -o '-k /tmp' -w start"; \
    su vscode -c "/usr/local/pgbin/createdb -h /tmp -U compras compras"; \
    su vscode -c "/usr/local/pgbin/pg_ctl -D /home/vscode/pgdata -w stop"
