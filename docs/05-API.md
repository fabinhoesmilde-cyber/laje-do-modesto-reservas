# API REST

# Laje do Modesto Reservas

## Objetivo

Este documento descreve os endpoints da API REST do sistema **Laje do Modesto Reservas**.

A API é responsável por realizar toda a comunicação entre o Frontend e o Backend.

Todas as respostas são retornadas no formato **JSON**.

---

# URL Base

```
http://127.0.0.1:8000/api/
```

Em produção:

```
https://seudominio.com/api/
```

---

# Autenticação

As rotas administrativas e as da Área do Cliente utilizam:

* Token Authentication

O painel e a Área do Cliente entram por cookies seguros (HttpOnly: nenhum JavaScript da página lê o login). O painel está descrito em "Entrada no painel"; o cliente, em "Área do Cliente". O cabeçalho `Authorization: Token <token>` continua aceito (testes e integrações). As permissões são separadas: o login de cliente não funciona nas rotas administrativas, e o de administrador não funciona na Área do Cliente.

---

# Clientes

## Listar Clientes

```
GET /clientes/
```

---

## Cadastrar Cliente

```
POST /clientes/
```

---

## Consultar Cliente

```
GET /clientes/{id}/
```

---

## Atualizar Cliente

```
PUT /clientes/{id}/
```

---

## Excluir Cliente

```
DELETE /clientes/{id}/
```

---

# Reservas

## Listar Reservas

```
GET /reservas/
```

---

## Criar Reserva

```
POST /criar-reserva/
```

Rota usada pelo site. Os preços são sempre calculados pelo servidor.

Corpo: `data` (AAAA-MM-DD), `hora_inicio` (HH:MM, hora cheia entre 08:00 e 21:00), `convidados` (de 1 a 100), `horas_extras`, `adicionais` (lista de `{"id": ...}`) e `cupom_codigo` (opcional).

* **Visitante (sem login):** também envia `nome`, `cpf`, `telefone` e `email`, que são obrigatórios.
* **Cliente logado:** usa o login do cliente (cookie com `X-Laje-Cliente: 1` e `X-CSRFToken`, ver "Área do Cliente"; ou `Authorization: Token <token>`) e não precisa mandar os dados pessoais. A reserva vai para a conta do login, mesmo que outro CPF seja enviado. Login inválido ou vencido responde `401`. O login do administrador é tratado como visitante.

Regras conferidas pelo servidor: uma reserva por dia, data não bloqueada, término até 05:00 e no máximo 100 convidados. Em caso de sucesso (`201`) devolve `codigo_reserva` e os `valores` calculados.

---

## Datas indisponíveis (calendário)

```
GET /disponibilidade/
```

Pública. Devolve apenas `datas_indisponiveis`: datas futuras com reserva ativa e datas bloqueadas pelo administrador. Não traz dados de clientes. Limite de 300 chamadas por hora por endereço.

---

## Consultar Reserva

```
GET /reservas/{id}/
```

---

Reservas, pagamentos e status são somente leitura pela API: criar,
editar ou excluir diretamente responde `405`. Toda mudança passa pelas
ações (criar reserva, cancelar, alterar, aprovar/rejeitar, nova reserva
do painel), que conferem as regras e gravam o histórico.

---

## Histórico da reserva (administrador)

```
GET /reservas/{id}/historico/
```

Lista do mais novo ao mais antigo: `quando`, `acao`, `titulo`, `origem`
(ADMIN, CLIENTE, SISTEMA, MERCADO_PAGO), `quem` e `descricao`.

---

# Área do Cliente

Rotas sob `/cliente/`. As rotas de **cadastro, confirmação, login e senha** são públicas. As demais exigem o login do cliente, que vai em cookies (`config/sessao_cliente.py`):

* `laje_cliente`: o token. HttpOnly (nenhum JavaScript lê), SameSite=Strict, Secure com `USAR_HTTPS=True`, caminho `/api/`. Vale `TOKEN_VALIDADE_CLIENTE_DIAS` (7 dias), como o token sempre valeu.
* `laje_cliente_csrf`: as telas leem e devolvem no cabeçalho `X-CSRFToken` em todo POST/PUT/PATCH/DELETE; sem ele, `403`. É um HMAC do token: não revela o token.

O cookie só vale nos pedidos com o cabeçalho `X-Laje-Cliente: 1` (as telas do cliente mandam). Nos outros pedidos (validar cupom, entrar, cadastro...) o navegador manda o cookie sozinho, e ele é ignorado. Cookie de um login vencido ou inexistente responde `401`.

