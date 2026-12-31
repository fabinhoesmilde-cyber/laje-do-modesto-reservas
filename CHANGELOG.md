# CHANGELOG

Todas as mudanças importantes do projeto **Laje do Modesto Reservas** serão registradas neste documento.

---

# Feliz 2027 na página inicial (temporário)

* O topo da página inicial mostra **Feliz 2027**, com fogos por alguns
  segundos e a contagem para a virada até a meia-noite.
* **Volta sozinho ao normal** em 04/01/2027, à 00:00 (horário de Brasília),
  sem precisar publicar de novo. A data fica em `FIM`, no
  `frontend/js/ano-novo.js`. Sem migrations.

---

# Google Analytics com permissão do visitante

* O site usa o Google Analytics. O código `G-...` fica em
  `frontend/js/config.js`; vazio, fica **desligado**.
* Ligado, o aviso de cookies pergunta (**Recusar**, **Escolher**,
  **Aceitar**). Nada do Google carrega antes do aceite.
* Mede páginas vistas, etapas da reserva, ida ao pagamento, reserva paga (com
  valor) e cliques no WhatsApp. Não envia dados pessoais nem o código da
  reserva, e fica fora do painel e das páginas da conta.
* **Recusar todos**, na janela de preferências, agora já salva a escolha.
* Exige atualizar o `cabecalhos.conf` do Nginx e publicar as novas Políticas
  de Cookies e de Privacidade: `docs/11-GoogleAnalytics.md`. Sem migrations.

---

# Nova tela de reserva confirmada

* A tela que aparece depois do pagamento aprovado foi refeita: agradece a
  reserva, mostra o código em destaque (com botão **Copiar**) e quantos dias
  faltam para a festa.
* Mostra tudo o que o cliente precisa saber: data por extenso, horário
  (avisando quando termina no dia seguinte), duração, convidados, o que foi
  pago item a item, a forma de pagamento, a regra de cancelamento, os
  próximos passos e o endereço e contato da laje (mapa, WhatsApp e e-mail).
* Botões **Adicionar à agenda** (arquivo .ics) e **Imprimir / salvar**.
* As outras situações (aguardando, expirada, cancelada) ganharam um cartão
  com ícone.
* A resposta de `/api/situacao-pagamento/` traz os detalhes só com a reserva
  confirmada, e continua sem dados pessoais do cliente. Sem migrations.

---

# Puxar para atualizar no aplicativo

* No app instalado (cliente e painel), puxar a tela para baixo no topo da
  página atualiza. Substitui a barra **Atualizar**.
* Não funciona dentro de janelas e listas abertas, para não atualizar sem
  querer. Se houver algo preenchido e não enviado, pergunta antes.
* Só muda a tela: sem migrations.

---

# Reservas expiradas, barra Atualizar e decisão pela notificação

* **Minha conta:** reserva não paga no prazo sai de "Sua próxima reserva" e
  da aba **Próximas** e vai para a aba nova **Expiradas**. Festa de hoje que
  já terminou passa para **Passadas**.
* **Aplicativo (cliente e painel):** barra no topo com a hora da última
  atualização e o botão **Atualizar**. Só aparece no app instalado. Se houver
  algo preenchido e não enviado, pergunta antes.
* **Painel:** a janela da reserva mostra o pedido de alteração ou de
  cancelamento no alto, com **Aprovar** e **Rejeitar**. Abrir pela
  notificação busca os dados de novo antes de mostrar.
* Alteração que ainda espera o cliente pagar a diferença aparece na janela
  com essa explicação (antes a notificação chegava e a janela não dizia nada).
* Corrigido: na **Agenda**, reserva com pedido de alteração não abria.
* **Notificações no celular:** a lista cabe na tela e rola até o fim.
* Sem migrations. Nenhuma regra de reserva, preço ou cancelamento mudou.

---

# Adicional que já inclui outro

* Em **Configurações > Adicionais**, cada adicional ganhou **Já inclui**:
  marque os que já vêm dentro dele. Quem escolhe o maior não consegue
  contratar o menor à parte.
* Na reserva, o menor fica bloqueado com "Já incluso em ...", sai da seleção
  se já estava marcado e o preço é recalculado. O mesmo na alteração em
  Minha conta e em **Nova reserva** do painel.
