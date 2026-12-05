# Deploy

# Laje do Modesto Reservas

## Objetivo

Passo a passo para publicar o sistema com segurança. Tudo o que muda entre
o computador de desenvolvimento e o servidor fica no arquivo `backend/.env`
(modelo em `backend/.env.example`). O código é o mesmo nos dois lugares.

---

# Como o sistema é montado

| Parte | Desenvolvimento | Produção |
| --- | --- | --- |
| API (Django) | `python manage.py runserver` | Gunicorn (Linux) ou Waitress (Windows) atrás do Nginx |
| Páginas (`frontend/`) | Live Server, porta 5500 | Arquivos estáticos servidos pelo Nginx |
| Banco | SQLite (`backend/db.sqlite3`) | PostgreSQL |
| E-mail | Aparece no terminal | SMTP real |
| Pagamento | `PAGAMENTO_ONLINE_ATIVO=False` ou token de teste | Token de produção do Mercado Pago |
| HTTPS | Não | Sim (`USAR_HTTPS=True`) |

O endereço da API usado pelas páginas fica em `frontend/js/config.js`.
Em produção, defina `window.LAJE_API_URL` antes de carregar `config.js`, ou
ajuste o valor padrão desse arquivo.

---

# 1. Variáveis do `.env` em produção

Copie `backend/.env.example` para `backend/.env` no servidor e preencha.
O mínimo:

```ini
SECRET_KEY=<gerada, ver abaixo>
DEBUG=False
ALLOWED_HOSTS=api.seudominio.com.br
CORS_ALLOWED_ORIGINS=https://seudominio.com.br
CSRF_TRUSTED_ORIGINS=https://api.seudominio.com.br
FRONTEND_URL=https://seudominio.com.br

USAR_HTTPS=True
ATRAS_DE_PROXY=True
SECURE_HSTS_SECONDS=3600

DB_ENGINE=postgresql
DB_NAME=laje_do_modesto
DB_USER=laje
DB_PASSWORD=<senha forte>
DB_HOST=localhost
DB_PORT=5432

CACHE_NO_BANCO=True
LOG_ARQUIVO=/var/log/laje/laje.log

EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.seuprovedor.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=...
EMAIL_HOST_PASSWORD=...
DEFAULT_FROM_EMAIL=Laje do Modesto <reservas@seudominio.com.br>

PAGAMENTO_ONLINE_ATIVO=True
MERCADOPAGO_ACCESS_TOKEN=<token de PRODUÇÃO>
MERCADOPAGO_WEBHOOK_SECRET=<assinatura do webhook>
```

Gerar a `SECRET_KEY`:

```bash
python -c "from django.core.management.utils import get_random_secret_key as g; print(g())"
```

**Nunca** envie o `.env` para o GitHub (o `.gitignore` já bloqueia).

### Sobre o HSTS

Com `USAR_HTTPS=True`, o navegador passa a só aceitar HTTPS no domínio pelo
tempo de `SECURE_HSTS_SECONDS`. Comece com `3600` (1 hora). Depois de uma
semana sem problemas, suba para `31536000` (1 ano).
`SECURE_HSTS_INCLUDE_SUBDOMAINS` só deve ser ligado se **todos** os
subdomínios tiverem HTTPS: não dá para desfazer rápido. Por isso o
`check --deploy` continua avisando sobre ele e sobre o "preload"; isso é
proposital.

---

# 2. Banco PostgreSQL

No servidor (ou no computador, para testar), como administrador do
PostgreSQL:

```sql
CREATE USER laje WITH PASSWORD 'senha-forte';
CREATE DATABASE laje_do_modesto OWNER laje ENCODING 'UTF8';
```

Com `DB_ENGINE=postgresql` e as variáveis `DB_*` no `.env`:

```bash
python manage.py migrate
python manage.py createcachetable      # por causa do CACHE_NO_BANCO=True
python manage.py createsuperuser       # administrador do painel
```

### Levar os dados do SQLite para o PostgreSQL

1. Com o `.env` ainda apontando para o SQLite, exporte:

   ```bash
   python manage.py dumpdata --natural-foreign --natural-primary \
       --exclude contenttypes --exclude auth.permission \
       --exclude admin.logentry --exclude sessions \
       --indent 2 -o dados.json
   ```

   **No Windows**, rode antes `set PYTHONUTF8=1` (cmd) ou
   `$env:PYTHONUTF8=1` (PowerShell). Sem isso o arquivo sai na codificação
   do Windows e o `loaddata` falha nos acentos.

