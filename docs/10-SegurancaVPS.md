# Segurança da VPS

# Laje do Modesto Reservas

## Objetivo

Passo a passo para aplicar, na VPS, as correções de segurança que não
dependem só do código: conferir o `.env`, atualizar o Nginx, proteger o
backup e o acesso SSH contra robôs de senha. Faça na ordem. Todos os comandos rodam na VPS,
como `root` (ou com `sudo`), salvo quando indicado.

Antes de mexer em qualquer coisa, faça um backup e guarde fora da VPS:

```bash
sudo systemctl start laje-backup
ls -l /srv/backup | tail -3
```

---

# 1. Conferir o `.env`

```bash
nano /srv/laje/app/backend/.env
```

Confira estas linhas (o resto fica como está):

```ini
PAGAMENTO_ONLINE_ATIVO=True
CACHE_NO_BANCO=True
SECURE_HSTS_SECONDS=31536000
```

* **`PAGAMENTO_ONLINE_ATIVO=True`**: sem isso a reserva é confirmada sem
  pagamento. Agora o `atualizar.sh` para com o erro `laje.E001` se ela
  estiver desligada (o site continua no ar, na versão anterior).
* **`CACHE_NO_BANCO=True`**: os limites de tentativas de login ficam
  iguais para os 2 processos do Gunicorn. Se acabou de ligar, rode uma
  vez `sudo -u laje /srv/laje/venv/bin/python /srv/laje/app/backend/manage.py createcachetable`.
* **`SECURE_HSTS_SECONDS`**: o navegador passa a usar sempre HTTPS por
  1 ano (antes era 1 hora).

A `SECRET_KEY` de produção não pode ser a que um dia esteve no GitHub
(começava com `django-insecure`). Confira, sem mostrar a chave:

```bash
grep -c '^SECRET_KEY=django-insecure' /srv/laje/app/backend/.env
```

* `0`: tudo certo.
* `1`: gere uma nova e troque a linha `SECRET_KEY=` do `.env` por ela:

```bash
/srv/laje/venv/bin/python -c "import secrets; print(secrets.token_urlsafe(50))"
```

Trocar a chave invalida os links de "acompanhar pagamento" já enviados
e as sessões abertas: os clientes e o administrador entram de novo.

Permissões do `.env` (só o dono lê):

```bash
chown laje:laje /srv/laje/app/backend/.env
chmod 600 /srv/laje/app/backend/.env
```

---

# 2. Atualizar o sistema

```bash
sudo -u laje /srv/laje/app/deploy/atualizar.sh
```

Confira as versões instaladas:

```bash
/srv/laje/venv/bin/pip freeze | grep -iE "^(django|djangorestframework|sqlparse)=="
```

Tem de mostrar `Django==5.2.20`, `djangorestframework==3.18.3` e
`sqlparse==0.6.0`.

---

# 3. Nginx

Copie os arquivos de cabeçalhos (o `cabecalhos.conf` é novo):

```bash
cp /srv/laje/app/deploy/nginx/cabecalhos.conf /etc/nginx/snippets/laje-cabecalhos.conf
cp /srv/laje/app/deploy/nginx/seguranca.conf /etc/nginx/snippets/laje-seguranca.conf
```

O arquivo do site foi alterado pelo certbot quando o HTTPS foi ligado,
então **não o substitua**: edite à mão.

```bash
cp /etc/nginx/sites-available/laje /root/laje.nginx.antes
nano /etc/nginx/sites-available/laje
```

1. **No começo do arquivo**, antes do primeiro `server {`, cole:

```nginx
limit_req_zone $binary_remote_addr zone=laje_api:10m rate=10r/s;
limit_req_status 429;

log_format laje_sem_parametros '$remote_addr - [$time_local] "$request_method $uri" '
                               '$status $body_bytes_sent "$http_user_agent"';
```

2. **Dentro de `location /api/ {`**, como primeira linha:

```nginx
        limit_req zone=laje_api burst=30 nodelay;
```

3. **Troque as três linhas de `/css/`, `/js/` e `/assets/`** por:

