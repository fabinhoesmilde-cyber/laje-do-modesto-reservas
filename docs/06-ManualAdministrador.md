# Manual do Administrador

# Laje do Modesto Reservas

## Objetivo

Este manual descreve todas as funcionalidades disponíveis para o administrador do sistema **Laje do Modesto Reservas**.

O administrador é o responsável pelo gerenciamento completo das reservas e pela administração do funcionamento da plataforma.

---

# Como o painel é organizado

O menu lateral (preto, com o logotipo) separa as telas em grupos:

* **Visão geral:** Dashboard, Agenda e Notificações (o número dourado é
  o de não lidas; abre a mesma lista do sino).
* **Reservas:** Reservas, Clientes e Pagamentos.
* **Gestão:** Relatórios, Avaliações, Histórico e Documentos e termos.
* **Sistema:** Configurações e o botão **Sair**.

No celular o menu fica recolhido no topo: toque no botão de três linhas
para abrir e escolha a tela.

O **Dashboard** mostra os 6 indicadores (cada um abre a lista filtrada),
o gráfico **Faturamento por mês** dos últimos 6 meses (passe o mouse ou o
dedo nas barras para ver o valor), **Reservas por situação** no mesmo
período, a **próxima reserva**, as **notificações recentes** e a lista de
reservas. Os números dos gráficos são os mesmos de **Relatórios** (pela
data do evento).

---

# Acesso ao Sistema

Para chegar ao login do painel:

* clique em **Área do administrador**, no rodapé da página inicial; ou
* digite `seudominio.com.br/painel`.

O login tem duas etapas:

1. Informe **usuário** e **senha** e clique em **Continuar**.
2. Abra o e-mail do administrador e digite o **código de 6 números**. O
   código vale 10 minutos. Se não chegar, confira o spam ou clique em
   **Reenviar código**.

**Confiar neste dispositivo:** na tela do código, marque **Confiar neste
dispositivo por 30 dias** no seu celular ou computador. Nos 30 dias
seguintes (contados do código, sem renovar), esse aparelho entra só com a
senha e o painel continua aberto, sem pedir login. Depois dos 30 dias, a
entrada pede o código uma vez e você pode marcar de novo. **Não marque em
computador de outra pessoa.** Sem marcar, o painel fica aberto por até 12
horas, como antes.

**Aplicativo autenticador (recomendado):** o código por e-mail chega no
mesmo e-mail do **Esqueci a senha**; quem tomar esse e-mail consegue
entrar. Com um aplicativo autenticador no celular (Google Authenticator,
Microsoft Authenticator ou outro), o código passa a vir do celular e nada
vai por e-mail. Cada administrador ativa o seu:

1. Instale o aplicativo no celular.
2. Em **Configurações → Acesso ao painel → Aplicativo autenticador**,
   informe a sua senha e clique em **Ativar aplicativo**.
3. No aplicativo, leia o QR Code (ou digite a chave que aparece embaixo).
4. Digite o código de 6 números do aplicativo e clique em **Confirmar e
   ativar**.
5. Aparecem **10 códigos de recuperação**. Imprima ou anote em papel e
   guarde: cada um entra no painel uma vez se você estiver sem o celular.
   Eles não aparecem de novo.

Depois disso, a entrada pede a senha e o código do aplicativo. Sem o
celular, clique em **Usar código de recuperação** na tela do código; você
recebe um e-mail avisando que um código foi usado. Com poucos códigos
restantes, gere novos na mesma tela (pede o código do aplicativo). Para
desativar, informe a senha e o código do aplicativo. Trocou de celular?
Desative no celular antigo (ou use um código de recuperação) e ative de
novo no novo. Perdeu o celular **e** os códigos: o dono técnico desliga
pela VPS (`python manage.py desligar_autenticador USUARIO`, ver
docs/10-SegurancaVPS.md, seção 7) e a entrada volta a usar o e-mail.

Aparelhos já marcados como confiáveis continuam entrando só com a senha
até o fim dos 30 dias.

**Sessões e aparelhos:** em **Configurações → Acesso ao painel** aparecem
os lugares onde o painel está aberto com o seu usuário e os aparelhos
confiáveis. Dá para encerrar uma sessão, deixar de confiar num aparelho
ou **Sair de todos os outros aparelhos** (por exemplo, se perder o
celular). Trocar a senha também desconecta os outros aparelhos.

Errar a senha 5 vezes seguidas bloqueia o login por 15 minutos.

**Esqueci a senha:** na tela de login, clique em **Esqueci a senha** e
informe o e-mail do administrador. Chega um link (válido por 1 hora) para
criar uma senha nova. Ao trocar a senha, quem estava no painel com a senha
antiga é desconectado.