Também aceita `Authorization: Token <token>` (testes e integrações), mas o token não aparece mais em nenhuma resposta. O login de um cliente não acessa rotas administrativas.

## Cadastro (passo 1)

```
POST /cliente/cadastro/
```

Corpo: `nome`, `email`, `cpf`, `telefone`. Envia um link por e-mail (válido por 24 h). Nenhuma conta é criada ainda. A resposta é a mesma exista ou não uma conta com o e-mail.

## Confirmar cadastro (passo 2)

```
POST /cliente/confirmar-cadastro/
```

Corpo: `token` (do link) e `senha`. Cria a conta e liga ao cliente. Se o cliente já reservou como visitante com o mesmo e-mail, as reservas passam a aparecer na conta.

## Login

```
POST /cliente/login/
```

Corpo: `email` e `senha`. Grava os cookies do login e retorna os dados do cliente (o token não vem no corpo). Erro de login responde sempre `401` com a mesma mensagem.

## Logout

```
POST /cliente/logout/
```

Apaga o token do cliente (encerra o login nos aparelhos dele) e os cookies deste navegador. Com o login já vencido, só limpa os cookies.

## Meus dados

```
GET /cliente/meus-dados/
PATCH /cliente/meus-dados/
```

O `PATCH` aceita apenas `nome` e `telefone`. O CPF é devolvido parcialmente escondido.

## Minhas reservas

```
GET /cliente/minhas-reservas/
GET /cliente/minhas-reservas/{codigo}/
```

Cada reserva traz `quantidade_convidados`, `pode_cancelar` e `pode_alterar` e, quando cabível, `previa_cancelamento` com `dentro_do_prazo`, `taxa` (total retido), `taxa_servico_retida`, `multa`, `reembolso`, `politica` (`v1` ou `v2`), `percentual`, `dias_restantes`, `materiais` e `base_da_multa` (estes dois só na v2). Reserva de outra pessoa responde `404`, igual a um código inexistente.

## Cancelar reserva

```
POST /cliente/minhas-reservas/{codigo}/cancelar/
```

Corpo opcional: `{ "taxa_vista": "148.00" }`, o total retido mostrado ao cliente. Se a conta mudou desde então, responde `409` e não cancela.

Sem multa: status `CANCELADA`. Com multa: status `CANCELAMENTO_SOLICITADO`, aguardando o administrador. A conta segue a regra guardada na reserva (RN-206). A resposta traz `percentual_multa`, `multa` e `valor_reembolso`.

## Alterar reserva

```
POST /cliente/minhas-reservas/{codigo}/alterar/
```

Corpo: `nova_data` (AAAA-MM-DD) e `novo_horario_inicio` (HH:MM). O término é calculado pelo servidor. Status passa a `ALTERACAO_SOLICITADA`.

## Esqueci minha senha

```
POST /cliente/esqueci-senha/
POST /cliente/redefinir-senha/
```

O primeiro recebe `email` e envia um link (válido por 1 h). O segundo recebe `token` e `senha`, troca a senha e encerra os logins abertos.

## Trocar a senha (logado)

```
POST /cliente/trocar-senha/
{"senha_atual": "...", "nova_senha": "..."}
```

Exige o login do cliente. Senha atual errada, senha fraca ou igual à atual
respondem `400` (o cliente continua logado). Com sucesso, devolve
`mensagem` e grava um login novo no cookie: este aparelho continua logado
e os outros são desconectados. Links de "Esqueci minha senha" pendentes deixam
de valer e o cliente recebe um e-mail avisando da troca. Limite: 10
pedidos por hora.

---

# Alterações (administrador)

Aprovar:

```
POST /aprovar-alteracao/
```

Rejeitar:

```
POST /rejeitar-alteracao/
```

---

# Cancelamentos (administrador)

Aprovar:

```
POST /aprovar-cancelamento/
```

Rejeitar:

```
POST /rejeitar-cancelamento/
```

Os pedidos de cancelamento e alteração são feitos pela Área do Cliente. As antigas rotas públicas `/solicitar-alteracao/` e `/solicitar-cancelamento/` foram removidas.

---

# Login Administrativo

```
POST /admin-login/
{"username": "...", "password": "..."}
```

Usuário inexistente, senha errada, conta de cliente ou conta desativada
recebem a mesma resposta: `401` "Usuário ou senha inválidos.". Depois de 5
erros seguidos no mesmo usuário, o login fica bloqueado por 15 minutos
(`429`). Limite: 10 pedidos por hora por IP.

