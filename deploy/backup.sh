#!/bin/sh
# Backup do banco da Laje do Modesto. Guarda os últimos 14 dias em
# /srv/backup. Roda como o usuário postgres (laje-backup.service).
set -eu
PASTA=/srv/backup
BANCO=laje_do_modesto
DIAS=14

mkdir -p "$PASTA"
pg_dump -Fc "$BANCO" > "$PASTA/laje_$(date +%F).dump"
find "$PASTA" -name 'laje_*.dump' -mtime +"$DIAS" -delete
