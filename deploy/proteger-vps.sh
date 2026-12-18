#!/usr/bin/env bash
# Protege a VPS contra robôs que tentam adivinhar a senha (docs/10, seção 5):
#   1. fail2ban: bloqueia o IP de quem erra a senha do SSH ou abusa do site;
#   2. firewall: só SSH (com limite de conexões), HTTP e HTTPS;
#   3. atualizações de segurança automáticas;
#   4. SSH só com chave e sem root (só depois que a entrada com chave do
#      usuário laje já funcionou, para ninguém ficar trancado para fora).
# Uso, na VPS:  sudo bash /srv/laje/app/deploy/proteger-vps.sh
# Pode rodar de novo quantas vezes quiser.
set -euo pipefail

USUARIO=laje
CONF_SSH=/etc/ssh/sshd_config.d/01-laje.conf
CONF_F2B=/etc/fail2ban/jail.d/laje.local

if [[ $EUID -ne 0 ]]; then
    echo "Rode como administrador: sudo bash $0"
    exit 1
fi
export DEBIAN_FRONTEND=noninteractive
# No Ubuntu 24.04 o SSH sobe sob demanda; sem esta pasta o "sshd -t" falha.
install -d -m 0755 /run/sshd
passo() { printf '\n== %s ==\n' "$1"; }
aviso() { printf '  ATENÇÃO: %s\n' "$1"; }

passo "Instalando fail2ban, firewall e atualizações automáticas"
apt-get update -qq
apt-get install -y -qq fail2ban ufw unattended-upgrades >/dev/null

# ---------------------------------------------------------------- 1. fail2ban
passo "1/4 fail2ban"
# O Ubuntu grava as entradas do SSH em /var/log/auth.log; sem esse arquivo
# (rsyslog removido), o fail2ban lê o journal do systemd.
backend_ssh=""
if [[ ! -f /var/log/auth.log ]]; then
    apt-get install -y -qq python3-systemd >/dev/null
    backend_ssh="backend = systemd"
fi
cat > "$CONF_F2B" <<EOF
# Laje do Modesto (deploy/proteger-vps.sh). Não edite: o script reescreve.
[DEFAULT]
# 1 hora de bloqueio, que dobra a cada nova reincidência (até 4 semanas).
bantime = 1h
bantime.increment = true
bantime.maxtime = 4w
findtime = 10m
maxretry = 5
ignoreip = 127.0.0.1/8 ::1

[sshd]
enabled = true
mode = aggressive
maxretry = 3
$backend_ssh

# Pedidos recusados pelo limite do Nginx (limit_req, docs/10 seção 3):
# quem insiste fica fora do site por 10 minutos.
[nginx-limit-req]
enabled = true
port = http,https
logpath = /var/log/nginx/error.log
findtime = 2m
maxretry = 20
bantime = 10m
bantime.increment = false
EOF
if [[ ! -f /var/log/nginx/error.log ]]; then
    sed -i '/^\[nginx-limit-req\]/,$ s/^enabled = true/enabled = false/' "$CONF_F2B"
    aviso "Nginx sem /var/log/nginx/error.log: bloqueio do site desligado."
fi
systemctl enable --now fail2ban >/dev/null 2>&1
systemctl restart fail2ban
sleep 2
if fail2ban-client status sshd >/dev/null 2>&1; then
    echo "  fail2ban vigiando o SSH."
else
    aviso "o fail2ban não subiu. Veja: sudo journalctl -u fail2ban -n 30"
fi

# ---------------------------------------------------------------- 2. firewall
passo "2/4 Firewall"
porta_ssh=$(sshd -T 2>/dev/null | awk '$1 == "port" { print $2; exit }')
porta_ssh=${porta_ssh:-22}
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
# "limit": mais de 6 conexões em 30 segundos do mesmo IP são recusadas.
ufw limit "$porta_ssh/tcp" comment 'SSH' >/dev/null
# Tira as regras antigas que liberavam o SSH sem limite.
ufw --force delete allow OpenSSH >/dev/null 2>&1 || true
ufw --force delete allow "$porta_ssh/tcp" >/dev/null 2>&1 || true
if ufw app info "Nginx Full" >/dev/null 2>&1; then
    ufw allow "Nginx Full" >/dev/null