Com a senha certa, o servidor envia um código de 6 números para o e-mail
do administrador e responde:

```
{"etapa": "codigo", "desafio": "...", "email": "f****@gmail.com", "validade_minutos": 10}
```

```
POST /admin-login/codigo/
{"desafio": "...", "codigo": "123456", "confiar": true}
```

Retorna só o nome do administrador (`username`). A sessão vai em cookies
(nunca na resposta):

* `laje_painel`: a sessão. HttpOnly, SameSite=Strict, Secure com
  `USAR_HTTPS=True`, caminho `/api/`. No banco fica só o hash.
* `laje_painel_csrf`: o painel lê e devolve no cabeçalho `X-CSRFToken` em
  todo POST/PUT/PATCH/DELETE; sem ele a resposta é `403`.
* `laje_aparelho` (com `"confiar": true`): aparelho confiável por 30 dias
  fixos, contados do código. Com ele, a senha certa no `/admin-login/` já
  entra, sem código.

Sem aparelho confiável a sessão vale 12 horas
(`TOKEN_VALIDADE_ADMIN_HORAS`); com ele, até o fim dos 30 dias. A chave da
sessão muda a cada 24 horas de uso. O código vale 10 minutos e aceita 5
tentativas; um novo login invalida o código anterior.

Com `LOGIN_ADMIN_COM_CODIGO=False` o `/admin-login/` já entra, sem código.

**Aplicativo autenticador:** se o administrador ativou um, a senha certa
responde `{"etapa": "aplicativo", "desafio": "...", "validade_minutos": 10}`
e nada vai por e-mail. No `/admin-login/codigo/`, o `codigo` é o de 6
números do aplicativo (TOTP, RFC 6238, passos de 30 s, aceita um passo de
diferença; o mesmo código não entra duas vezes) ou um código de
recuperação (10 letras e números, com ou sem traço; cada um vale uma vez
e o uso gera um e-mail de aviso). Mesmo limite de 5 tentativas por
desafio.

```
GET  /painel/autenticador/                {"ativo", "ativado_em", "codigos_restantes"}
POST /painel/autenticador/iniciar/        {"senha"} -> {"segredo", "endereco", "qr_code"}
POST /painel/autenticador/confirmar/      {"codigo"} -> ativa + "codigos_de_recuperacao" (10)
POST /painel/autenticador/novos-codigos/  {"codigo"} (do aplicativo) -> 10 códigos novos
POST /painel/autenticador/desativar/      {"senha", "codigo"} (aplicativo ou recuperação)
```

Cada administrador só vê e altera o próprio. Senha ou código errado
respondem `400` (não `401`). Limite: 20 pedidos por hora. Ativar e
desativar mandam e-mail de aviso e ficam no Histórico. O segredo fica no
banco; dos códigos de recuperação, só o hash.

```
GET  /admin-sessao/                          quem está logado (ou 401)
GET  /painel/sessoes/                        sessões e aparelhos do próprio admin
POST /painel/sessoes/<id>/encerrar/
POST /painel/sessoes/encerrar-outras/        encerra as outras e desfaz a confiança nos outros aparelhos
POST /painel/aparelhos/<id>/revogar/         deixa de confiar (e encerra as sessões dele)
```

O cabeçalho `Authorization: Token <token>` continua aceito nas rotas do
painel (para a API), mas o login do painel não entrega mais token.

## Notificações do painel

Cada administrador vê e mexe só nas próprias notificações e aparelhos.

```
GET  /painel/notificacoes/?antes=<id>       20 por vez: {"itens", "mais", "nao_lidas"}
GET  /painel/notificacoes/contagem/         {"nao_lidas": 3}
POST /painel/notificacoes/<id>/lida/
POST /painel/notificacoes/todas-lidas/

GET  /painel/push/                          {"ativo", "chave_publica", "aparelhos"}
POST /painel/push/inscrever/                PushSubscription do navegador (endpoint HTTPS + keys)
POST /painel/push/cancelar/                 {"endpoint": "..."} (usado no "Sair")
POST /painel/push/<id>/remover/
POST /painel/push/teste/                    notificação de teste nos meus aparelhos
```

Tipos: `NOVA_RESERVA`, `CANCELAMENTO`, `ALTERACAO_PEDIDA`,
`RESERVA_ALTERADA` e `PAGAMENTO`. O Web Push usa as chaves VAPID do
`.env` (`gerar_chaves_push`); sem elas, `ativo` é `false` e só a central
funciona. O conteúdo enviado ao aparelho é genérico (título, texto curto e
`admin.html?reserva=<código>`).

