# Variáveis da base de TESTES (use com "source"). Ela tem banco próprio (compras_teste) e
# Redis próprio (base 1), então nada do que acontece nela aparece na base real.
export DATABASE_URL="postgres://compras:compras@localhost:5432/compras_teste"
export REDIS_URL="redis://localhost:6379/1"
export AMBIENTE_TESTE=true
