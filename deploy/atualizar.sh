#!/bin/sh
# Atualiza o sistema na VPS com o que está na branch main do GitHub.
# Rode como o usuário laje:  /srv/laje/app/deploy/atualizar.sh
set -eu
cd /srv/laje/app
git pull --ff-only origin main

/srv/laje/venv/bin/pip install -r backend/requirements-producao.txt

cd backend
/srv/laje/venv/bin/python manage.py migrate --noinput
/srv/laje/venv/bin/python manage.py collectstatic --noinput
/srv/laje/venv/bin/python manage.py check --deploy

sudo systemctl restart laje-api
echo "Atualizado. Confira: sudo systemctl status laje-api"