```
POST /admin-esqueci-senha/
{"email": "..."}
```

Sempre a mesma resposta, exista ou não o administrador. Se existir, envia
um link para `admin-redefinir-senha.html`, válido por 1 hora. Limite: 5
pedidos por hora por IP.

```
POST /admin-redefinir-senha/
{"token": "...", "senha": "..."}
```

Troca a senha (regras de senha do Django), encerra as sessões abertas e
registra no histórico. Link de cliente não serve aqui, e vice-versa.

Logins, falhas e troca de senha ficam no Histórico (com IP, nunca a
senha).

O token do cliente vale 7 dias; token vencido responde `401` com "Sua
sessão expirou". Trocar ou redefinir a senha e desativar o administrador
encerram as sessões e os aparelhos confiáveis dele.

```
POST /admin-logout/
```

Encerra a sessão no servidor e apaga os cookies `laje_painel` e
`laje_painel_csrf`. O aparelho continua confiável.

---

# Acesso ao painel

```
GET /painel/acesso/
```

Administrador logado. Devolve `eu` (id, username, nome, email,
`dono_tecnico`, situacao, ultimo_acesso) e `administradores`: a lista de
todos para o dono técnico (superusuário) e `null` para os demais.
`situacao`: `ativo`, `convite_pendente` (ainda não criou a senha) ou
`desativado`.

```
POST /painel/minha-senha/
{"senha_atual": "...", "nova_senha": "..."}
```

Qualquer administrador. Senha atual errada, senha fraca ou igual à atual
respondem `400`. Com sucesso devolve `mensagem` e um `token` novo (este
aparelho continua; os outros saem), envia e-mail de aviso e registra no
Histórico. Limite: 10 pedidos por hora.

Só o dono técnico (os demais recebem `403`):

```
POST /painel/administradores/
{"nome": "...", "username": "...", "email": "..."}
```

Cria o administrador sem senha (não é superusuário) e envia o convite
para criar a senha em `admin-redefinir-senha.html` (válido por 48 horas).
Usuário repetido (sem diferenciar maiúsculas) ou e-mail de outro
administrador respondem `400`. Se o e-mail não sair, nada é criado
(`503`).

```
POST /painel/administradores/<id>/convite/
POST /painel/administradores/<id>/desativar/
POST /painel/administradores/<id>/reativar/
```

Reenviar o convite (anula o anterior; só para quem ainda não criou a
senha), desativar (sai do painel na hora; código e links pendentes deixam
de valer) e reativar. Ninguém desativa a própria conta. Tudo fica no
Histórico.

---

# Avaliação da festa

O cliente recebe o link `avaliar.html?token=...` no dia seguinte à festa
(tarefas_periodicas). O token vale 30 dias.

```
POST /avaliacao/consultar/
{"token": "..."}
```

Devolve `nome` (só o primeiro), `data_festa`, `codigo` e `respondida`.
Link inválido ou vencido: `404`.

```
POST /avaliacao/responder/
{"token": "...", "nota": 1-5, "o_que_nao_foi_bom": "...", "sugestao": "..."}
```

Nota de 1 a 3 exige `o_que_nao_foi_bom`. Cada texto até 2000 caracteres.
Só responde uma vez (`400` na segunda). Limite: 30 pedidos por hora por IP.

```
GET /painel/avaliacoes/?inicio=AAAA-MM-DD&fim=AAAA-MM-DD&nota_max=3
```

Administrador. Período pela data da festa; `nota_max` filtra a lista.
Devolve `resumo` (enviadas, respondidas, media, distribuicao de 1 a 5) e
`itens` (codigo, cliente, data_festa, nota, o_que_nao_foi_bom, sugestao,
respondida_em), até 300, mais recentes primeiro.

---

# Painel do administrador

Todas as rotas abaixo exigem o token de administrador
(`Authorization: Token <token>`). Datas no formato `AAAA-MM-DD`.
Onde houver período, use `?inicio=AAAA-MM-DD&fim=AAAA-MM-DD`.

## Indicadores do topo

```
GET /painel/indicadores/
```

Recebido no mês (líquido de devoluções), reservas do mês, próximas
reservas, pendências (pedidos de alteração e de cancelamento, aguardando
pagamento, devoluções manuais) e fins de semana ocupados no mês.

