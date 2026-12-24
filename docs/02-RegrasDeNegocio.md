# Regras de Negócio

# Laje do Modesto Reservas

## Objetivo

Este documento descreve todas as regras de negócio que deverão ser respeitadas pelo sistema Laje do Modesto Reservas.

As regras aqui definidas representam o funcionamento real da empresa e deverão ser consideradas durante o desenvolvimento de todas as funcionalidades.

---

# RN-100 — Regras de Reserva

## RN-101 — Horário máximo do evento

Toda locação deverá terminar obrigatoriamente até às **05:00 da manhã**.

O sistema deverá impedir reservas que ultrapassem esse horário.

**Motivo:**

Garantir tempo suficiente para limpeza e preparação da Laje para um novo evento.

---

## RN-102 — Permanência após o evento

Após o término da reserva, os clientes deverão deixar o espaço.

Não será permitida permanência após o horário contratado.

---

## RN-103 — Entrada antecipada

O cliente poderá entrar antes do horário oficial da reserva para organizar a festa.

Essa entrada antecipada somente será permitida quando não existir outra reserva anteriormente na mesma data.

A autorização será sempre do administrador.

---

## RN-104 — Apenas uma reserva por dia

A Laje do Modesto aceitará somente uma reserva por dia.

Essa decisão foi tomada para garantir tempo adequado para limpeza, organização e preparação do espaço.

---

## RN-105 — Horário de início e duração

O início da festa deve ser em **hora cheia, entre 08:00 e 21:00**.

A duração base é de **8 horas**. O cliente pode contratar horas extras, desde que o término continue sendo, no máximo, às 05:00 da manhã seguinte.

Esses horários (primeiro e último início, horário limite de término) são os valores padrão e podem ser mudados pelo administrador em Configurações. O preço de cada hora extra aparece no site antes da escolha.

---

# RN-200 — Regras de Pagamento

## RN-201 — Pagamento obrigatório

Toda reserva deverá ser paga integralmente.

Não existirão pagamentos parciais.

---

## RN-202 — Tempo para pagamento

Após realizar uma reserva, o cliente terá **30 minutos** para concluir o pagamento.

Após esse prazo, a reserva fica **expirada** (`EXPIRADA`) e a data fica disponível novamente. Nada é cobrado.

---

## RN-203 — Formas de pagamento

O pagamento é feito no ambiente do **Mercado Pago** (PIX e cartão, conforme o que o Mercado Pago oferece). O sistema não recebe nem guarda dados de cartão.

---

## RN-204 — Reservas gratuitas

O administrador poderá criar reservas sem cobrança de pagamento.

Essa funcionalidade será utilizada para eventos particulares, familiares ou promocionais.

---

## RN-205 — Caução

Não será exigido caução.

A confirmação do pagamento integral será suficiente para validar a reserva.

---

## RN-206 — Cancelamento

Só reservas **confirmadas** podem ser canceladas, e somente pelo próprio cliente logado, **até o horário de início da festa** (depois disso o espaço já está em uso).

**Cada reserva guarda a regra com que foi vendida** (`politica_cancelamento`) e ela não muda depois, nem com alteração da reserva. A reserva feita no site usa a regra do Regulamento que o cliente aceitou; a v2 começa quando o administrador publica um Regulamento marcado com ela. Reservas anteriores e as criadas pelo painel ficam na v1.

**Nas duas regras, primeiro se confere o arrependimento (art. 49 do CDC):** em até **7 dias da contratação**, o cancelamento é automático, sem multa e com reembolso integral, qualquer que seja a data do evento. A contratação é a data do primeiro pagamento (sem pagamento, a criação da reserva); o dia da contratação não conta e o 7º dia conta. Pagamentos de alteração não reabrem o prazo.

### Regra v2 (reservas novas do site)

Passado o arrependimento, sempre há multa, e o pedido fica em `CANCELAMENTO_SOLICITADO` até o administrador aprovar:

