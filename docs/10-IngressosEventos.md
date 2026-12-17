# 10 - Venda de Ingressos para Eventos (planejamento)

**Status:** ⏳ Ideia planejada, ainda não começada.
**Registrado em:** 17/12/2026

Este documento guarda o plano para, no momento certo, começar a
implementação sem precisar redescobrir tudo.

---

## 1. A ideia em uma frase

Uma aba **Eventos** no site onde a Laje anuncia um evento, o cliente compra o
ingresso pelo Mercado Pago, recebe um **QR Code** na **Minha conta** e, na
entrada, a equipe lê o QR Code pelo celular para liberar o acesso.

---

## 2. Como fica para cada pessoa

### Cliente

1. Abre `lajedomodesto.com.br` → aba **Eventos**.
2. Vê os eventos à venda: nome, tipo (show, festa, roda de samba…), data,
   horário, foto, descrição, preço, quantos ingressos restam.
3. Escolhe a quantidade (com limite por compra) e o tipo de ingresso, se houver
   (inteira, meia-entrada, lote 1, lote 2…).
4. Faz login (ou cria a conta — a mesma conta das reservas).
5. Aceita os termos do evento e paga por Pix ou cartão (Mercado Pago).
6. Pagamento confirmado → os ingressos aparecem em **Minha conta → Meus
   ingressos**, um QR Code por ingresso, e chega um e-mail avisando.
7. No dia, mostra o QR Code na entrada (de preferência com o brilho da tela no
   máximo). O ingresso também abre sem internet, porque fica guardado no
   aparelho.

### Administrador (painel)

- Cria e edita eventos: nome, tipo, descrição, foto, data, horário de abertura
  dos portões, capacidade, tipos de ingresso e preços, data de início e fim das
  vendas, limite por compra, classificação etária.
- Publica, pausa as vendas, encerra ou cancela o evento.
- Acompanha: vendidos, pagos, aguardando pagamento, já entraram, faturamento.
- Lista de compradores (exporta em CSV, como os outros relatórios).
- Cancela um ingresso e devolve o dinheiro (reaproveitando o reembolso que já
  existe).

### Equipe da portaria

- Abre uma página **Portaria** no celular (login próprio, com permissão só
  para validar ingressos — não vê o resto do painel).
- Aponta a câmera para o QR Code. A tela fica:
  - **Verde — LIBERADO**: nome do titular, tipo do ingresso.
  - **Amarelo — JÁ UTILIZADO**: mostra o horário em que entrou e quem validou.
  - **Vermelho — INVÁLIDO**: ingresso cancelado, de outro evento, falso ou não
    pago.
- Opção de digitar o código manualmente (se a câmera falhar ou a tela do
  cliente estiver quebrada) e de buscar pelo nome/CPF do comprador.
- Contador ao vivo: entraram X de Y.

---

## 3. Como o QR Code funciona (e por que é seguro)

- Cada ingresso recebe um **código aleatório e longo** (ex.: 32 caracteres
  gerados com `secrets.token_urlsafe`). O QR Code contém só esse código — nunca
  o número sequencial do ingresso, nem nome ou CPF.
- Não dá para "adivinhar" um código válido, e copiar um ingresso não ajuda:
  **só o primeiro uso libera**. A validação marca o ingresso como utilizado de
  forma atômica no banco (`select_for_update` / `UPDATE ... WHERE utilizado =
  false`), então dois celulares lendo o mesmo QR ao mesmo tempo não liberam duas
  pessoas.
- A validação acontece **no servidor**: a página da portaria manda o código e o
  servidor responde verde/amarelo/vermelho. O QR em si não carrega "verdade";
  quem decide é o banco.
- Cada validação fica registrada no **Histórico** (quem leu, quando, de qual
  aparelho, resultado).
- Limite de tentativas na rota de validação (reaproveitar
  `config/tentativas.py`) para impedir alguém de testar códigos em massa.
- Se um ingresso vazar (o cliente mandou print para alguém), o administrador
  pode **gerar um novo código** para ele: o antigo deixa de valer.

### E se a internet cair na portaria?

Primeira versão: validação **online** (mais simples e mais segura). Como plano
B, a página da portaria pode baixar antes do evento a lista dos códigos
válidos e validar offline, sincronizando depois — mas isso traz o risco de o
mesmo ingresso entrar por dois celulares sem internet. Decidir na hora de
implementar, conforme a qualidade do sinal no local.

---

## 4. O que muda no sistema (visão técnica)

### Novo app Django: `eventos`

| Modelo | Campos principais |
|---|---|
| `Evento` | nome, slug, tipo, descrição, foto, data, hora_abertura, hora_inicio, capacidade_total, venda_inicio, venda_fim, limite_por_compra, classificacao_etaria, status (rascunho / à venda / esgotado / vendas encerradas / realizado / cancelado) |
| `TipoIngresso` | evento, nome (Inteira, Meia, Lote 1…), preço, quantidade, é_meia_entrada, venda_inicio/fim (para lotes) |
| `PedidoIngresso` | cliente, evento, status (aguardando pagamento / pago / cancelado / expirado / reembolsado), valor_total, expira_em, cupom (opcional), aceite dos termos |
| `Ingresso` | pedido, tipo, código (único, aleatório), nome do titular, status (válido / utilizado / cancelado), utilizado_em, validado_por |
| `ValidacaoIngresso` | ingresso (ou código lido), resultado, usuário da portaria, data/hora, aparelho — registro de tudo, inclusive tentativas inválidas |

### Regras que valem desde o início

- **Pedido aguardando pagamento segura a vaga** por 30 minutos (mesmo prazo e
  mesma lógica da reserva com cupom, do commit `cb72994`). Expirou sem pagar →
  os ingressos voltam a ficar disponíveis (tarefa em `tarefas_periodicas`).
