#!/bin/sh
cd "$(dirname "$0")" || exit 1
PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"
export PATH
if command -v python3 >/dev/null 2>&1; then
    python3 start.py && exit 0
else
    echo "Instale o Python 3.9 ou mais recente para abrir o Reels Lab."
fi
printf 'Pressione Enter para fechar. '
read -r resposta
exit 1
