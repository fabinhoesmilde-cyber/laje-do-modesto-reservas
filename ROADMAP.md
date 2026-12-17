# ROADMAP

# Laje do Modesto Reservas

## Objetivo

Planejamento do desenvolvimento do sistema **Laje do Modesto Reservas**:
o que já está pronto e o que falta.

Legenda: ✅ pronto · 🔄 em andamento · ⏳ não começado

---

# Versão 1.0 - Fundação do Sistema

**Status:** ✅ Concluída

* API REST, cadastro de clientes, reservas, status, cupons e adicionais.
* Página inicial, página de reservas, login e painel administrativo.
* Login por token, logout e rotas do administrador protegidas.
* Aprovação e rejeição de alterações e cancelamentos.
* Documentação inicial.

---

# Versão 1.1 - Melhorias Administrativas

**Status:** ✅ Concluída

* ✅ Agenda (calendário) do administrador
* ✅ Filtros por situação, abas por período e busca por código ou nome
* ✅ Bloqueio de datas
* ✅ Cadastro manual de reservas (telefone/balcão)
* ✅ Edição de data e horário pelo painel (quando o valor não muda)
* ✅ Cancelamento pelo painel, com devolução integral ou pela regra do prazo
* ✅ Indicadores do mês no topo do painel
* ✅ Histórico de tudo o que acontece (reservas, pagamentos, cadastros)
* Exclusão de reservas: **não será feita** de propósito. Reserva é
  cancelada, nunca apagada, para não perder o histórico e os pagamentos.

---

# Versão 1.2 - Experiência do Cliente

**Status:** ✅ Concluída (exceto comprovante)

* ✅ Calendário com datas indisponíveis em tempo real
* ✅ Horários disponíveis conforme a configuração
* ✅ Área do cliente: cadastro, login, minhas reservas, alteração,
  cancelamento e recuperação de senha
* ✅ Interface ajustada para celular
* ⏳ Comprovante da reserva para imprimir/baixar

---

# Versão 1.3 - Pagamentos

**Status:** ✅ Concluída (exceto comprovante)

* ✅ Pix e cartão pelo Mercado Pago (Orders API)
* ✅ Confirmação automática pelo webhook, com assinatura conferida
* ✅ Conferência periódica das cobranças (caso um aviso se perca)
* ✅ Devolução automática pelo Mercado Pago e controle das devoluções
  manuais (pagamentos feitos por fora)
* ✅ Cobrança da diferença em pedidos de alteração
* ⏳ Comprovante de pagamento

---

# Versão 1.4 - Relatórios

**Status:** ✅ Concluída (exportação em CSV no lugar de PDF)

* ✅ Relatório de reservas e faturamento por período
* ✅ Relatório de pagamentos
* ✅ Gráfico por mês, adicionais, horários e cupons mais usados
* ✅ Ficha do cliente
* ✅ Exportação em CSV (abre no Excel)
* ⏳ Exportação em PDF

---

# Versão 2.0 - Produção

**Status:** 🔄 Em andamento

* ✅ Configurações de produção pelo `.env` (HTTPS, HSTS, CORS, CSRF)
* ✅ Registro de erros (logs) em arquivo
* ✅ Tarefas automáticas (`tarefas_periodicas`)
* ✅ Suporte a PostgreSQL pelo `.env` e guia de migração dos dados
* ✅ Dados migrados para o PostgreSQL no computador de desenvolvimento
* ✅ Comandos para testar os e-mails, conferir a conta do Mercado Pago e
  zerar os dados de teste
* ✅ Documentos versionados (termos, regulamento, privacidade, cookies),
  aceites imutáveis, página "Documentos e políticas" e aviso de cookies
* ✅ Direito de arrependimento (art. 49 do CDC) no cancelamento
* ✅ Cancelamento com multa por faixa de dias (regra v2), só para reservas novas
* ⏳ Publicar os textos da regra v2 (passo a passo no Manual do Administrador)
* ⏳ Revisar e publicar os documentos (pontos `[A CONFIRMAR]`)
* ✅ Conta do vendedor no Mercado Pago (credenciais de produção e webhook),
  testada com Pix real: confirmação e devolução
* ✅ Servidor começou com banco vazio (sem dados de teste para zerar)
* ✅ Hospedagem escolhida (VPS Hostinger) e arquivos do servidor prontos
  (`deploy/`, guia [docs/09-Hostinger.md](docs/09-Hostinger.md))
* ✅ Hospedagem (VPS Hostinger) e domínio `lajedomodesto.com.br` contratados
* ✅ Publicado com HTTPS (Let's Encrypt, renovação automática)
* ✅ Backup automático diário do banco
* ⏳ Cópia dos backups fora da VPS
* ⏳ Monitoramento (aviso se o site cair)

Guia: [docs/08-Deploy.md](docs/08-Deploy.md)

---

# Ideias para depois

* Notificações por WhatsApp.
* Comprovantes em PDF.
* Dashboard financeiro avançado.
* Venda de ingressos para eventos com QR Code na Minha conta e validação
  na portaria (planejamento em
  [docs/10-IngressosEventos.md](docs/10-IngressosEventos.md)).

---

**Projeto:** Laje do Modesto Reservas

**Versão Atual:** 1.4

**Próxima Versão:** 2.0 (produção)

**Status Geral:** No ar em https://lajedomodesto.com.br; faltam publicar os documentos e a cópia externa dos backups