* O servidor recusa os dois juntos nos três caminhos (RN-209). Reservas que
  já tinham os dois continuam iguais, com o mesmo valor.
* Substitui um bloqueio antigo preso a nomes de adicionais que não existem
  mais.
* O histórico mostra quando a relação muda.
* Migration: `adicionais.0003` (só acrescenta uma tabela de ligação).

---

# Cancelamento com multa por faixa de dias (regra v2)

* **Só para reservas novas do site**, e só depois que o administrador
  publicar um Regulamento marcado com a regra v2. Até lá nada muda.
  Reservas existentes e as criadas no painel continuam na v1.
* Arrependimento (7 dias da contratação): devolve tudo. Depois, multa de
  20% / 30% / 40% / 50% (15 ou mais / 14 a 7 / 6 a 3 / menos de 3 dias) e
  aprovação do administrador. Materiais de limpeza e higiene sempre
  devolvidos; taxa de serviço retida quando há multa (RN-206).
* Cada reserva guarda a regra, a data do aceite da tabela, a parte dos
  materiais e o percentual aplicado. A regra vendida não pode ser trocada.
* Site: tabela de multas com os valores da reserva e aceite próprio na etapa
  Termos, preço dividido em data + materiais, tabela no resumo final e conta
  detalhada antes de confirmar o cancelamento.
* Se a multa mudar de faixa entre abrir a tela e confirmar, o pedido não é
  feito e o cliente vê o valor novo.
* Aprovar, ou cancelar pelo painel um pedido já feito, usa o valor do dia do
  pedido.
* Painel: valor dos materiais em Configurações > Valores, escolha da regra
  no editor do Regulamento, regra e multa no detalhe da reserva e no CSV.
* E-mails e comprovante com a regra e os valores de cada reserva.
* Passo a passo para ligar a regra em `docs/06-ManualAdministrador.md`.
* Migrations: `reservas.0018`, `configuracao_laje.0005`, `documentos.0002`
  (só acrescentam campos).

---

# Contador de visitantes do site

* Cartão **Visitantes do site** no Dashboard: hoje, últimos 7 dias, este
  mês e total. Só administradores veem. É uma estimativa.
* Contagem própria (app `visitas`), sem cookie, sem serviço de terceiros e
  sem guardar o IP: ele vira um código embaralhado que vale só no dia, para
  não contar a mesma pessoa duas vezes. Ficam guardados só os totais (RN-606).
* Não conta robôs conhecidos, quem está com o painel aberto no navegador nem
  quem liga "não me rastreie".
* Os códigos do dia também não entram no backup (`deploy/backup.sh`).
* Janela "Preferências de cookies" explica a contagem; o aviso aparece mais
  uma vez para todos.
* **Antes de atualizar o servidor**, publique as versões novas da Política de
  Cookies e da Política de Privacidade, que explicam a contagem.
* Migration: `visitas.0001` (só cria tabelas novas).

---

# Correção: datas bloqueadas na agenda do administrador

* A agenda do painel buscava só as reservas. Agora também mostra as datas
  bloqueadas, com faixa vermelha e a etiqueta "Bloqueado: motivo"
  (clicar não abre nada), e a cor entrou na legenda.
* Se as datas bloqueadas não carregarem, as reservas continuam na tela e
  aparece um aviso.

---

# Ícone novo do aplicativo

* O aplicativo do cliente e o do painel usam o logotipo redondo novo: ícones
  (192, 512, maskable, apple-touch-icon, favicon) e telas de abertura do
  iPhone, em `assets/icons/v2` e `assets/splash/v2`. Pasta nova para ninguém
  ficar com a imagem antiga guardada.
* `sw.js` na versão `laje-v2`.
* Arte original e script que gera os tamanhos em `projeto/icone-do-app`.
* Quem já instalou pode precisar remover e instalar de novo (no iPhone,
  sempre).
* O comprovante em PDF e a página "sem internet" também usam o logotipo novo
  (`assets/img/logo-laje-v2.png`).

---

# Visual novo do painel

* Painel nas cores da marca (preto, branco e dourado), com o logotipo
  redondo no menu e fonte do próprio sistema (sem baixar fonte de outro
  site). Tudo em `css/painel-tema.css`, carregado depois de `admin.css`:
  nenhuma função foi removida.