2. Troque o `.env` para o PostgreSQL (`DB_ENGINE=postgresql` e `DB_*`).
3. `python manage.py migrate` no banco vazio.
4. As migrações já criam dois status (`AGUARDANDO_PAGAMENTO` e `EXPIRADA`)
   com números diferentes dos do SQLite. Com o banco ainda vazio, apague-os
   para os números voltarem iguais aos de antes:

   ```bash
   python manage.py shell -c "from reservas.models import StatusReserva; StatusReserva.objects.all().delete()"
   ```

5. Importe: `python manage.py loaddata dados.json`
6. Confira: `python manage.py check` e abra o painel.
7. Guarde o `db.sqlite3` antigo como cópia de segurança.

Para voltar ao SQLite basta tirar `DB_ENGINE` do `.env`.

---

# 3. Arquivos e servidor

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput   # arquivos do /admin do Django
python manage.py check --deploy
```

Servidor de aplicação (Linux):

```bash
pip install gunicorn
gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 3
```

O Nginx recebe o HTTPS, serve a pasta `frontend/` e `backend/staticfiles/`,
e repassa `/api/` e `/admin/` para o Gunicorn com o cabeçalho
`X-Forwarded-Proto` (por isso `ATRAS_DE_PROXY=True`).

---

# 4. Tarefas automáticas (obrigatório)

Agende para rodar **a cada 5 minutos**:

```bash
python manage.py tarefas_periodicas
```

Ela faz duas coisas:

1. Confere no Mercado Pago as cobranças pendentes, caso o aviso do webhook
   tenha se perdido.
2. Expira reservas e pedidos de alteração que passaram do prazo de
   pagamento, liberando a data.

Linux (cron, `crontab -e`):

```cron
*/5 * * * * cd /srv/laje/backend && /srv/laje/venv/bin/python manage.py tarefas_periodicas >> /var/log/laje/tarefas.log 2>&1
```

Windows (Agendador de Tarefas), num PowerShell como administrador:

```powershell
$acao = New-ScheduledTaskAction -Execute "C:\caminho\backend\venv\Scripts\python.exe" -Argument "manage.py tarefas_periodicas" -WorkingDirectory "C:\caminho\backend"
$gatilho = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName "Laje - tarefas periodicas" -Action $acao -Trigger $gatilho
```

O comando antigo `expirar_reservas` continua funcionando, mas não confere
os pagamentos; use o novo.

---

# 5. Mercado Pago

1. No painel do Mercado Pago, em **Suas integrações > Webhooks**, cadastre
   `https://api.seudominio.com.br/api/pagamentos/webhook/` com o evento
   **Order**.
2. Copie a **assinatura secreta** para `MERCADOPAGO_WEBHOOK_SECRET`.
3. Use o **Access Token de produção** (não o de teste).
4. Faça uma reserva real de valor baixo e confira: reserva confirmada,
   e-mail recebido, pagamento no painel. Depois cancele pelo painel com
   devolução integral.

---

# 6. Registro de erros (logs)

* Sempre aparecem no terminal / saída do serviço.
* Com `LOG_ARQUIVO`, também vão para o arquivo (5 arquivos de até 5 MB).
* `LOG_NIVEL=INFO` (padrão) registra confirmações, devoluções e a conferência
  periódica. Use `WARNING` para registrar só problemas.
* Erros 500 do Django aparecem com o rastro completo.

O que olhar com frequência: avisos `pagamentos` com `ERROR` (assinatura
inválida, valor divergente, falha no Mercado Pago).

---

# 7. Backup

PostgreSQL, todo dia (cron):

```cron
0 3 * * * pg_dump -U laje -Fc laje_do_modesto > /srv/backup/laje_$(date +\%F).dump
```

Guarde pelo menos 7 dias, e de vez em quando teste a volta:

```bash
pg_restore -U laje -d laje_teste --clean /srv/backup/laje_AAAA-MM-DD.dump
```

---

# Checklist antes de publicar

* [ ] `DEBUG=False` e `SECRET_KEY` nova.
* [ ] `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` e
      `FRONTEND_URL` com o domínio real.
* [ ] `CORS_ALLOW_ALL_ORIGINS` ausente ou `False`.
* [ ] HTTPS funcionando e `USAR_HTTPS=True`.
* [ ] PostgreSQL com `migrate` e `createcachetable` feitos.
* [ ] E-mail SMTP testado (cadastro de cliente e "esqueci a senha").
* [ ] Mercado Pago de produção, webhook cadastrado e testado.
* [ ] `tarefas_periodicas` agendada a cada 5 minutos.
* [ ] Backup diário agendado.
* [ ] `python manage.py check --deploy` sem avisos além dos de HSTS
      explicados acima.
* [ ] `frontend/js/config.js` apontando para a API de produção.

---

**Versão:** 2.0

**Status:** Pronto para seguir na publicação
