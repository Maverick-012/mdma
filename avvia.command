#!/bin/sh
# Avvio di MDMA su Mac: doppio clic su questo file.
cd "$(dirname "$0")" || exit 1
sh ./avvia.sh "$@"
status=$?
if [ "$status" -ne 0 ]; then
    printf 'Premi Invio per chiudere.'
    read -r _
fi
exit "$status"