else
    ufw allow 80/tcp >/dev/null
    ufw allow 443/tcp >/dev/null
fi
ufw --force enable >/dev/null
echo "  Firewall ligado: SSH (porta $porta_ssh, com limite), HTTP e HTTPS."

# ------------------------------------------------------ 3. atualizações
passo "3/4 Atualizações de segurança automáticas"
# Só as atualizações de segurança do Ubuntu, todo dia. A VPS não reinicia
# sozinha: quando precisar, aparece "*** System restart required ***" ao
# entrar no SSH.
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
EOF
systemctl enable --now unattended-upgrades >/dev/null 2>&1 || true
echo "  Ligadas."

# ------------------------------------------------------ 4. SSH só com chave
passo "4/4 SSH só com chave"
casa=$(getent passwd "$USUARIO" | cut -d: -f6 || true)

entrou_com_chave() {
    # Sem "grep -q": com pipefail, o journalctl interrompido daria erro.
    journalctl --since "-30 days" _COMM=sshd _COMM=sshd-session 2>/dev/null \
        | grep "Accepted publickey for $USUARIO from" >/dev/null && return 0
    grep -s "Accepted publickey for $USUARIO from" \
        /var/log/auth.log /var/log/auth.log.1 >/dev/null
}

pular=""
if [[ -z $casa || ! -s $casa/.ssh/authorized_keys ]]; then
    pular="o usuário $USUARIO ainda não tem chave cadastrada."
elif ! entrou_com_chave; then
    pular="o usuário $USUARIO ainda não entrou nenhuma vez com a chave."
elif ! id -nG "$USUARIO" | grep -qw sudo; then
    pular="o usuário $USUARIO não está no grupo sudo."
fi

if [[ -n $pular ]]; then
    aviso "SSH com senha continua ligado: $pular"
    echo "  Siga docs/10, seção 5 (criar a chave e entrar com ela) e rode"
    echo "  este script de novo. Os passos 1 a 3 já estão valendo."
else
    # O SSH usa o primeiro valor que encontra e lê os arquivos em ordem
    # alfabética: o "01-" vem antes do 50-cloud-init.conf da Hostinger,
    # que liga a senha. O 99-laje.conf (versão anterior do guia) sai.
    cat > "$CONF_SSH" <<'EOF'
# Laje do Modesto (deploy/proteger-vps.sh): entrada só com chave, sem root.
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitEmptyPasswords no
PermitRootLogin no
MaxAuthTries 3
LoginGraceTime 30
X11Forwarding no
EOF
    if ! sshd -t; then
        rm -f "$CONF_SSH"
        aviso "configuração recusada pelo SSH; nada foi mudado nele."
        exit 1
    fi
    rm -f /etc/ssh/sshd_config.d/99-laje.conf
    # Quem já está conectado continua conectado.
    systemctl try-reload-or-restart ssh >/dev/null 2>&1 || true
    efetiva=$(sshd -T)
    if grep -qx "passwordauthentication no" <<<"$efetiva" \
        && grep -qx "permitrootlogin no" <<<"$efetiva"; then
        echo "  Senha e root desligados no SSH. Entre com: ssh $USUARIO@IP_DA_VPS"
    else
        aviso "outro arquivo do SSH ainda liga a senha. Veja:"
        grep -rniE "^\s*(PasswordAuthentication|PermitRootLogin)" \
            /etc/ssh/sshd_config /etc/ssh/sshd_config.d/ || true
    fi
fi

# ------------------------------------------------------------------- resumo
passo "Resumo"
ufw status | sed 's/^/  /'
fail2ban-client status sshd 2>/dev/null | sed 's/^/  /' || true
echo
echo "Teste agora, numa janela NOVA, sem fechar esta: ssh $USUARIO@IP_DA_VPS"
