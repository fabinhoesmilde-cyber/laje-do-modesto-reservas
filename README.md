# Sistema de Reservas - Laje do Modesto

Sistema completo de reservas para um espaço de eventos, **em produção e
usado de verdade**: o cliente escolhe a data, paga pelo Mercado Pago e a
reserva se confirma sozinha; o dono administra tudo por um painel.

🌐 **No ar:** [lajedomodesto.com.br](https://lajedomodesto.com.br)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/Django%20REST%20Framework-3.17-A30000)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![Nginx](https://img.shields.io/badge/Nginx-009639?logo=nginx&logoColor=white)
![Testes](https://img.shields.io/badge/testes-653%20passando-brightgreen)

---

## Destaques

- **Pagamento online real** (Pix e cartão) pelo Mercado Pago (Orders API),
  com **webhook validado por assinatura HMAC** e uma tarefa automática que
  confirma o pagamento mesmo se o aviso não chegar.
- **Devolução pelo painel**, integral ou pela regra do prazo, incluindo o
  direito de arrependimento do Código de Defesa do Consumidor (art. 49).
- **Mais de 750 testes automatizados** cobrindo regras de negócio, pagamentos,
  permissões e cancelamentos.
- **Segurança:** login do painel com **código enviado por e-mail** (dois
  fatores), sessão em **cookies HttpOnly/SameSite com proteção CSRF**,
  "confiar neste dispositivo" por 30 dias, tela para encerrar sessões,
  central de notificações e **Web Push** (VAPID) sem dados pessoais na
  tela bloqueada,
  limite de tentativas nas rotas públicas, login com validade,
  permissão checada por objeto (um cliente não vê a reserva de outro),
  textos do usuário sempre exibidos como texto (sem XSS) e cabeçalhos de
  proteção (HSTS, X-Frame-Options, nosniff).
- **LGPD:** termos e políticas versionados, com registro de aceite que não
  pode ser alterado depois.
- **Aplicativo (PWA):** instalável no iPhone e no Android, com ícone,
  tela de abertura e modo offline que nunca guarda dados da API.
- **Deploy feito do zero** numa VPS Ubuntu: Nginx, Gunicorn, PostgreSQL,
  serviços do systemd, HTTPS com Let's Encrypt e backup diário do banco.
- **Documentação** de requisitos, regras de negócio, API, banco, manuais e
  diagramas na pasta [`docs/`](docs).

---

## Funcionalidades

**Cliente**

- Reserva pelo site com calendário de datas livres, horário, horas extras,
  adicionais e cupom.
- Pagamento pelo Mercado Pago (Pix ou cartão), com confirmação automática.
- Área do cliente: cadastro com confirmação por e-mail, login, minhas
  reservas, pedido de alteração (pagando a diferença, se houver) e de
  cancelamento, recuperação de senha.

**Administrador**

- Painel com indicadores, reservas por vir na frente e as já realizadas
  separadas por mês.
- Aprovar ou rejeitar pedidos; cancelar (devolução integral ou pela regra
  do prazo) e editar data/horário pelo painel.
- Agenda, nova reserva por telefone/balcão, clientes com ficha completa.
- Pagamentos, relatórios, exportação CSV, devoluções pendentes e histórico
  de tudo o que aconteceu.
- Configuração de valores, horários, adicionais, cupons e dias bloqueados.

---

## Tecnologias

- **Back-end:** Python, Django 5, Django REST Framework
- **Front-end:** HTML, CSS e JavaScript (sem framework)
- **Banco:** PostgreSQL (SQLite também funciona no desenvolvimento)
- **Pagamentos:** Mercado Pago (Orders API e webhook)
- **Servidor:** Ubuntu 24.04, Nginx, Gunicorn, systemd, Let's Encrypt

---

## Rodar no computador

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # e preencha a SECRET_KEY
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Abra `frontend/pages/index.html` com o Live Server do VS Code (porta 5500).
O painel fica em `frontend/pages/admin-login.html`.

Testes:

```bash
python manage.py test --parallel 4
```

---

## Estrutura

```text
backend/    API Django (apps: reservas, pagamentos, clientes, cupons,
            adicionais, configuracao_laje, dias_bloqueados, historico,
            users, documentos, avaliacoes)
frontend/   páginas, CSS e JavaScript
deploy/     configuração do servidor (Nginx, systemd, backup, atualização)
docs/       documentação (requisitos, regras, API, manuais, deploy)
```

---

## Publicar

Ver [docs/08-Deploy.md](docs/08-Deploy.md): variáveis do `.env`,
PostgreSQL, HTTPS, tarefas automáticas, Mercado Pago, logs e backup.

Passo a passo na VPS da Hostinger: [docs/09-Hostinger.md](docs/09-Hostinger.md)
(arquivos do servidor na pasta `deploy/`).

---

## Autor

Fabio Esmilde
