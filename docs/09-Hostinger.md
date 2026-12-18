# Publicar na VPS da Hostinger

# Laje do Modesto Reservas

## Objetivo

Passo a passo para colocar o sistema no ar numa **VPS KVM 1 da Hostinger**
(Ubuntu, datacenter em São Paulo), com o site e a API no **mesmo domínio**:

| Endereço | O que é |
| --- | --- |
| `https://SEU_DOMINIO/` | Páginas do site (`frontend/pages`) |
| `https://SEU_DOMINIO/api/` | API Django (Gunicorn) |
| `https://SEU_DOMINIO/painel` | Atalho para o login do administrador |

Com tudo no mesmo domínio há um só certificado HTTPS e não há CORS. As
regras gerais (variáveis, logs, Mercado Pago, dados de teste) continuam em
[08-Deploy.md](08-Deploy.md); este guia diz **onde e em que ordem**.

Os arquivos de configuração estão na pasta [`deploy/`](../deploy):

| Arquivo | Para quê |
| --- | --- |
| `deploy/nginx/laje.conf` | Nginx: páginas, `/api/` e o atalho `/painel` |
| `deploy/nginx/cabecalhos.conf` | Cabeçalhos de proteção (moldura, HTTPS, tipo de arquivo, CSP) das páginas, CSS, JS e imagens |
| `deploy/nginx/seguranca.conf` | `cabecalhos.conf` + `Cache-Control` das páginas |
| `deploy/systemd/laje-api.service` | API com Gunicorn, reinicia sozinha |
| `deploy/systemd/laje-tarefas.service` + `.timer` | `tarefas_periodicas` a cada 5 minutos |
| `deploy/systemd/laje-backup.service` + `.timer` | Backup do banco todo dia às 03:00 (guarda 14 dias) |
| `deploy/backup.sh` | Script do backup |
| `deploy/atualizar.sh` | Atualizar o sistema depois de mudanças no GitHub |
| `backend/requirements-producao.txt` | Pacotes + Gunicorn |

> Nos comandos, troque `SEU_DOMINIO` pelo domínio (ex.: `lajedomodesto.com.br`)
> e `IP_DA_VPS` pelo IP que a Hostinger mostra.

---

# 1. Contratar

1. **VPS:** Hostinger, plano **KVM 1**, sistema **Ubuntu 24.04 LTS** (sem
   painel), localização **São Paulo**. Anote o IP e defina a senha do `root`.
   Confira o preço de renovação antes de escolher o período.