| Dias que faltam para o evento | Multa |
|---|---|
| 15 ou mais | 20% |
| 14 a 7 | 30% |
| 6 a 3 | 40% |
| menos de 3 | 50% |

* **Base da multa:** valor pago − taxa de serviço − materiais. Horas extras e adicionais **entram** na base.
* **Materiais de limpeza e higiene** (padrão R$ 60,00, já dentro do valor da festa): sempre devolvidos. O administrador muda o valor em **Configurações > Valores**; cada reserva guarda o da época.
* **Cupom:** o desconto é dividido na mesma proporção entre a data e os materiais.
* **Taxa de serviço** (RN-208): fica retida quando há multa.
* Antes de pagar, o cliente vê a tabela com os valores da reserva e marca um aceite próprio (além do aceite dos documentos). A data e hora ficam em `politica_aceita_em`. Sem esse aceite o servidor não cria a reserva.

Exemplos com R$ 720,00 pagos (data 640 + materiais 60 + taxa 20):

| Situação | Multa | Taxa retida | Devolve |
|---|---|---|---|
| Arrependimento | 0 | 0 | R$ 720,00 |
| Faltam 30 dias | R$ 128,00 | R$ 20,00 | R$ 572,00 |
| Faltam 10 dias | R$ 192,00 | R$ 20,00 | R$ 508,00 |
| Faltam 5 dias | R$ 256,00 | R$ 20,00 | R$ 444,00 |
| Faltam 2 dias | R$ 320,00 | R$ 20,00 | R$ 380,00 |

### Regra v1 (reservas antigas e do painel)

* **Até 7 dias antes do evento:** automático, sem taxa, com reembolso integral.
* **Com menos de 7 dias para o evento e depois dos 7 dias da contratação:** fica retida a **taxa de serviço** e é cobrada multa de **20% do restante**. Depende da aprovação do administrador.

### Nas duas regras

O percentual, o valor retido e o valor a devolver são calculados no momento do pedido e guardados na reserva: na aprovação vale o que o cliente viu, mesmo que a multa tenha subido de faixa na espera. Se a conta mudar entre o cliente abrir a tela e confirmar (virada do dia), o sistema não cancela e mostra o valor novo.

A devolução é feita pelo **Mercado Pago**, no mesmo meio de pagamento: na hora, no cancelamento sem multa; na aprovação, no cancelamento com multa. A parte que não foi paga pelo Mercado Pago (reserva criada pelo administrador, por exemplo) é devolvida **manualmente** pelo administrador, e o sistema a mostra em "Devoluções pendentes".

O administrador também pode cancelar uma reserva, com devolução integral ou pela regra do prazo.

---

## RN-207 — Alteração da reserva

Só reservas **confirmadas** e de **data futura** podem ter alteração solicitada, e somente pelo próprio cliente logado. O pedido pode mudar data, horário, horas extras e adicionais.

* A duração contratada (8 horas + horas extras) é mantida; quem calcula o novo término é o sistema.
* O novo início segue a RN-105 e o término não pode passar das 05:00.
* O novo horário não pode conflitar com outra reserva.
* Enquanto o pedido está pendente, o **horário original continua bloqueado** para outros clientes.
* O administrador aprova ou rejeita. Na aprovação, o sistema confere de novo se o horário continua livre.
* Diferença de valor: horas extras e adicionais novos custam o preço atual e os retirados saem pelo preço cobrado. Se a reserva tem cupom, ele é aplicado de novo, pela regra dele, sobre o que a reserva passa a ter (RN-210): quem tira um item recebe de volta só o que pagou por ele.
* Diferença a pagar: o cliente paga pelo Mercado Pago em até 30 minutos, e só então o pedido vai para o administrador. Se for rejeitado, a diferença é devolvida.
* Diferença a receber: é devolvida na aprovação.
* Se um documento mudou de forma relevante desde a reserva, o pedido exige o aceite da versão nova (RN-600).

---

## RN-208 — Taxa de serviço

