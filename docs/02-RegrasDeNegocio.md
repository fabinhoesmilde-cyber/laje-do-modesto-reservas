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

* **Até 7 dias antes do evento:** o cancelamento é automático, sem taxa, com reembolso integral do valor pago.
* **Arrependimento (art. 49 do CDC):** em até **7 dias da contratação**, o cancelamento também é automático, sem taxa e com reembolso integral, qualquer que seja a data do evento. A contratação é a data do primeiro pagamento (sem pagamento, a criação da reserva); o dia da contratação não conta e o 7º dia conta. Pagamentos de alteração não reabrem o prazo.
* **Com menos de 7 dias para o evento e depois dos 7 dias da contratação:** fica retida a **taxa de serviço** (RN-208) e é cobrada multa de **20% do restante** do valor da reserva. O pedido fica em `CANCELAMENTO_SOLICITADO` e depende da aprovação do administrador.

A taxa e o valor a devolver são calculados no momento do pedido e guardados na reserva. Antes de confirmar, o cliente vê esses valores.

A devolução é feita pelo **Mercado Pago**, no mesmo meio de pagamento: na hora, no cancelamento sem taxa; na aprovação, no cancelamento com taxa. A parte que não foi paga pelo Mercado Pago (reserva criada pelo administrador, por exemplo) é devolvida **manualmente** pelo administrador, e o sistema a mostra em "Devoluções pendentes".

O administrador também pode cancelar uma reserva, com devolução integral ou pela regra do prazo.

---

## RN-207 — Alteração da reserva

Só reservas **confirmadas** e de **data futura** podem ter alteração solicitada, e somente pelo próprio cliente logado. O pedido pode mudar data, horário, horas extras e adicionais.

* A duração contratada (8 horas + horas extras) é mantida; quem calcula o novo término é o sistema.
* O novo início segue a RN-105 e o término não pode passar das 05:00.
* O novo horário não pode conflitar com outra reserva.
* Enquanto o pedido está pendente, o **horário original continua bloqueado** para outros clientes.
* O administrador aprova ou rejeita. Na aprovação, o sistema confere de novo se o horário continua livre.
* Diferença de valor: horas extras e adicionais novos custam o preço atual; os retirados devolvem o valor pago; o desconto do cupom continua o mesmo em reais.
* Diferença a pagar: o cliente paga pelo Mercado Pago em até 30 minutos, e só então o pedido vai para o administrador. Se for rejeitado, a diferença é devolvida.
* Diferença a receber: é devolvida na aprovação.
* Se um documento mudou de forma relevante desde a reserva, o pedido exige o aceite da versão nova (RN-600).

---

## RN-208 — Taxa de serviço

Cada reserva tem uma **taxa de serviço** fixa (padrão **R$ 20,00**), cobrada à parte e mostrada em linha própria no resumo, antes do pagamento. O administrador muda o valor em **Configurações > Valores** (0 = não cobra); reservas já feitas guardam o valor da época.

* O **cupom não desconta** a taxa: o desconto vale sobre festa, horas extras e adicionais; a taxa entra depois.
* Na reserva criada pelo painel a taxa é cobrada por padrão, e o administrador pode tirar.
* No cancelamento grátis (prazo ou arrependimento) a taxa **volta junto**. Fora do prazo grátis ela fica retida e a multa de 20% vale só sobre o restante.

---

# RN-300 — Regras do Cliente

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

## RN-604 — Direitos do consumidor

Nenhum documento ou aceite pode afastar direitos previstos em lei. Em especial, o direito de arrependimento do art. 49 do CDC é aplicado no cancelamento (RN-206).

## RN-605 — Cookies e armazenamento

O site não usa cookies próprios nem ferramentas de estatística, publicidade ou redes sociais. Guarda no navegador só o necessário para funcionar, e o aviso de cookies é informativo. Uma ferramenta opcional só pode ser adicionada depois de cadastrada no aviso (com escolha do usuário) e na Política de Cookies.

---

# Observações

Toda nova funcionalidade implementada deverá respeitar as regras deste documento.

Caso uma nova regra seja criada futuramente, este documento deverá ser atualizado antes da implementação da funcionalidade correspondente.

---

**Versão:** 1.2

**Status:** Em desenvolvimento