Entradas no painel, tentativas erradas e trocas de senha ficam em
**Histórico**.

---

# Dashboard

Ao acessar o painel, o administrador visualizará um resumo das principais informações do sistema.

Indicadores disponíveis:

* Total de reservas.
* Reservas confirmadas.
* Alterações pendentes.
* Cancelamentos pendentes.
* Reservas do dia.

O cartão **Visitantes do site** mostra quantas pessoas visitaram o site hoje,
nos últimos 7 dias, neste mês e no total desde que a contagem começou. É uma
**estimativa**: quem volta em outro dia, ou usa outro aparelho, conta de novo.
Robôs conhecidos não contam, nem você, enquanto estiver com o painel aberto
no mesmo navegador. Só administradores veem esses números.

---

# Pesquisa de Reservas

O painel permite pesquisar reservas utilizando:

* Código da reserva.
* Nome do cliente.
* CPF.
* Data da reserva.

---

# Gerenciamento de Reservas

O administrador poderá:

* Criar reservas.
* Editar reservas.
* Consultar reservas.
* Cancelar reservas.
* Aprovar alterações solicitadas pelos clientes.
* Rejeitar alterações.
* Aprovar cancelamentos.
* Rejeitar cancelamentos.

---

# Bloqueio de Datas

O administrador poderá bloquear datas para impedir novas reservas.

Exemplos:

* Manutenção.
* Feriados.
* Eventos particulares.
* Reformas.

Cada data bloqueada aparece na **Agenda** com uma faixa vermelha e a
etiqueta "Bloqueado: motivo". A faixa só informa: clicar nela não abre
nada. Para bloquear ou liberar uma data, use **Configurações → Dias Bloqueados**.

---

# Cupons

O administrador poderá:

* Criar cupons.
* Editar cupons.
* Ativar ou desativar cupons.
* Definir validade.
* Definir percentual de desconto.

---

# Adicionais

O administrador poderá cadastrar e gerenciar serviços adicionais oferecidos junto à reserva.

## Quando um adicional já inclui outro

Exemplo: o Som profissional já vem com o Som Bluetooth.

1. No menu, clique em **Configurações** e depois no cartão **Adicionais**.
2. Em **Adicionais cadastrados**, clique no lápis (**Editar**) do adicional
   **maior** (no exemplo, Som profissional).
3. Em **Já inclui (opcional)**, marque o menor (Som Bluetooth).
4. Clique em **Salvar alterações**. Na lista aparece "Já inclui: Som
   Bluetooth".

A partir daí, quem escolhe o maior vê o menor bloqueado, com o aviso "Já
incluso em Som profissional". O menor continua à venda sozinho. Reservas já
feitas não mudam.

---

# Pagamentos

O administrador poderá consultar o status dos pagamentos realizados pelos clientes.

---

# Documentos e termos

No menu **Documentos e termos** ficam os quatro documentos do site: Termos de Locação, Condições e Regulamento de Reservas, Política de Privacidade e Política de Cookies.

* **Os textos são de responsabilidade da Laje do Modesto.** Os rascunhos sugeridos pelo sistema não têm revisão jurídica.
* Para mudar um documento, clique em **Criar nova versão** (o rascunho começa com o texto atual), edite e use **Pré-visualizar**. Depois, **Publicar**.
* **Uma versão publicada não pode ser alterada nem excluída.** Para corrigir, crie outra versão.
* Marque **"exige novo aceite"** quando a mudança for relevante: quem já reservou terá de aceitar a versão nova ao pedir uma alteração.
* Pontos marcados com **[A CONFIRMAR]** precisam ser resolvidos e a marca apagada; enquanto houver algum, o sistema não publica. O editor mostra quantos faltam.
* Em cada versão, **Aceites** mostra quem aceitou. Os aceites de uma reserva também aparecem na reserva e na ficha do cliente, com data, IP, navegador e o código de verificação do texto. Aceites não podem ser alterados nem apagados.

Os rascunhos sugeridos são cadastrados uma vez com `python manage.py criar_rascunhos_documentos` (ver Deploy).

---

# Acesso ao painel (senha e administradores)

Em **Configurações > Acesso ao painel**:

**Minha senha** (todo administrador): informe a senha atual e a nova duas
vezes. Você continua conectado neste aparelho e sai dos outros. Chega um
e-mail avisando da troca.

**Administradores** (só a conta do dono técnico vê e usa esta parte):

* A lista mostra quem tem acesso, o usuário, o e-mail, o último acesso e a
  situação: *Ativo*, *Aguardando criar a senha* ou *Desativado*.
