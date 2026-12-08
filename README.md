# Sistema de Reservas - Laje do Modesto

Sistema para gerenciar as reservas da Laje do Modesto: agenda, pagamento
online, pedidos de alteração e cancelamento, área do cliente e painel do
administrador.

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
- **Banco:** SQLite no desenvolvimento, PostgreSQL em produção
- **Pagamentos:** Mercado Pago (Orders API e webhook)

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
            adicionais, configuracao_laje, dias_bloqueados, historico, users)
frontend/   páginas, CSS e JavaScript
docs/       documentação (requisitos, regras, API, manuais, deploy)
postman/    coleção para testar a API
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