Cada reserva tem uma **taxa de serviço** fixa (padrão **R$ 20,00**), cobrada à parte e mostrada em linha própria no resumo, antes do pagamento. O administrador muda o valor em **Configurações > Valores** (0 = não cobra); reservas já feitas guardam o valor da época.

* O **cupom não desconta** a taxa: o desconto vale sobre festa, horas extras e adicionais; a taxa entra depois.
* Na reserva criada pelo painel a taxa é cobrada por padrão, e o administrador pode tirar.
* No cancelamento sem multa a taxa **volta junto**. Quando há multa ela fica retida, e a multa não é calculada sobre ela (RN-206).

## RN-209 — Adicional que já inclui outro

Um adicional pode **já incluir** outros (configurado no painel, em Configurações > Adicionais). Quem contrata o que inclui não pode contratar o incluso à parte, porque já o recebe.

* Vale na reserva pelo site, no pedido de alteração e na reserva criada pelo painel, sempre conferido no servidor.
* Vale em cadeia: se A inclui B e B inclui C, A inclui C. Dois adicionais não podem incluir um ao outro.
* Na alteração, trocar o incluso pelo que inclui cobra o preço do novo menos o valor pago pelo antigo (RN-207).
* Reservas que já tinham os dois antes da configuração continuam válidas, com o mesmo valor.

---

# RN-300 — Regras do Cliente

## RN-210 — Cupom

* O cupom vale para a reserva inteira (festa, horas extras e adicionais), nunca para a taxa de serviço (RN-208).
* **Limite de usos:** com pagamento online, o uso é contado quando o pagamento é aprovado, mas a reserva que aguarda pagamento dentro do prazo já ocupa uma vaga. Se o prazo vencer sem pagamento, a vaga volta.
* **Uma vez por cliente:** cada cliente usa o mesmo cupom em uma reserva só. Reservas expiradas sem pagamento não contam.
* Na alteração da reserva, o cupom é recalculado (RN-207).

---

## RN-301 — Capacidade

A capacidade máxima por reserva será de **100 convidados**.

A quantidade de convidados é obrigatória ao reservar (mínimo 1) e fica registrada na reserva. O servidor recusa qualquer reserva com mais de 100 convidados, mesmo que o limite do formulário seja contornado.

---

## RN-302 — Som

Será permitida a utilização de equipamentos de som durante todo o período da reserva.

---

## RN-303 — Bebidas e alimentos

O cliente poderá levar livremente alimentos e bebidas.

O sistema não realizará controle desses itens.

---

## RN-304 — Consulta da reserva

A consulta é feita na **Área do Cliente** ("Minha conta"), com login. Não existe mais consulta pública por CPF e código: a página "Consultar reserva" apenas leva o cliente a entrar na conta.

---

# RN-400 — Regras Administrativas

## RN-401 — Administrador

O sistema possuirá apenas um administrador.

Esse administrador será o proprietário da Laje do Modesto.

---

## RN-402 — Datas bloqueadas

O administrador poderá bloquear datas por qualquer motivo, como:

* Manutenção
* Feriados
* Eventos particulares
* Reformas
* Qualquer outro motivo operacional

Datas bloqueadas não poderão ser reservadas pelos clientes. Elas aparecem na agenda do administrador com faixa vermelha e a etiqueta "Bloqueado: motivo".

---

# RN-500 — Regras da Conta do Cliente

## RN-501 — Conta obrigatória para reservar

Para reservar é preciso **entrar na conta** (ou criar uma). As escolhas feitas antes do login ficam guardadas no navegador e são retomadas depois. Consultar, alterar e cancelar também exigem login.

## RN-502 — Cadastro com confirmação de e-mail

O cadastro pede nome, e-mail, CPF e telefone. O sistema envia um link ao e-mail informado, válido por **24 horas** e de **uso único**. A conta só é criada, e a senha só é escolhida, depois que o cliente abre o link.

## RN-503 — Login

O login é feito com **e-mail e senha**. Contas do administrador não entram pela Área do Cliente.

## RN-504 — Reservas anteriores

