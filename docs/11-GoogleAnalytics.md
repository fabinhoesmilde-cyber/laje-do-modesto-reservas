# Google Analytics

O código `G-...` fica em `frontend/js/config.js`. Faça os passos nesta ordem: ligar antes
de publicar as políticas deixaria o site em desacordo com elas.

## 1. Criar a propriedade

1. Entre em https://analytics.google.com com a conta Google da laje.
2. **Administrador > Criar > Propriedade**: nome "Laje do Modesto", fuso
   horário do Brasil (Rio de Janeiro), moeda Real (BRL).
3. Crie um fluxo de dados **Web** com o endereço do site.
4. **Desligue a "Métrica otimizada"** desse fluxo. Ela envia o endereço
   completo dos links clicados, e o link do WhatsApp na tela de reserva
   confirmada leva o código da reserva. O site já mede o que interessa.
   Em **Coleta de dados**, deixe **sem ativar** os "Indicadores do Google" e a
   "Coleta de dados fornecidos pelo usuário": ela enviaria e-mail e telefone
   das páginas, o que a Política de Privacidade diz que não acontece.
5. Copie o **ID da métrica** (`G-XXXXXXXXXX`).
6. Em **Administrador > Detalhes da conta**, leia e aceite os termos de
   tratamento de dados do Google.

## 2. Publicar as políticas

No painel, em **Documentos e termos**, publique as novas versões com os textos
`textos-para-publicar/3-politica-de-cookies.md` e
`textos-para-publicar/4-politica-de-privacidade.md`.

## 3. Atualizar o Nginx na VPS

O navegador bloqueia o Google enquanto o Nginx não o liberar, e o
`atualizar.sh` não copia estes arquivos. Depois do `atualizar.sh`:

```bash
sudo cp /srv/laje/app/deploy/nginx/cabecalhos.conf /etc/nginx/snippets/laje-cabecalhos.conf
sudo cp /srv/laje/app/deploy/nginx/seguranca.conf /etc/nginx/snippets/laje-seguranca.conf
sudo nginx -t && sudo systemctl reload nginx
```

## 4. Ligar

Em `frontend/js/config.js`, preencha `GOOGLE_ANALYTICS_ID_PRODUCAO` com o
código `G-...` e publique. Para desligar, deixe vazio de novo.

Confira: abra o site, clique em **Aceitar** e veja a visita em **Relatórios >
Tempo real**.

## O que é medido

| Evento | Quando |
| --- | --- |
| `page_view` | Página aberta (home, reserva, documentos, instalar, retorno do pagamento) |
| `etapa_reserva` | Avançou no assistente (`etapa_numero`, `etapa_nome`) |
| `begin_checkout` | Foi para o Mercado Pago (valor) |
| `purchase` | Reserva confirmada na tela de retorno (valor) |
| `clique_whatsapp` | Clicou em um link do WhatsApp |

Para ver `etapa_nome` nos relatórios, crie uma dimensão personalizada de
evento com esse nome em **Administrador > Definições personalizadas**.

Os números são menores que os reais: quem recusa, usa bloqueador ou não volta
ao site depois de pagar não aparece. O valor certo das reservas é o do painel.
