#!/usr/bin/env bash
# Cria na base de TESTES os mesmos coordenadores da base real, para entrar com o mesmo e-mail.
cd "$(dirname "$0")/../backend"
emails=$(python manage.py shell --no-imports -c "
from contas.models import Usuario
print(' '.join(Usuario.objects.filter(is_active=True, perfil__codigo='coordenador').values_list('email', flat=True)))
" 2>/dev/null | tr ' ' '\n' | grep '@')
source ../.devcontainer/ambiente-teste.sh
for e in $emails; do
  python manage.py criar_coordenador "$e" > /dev/null && echo "    coordenador na base de testes: $e"
done