* Menu lateral em grupos (Visão geral, Reservas, Gestão, Sistema), com o
  item **Notificações** e o número de não lidas. No celular o menu fica
  recolhido atrás de um botão.
* Dashboard: indicadores em cartões com ícones padronizados, gráfico
  **Faturamento por mês** (últimos 6 meses), **Reservas por situação**,
  próxima reserva e **notificações recentes** (`js/admin-dashboard.js`,
  só leitura de `/painel/relatorio/` e `/painel/notificacoes/`).
* Cards da lista de reservas com ícones no lugar de emojis; botões
  Aprovar/Rejeitar com cores.
* Clientes, Pagamentos, Relatórios, Avaliações, Histórico, Documentos,
  Configurações e o detalhe da reserva no mesmo visual.
* Agenda: topo com o logotipo, legenda das cores e os ícones, que não
  apareciam porque a página não carregava a biblioteca de ícones.

---

# Central de notificações e notificações no celular (Web Push)

* **Sino no topo do painel** com o número de não lidas e a lista:
  nova reserva, cancelamento, pedido de alteração, reserva alterada e
  pagamento. Marcar como lida, marcar todas, ver a reserva e carregar
  mais. Cada administrador tem a própria lista; quem fez a ação não é
  avisado dela.
* As notificações nascem de `historico.registro.registrar` (mesma
  transação da ação) e, a de nova reserva, no mesmo momento do e-mail
  para a equipe.
* **Web Push** (Configurações → Notificações no celular): ativar neste
  aparelho, notificação de teste, lista de aparelhos e remover. iPhone
  com o painel instalado na tela inicial (iOS 16.4+); Android e
  computador pelo navegador. O texto no aparelho é genérico (sem dados do
  cliente) e o toque abre a reserva no painel.
* O envio sai depois da transação, em segundo plano. Aparelho que recusa
  (404/410) sai da lista; outras falhas ficam no log e, após 10 seguidas,
  a inscrição sai. "Sair" desliga o aparelho; desativar um administrador
  remove os aparelhos dele.
* Lidas há mais de 12 meses são apagadas por `tarefas_periodicas`.
* Novo app `notificacoes` (migration `0001_central_e_push`), biblioteca
  `pywebpush` e o comando `gerar_chaves_push` (grava as chaves VAPID no
  `.env` sem mostrar a privada).
* No servidor: `atualizar.sh`, `gerar_chaves_push` uma vez e reiniciar a
  API (docs/09).

---

# Correção: versão antiga guardada no navegador

* Depois da atualização da sessão do painel, navegadores que tinham o JS
  antigo guardado (até 1 hora) misturavam página nova com JS antigo e
  mostravam "Sua sessão expirou" logo depois de entrar.
* Nginx: páginas, CSS e JS passam a ser conferidos a cada visita
  (`Cache-Control: no-cache`, resposta 304 quando nada mudou). Depois de
  cada `atualizar.sh` todos recebem a versão nova na hora.
* No servidor: trocar o `expires 1h` do `/etc/nginx/sites-available/laje`
  e copiar o `seguranca.conf` (passos em docs/09).

---

# Sessão do painel em cookies seguros e "Confiar neste dispositivo"

* O login do administrador saiu do localStorage: agora fica em cookies
  HttpOnly (o JavaScript não lê), SameSite=Strict e Secure em HTTPS, com
  proteção CSRF (cabeçalho `X-CSRFToken`). No banco ficam só hashes.
* **Confiar neste dispositivo por 30 dias** (na tela do código): nos 30
  dias seguintes, contados do código e sem renovar, o aparelho entra só
  com a senha e o painel continua aberto. Sem marcar, 12 horas como antes.
* A chave da sessão muda a cada 24 horas de uso.
* Nova tela **Sessões e aparelhos** (Configurações → Acesso ao painel):
  encerrar uma sessão, deixar de confiar num aparelho ou sair de todos os
  outros. Cada administrador vê só os próprios.
* Trocar ou redefinir a senha e desativar um administrador encerram as
  sessões e os aparelhos confiáveis dele.
* A verificação em duas etapas continua ligada; o login dos clientes não
  mudou.