```nginx
    location /css/    { alias /srv/laje/app/frontend/css/;    include snippets/laje-seguranca.conf; }
    location /js/     { alias /srv/laje/app/frontend/js/;     include snippets/laje-seguranca.conf; }
    location /assets/ { alias /srv/laje/app/frontend/assets/; include snippets/laje-cabecalhos.conf; expires 7d; }
```

4. **Dentro de `location / {`**, logo depois de `try_files`:

```nginx
        access_log /var/log/nginx/access.log laje_sem_parametros;
```

Se o arquivo tiver dois blocos `server` com essas linhas (um para a
porta 80 e outro para a 443), faça os passos 2 a 4 nos dois.

Teste e aplique:

```bash
nginx -t && systemctl reload nginx
```

Se o `nginx -t` acusar erro, volte o arquivo anterior e me mande a mensagem:

```bash
cp /root/laje.nginx.antes /etc/nginx/sites-available/laje && nginx -t && systemctl reload nginx
```

Confira os cabeçalhos (no seu computador ou na VPS):

```bash
curl -sI https://lajedomodesto.com.br/ | grep -iE "content-security|strict-transport"
curl -sI https://lajedomodesto.com.br/js/config.js | grep -iE "content-security|nosniff"
```

Depois, abra o site e o painel no navegador e use normalmente (reserva,
agenda, configurações). Se algo parar de funcionar, aperte F12, aba
"Console": uma mensagem com "Content Security Policy" mostra o que foi
bloqueado.

---

# 4. Backup

Os arquivos têm nome, CPF e telefone dos clientes. O `backup.sh` novo
já cria tudo só para o usuário `postgres`; ajuste os arquivos antigos:

```bash
chmod 700 /srv/backup
chmod 600 /srv/backup/*.dump
ls -ld /srv/backup && ls -l /srv/backup | head -3
```

Tem de aparecer `drwx------` na pasta e `-rw-------` nos arquivos.

**Cópia fora da VPS.** Se a VPS for perdida, o backup vai junto. Ligue o
backup automático da Hostinger (hPanel > VPS > Backups) e, de vez em
quando, baixe o arquivo mais recente para um lugar seguro (no seu
computador, rode):

```bash
scp laje@IP_DA_VPS:/srv/backup/laje_AAAA-MM-DD.dump .
```

Para o `scp` funcionar com o usuário `laje`, ele precisa ler o arquivo:
copie primeiro para a pasta dele (`sudo cp /srv/backup/laje_AAAA-MM-DD.dump /home/laje/ && sudo chown laje /home/laje/laje_AAAA-MM-DD.dump`)
e apague a cópia depois de baixar.

**Teste de volta** (uma vez por mês), num banco separado:

```bash
sudo -u postgres createdb laje_teste
sudo -u postgres pg_restore -d laje_teste /srv/backup/laje_AAAA-MM-DD.dump
sudo -u postgres psql -d laje_teste -c "select count(*) from reservas_reserva;"
sudo -u postgres dropdb laje_teste
```

---

# 5. Acesso SSH e robôs de senha

Robôs do mundo todo tentam adivinhar a senha do SSH o dia inteiro. O
script `deploy/proteger-vps.sh` faz quatro coisas:

1. **fail2ban:** 3 senhas erradas no SSH bloqueiam o IP por 1 hora; a
   cada reincidência o bloqueio dobra (até 4 semanas). Quem estoura o
   limite de pedidos do site (seção 3) fica 10 minutos fora.
2. **Firewall:** só SSH, HTTP e HTTPS. No SSH, mais de 6 conexões em
   30 segundos do mesmo IP são recusadas.
3. **Atualizações de segurança automáticas,** todo dia. A VPS não
   reinicia sozinha: quando aparecer `*** System restart required ***`
   ao entrar, reinicie num horário calmo (`sudo reboot`).
4. **SSH só com chave e sem `root`:** sem o arquivo da chave ninguém
   entra, mesmo sabendo a senha. Para ninguém ficar trancado para fora,
   o script só faz esta parte depois que o usuário `laje` já entrou uma
   vez com a chave.

## 5.1 Criar a chave (no seu computador)