* **Adicionar administrador:** informe nome, usuário (para entrar) e
  e-mail. Ninguém digita a senha de outra pessoa: o novo administrador
  recebe um convite por e-mail (válido por 48 horas) e cria a própria
  senha. Se o link vencer, use o botão de reenviar o convite.
* O novo administrador tem as mesmas permissões no dia a dia (reservas,
  pagamentos, configurações etc.), mas não adiciona nem desativa
  administradores.
* **Desativar:** a pessoa sai do painel na hora e não consegue mais entrar.
  A conta não é apagada: o Histórico continua mostrando o que ela fez.
  Dá para reativar depois. Ninguém desativa a própria conta.
* Cada administrador precisa de um e-mail próprio: é para ele que vão o
  código de acesso e o "Esqueci a senha".

Trocas de senha, administradores adicionados, desativados e reativados
ficam no **Histórico**, com quem fez.

---

# Taxa de serviço

Em **Configurações > Valores** fica a **taxa de serviço** (padrão R$ 20,00),
somada a cada reserva nova; 0 deixa de cobrar. O cupom não a desconta. Na
**Nova reserva** do painel ela vem marcada em "Cobrar a taxa de serviço";
desmarque para não cobrar. No cancelamento sem multa ela volta ao cliente;
quando há multa, fica retida. O relatório mostra o total de taxas de serviço
do período.

---

# Regra de cancelamento

Cada reserva segue a regra com que foi feita; o detalhe da reserva mostra qual.

* **v1** (reservas antigas e as criadas em Nova reserva): grátis até 7 dias
  antes do evento; depois, taxa de serviço + 20% do restante.
* **v2** (reservas novas do site): nos 7 dias depois da contratação, devolve
  tudo. Depois, multa de 20% (15 dias ou mais), 30% (14 a 7), 40% (6 a 3) ou
  50% (menos de 3), mais a taxa de serviço. Os materiais de limpeza e higiene
  sempre voltam. Todo cancelamento com multa espera a sua aprovação.

Em **Configurações > Valores**, **Materiais de limpeza e higiene** (padrão
R$ 60,00) é quanto do valor da festa é material. Não é somado ao preço. Use o
custo real.

Ao aprovar, vale a multa do dia em que o cliente pediu.

## Como ligar a regra v2 (uma vez só)

Enquanto o novo Regulamento não for publicado, nada muda no site. Os textos
prontos estão na pasta `textos-para-publicar`, dentro da pasta do projeto no
computador (não vai para o GitHub, porque traz os dados do locador). Depois de
atualizar o servidor:

1. Em **Configurações > Valores**, confira o valor dos materiais.
2. Em **Documentos e termos**, nos **Termos de Locação**, clique em **Criar
   nova versão**, troque o texto pelo arquivo `1-termos-de-locacao.md`,
   pré-visualize e publique.
3. Em **Condições e Regulamento de Reservas**, clique em **Criar nova
   versão** e troque o texto pelo arquivo `2-regulamento-cancelamento-v2.md`.
4. Em **Regra de cancelamento descrita neste texto**, escolha **v2**.
5. Pré-visualize e clique em **Publicar**. O aviso tem de dizer que a regra
   muda de v1 para v2. A partir daí, as reservas novas do site usam a v2.
6. Faça uma reserva de teste até a etapa **Termos**: a tabela de multas
   precisa aparecer.

Não marque "exige novo aceite" por causa desta mudança: quem já reservou
continua com a regra antiga.

Para voltar à regra v1, publique uma nova versão do Regulamento com o texto
antigo e a opção **v1**. As reservas feitas no meio-tempo continuam na v2.

---

# Aplicativo do painel no celular

Abra **lajedomodesto.com.br/painel** no celular e instale:

* **iPhone (Safari):** Compartilhar → **Adicionar à Tela de Início**.
* **Android (Chrome):** menu ⋮ → **Instalar app**.

O ícone se chama **Laje Painel** e abre direto no painel. O aplicativo não
guarda no celular nenhum dado do painel: tudo vem do servidor na hora.

**O ícone mudou e o celular mostra o antigo?** No iPhone, segure o ícone,
toque em **Remover App** e instale de novo pelos passos acima. No Android o
ícone costuma trocar sozinho em alguns dias; para trocar na hora, desinstale
e instale de novo. Nada se perde: só é preciso entrar outra vez e, se usava,
ligar de novo as notificações no celular.

---

# Central de notificações

O **sino** no topo do painel mostra quantas notificações você ainda não
leu (confere a cada 1 minuto com o painel aberto). Clique nele para ver a
lista, com o tipo, a data e a hora e um resumo:

* **Nova reserva** — reserva confirmada (paga, sem pagamento online ou
  criada por outro administrador no painel);