- **Nunca vender mais que a capacidade**: conferir a quantidade dentro de uma
  transação com trava (`select_for_update` no `TipoIngresso`), para dois
  clientes comprando o último ingresso ao mesmo tempo não passarem os dois.
- **Preço sempre do banco**, nunca do navegador (igual às reservas).
- Ingresso só nasce com status **válido** depois do pagamento confirmado pelo
  webhook/conferência.

### Pagamentos (ponto de atenção)

Hoje `Pagamento.reserva` é obrigatório (`ForeignKey` sem `null`), e o webhook
do Mercado Pago entende que toda cobrança é de uma reserva. Opções:

1. **Tornar o pagamento genérico**: `reserva` passa a ser opcional e entra
   `pedido_ingresso` (também opcional), com uma regra garantindo que exatamente
   um dos dois esteja preenchido. O webhook olha o `external_reference`
   (ex.: `R-123` para reserva, `I-456` para ingresso) e manda para o lugar
   certo. — **Recomendada**: reaproveita conferência, reembolso e relatórios.
2. Criar um `PagamentoIngresso` separado — mais isolado, mas duplica a
   conferência, o reembolso e os relatórios.

Essa mudança mexe em código que já está em produção e funcionando, então deve
ser feita com testes cobrindo o fluxo atual de reservas antes de tudo.

### Telas

- `pages/eventos.html` — lista e detalhe do evento, compra.
- `pages/minha-conta.html` — nova aba **Meus ingressos** (QR Code gerado no
  navegador a partir do código, por exemplo com a biblioteca `qrcode` em JS,
  ou uma imagem gerada pelo backend). Guardar os ingressos no cache do
  service worker (`sw.js`) para abrir sem internet.
- `pages/admin.html` — nova seção **Eventos**.
- `pages/portaria.html` — leitor de QR Code pela câmera. A API nativa
  `BarcodeDetector` não funciona no iPhone (Safari), então usar uma biblioteca
  leve de leitura (ex.: `jsQR`) servida pelo próprio site.
- E-mail de confirmação da compra com link para os ingressos (não anexar o QR
  no e-mail na primeira versão, para o ingresso ficar só na conta).

---

## 5. Pontos jurídicos para confirmar antes de vender

Levantados para análise — **a confirmar com advogado** antes do lançamento:

- **Meia-entrada** (Lei nº 12.933/2013 e Decreto nº 8.537/2015): em eventos
  artístico-culturais e esportivos, estudantes, pessoas com deficiência (e
  acompanhante, quando necessário) e jovens de 15 a 29 anos de baixa renda têm
  direito a meia-entrada, garantida em no mínimo 40% dos ingressos
  disponíveis (art. 1º, § 10, da Lei 12.933/2013). Idosos têm direito a meia
  pelo Estatuto da Pessoa Idosa (Lei nº 10.741/2003, art. 23). Confirmar se os
  eventos da Laje se enquadram e como conferir o documento na portaria.
  Fonte oficial: planalto.gov.br.
- **Direito de arrependimento** (CDC, art. 49, e Decreto nº 7.962/2013 sobre
  comércio eletrônico): compra pela internet, 7 dias. Definir a regra de
  cancelamento do ingresso e como fica quando a compra é feita a menos de 7
  dias do evento.
- **Cancelamento ou adiamento do evento pela Laje**: devolução integral (CDC).
- **Classificação etária e venda de bebida alcoólica** (ECA, Lei nº
  8.069/1990, arts. 75 e 81, II): definir idade mínima e se menor entra
  acompanhado.
- **Taxa de conveniência**: se houver, precisa estar clara antes do pagamento.
- **Termos do evento**: novo documento versionado (o sistema de documentos e
  aceites já existe) e atualização da Política de Privacidade (nome/CPF do
  titular e registro de entrada).
- **Nota fiscal / tributação** da venda de ingressos — conversar com o
  contador.

---

## 6. Perguntas para decidir antes de começar

1. Ingresso **nominal** (com nome do titular, conferido na entrada) ou ao
   portador?
2. Pode **transferir** o ingresso para outra pessoa pela conta?
3. Vai ter **meia-entrada**, **lotes** e **cupons de desconto** para eventos?
4. Haverá **taxa de conveniência**?
5. Quantas pessoas trabalham na portaria? Cada uma com login próprio?
6. Como é o sinal de internet na entrada da Laje?
7. Evento e reserva da Laje podem acontecer no mesmo dia? (Se não, criar o
   evento deve **bloquear a data** para reservas automaticamente.)
8. Venda também na porta (bilheteria) registrada pelo painel?

---

## 7. Ordem sugerida de implementação

Cada etapa é um PR separado, com testes:

1. **Pagamento genérico** — preparar `Pagamento` e webhook para aceitar outro
   tipo de cobrança, sem mudar nada para as reservas.
2. **Eventos no painel** — cadastro de eventos e tipos de ingresso; evento
   bloqueia a data para reservas (se for a regra).
3. **Página Eventos e compra** — vitrine, pedido com vaga segura por 30 min,
   pagamento, expiração.
4. **Meus ingressos** — aba na Minha conta com QR Code, funcionando offline, e
   e-mail de confirmação.
5. **Portaria** — usuário de portaria, leitor de QR Code, validação de uso
   único, histórico.
6. **Cancelamento e reembolso** de ingresso e do evento inteiro.
7. **Relatórios** — vendas por evento, entradas, CSV.
8. **Documentos** — termos do evento e ajustes na Política de Privacidade.

Etapas 1 a 5 formam a primeira versão que já dá para usar num evento real.
Antes do primeiro evento, fazer um **ensaio**: compra com Pix real de valor
baixo, leitura na portaria com celulares Android e iPhone, e devolução.
