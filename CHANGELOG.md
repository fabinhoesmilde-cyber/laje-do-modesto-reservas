# CHANGELOG

Todas as mudanças importantes do projeto **Laje do Modesto Reservas** serão registradas neste documento.

---

# Preparação para abrir

* Janela de Configurações redesenhada: cartões com resumo do que está
  salvo e telas com formulário e lista lado a lado (e uma coluna no celular).
* Informações da Laje passaram a funcionar (antes o botão Salvar não fazia
  nada) e vão no rodapé de todos os e-mails aos clientes.
* Valores com simulação do preço; horários com exemplo; cupons com
  situação (ativo, vencido, esgotado, agendado) e barra de usos.
* Corrigido: o botão de ativar/desativar cupom dava erro; o cartão
  Horários não abria depois de voltar de outra tela.
* E-mails de alteração com devolução: a frase da devolução agora vem depois
  dos dados da reserva.
* Comandos novos: `testar_emails` (prévia e envio de teste de cada e-mail),
  `conferir_mercadopago` (de quem é o token, sem mostrá-lo) e
  `zerar_dados_de_teste` (apaga reservas e clientes de teste e mantém as
  configurações).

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