* Migrations: `users 0004_sessoes_do_painel` e
  `historico 0005_sessao_admin_encerrada`. No servidor, só o
  `atualizar.sh` (nada muda no Nginx nem no `.env`).

---

# Aplicativo (PWA)

* O site pode ser instalado na tela inicial do iPhone e do Android, sem
  loja: `pages/manifest.json` ("Laje do Modesto", nome curto "Laje") e
  `pages/manifest-painel.json` ("Laje Painel", abre direto no painel, usado
  pelas páginas admin*).
* Ícones (192, 512, maskable, apple-touch-icon, favicon) e telas de
  abertura do iPhone gerados a partir do logotipo, em `assets/icons` e
  `assets/splash`.
* Service worker (`pages/sw.js`): páginas públicas, CSS e JS com a
  internet primeiro (cópia só sem conexão); imagens da cópia guardada.
  **Nunca guarda a API nem as páginas do painel.** Sem internet, mostra
  `offline.html`.
* `js/pwa.js` registra o service worker (só em HTTPS ou no computador) e
  mostra o botão "Instalar o aplicativo" quando o navegador permite.
* Página `instalar.html` com o passo a passo (iPhone e Android), com link
  no rodapé da página inicial.
* No servidor não muda nada: o manifest é `.json` (o Nginx já entrega com
  o tipo certo).

---

# O que está incluso na locação

* Página inicial: seção "Incluso na locação" (Wi-Fi liberado,
  churrasqueira e freezer, sem cobrança adicional), com o valor da locação
  vindo de Configurações > Valores e a taxa de serviço informada à parte.
  Link "O que inclui" no menu.
* Reserva: aviso no passo de adicionais e linha "Inclui ..." no resumo.
* Lista única em `frontend/js/incluso.js` (para mudar os itens, só ali).
* Exemplo do campo de adicionais no painel deixou de sugerir
  "Churrasqueira" (é item incluso, não adicional pago).

---

# Comprovante em PDF e e-mail de cancelamento

* O e-mail de reserva confirmada leva o **comprovante em PDF** (ReportLab):
  logotipo, código, data, horário, serviços e valores discriminados
  (locação, horas extras, adicionais, cupom, taxa), total, situação do
  pagamento e contato da Laje. Diz que não é documento fiscal e não leva
  CPF (LGPD, art. 6º, III).
* O cliente que **cancela** passa a receber a confirmação por e-mail (antes
  não recebia nada): no cancelamento grátis, na hora; no pedido com taxa,
  só quando o administrador aprova. Informa valor pago, valor retido e a
  devolução (Mercado Pago ou direta).
* Sem duplicidade: campos `comprovante_enviado_em` e
  `email_cancelamento_enviado_em` (migration `reservas/0017`); se o envio
  falha, a marca é desfeita.
* Logotipo oficial em `frontend/assets/img/logo-laje.png` (fundo de fora
  do círculo removido; a marca não foi alterada).
* `testar_emails` mostra os e-mails novos e o PDF de exemplo.

---

# Correção: banco novo sem as situações de reserva

* Migration `reservas/0016_cria_todos_os_status` cria as 8 situações de
  reserva em qualquer banco novo. Antes só AGUARDANDO_PAGAMENTO e EXPIRADA
  eram criadas, e no servidor recém-instalado o pagamento aprovado não
  conseguia confirmar a reserva (faltava CONFIRMADA).
* Testes passam a reaproveitar as situações criadas pela migration.

---

# Taxa de serviço

* Taxa de serviço fixa por reserva (padrão R$ 20,00), editável em
  Configurações > Valores; aparece em linha própria no resumo da reserva,
  no e-mail, no detalhe da Área do Cliente, no painel e no CSV.
* O cupom não desconta a taxa. Reserva do painel cobra por padrão, com
  opção de tirar. Relatório soma as taxas de serviço.
* Cancelamento: no prazo grátis e no arrependimento a taxa volta; fora do
  prazo fica retida e a multa de 20% vale sobre o restante.
* Home: o "a partir de" mostra o valor já com a taxa.
* Rascunho do Regulamento: cláusula da taxa [A CONFIRMAR].

---

# Avaliações, aviso de nova reserva e crédito do desenvolvedor