Se o cliente já reservou como visitante com o mesmo e-mail, a conta passa a ser dele e essas reservas aparecem na Área do Cliente. Como o e-mail foi confirmado, ninguém consegue "pegar" reservas de outra pessoa criando uma conta.

## RN-505 — CPF e e-mail

Um CPF que já pertence a um cliente com outro e-mail não pode ser usado em um novo cadastro.

## RN-506 — Recuperação de senha

O cliente pede um link por e-mail, válido por **1 hora** e de **uso único**. Ao criar a nova senha, todos os logins abertos são encerrados.

## RN-507 — Privacidade

Cada cliente só vê e age sobre as próprias reservas. O sistema responde da mesma forma exista ou não uma conta com o e-mail informado, para não revelar quem é cliente.

## RN-508 — Limites de tentativas

Cadastro, login, confirmação e recuperação de senha têm limite de tentativas por hora, para dificultar abusos.

---

# RN-600 — Documentos, aceites e privacidade

## RN-601 — Documentos versionados

Existem quatro documentos: Termos de Locação, Condições e Regulamento de Reservas, Política de Privacidade e Política de Cookies. O administrador escreve um rascunho e o publica; a versão publicada **não pode ser alterada nem excluída**. Toda mudança é uma nova versão, e as anteriores continuam disponíveis em "Documentos e políticas".

## RN-602 — Pontos a confirmar

Os textos sugeridos pelo sistema (comando `criar_rascunhos_documentos`) **não têm revisão jurídica** e trazem pontos marcados com `[A CONFIRMAR`. O sistema não publica texto com essa marca.

## RN-603 — Aceite na reserva

Ao reservar, o cliente **aceita** os Termos de Locação e o Regulamento e declara **ciência** da Política de Privacidade (só documentos publicados). Cada aceite guarda a versão, data e hora, IP, navegador e o hash do texto. Aceites **não podem ser alterados nem apagados** e ficam visíveis ao cliente e ao administrador.

Quando uma versão nova é marcada como mudança relevante, o próximo pedido de alteração do cliente exige o aceite dela.

O Regulamento também define a regra de cancelamento das reservas novas (RN-206). Na regra v2, a tabela de multas tem um aceite próprio.

## RN-604 — Direitos do consumidor

Nenhum documento ou aceite pode afastar direitos previstos em lei. Em especial, o direito de arrependimento do art. 49 do CDC é aplicado no cancelamento (RN-206).

## RN-605 — Cookies e armazenamento

Sem permissão, o site guarda no navegador só o necessário para funcionar. O Google Analytics é a única ferramenta opcional: só carrega depois do "Aceitar" e para quando a permissão é retirada (`docs/11-GoogleAnalytics.md`). Sem código configurado, fica desligado e o aviso é só informativo. Não há publicidade nem redes sociais. Outra ferramenta opcional só pode ser adicionada depois de cadastrada no aviso (com escolha do usuário) e na Política de Cookies.

## RN-606 — Contagem de visitantes

O servidor soma quantos visitantes o site teve em cada dia. Só administradores veem os números, que são uma estimativa.

* Não usa cookie, não guarda nada no navegador e não envia dados a terceiros.
* O IP e a identificação do navegador viram um código embaralhado com um segredo sorteado no dia. O código só evita contar a mesma pessoa duas vezes no dia. Código e segredo são apagados no dia seguinte e não entram no backup; ficam só os totais.
* Não são guardados o IP, a conta nem as páginas abertas.
* Não contam: robôs conhecidos, navegador com o painel aberto e navegador com Do Not Track ou Global Privacy Control ligado.
* Períodos somam os visitantes de cada dia: quem volta em outro dia conta de novo.

---

# Observações

Toda nova funcionalidade implementada deverá respeitar as regras deste documento.

Caso uma nova regra seja criada futuramente, este documento deverá ser atualizado antes da implementação da funcionalidade correspondente.

---

**Versão:** 1.3

**Status:** Em desenvolvimento