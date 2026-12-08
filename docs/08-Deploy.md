# Deploy

# Laje do Modesto Reservas

## Objetivo

Passo a passo para publicar o sistema com segurança. Tudo o que muda entre
o computador de desenvolvimento e o servidor fica no arquivo `backend/.env`
(modelo em `backend/.env.example`). O código é o mesmo nos dois lugares.

**Hospedagem escolhida:** VPS da Hostinger, com site e API no mesmo
domínio. O passo a passo, na ordem, está em
[09-Hostinger.md](09-Hostinger.md), e os arquivos do servidor em `deploy/`.
Os exemplos abaixo com `api.seudominio.com.br` valem para quem separar a API
num subdomínio; no formato da Hostinger, use o domínio do site.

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

# Login do painel: código por e-mail ligado e /admin/ do Django desligado
LOGIN_ADMIN_COM_CODIGO=True
ADMIN_DJANGO_ATIVO=False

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
e repassa `/api/` para o Gunicorn com o cabeçalho
`X-Forwarded-Proto` (por isso `ATRAS_DE_PROXY=True`).

---

# 4. Tarefas automáticas (obrigatório)

Agende para rodar **a cada 5 minutos**:

```bash
python manage.py tarefas_periodicas
```

Ela faz três coisas:

1. Confere no Mercado Pago as cobranças pendentes, caso o aviso do webhook
   tenha se perdido.
2. Expira reservas e pedidos de alteração que passaram do prazo de
   pagamento, liberando a data.
3. Envia o e-mail de agradecimento e avaliação das festas que já acabaram
   (no dia seguinte, a partir das 10h; uma vez por reserva). Festas que
   acabaram há mais de 3 dias da hora do envio não recebem: ao publicar o
   sistema, as festas antigas não disparam e-mails de uma vez.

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

# 5. Mercado Pago (conta do vendedor)

O dinheiro das reservas vai para a conta dona do **Access Token** que está
no `.env`. Durante o desenvolvimento esse token é de uma conta de teste;
antes de abrir, troque pelo da conta do vendedor (a conta da Laje que vai
receber os pagamentos). Quem faz os passos abaixo é o dono da conta, logado
nela; o token é uma senha e não deve ser enviado por mensagem.

1. Entre em <https://www.mercadopago.com.br/developers/panel/app> **com a
   conta do vendedor** e crie uma aplicação (ou abra a que já existe).
   Os nomes das telas podem mudar um pouco; o que importa são as
   credenciais de produção e o webhook.
2. Em **Credenciais de produção**, ative as credenciais (o Mercado Pago
   pede alguns dados do negócio) e copie o **Access Token** (começa com
   `APP_USR-`).
3. Em **Webhooks > Configurar notificações**, no modo **produção**:
   * URL: `https://seudominio.com.br/api/pagamentos/webhook/` (API no mesmo
     domínio, como na Hostinger) ou `https://api.seudominio.com.br/api/pagamentos/webhook/`
     se a API estiver num subdomínio
   * Evento: **Order**
   * Salve e copie a **assinatura secreta**.
4. No `backend/.env` do servidor, troque:

   ```ini
   PAGAMENTO_ONLINE_ATIVO=True
   MERCADOPAGO_ACCESS_TOKEN=<Access Token de produção do vendedor>
   MERCADOPAGO_WEBHOOK_SECRET=<assinatura secreta do webhook>
   ```

5. Reinicie o serviço da API e confira:

   ```bash
   python manage.py conferir_mercadopago
   ```

   Ele mostra o e-mail e o apelido da conta que vai receber (sem mostrar o
   token) e avisa se o token ainda é de teste ou se falta a assinatura do
   webhook. O e-mail mostrado tem de ser o da conta do vendedor.
6. Faça uma reserva real de valor baixo (dá para baixar o valor em
   Configurações > Valores só para esse teste) e confira: reserva
   confirmada, e-mail recebido, pagamento no painel e o dinheiro na conta
   do vendedor. Depois cancele pelo painel com devolução integral e volte o
   valor da reserva.

**Atenção:** reservas e cobranças criadas com o token antigo (de teste)
não podem ser consultadas nem devolvidas com o token novo. Por isso, zere
os dados de teste (seção 8) na mesma hora em que trocar o token.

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

# 8. Zerar os dados de teste (uma vez, antes de abrir)

Apaga as reservas, os pagamentos, os clientes, as contas de cliente, os
cadastros não concluídos e o histórico criados nos testes. **Mantém** a
configuração (valores, horários, informações da laje), os adicionais, os
cupons (com o contador de usos zerado), os dias bloqueados e os
administradores.

1. Faça o backup (seção 7) e guarde o arquivo.
2. Veja o que vai ser apagado (não apaga nada):

   ```bash
   python manage.py zerar_dados_de_teste
   ```

3. Se estiver certo, apague:

   ```bash
   python manage.py zerar_dados_de_teste --confirmar
   ```

Não tem como desfazer, a não ser voltando o backup. Não rode depois que o
sistema estiver no ar com clientes de verdade.

---

# 8.1 Rascunhos dos documentos

Cadastra como rascunho os textos sugeridos dos quatro documentos (só para
os tipos que ainda não têm nenhuma versão; nunca altera o que existe):

```bash
python manage.py criar_rascunhos_documentos
```

Os textos **não têm revisão jurídica** e trazem pontos `[A CONFIRMAR]`.
Revise no painel (Documentos e termos), resolva os pontos e publique. O
`zerar_dados_de_teste` não apaga documentos.

---

# 9. Testar os e-mails

Mostra um exemplo de cada e-mail que o cliente recebe (11 ao todo), com uma
reserva de mentira; nada é gravado no banco.

```bash
python manage.py testar_emails                     # mostra no terminal
python manage.py testar_emails --html previa.html  # prévia para abrir no navegador
python manage.py testar_emails --para seu@email.com
```

Com `--para`, envia de verdade, pelo SMTP do `.env`, um de cada para esse
endereço, com `[TESTE]` no assunto. Confira se chegaram (olhe o spam) e se
o rodapé tem os dados de Configurações > Informações da Laje.

---

# Checklist antes de publicar

* [ ] `DEBUG=False` e `SECRET_KEY` nova.
* [ ] `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` e
      `FRONTEND_URL` com o domínio real.
* [ ] `CORS_ALLOW_ALL_ORIGINS` ausente ou `False`.
* [ ] `ADMIN_DJANGO_ATIVO=False` e administrador com e-mail cadastrado
      (o login do painel envia um código para ele).
* [ ] HTTPS funcionando e `USAR_HTTPS=True`.
* [ ] PostgreSQL com `migrate` e `createcachetable` feitos.
* [ ] E-mails testados com `testar_emails --para` e Informações da Laje
      preenchidas (Configurações).
* [ ] Token e webhook da conta do vendedor; `conferir_mercadopago` mostra
      o e-mail do vendedor e nenhum aviso.
* [ ] Backup feito e `zerar_dados_de_teste --confirmar` rodado.
* [ ] Documentos revisados e publicados (Termos de Locação, Regulamento,
      Privacidade e Cookies), sem pontos `[A CONFIRMAR]`.
* [ ] `tarefas_periodicas` agendada a cada 5 minutos.
* [ ] Backup diário agendado.
* [ ] `python manage.py check --deploy` sem avisos além dos de HSTS
      explicados acima.
* [ ] `frontend/js/config.js` apontando para a API de produção.

---

**Versão:** 2.0

**Status:** Pronto para seguir na publicação