* E-mail de agradecimento no dia seguinte à festa (a partir das 10h, uma
  vez por reserva) com link para avaliar de 1 a 5 estrelas; notas de 1 a 3
  pedem o que não foi bom; sugestão de melhoria opcional.
* Página pública `avaliar.html` e menu **Avaliações** no painel (média,
  distribuição, filtro de notas baixas e comentários).
* Administradores ativos recebem e-mail quando uma reserva é confirmada
  (quem criou pelo painel não recebe o próprio aviso).
* Rascunho da Política de Privacidade: item sobre a avaliação [A CONFIRMAR].
* Rodapé do site: "Desenvolvido por Fabio Esmilde".

---

# Acesso ao painel: senha e administradores

* Configurações > Acesso ao painel: todo administrador troca a própria
  senha (mantém este aparelho, desconecta os outros, e-mail de aviso).
* O dono técnico (superusuário) adiciona administradores por convite por
  e-mail (a pessoa cria a própria senha; link de 48 horas), reenvia o
  convite, desativa e reativa. Ninguém é apagado nem desativa a si mesmo.
* Histórico: senha trocada no painel, administrador adicionado,
  desativado e reativado.
* Na troca de senha (cliente e administrador) o e-mail de aviso sai antes
  de trocar o token, para o aparelho não cair enquanto o e-mail é enviado.

---

# Trocar a senha na Minha conta

* Bloco "Senha" na área do cliente: senha atual, nova e confirmação.
* Mantém este aparelho conectado e desconecta os outros; anula links de
  "Esqueci minha senha" pendentes; envia e-mail avisando da troca.

---

# Login do administrador

* Mesma resposta para usuário inexistente, senha errada e conta de
  cliente; bloqueio de 15 minutos depois de 5 erros seguidos.
* Código de 6 números por e-mail na segunda etapa do login (10 minutos,
  5 tentativas).
* "Esqueci a senha" do administrador, com link de 1 hora.
* Entradas, falhas e trocas de senha no Histórico.
* Tela de login nova, link "Área do administrador" no rodapé e atalho
  `/painel` no servidor.
* `/admin/` do Django pode ser desligado (`ADMIN_DJANGO_ATIVO=False`).

---

# Publicação na VPS

* Pasta `deploy/`: Nginx (site e API no mesmo domínio), serviços do
  systemd para a API (Gunicorn), tarefas a cada 5 minutos e backup diário,
  e script de atualização.
* `requirements-producao.txt` com o Gunicorn.
* `config.js` usa `/api` sozinho quando o site não está em 127.0.0.1.
* Guia [docs/09-Hostinger.md](docs/09-Hostinger.md).

---

# Documentos, aceites e LGPD (etapas 1 a 6)

* Documentos com versão: Termos de Locação, Condições e Regulamento de
  Reservas, Política de Privacidade e Política de Cookies. Versão publicada
  não muda nem é excluída.
* Aceite na reserva (termos e regulamento) e ciência da privacidade, com
  data, IP, navegador e hash do texto. Aceites não podem ser alterados nem
  apagados. Mudança relevante pede novo aceite no pedido de alteração.
* Cliente vê os documentos aceitos em cada reserva; administrador vê na
  reserva, na ficha do cliente e por versão.
* Painel "Documentos e termos": rascunho, prévia, publicação e aceites.
* Página pública "Documentos e políticas", links no rodapé e aviso de
  cookies informativo (o site não usa cookies opcionais).
* Rascunhos sugeridos dos 4 documentos (`criar_rascunhos_documentos`), sem
  revisão jurídica, com pontos `[A CONFIRMAR]`; o sistema não publica texto
  com essa marca.
* Cancelamento com direito de arrependimento (art. 49 do CDC): em até 7
  dias da contratação é grátis e automático, qualquer que seja a data do
  evento. A taxa de 20% só vale com menos de 7 dias para o evento e
  depois dos 7 dias da contratação.
* O cliente não cancela depois do horário de início da festa.
* Reserva: cartão "Regras da Laje" na etapa de termos.
* Reserva: cartões redesenhados, resumo final novo e preço da hora extra.
* Página inicial com visual novo.
* Documentação atualizada: regras RN-202, RN-203, RN-206, RN-207, RN-304,
  RN-501 e as novas RN-600; manuais, banco, API e deploy.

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