2. **Domínio:** registre o `.com.br` no [registro.br](https://registro.br)
   (no nome/CPF ou CNPJ do dono da Laje).
3. **DNS** (no registro.br, ou no DNS da Hostinger se preferir):
   * `A` `SEU_DOMINIO` → `IP_DA_VPS`
   * `A` `www.SEU_DOMINIO` → `IP_DA_VPS`

   Pode levar algumas horas para valer. Confira com `ping SEU_DOMINIO`.

---

# 2. Preparar o servidor

Entre pelo terminal do seu computador:

```bash
ssh root@IP_DA_VPS
```

Atualize e instale o necessário:

```bash
apt update && apt upgrade -y
apt install -y python3-venv python3-dev build-essential git nginx \
    postgresql certbot python3-certbot-nginx ufw
```

Firewall (só SSH e web):

```bash
ufw allow OpenSSH
ufw allow "Nginx Full"
ufw enable
```

Usuário do sistema (não use o `root` no dia a dia):

```bash
adduser laje
usermod -aG sudo laje
mkdir -p /srv/laje /srv/backup /var/log/laje
chown laje:laje /srv/laje /var/log/laje
chown postgres:postgres /srv/backup
```

---

# 3. Banco PostgreSQL

```bash
sudo -u postgres psql
```

```sql
CREATE USER laje WITH PASSWORD 'TROQUE-POR-UMA-SENHA-FORTE';
CREATE DATABASE laje_do_modesto OWNER laje ENCODING 'UTF8';
\q
```

Guarde a senha: ela vai no `.env`.

---

# 4. Código e `.env`

Como usuário `laje`:

```bash
su - laje
git clone https://github.com/fabinhoesmilde-cyber/laje-do-modesto-reservas.git /srv/laje/app
python3 -m venv /srv/laje/venv
/srv/laje/venv/bin/pip install -r /srv/laje/app/backend/requirements-producao.txt
```

Se o repositório for **privado**, o `git clone` pede login: use um token
de acesso do GitHub (somente leitura) ou uma "deploy key". Não deixe o
token gravado em arquivos do projeto.

Crie o `.env` (o modelo completo está na seção 1 do
[08-Deploy.md](08-Deploy.md)):

```bash
cp /srv/laje/app/backend/.env.example /srv/laje/app/backend/.env
nano /srv/laje/app/backend/.env
chmod 600 /srv/laje/app/backend/.env
```

O que muda por estar tudo no mesmo domínio:

```ini
DEBUG=False
ALLOWED_HOSTS=SEU_DOMINIO,www.SEU_DOMINIO
CORS_ALLOWED_ORIGINS=https://SEU_DOMINIO
CSRF_TRUSTED_ORIGINS=https://SEU_DOMINIO
FRONTEND_URL=https://SEU_DOMINIO

USAR_HTTPS=False        # vira True no passo 7, depois do certificado
ATRAS_DE_PROXY=True
SECURE_HSTS_SECONDS=31536000

DB_ENGINE=postgresql
DB_NAME=laje_do_modesto
DB_USER=laje
DB_PASSWORD=<a senha do passo 3>
DB_HOST=localhost
DB_PORT=5432

CACHE_NO_BANCO=True
LOG_ARQUIVO=/var/log/laje/laje.log

PAGAMENTO_ONLINE_ATIVO=False   # liga no passo 8, com a conta do vendedor

ADMIN_DJANGO_ATIVO=False       # desliga o /admin/ do Django (não pede o código por e-mail)
```

O login do painel pede um código de 6 números enviado ao e-mail do
administrador (`LOGIN_ADMIN_COM_CODIGO=True`, o padrão). Por isso o
e-mail (passo 5 e 08-Deploy) precisa estar funcionando antes do primeiro
acesso.

As páginas usam `/api` sozinhas quando não estão em `127.0.0.1`
(`frontend/js/config.js`): não precisa editar nada no site.

---

# 5. Preparar o Django

```bash
cd /srv/laje/app/backend
/srv/laje/venv/bin/python manage.py migrate
/srv/laje/venv/bin/python manage.py createcachetable
/srv/laje/venv/bin/python manage.py collectstatic --noinput
/srv/laje/venv/bin/python manage.py createsuperuser
/srv/laje/venv/bin/python manage.py criar_rascunhos_documentos
/srv/laje/venv/bin/python manage.py check --deploy
```

O `createsuperuser` cria a conta do **dono técnico** (superusuário): quem
digita a senha é ele. **Informe um e-mail que o dono lê**: é para ele que vão o código
de acesso e o link de "Esqueci a senha". Sem e-mail o login do painel
não termina.

Os outros administradores (por exemplo, quem cuida da laje no dia a dia)
**não** são criados aqui: o dono técnico entra no painel e usa
Configurações > Acesso ao painel > Adicionar administrador. A pessoa
recebe um convite por e-mail e cria a própria senha.

Para entrar no painel: `https://SEU_DOMINIO/painel` (ou o link "Área do
administrador" no rodapé do site). O banco começa vazio, então não é preciso zerar dados de teste
aqui (só se você levar os dados do computador, ver 08-Deploy seção 2).

---

# 6. Serviços (API, tarefas e backup)

Volte para o `root` (`exit`) e instale os serviços:

```bash
cp /srv/laje/app/deploy/systemd/laje-*.service /srv/laje/app/deploy/systemd/laje-*.timer /etc/systemd/system/
chmod +x /srv/laje/app/deploy/backup.sh /srv/laje/app/deploy/atualizar.sh
systemctl daemon-reload
systemctl enable --now laje-api laje-tarefas.timer laje-backup.timer
systemctl status laje-api
```

Conferir:

```bash
curl -s -H "Host: SEU_DOMINIO" http://127.0.0.1:8000/api/configuracao-laje/reserva/   # responde JSON
systemctl list-timers 'laje-*'                                   # próximos disparos
journalctl -u laje-tarefas -n 20                                 # últimas execuções
```

---

# 7. Nginx e HTTPS

```bash
cp /srv/laje/app/deploy/nginx/cabecalhos.conf /etc/nginx/snippets/laje-cabecalhos.conf
cp /srv/laje/app/deploy/nginx/seguranca.conf /etc/nginx/snippets/laje-seguranca.conf
cp /srv/laje/app/deploy/nginx/laje.conf /etc/nginx/sites-available/laje
sed -i 's/SEU_DOMINIO/seudominio.com.br/g' /etc/nginx/sites-available/laje   # o domínio real
ln -s /etc/nginx/sites-available/laje /etc/nginx/sites-enabled/laje
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx
```

Abra `http://SEU_DOMINIO/` no navegador: a página inicial deve aparecer.

Certificado HTTPS gratuito (Let's Encrypt), com renovação automática:

```bash
certbot --nginx -d SEU_DOMINIO -d www.SEU_DOMINIO --redirect
```

Agora ligue o HTTPS no Django e reinicie:

```bash
sed -i 's/^USAR_HTTPS=False/USAR_HTTPS=True/' /srv/laje/app/backend/.env
systemctl restart laje-api
```

Abra `https://SEU_DOMINIO/`, entre no painel e faça um cadastro de
cliente para testar o e-mail.

---

# 8. Mercado Pago da Laje

Siga a seção 5 do [08-Deploy.md](08-Deploy.md), com o webhook em:

```
https://SEU_DOMINIO/api/pagamentos/webhook/
```

Na criação da aplicação no Mercado Pago escolha **Checkout Pro** e tipo de
API **API de Orders** (é a que o sistema usa).

Em **Credenciais de produção** aparecem duas chaves que começam com
`APP_USR-`. Use o **Access Token** (o longo, uns 70 a 80 caracteres). A
**Public Key** (44 caracteres, com hífens no formato de um código) não dá
acesso à conta: com ela o `conferir_mercadopago` falha com HTTP 403
(`PA_UNAUTHORIZED_RESULT_FROM_POLICIES`).

Em **Configuração de webhooks**, aba **Produção**: a URL acima e só o
evento **Order (Mercado Pago)**. Depois de salvar, copie a **assinatura
secreta** dessa tela. O botão de simular nem sempre aparece para o evento
Order: o teste de verdade é o pagamento e a devolução abaixo.

Quem cola o Access Token e a assinatura no `.env` é o dono da conta. Depois:

```bash
sed -i 's/^PAGAMENTO_ONLINE_ATIVO=False/PAGAMENTO_ONLINE_ATIVO=True/' /srv/laje/app/backend/.env
systemctl restart laje-api
sudo -u laje /srv/laje/venv/bin/python /srv/laje/app/backend/manage.py conferir_mercadopago
```

O e-mail mostrado tem de ser o da conta da Laje. Faça uma reserva real de
valor baixo e cancele pelo painel com devolução integral.

---

# 9. Antes de divulgar

* [ ] Documentos revisados e publicados no painel (sem `[A CONFIRMAR]`).
* [ ] Configurações > Informações da Laje preenchidas.
* [ ] `testar_emails --para <seu e-mail>` recebido (olhe o spam).
* [ ] Reserva real paga, confirmada, e devolução testada.
* [ ] `systemctl list-timers 'laje-*'` mostrando tarefas e backup.
* [ ] Primeiro backup em `/srv/backup` (ou rode `systemctl start laje-backup`).
* [ ] Uma cópia dos backups fora da VPS (baixe de vez em quando ou use o
      backup pago da Hostinger).

---

# Atualizar depois

Depois de juntar mudanças na branch `main` do GitHub:

```bash
su - laje
/srv/laje/app/deploy/atualizar.sh
```

Ele baixa o código, instala pacotes, roda as migrações, o `collectstatic`,
o `check --deploy` e reinicia a API. Se o `check --deploy` acusar erro
(por exemplo `laje.E001`, pagamento online desligado no `.env`), ele para
antes de reiniciar e o site continua na versão anterior.

Proteções da VPS (SSH, backup, cabeçalhos do Nginx): ver
[10-SegurancaVPS.md](10-SegurancaVPS.md).

## Notificações no celular (uma vez)

As notificações no aparelho (Web Push) precisam de um par de chaves
VAPID. Gere **no servidor** (o comando grava no `.env` sem mostrar a chave
privada e não faz nada se elas já existirem):

```bash
su - laje
cd /srv/laje/app/backend
/srv/laje/venv/bin/python manage.py gerar_chaves_push
exit
systemctl restart laje-api
```

Não troque as chaves depois: os aparelhos teriam de ativar de novo. O
backup do `.env` guarda as chaves junto com o resto.

---

# Quando algo não funciona

| Sintoma | Onde olhar |
| --- | --- |
| Página "502 Bad Gateway" | `systemctl status laje-api` e `journalctl -u laje-api -n 50` |
| Erro na API | `/var/log/laje/laje.log` |
| Reservas não expiram | `journalctl -u laje-tarefas -n 20` |
| Nginx não sobe | `nginx -t` |
| `seguranca.conf` mudou no GitHub | Depois do `atualizar.sh`: `cp /srv/laje/app/deploy/nginx/seguranca.conf /etc/nginx/snippets/laje-seguranca.conf && nginx -t && systemctl reload nginx` |
| Depois de atualizar, o painel diz "sessão expirou" ou mostra a versão antiga | O navegador usou CSS/JS guardados. O Nginx deve mandar `Cache-Control: no-cache`: `grep -n "expires 1h" /etc/nginx/sites-available/laje` tem de dar vazio (senão: `sed -i 's/expires 1h;/add_header Cache-Control "no-cache";/' /etc/nginx/sites-available/laje && nginx -t && systemctl reload nginx`). No aparelho: Ctrl+Shift+R |
| Certificado | `certbot certificates` |
| Teste da API com `curl` responde 400 | Falta o cabeçalho do domínio: `curl -H "Host: SEU_DOMINIO" ...` (o Django só aceita os endereços de `ALLOWED_HOSTS`) |
| `conferir_mercadopago` dá HTTP 403 | Foi colada a Public Key no lugar do Access Token (ver passo 8) |
| Pix pago e a reserva não confirma | `grep webhook /var/log/nginx/access.log \| tail` (200 = aviso aceito; 401 = assinatura do `.env` diferente da do painel; nenhuma linha = webhook não salvo no Mercado Pago). A conferência a cada 5 minutos confirma mesmo sem o webhook: `journalctl -u laje-tarefas -n 20` |
| Colagem no terminal sai com `[www...](https://...)` | É o chat/editor transformando o endereço em link na cópia: confira o arquivo com `grep -c '\[' arquivo` (tem de dar 0) |

---

**Versão:** 1.0