## Visitantes do site

```
GET /painel/visitas/
```

`hoje`, `ultimos_7_dias`, `mes`, `total` e `desde` (primeiro dia contado).

As páginas públicas chamam `POST /visita/` (sem login e sem corpo). A
resposta é sempre `204`, tendo contado ou não. Limite de 300 por hora por IP.

## Pagamentos e relatório

```
GET /painel/pagamentos/?inicio=&fim=
GET /painel/relatorio/?inicio=&fim=
```

## Nova reserva pelo administrador

```
POST /painel/nova-reserva/
```

Reserva feita por telefone ou no balcão. Já nasce confirmada, sem passar
pelo Mercado Pago, e o cliente recebe o e-mail de confirmação.

A taxa de serviço da configuração entra no total por padrão; envie
`"cobrar_taxa_servico": false` para não cobrar. A resposta (e a simulação)
traz `valor_taxa_servico`.

## Cancelar reserva

```
POST /painel/reservas/{codigo}/cancelar/
```

Corpo:

```json
{ "devolucao": "INTEGRAL", "motivo": "texto opcional", "simular": false }
```

* `devolucao`: `INTEGRAL` (devolve tudo) ou `REGRA` (aplica a taxa do prazo,
  a mesma de quando o cliente cancela).
* `simular: true` só calcula (`pago`, `taxa`, `devolver`, `percentual`, `politica`) e não muda nada.
* Se o cliente já pediu o cancelamento, `REGRA` usa o valor calculado no dia do pedido.
* O que foi pago pelo Mercado Pago volta automaticamente; o que foi pago por
  fora fica em **Devoluções pendentes**.

## Editar data e horário

```
POST /painel/reservas/{codigo}/editar/
```

Corpo: `nova_data`, `novo_horario_inicio`, `motivo` (opcional) e
`simular`. Só vale quando o valor não muda. Mudanças com diferença de valor
continuam pelo pedido de alteração do cliente.

## Devoluções manuais

```
GET  /painel/devolucoes-pendentes/
POST /painel/reservas/{codigo}/devolucao-manual-feita/
```

Corpo do POST: `{ "como": "Pix para o CPF" }` (opcional).

## Ficha do cliente

```
GET /painel/clientes/{id}/
```

Dados do cliente, resumo (reservas, ativas, canceladas, total pago),
reservas e pagamentos.

## Histórico geral

```
GET /painel/historico/?inicio=&fim=&tipo=&origem=&busca=
```

* `tipo`: `reservas` ou `cadastros`.
* `origem`: `ADMIN`, `CLIENTE`, `SISTEMA` ou `MERCADO_PAGO`.
* Devolve no máximo 300 registros (`total` diz quantos existem).

## Exportar CSV

```
GET /painel/exportar/reservas/?inicio=&fim=
GET /painel/exportar/pagamentos/?inicio=&fim=
```

Arquivo separado por `;`, com vírgula nos decimais, para abrir direto no
Excel.

---

# Cupons, adicionais, configuração e dias bloqueados (administrador)

```
GET|POST /cupons/                 GET|PUT|PATCH|DELETE /cupons/{id}/
GET|POST /adicionais/             GET|PUT|PATCH|DELETE /adicionais/{id}/
GET|PUT  /configuracao-laje/reserva/
GET|POST /dias-bloqueados/        GET|PUT|PATCH|DELETE /dias-bloqueados/{id}/
```

A listagem de adicionais ativos e a configuração de horários também são
lidas pela página pública de reserva.

Em cada adicional, `ja_inclui` (lista de ids, gravável) diz quais já vêm
dentro dele, e `inclui_todos` (só leitura) soma as inclusões em cadeia. Pedir
um adicional junto de outro que já o inclui devolve `400` em
`/criar-reserva/`, na alteração do cliente e em `/painel/nova-reserva/`.

A configuração também guarda as informações da laje (`nome_laje`,
`telefone`, `email_contato`, `endereco`). Elas vão no rodapé de todos os
e-mails enviados aos clientes; campos vazios não aparecem. O `PUT` aceita só
os campos que mudaram.

`taxa_servico` (padrão `20.00`, não negativa) é a taxa de serviço somada a
cada nova reserva depois do cupom. A reserva guarda o valor em
`valor_taxa_servico`, que aparece nos `valores` da criação, no detalhe da
Área do Cliente e no CSV; o relatório soma `taxas_de_servico`.