No PowerShell, crie a chave (aperte Enter nas perguntas; uma senha para a
chave é opcional e recomendada). Se ele perguntar se quer sobrescrever
uma chave que já existe, responda `n` e use a que já tem:

```powershell
ssh-keygen -t ed25519
```

Envie a chave pública para a VPS (pede a senha do `laje`):

```powershell
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh laje@IP_DA_VPS "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

**Teste numa janela nova:** tem de entrar sem pedir a senha da VPS (se
você pôs senha na chave, ele pede essa, que é outra):

```powershell
ssh laje@IP_DA_VPS
```

**Guarde uma cópia da chave** (a pasta `.ssh` do seu usuário do Windows,
arquivos `id_ed25519` e `id_ed25519.pub`) num pendrive ou num cofre de
senhas. Se o computador for perdido sem essa cópia, só o console do
hPanel entra na VPS.

## 5.2 Rodar o script (na VPS)

Nessa janela em que entrou com a chave:

```bash
sudo bash /srv/laje/app/deploy/proteger-vps.sh
```

No fim ele mostra o firewall e o fail2ban. **Sem fechar essa janela,**
abra outra e entre de novo com `ssh laje@IP_DA_VPS`. Daqui em diante o
`root` não entra mais pelo SSH: entre como `laje` e use `sudo`.

Se ele disser `SSH com senha continua ligado`, a chave ainda não foi
usada: faça a seção 5.1 e rode o script de novo. Os passos 1 a 3 já
ficam valendo.

Pode rodar o script de novo quando quiser (depois de cada `atualizar.sh`,
por exemplo): ele reescreve as mesmas configurações.

**Se você fez a versão anterior deste guia** (arquivo `99-laje.conf`):
a Hostinger liga a senha num arquivo que o SSH lê antes desse, então a
senha pode ter continuado ligada. O script troca pelo `01-laje.conf`.
Confira:

```bash
sudo sshd -T | grep -E "^(passwordauthentication|permitrootlogin) "
```

Tem de mostrar `no` nas duas linhas.

## 5.3 Acompanhar e desbloquear

IPs bloqueados agora e quantos já foram:

```bash
sudo fail2ban-client status sshd
```

Se **você** for bloqueado (errou a senha da chave várias vezes, por
exemplo), espere 1 hora ou, pelo console do hPanel (VPS > Terminal do
navegador), libere seu IP (pesquise "meu ip" no Google para ver o seu):

```bash
sudo fail2ban-client unban SEU_IP
```

**Perdeu a chave:** entre pelo console do hPanel, apague o arquivo
`/etc/ssh/sshd_config.d/01-laje.conf` e rode
`sudo systemctl restart ssh`. A senha volta a funcionar no SSH; crie uma
chave nova (5.1) e rode o script de novo.

---

# 6. Conferências rápidas

Só as portas do SSH e do site abertas:

```bash
sudo ufw status
sudo ss -tlnp | grep -E ':(5432|8000)\b'
```

* `ufw`: só `22/tcp` (como `LIMIT`) e `Nginx Full`.
* `ss`: o PostgreSQL (5432) e o Gunicorn (8000) só em `127.0.0.1`.

---

# 7. E-mail do administrador

Sem o aplicativo autenticador, o código de entrada do painel e o
"Esqueci a senha" vão para o mesmo e-mail. Depois de atualizar, **cada
administrador ativa o aplicativo autenticador** em Configurações > Acesso
ao painel (passo a passo em docs/06-ManualAdministrador.md, "Acesso ao
Sistema"). Assim, quem tomar o e-mail não entra no painel.

Mesmo assim, ligue a verificação em duas etapas na conta desse e-mail (no
Gmail: Conta Google > Segurança > Verificação em duas etapas) e use uma
senha que não seja usada em outro lugar: o "Esqueci a senha" continua
indo para ele.

**Administrador sem o celular e sem os códigos de recuperação:** na VPS,

```bash
sudo -u laje /srv/laje/venv/bin/python /srv/laje/app/backend/manage.py desligar_autenticador USUARIO
```

A entrada dele volta a pedir o código por e-mail (ele recebe um aviso) e
ele pode ativar o aplicativo de novo. Confirme antes, por telefone, que o
pedido veio mesmo dele.
