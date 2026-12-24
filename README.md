# Sistema de Reservas - Laje do Modesto

Sistema completo de reservas para um espaço de eventos, **em produção e
usado de verdade**: o cliente escolhe a data, paga pelo Mercado Pago e a
reserva se confirma sozinha; o dono administra tudo por um painel.

🌐 **No ar:** [lajedomodesto.com.br](https://lajedomodesto.com.br)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/Django%20REST%20Framework-3.18-A30000)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)
![Nginx](https://img.shields.io/badge/Nginx-009639?logo=nginx&logoColor=white)
![Testes](https://img.shields.io/badge/testes-877%20passando-brightgreen)

---

## Destaques

- **Pagamento online real** (Pix e cartão) pelo Mercado Pago (Orders API),
  com **webhook validado por assinatura HMAC** e uma tarefa automática que
  confirma o pagamento mesmo se o aviso não chegar.
- **Cancelamento e devolução** com a regra calculada pelo sistema: direito de
  arrependimento do Código de Defesa do Consumidor (art. 49) e multa por
  faixa de dias. Cada reserva guarda a regra que o cliente aceitou.
- **877 testes automatizados** cobrindo regras de negócio, pagamentos,
  permissões e cancelamentos.
- **Aplicativo (PWA)** do cliente e do painel, instalável no iPhone e no
  Android, com modo offline que nunca guarda dados da API e **notificações
  no celular** (Web Push) para o administrador.
- **Tour 360°** do espaço na página inicial, com troca de andar.
- **Deploy feito do zero** numa VPS Ubuntu: Nginx, Gunicorn, PostgreSQL,
  serviços do systemd, HTTPS com Let's Encrypt e backup diário do banco.
- **Documentação** de requisitos, regras de negócio, API, banco, manuais e
  diagramas na pasta [`docs/`](docs).

### Segurança

- Painel com **verificação em duas etapas**: código por e-mail ou aplicativo
  autenticador, com códigos de recuperação.
- Login em **cookies HttpOnly/SameSite com proteção CSRF**, "confiar neste
  dispositivo" por 30 dias e tela para encerrar sessões e aparelhos.
- Limite de tentativas nas rotas públicas e permissão checada por objeto: um
  cliente não vê a reserva de outro.
- **Content-Security-Policy**, HSTS, X-Frame-Options e nosniff nas páginas;
  textos do usuário sempre exibidos como texto (sem XSS).

### Privacidade (LGPD)

- Termos e políticas versionados, com registro de aceite que não pode ser
  alterado depois.
- **Google Analytics só com a permissão do visitante**: nada do Google
  carrega antes do aceite, e nenhum dado pessoal é enviado.
- Contador de visitantes próprio, sem cookie e sem guardar o IP.

---

## Funcionalidades

**Cliente**

- Reserva pelo site com calendário de datas livres, horário, horas extras,
  adicionais e cupom.
- Pagamento pelo Mercado Pago (Pix ou cartão), com confirmação automática,
  tela de reserva confirmada, botão para adicionar à agenda e **comprovante
  em PDF** por e-mail.
- Área do cliente: cadastro com confirmação por e-mail, login, minhas
  reservas, pedido de alteração (pagando a diferença, se houver) e de
  cancelamento, troca e recuperação de senha.
- Avaliação da festa por um link enviado no dia seguinte.

**Administrador**

- Dashboard com indicadores, faturamento por mês, próxima reserva e
  visitantes do site.
- Reservas por vir na frente e as já realizadas separadas por mês.
- Aprovar ou rejeitar pedidos; cancelar (devolução integral ou pela regra
  do prazo) e editar data/horário pelo painel.
- Agenda, nova reserva por telefone/balcão, clientes com ficha completa.
- Central de notificações, com aviso de nova reserva, pagamento, alteração e
  cancelamento.
- Pagamentos, relatórios, exportação CSV, devoluções pendentes, avaliações e
  histórico de tudo o que aconteceu.
- Configuração de valores, horários, adicionais, cupons, dias bloqueados,
  documentos e administradores (convite por e-mail).

---

## Tecnologias

- **Back-end:** Python, Django 5.2, Django REST Framework
- **Front-end:** HTML, CSS e JavaScript (sem framework), PWA
- **Banco:** PostgreSQL (SQLite também funciona no desenvolvimento)
- **Pagamentos:** Mercado Pago (Orders API e webhook)
- **Notificações e PDF:** Web Push (VAPID) e ReportLab
- **Servidor:** Ubuntu 24.04, Nginx, Gunicorn, systemd, Let's Encrypt

---

## Rodar no computador

**1. API** (fica em `http://127.0.0.1:8000`)

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows  (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env          # Linux/Mac: cp. Depois preencha a SECRET_KEY
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

**2. Páginas** (em outro terminal, com o Node.js; não precisa instalar nada)

```bash
node frontend/server.js
```

Abra `http://127.0.0.1:5500`. O painel fica em
`http://127.0.0.1:5500/pages/admin-login.html`. O Live Server do VS Code, na
porta 5500, também funciona.

No desenvolvimento, os e-mails aparecem no terminal da API (inclusive o
código de entrada do painel), a reserva é confirmada sem pagamento e o Google
Analytics fica desligado.

**Testes** (na pasta `backend`)

```bash
python manage.py test --parallel 4
```

---

## Estrutura

```text
backend/    API Django (apps: reservas, pagamentos, clientes, cupons,
            adicionais, configuracao_laje, dias_bloqueados, historico,
            users, documentos, avaliacoes, notificacoes, visitas)
frontend/   páginas, CSS e JavaScript
deploy/     configuração do servidor (Nginx, systemd, backup, atualização)
docs/       documentação (requisitos, regras, API, manuais, deploy)
projeto/    planejamento (sprints) e arte do ícone do aplicativo
```

---

## Documentação

| Assunto | Onde |
| --- | --- |
| Regras de negócio | [docs/02-RegrasDeNegocio.md](docs/02-RegrasDeNegocio.md) |
| Arquitetura e diagramas | [docs/03-Arquitetura.md](docs/03-Arquitetura.md) e [docs/diagramas](docs/diagramas) |
| Banco de dados | [docs/04-BancoDeDados.md](docs/04-BancoDeDados.md) |
| API | [docs/05-API.md](docs/05-API.md) |
| Manuais | [administrador](docs/06-ManualAdministrador.md) e [cliente](docs/07-ManualCliente.md) |
| Publicação (`.env`, banco, HTTPS, Mercado Pago, backup) | [docs/08-Deploy.md](docs/08-Deploy.md) |
| Passo a passo na VPS da Hostinger | [docs/09-Hostinger.md](docs/09-Hostinger.md) |
| Segurança da VPS | [docs/10-SegurancaVPS.md](docs/10-SegurancaVPS.md) |
| Google Analytics | [docs/11-GoogleAnalytics.md](docs/11-GoogleAnalytics.md) |
| O que mudou e o que vem depois | [CHANGELOG.md](CHANGELOG.md) e [ROADMAP.md](ROADMAP.md) |

---

## Autor

Fabio Esmilde
