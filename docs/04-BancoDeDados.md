# Banco de Dados

# Laje do Modesto Reservas

## Objetivo

Este documento descreve a estrutura do banco de dados utilizada pelo sistema **Laje do Modesto Reservas**.

O banco de dados é responsável por armazenar todas as informações do sistema de forma organizada, segura e consistente.

---

# Banco utilizado

## Desenvolvimento

SQLite

## Produção

PostgreSQL

---

# Entidades do Sistema

Atualmente o sistema é composto pelas seguintes entidades:

* Clientes
* Reservas
* Status das Reservas
* Cupons
* Adicionais
* Pagamentos
* Usuário Administrador
* Conta do Cliente (usuário ligado ao cliente)
* Cadastro Pendente
* Reinício de Senha
* Documento (versões das políticas e termos)
* Aceite (registro do aceite de um documento)

---

# Cliente

Responsável por armazenar os dados do cliente.

Principais informações:

* Nome
* CPF
* Telefone
* E-mail

Cada cliente poderá possuir várias reservas.

O cliente pode ter, opcionalmente, uma **conta de acesso** (um usuário). Quem reservou como visitante não tem conta. Se a conta for apagada, o cliente e as reservas permanecem.

---

# Reserva

É a entidade principal do sistema.

Cada reserva possui:

* Cliente
* Código da reserva
* Data
* Hora de início
* Hora de término
* Quantidade de convidados
* Valor total
* Status
* Forma de pagamento

Também guarda, entre outros:

* Valores: base, desconto, adicionais e total.
* Horas extras contratadas.
* Pedido de alteração pendente (nova data e novo horário).
* Dados do cancelamento: percentual da multa, total retido, valor a devolver e data do cancelamento.
* Regra de cancelamento vendida (`politica_cancelamento`, v1 ou v2), quando o cliente aceitou a tabela de multas (`politica_aceita_em`) e a parte dos materiais dentro do valor base (`valor_materiais`). Estes três campos não mudam depois da criação.

Também poderá possuir:

* Cupons
* Adicionais

---

# Status da Reserva

Os status controlam a situação da reserva.

Exemplos:

* PENDENTE
* CONFIRMADA
* CANCELADA
* ALTERACAO_SOLICITADA
* CANCELAMENTO_SOLICITADO

---

# Cadastro Pendente

Guarda o pedido de cadastro até o cliente confirmar o e-mail: nome, e-mail, CPF, telefone, validade e data de uso. Não guarda senha e guarda apenas o **hash** do token enviado por e-mail.

---

# Reinício de Senha

Guarda o pedido de "esqueci minha senha": usuário, validade e data de uso. Também guarda apenas o hash do token.

---

# Pagamentos

Responsável por registrar:

* Valor
* Forma de pagamento
* Data
* Situação do pagamento

Exemplos de situação:

* Pendente
* Pago
* Cancelado

---

# Cupons

Cada cupom poderá possuir:

* Código
* Percentual de desconto
* Data de validade
* Ativo ou inativo

---

# Adicionais

Itens opcionais da reserva.

Exemplos:

* Churrasqueira
* Freezer
* Decoração
* Outros serviços

`ja_inclui` liga um adicional aos que já vêm dentro dele (RN-209).

---

# Documento

Uma linha por versão de cada documento (`privacidade`, `cookies`, `locacao`, `regulamento`).

* tipo, versão (única por tipo), título, conteúdo, o que mudou
* exige novo aceite
* situação: `RASCUNHO` ou `PUBLICADO` (no máximo um rascunho por tipo)
* hash do conteúdo (SHA-256), publicado em, publicado por

Versão publicada não pode ser alterada nem excluída, nem pelo ORM.

---

# Aceite

Registro de que um cliente aceitou (ou tomou ciência de) uma versão de um documento.

* cliente, reserva (opcional), documento
* natureza: `ACEITE` ou `CIENCIA`; origem (reserva, alteração etc.)
* data e hora, IP, navegador, hash do texto aceito, registrado por

Aceite não pode ser alterado nem apagado (só o `zerar_dados_de_teste` apaga, antes de abrir).

---

# Usuário Administrador

O sistema possuirá apenas um usuário administrador.

Esse usuário será responsável por toda a administração do sistema.

---

# Notificações do painel

* **Notificacao** (`notificacoes`): uma por administrador — tipo, título,
  texto, reserva e código, criada em, lida em. Lidas há mais de 12 meses
  são apagadas por `tarefas_periodicas`.
* **InscricaoPush**: aparelho que recebe notificações (Web Push) —
  administrador, endereço de entrega do navegador (`endpoint`, único),
  chaves públicas do navegador (`p256dh`, `auth`), nome do aparelho,
  último envio e falhas seguidas. Sai sozinha quando o aparelho recusa
  (HTTP 404/410) ou depois de 10 falhas seguidas.

---

# Visitas do site

* **VisitantesDoDia** (`visitas`): dia e quantidade. É só isto que fica.
* **MarcaDoDia** e **SegredoDoDia**: códigos do dia atual, apagados no dia
  seguinte por `tarefas_periodicas` (RN-606).

---

# Relacionamentos

Um cliente pode possuir várias reservas.

Uma reserva pertence a um único cliente.

Uma reserva possui apenas um status.

Uma reserva poderá possuir vários adicionais.

Uma reserva poderá utilizar um cupom.

Uma reserva possuirá um pagamento.

Um cliente e uma reserva podem ter vários aceites; cada aceite aponta para uma versão de documento.

---

# Objetivo

A estrutura do banco foi planejada para facilitar futuras expansões do sistema sem necessidade de alterações significativas.

---

**Versão:** 1.2

**Status:** Em desenvolvimento