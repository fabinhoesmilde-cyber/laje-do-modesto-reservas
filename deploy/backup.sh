#!/bin/sh
# Backup do banco da Laje do Modesto. Guarda os últimos 14 dias em
# /srv/backup. Roda como o usuário postgres (laje-backup.service).
set -eu
# Os arquivos têm nome, CPF e telefone dos clientes: só o dono (postgres)
# pode ler a pasta e os arquivos.
umask 077
PASTA=/srv/backup
BANCO=laje_do_modesto
DIAS=14

mkdir -p "$PASTA"
chmod 700 "$PASTA"
# Os códigos de visita do dia ficam de fora: são apagados no dia seguinte e
# não podem continuar guardados no backup (docs/02, RN-606).
pg_dump -Fc --exclude-table-data='visitas_marcadodia' \
    --exclude-table-data='visitas_segredododia' "$BANCO" > "$PASTA/laje_$(date +%F).dump"
find "$PASTA" -name 'laje_*.dump' -mtime +"$DIAS" -delete