* **Cancelamento** — o cliente cancelou ou pediu o cancelamento com multa;
* **Pedido de alteração** — o cliente pediu alteração ou pagou a diferença;
* **Reserva alterada** — alteração aprovada ou reserva editada por outro
  administrador;
* **Pagamento** — pagamento devolvido, diferença devolvida ou prazo de
  pagamento vencido.

Em cada uma: **Ver reserva** (abre a reserva e marca como lida) e
**Marcar como lida**. No topo, **Marcar todas como lidas**; no fim,
**Carregar mais** mostra as mais antigas. Cada administrador tem a
própria lista; quem fez a ação não recebe aviso dela. As lidas há mais de
12 meses são apagadas sozinhas (as reservas e o histórico continuam).

Num pedido de alteração ou de cancelamento, **Ver reserva** mostra o pedido
no alto da janela, com **Aprovar** e **Rejeitar**. Se o cliente ainda não
pagou a diferença da alteração, a janela avisa; os botões aparecem depois do
pagamento, quando chega outra notificação.

No aplicativo instalado, vá ao topo da página e **puxe a tela para baixo**
até o círculo ficar dourado: ao soltar, o painel recarrega. Com uma janela ou
a lista do sino aberta, feche antes.

## Notificações no celular

Em **Configurações → Notificações no celular** (ou **Receber no celular**,
no fim da lista do sino):

1. Abra o painel no aparelho que vai receber. **No iPhone** (iOS 16.4 ou
   mais novo) só funciona com o painel **instalado na tela inicial** e
   aberto pelo ícone (veja "Aplicativo do painel no celular"). No Android
   e no computador, Chrome, Edge ou Firefox.
2. Toque em **Ativar neste aparelho** e permita as notificações.
3. Toque em **Enviar notificação de teste** para conferir.

Os avisos chegam mesmo com o painel fechado, com o título **LAJE DO
MODESTO** e um texto curto (por exemplo, "Nova reserva recebida!"). Por
privacidade, o texto **não mostra nome, telefone nem valores** do cliente:
toque na notificação para abrir a reserva no painel.

**Sair** do painel desliga as notificações naquele aparelho. A lista
**Aparelhos que recebem** mostra os seus aparelhos, e a lixeira para de
enviar para um deles. Administrador desativado para de receber.

Se aparecer "bloqueadas", libere as notificações do site nas
configurações do navegador (no iPhone: Ajustes → Notificações → Laje
Painel) e ative de novo.

---

# Avisos de nova reserva

Quando uma reserva é **confirmada** (paga pelo Mercado Pago, sem pagamento
online ou criada pelo painel), todos os administradores ativos recebem um
e-mail com o código, a data, o horário, o valor, os convidados e os dados
do cliente. Quem criou a reserva pelo painel não recebe o próprio aviso.
Dica: deixe as notificações do app de e-mail ligadas no celular.

## E-mails que o cliente recebe

* **Reserva confirmada:** com o **comprovante em PDF** anexado (logotipo,
  código, data, horário, serviços, valores, situação do pagamento e o
  contato de Configurações > Informações da Laje). Não é nota fiscal.
  Preencha as Informações da Laje para o contato sair no comprovante.
* **Cancelamento confirmado:** quando o cliente cancela sem multa ou
  quando você aprova um pedido com multa. Traz o valor pago, o valor
  retido e como será a devolução.

Cada um desses e-mails sai **uma vez só** por reserva, mesmo que o
Mercado Pago avise o pagamento mais de uma vez. Se o envio falhar, a
reserva não muda e a falha fica no registro de erros.

---

# Avaliações

No dia seguinte à festa (a partir das 10h), o cliente recebe um e-mail de
agradecimento com um link para avaliar a festa de 1 a 5 estrelas. Notas de
1 a 3 exigem dizer o que não foi bom; a sugestão de melhoria é opcional.

No menu **Avaliações** você vê a nota média, quantas estrelas, quantos
clientes responderam e cada avaliação com os comentários. Marque **Mostrar
só as notas de 1 a 3** para ver o que precisa melhorar. As avaliações não
aparecem no site.

---

# Logout

Ao finalizar o uso do sistema, o administrador deverá utilizar a opção **Sair**, encerrando a sessão com segurança. **Sair** também desliga as notificações no celular daquele aparelho. Num aparelho confiável, **Sair** fecha o painel, mas a próxima entrada continua pedindo só a senha até o fim dos 30 dias; para desfazer, use **Deixar de confiar** em **Sessões e aparelhos**.

---

# Boas Práticas

* Não compartilhar usuário e senha.
* Sempre realizar logout ao finalizar o uso.
* Conferir os dados antes de aprovar alterações ou cancelamentos.
* Manter os cupons e adicionais atualizados.

---

**Versão:** 1.1

**Status:** Em desenvolvimento
