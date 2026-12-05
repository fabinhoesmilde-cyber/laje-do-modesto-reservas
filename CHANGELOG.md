# CHANGELOG

Todas as mudanças importantes do projeto **Laje do Modesto Reservas** serão registradas neste documento.

---

# Revisão geral (etapas 1 a 7)

## Segurança e regras

* Login com prazo de validade (administrador 12 horas, cliente 7 dias) e
  "Sair" que invalida o token no servidor.
* Reservas e pagamentos só mudam pelas ações com regra (sem edição "por fora").
* Histórico de tudo o que acontece, com quem fez.
* Rota pública de consulta por CPF e código removida.

## Painel

* Reservas por vir na frente; já realizadas e canceladas separadas por mês.
* Indicadores do mês, ficha do cliente, devoluções pendentes, histórico e
  exportação CSV.
* Cancelar e editar reserva pelo painel.
* Avisos no lugar das caixas do navegador e ajustes para celular.

## Produção

* Configurações de HTTPS, CORS, CSRF, cache e logs pelo `.env`
  (modelo em `backend/.env.example`).
* PostgreSQL pelo `.env`, com guia de migração dos dados.
* Comando `tarefas_periodicas`: confere pagamentos pendentes no Mercado Pago
  e expira reservas vencidas.
* Documentação atualizada (API, deploy, roadmap, README).

---

# Versão 1.0

## Backend

* Estrutura inicial da API REST.
* Cadastro de clientes.
* Cadastro de reservas.
* Sistema de status.
* Cupons.
* Adicionais.
* Estrutura de pagamentos.

## Frontend

* Página inicial.
* Página de reservas.
* Consulta de reservas.
* Login administrativo.
* Painel administrativo.

## Segurança

* Login administrativo.
* Token Authentication.
* Logout.
* Proteção das rotas.

## Administração

* Dashboard.
* Pesquisa de reservas.
* Aprovação de alterações.
* Aprovação de cancelamentos.

## Layout

* Responsividade inicial.
* Organização do CSS.
* Melhorias para dispositivos móveis.

## Documentação

* Criação da documentação oficial.
* Definição das regras de negócio.
* Documentação da API.
* Manual do administrador.
* Manual do cliente.

---

# Próxima Versão

Versão 1.1

* Calendário Administrativo.
* Calendário Inteligente.
* Filtros.
* Dashboard Financeiro.

---

**Última atualização:** Julho de 2026