`valor_materiais` (padrão `60.00`, entre 0 e `valor_base`) é a parte do valor
da festa que é material de limpeza e higiene; não é somada ao total.
`politica_cancelamento` (regra das novas reservas) e `faixas_cancelamento`
(tabela da v2) são só leitura: a regra vem do Regulamento vigente.

---

# Documentos (políticas, termos e regulamentos)

Tipos: `privacidade`, `cookies`, `locacao` (Termos de Locação) e
`regulamento` (Condições e Regulamento de Reservas).

```
GET /documentos/                       vigentes de cada tipo, sem o texto (público)
GET /documentos/{tipo}/                versão vigente, com o texto (público)
GET /documentos/{tipo}/versoes/        versões publicadas (público)
GET /documentos/{tipo}/versoes/{n}/    uma versão publicada, com o texto (público)
```

Só versões publicadas aparecem. Cada uma traz `hash_conteudo` (SHA-256 do
texto) e `natureza_na_reserva`: `ACEITE` (locação e regulamento),
`CIENCIA` (privacidade) ou vazio (cookies).

Administrador:

```
GET|POST         /painel/documentos/              POST cria rascunho (sem texto, copia a vigente)
GET|PATCH|DELETE /painel/documentos/{id}/         PATCH e DELETE só em rascunho (publicado: 409)
POST             /painel/documentos/{id}/publicar/
GET              /painel/aceites/?cliente=&reserva=&tipo=&documento=
```

* Um rascunho por tipo (o segundo dá 409).
* `politica_cancelamento` (`v1` ou `v2`) diz qual regra de cancelamento o
  texto descreve; só o `regulamento` pode ser `v2`. Ao publicar, as novas
  reservas do site passam a usá-la. Com ela em `v2`, criar a reserva exige
  `"politica_aceita": "v2"`; sem isso, `400` com
  `aceites_faltando: ["politica_cancelamento"]`.
* Publicar recusa (409) título ou texto vazios e texto com `[A CONFIRMAR`
  (marca dos rascunhos sugeridos pelo sistema).
* Publicado não muda nem é excluído: mudança é uma nova versão. A vigente
  é a publicada de número mais alto.
* Criar, editar, excluir e publicar ficam no histórico.
* Aceites são só leitura: não há rota para alterar ou apagar. Cada aceite
  guarda cliente, reserva, versão, data e hora, IP, navegador e o hash do
  texto aceito.

---

# Pagamentos

```
GET /pagamentos/             (administrador, só leitura)
GET /pagamentos/{id}/
```

Pagamentos não são criados nem editados à mão pela API: nascem da
confirmação do Mercado Pago, do cadastro manual do administrador e das
devoluções.

## Aviso do Mercado Pago (webhook)

```
POST /pagamentos/webhook/
```

Chamado pelo Mercado Pago. A assinatura (`x-signature`) é conferida com
`MERCADOPAGO_WEBHOOK_SECRET`; sem ela, o aviso é recusado. O sistema nunca
confia no conteúdo do aviso: consulta a order no Mercado Pago e só então
confirma, expira ou devolve.

## Situação do pagamento (cliente)

```
GET /situacao-pagamento/?chave=...
```

Usada pela página de retorno do Mercado Pago. A `chave` vem na resposta da
criação da reserva e é assinada pelo servidor.

---

# Tarefas automáticas

Não é rota da API: é um comando para o agendador do servidor rodar a cada
5 minutos (ver `08-Deploy.md`).

```
python manage.py tarefas_periodicas
```

1. Confere no Mercado Pago as cobranças pendentes, caso algum aviso do
   webhook tenha se perdido.
2. Expira as reservas e os pedidos de alteração que passaram do prazo de
   pagamento.
3. Apaga os códigos de visita dos dias anteriores (ficam só os totais).

---

# Códigos HTTP

A API utiliza os seguintes códigos de resposta:

| Código | Significado              |
| ------ | ------------------------ |
| 200    | Sucesso                  |
| 201    | Criado com sucesso       |
| 400    | Requisição inválida      |
| 401    | Não autenticado          |
| 403    | Acesso negado            |
| 404    | Não encontrado           |
| 429    | Muitas tentativas        |
| 500    | Erro interno do servidor |

---

# Padrão das Respostas

Sucesso:

```json
{
    "mensagem": "Operação realizada com sucesso."
}
```

Erro:

```json
{
    "erro": "Descrição do erro."
}
```

---

**Versão:** 1.2 (painel, pagamentos e tarefas automáticas)

**Status:** Em desenvolvimento