# ADR 0002 — R07 sob concorrência: trava na linha do evento, vaga derivada

## Contexto

A primeira tentativa do produto vendeu 112 ingressos para um show de 100 lugares. É o
caso clássico: a checagem "tem vaga?" e a escrita "reserva a vaga" acontecem em dois
instantes diferentes, e entre eles cabe outra compra. O brief não ensina como resolver
("pesquisar como garantir essa regra, e como provar que ela vale, faz parte do
desafio") e o avaliador cobra o resultado: **30 compras simultâneas num evento de
lotação 5 têm de produzir exatamente 5 respostas `202` e 25 `409`**, duas rodadas
seguidas, em eventos novos.

Vagas ocupadas, por R05, são os ingressos `pending` **mais** os `confirmed`.

## Opções consideradas

1. **Coluna contadora `vagas_vendidas` no evento.** Rápida de ler. Erra: um contador é
   uma segunda fonte da verdade que pode divergir dos ingressos (basta uma transição de
   status que não o atualize — e R08 tem três). Foi provavelmente o que produziu o
   oversell da primeira tentativa.
2. **`INSERT ... SELECT` condicional sem trava.** `insert into ingressos select … where
   (select count(*) …) < lotacao`. Em `read committed`, duas transações leem o mesmo
   `count` antes de qualquer uma inserir e as duas passam.
3. **Isolamento `serializable` com repetição em conflito.** Correto, mas transfere a
   prova para o tratamento de `40001`, que precisa ser repetido em todo caminho de
   escrita e é fácil de esquecer num deles.
4. **Trava explícita na linha do evento (`SELECT … FOR UPDATE`) dentro da transação que
   conta e insere.** O Postgres serializa as compras do mesmo evento; compras de eventos
   diferentes seguem em paralelo.
5. **Fila/broker serializando as compras.** Resolveria, mas exige infraestrutura nova e
   um consumidor assíncrono — e transformaria uma compra instantânea em uma compra
   dependente de broker.

## Decisão

**As vagas ocupadas são derivadas** (contagem de `pending` + `confirmed` sobre a tabela
`ingressos`), **nunca uma coluna**; e **`abrir_compra` roda numa transação que trava a
linha do evento** com `SELECT … FOR UPDATE` antes de contar e de inserir. A ordem
importa: travar, depois contar, depois inserir, tudo na mesma transação. O mesmo
`FOR UPDATE` é usado pelo cancelamento (F7), de modo que cancelar e comprar não se
cruzam.

O código que faz isso é `app/catraca/features/compra/inventario.py:abrir_compra`, e a
consulta é literalmente:

```sql
select * from eventos where id = %s for update;
select count(*) from ingressos where evento_id = %s and status in ('pending','confirmed');
-- só então:
insert into ingressos (…) values (…, 'pending', …);
```

## Consequências

- **A prova é um teste, não um argumento.** `tests/test_concorrencia.py` dispara 30
  compras simultâneas com threads contra a API de parceiros, em três eventos novos de
  lotação 5, e confere **as respostas HTTP e o banco**: exatamente 5 `202`, 25 `409`, 5
  ingressos ocupando vaga, `availableSeats` 0. Rodar uma vez não prova nada — por isso
  são três rodadas, e o teste conta as respostas em vez de olhar a tela.
- O caminho de compra do mesmo evento é serializado: em um pico de vendas de um único
  evento, as compras entram em fila pela trava. É o preço escolhido, e é aceitável para
  eventos pequenos — compras de eventos diferentes não se bloqueiam.
- `overflow` deixa de ser possível por construção: se a contagem e o `INSERT` estão na
  mesma transação travada, o pior caso é a compra esperar, nunca passar da lotação.
- **Limitação declarada:** a trava é por linha de evento no Postgres. Se o produto um dia
  rodar em vários bancos ou em um modelo sem transação (ex.: DynamoDB), esta decisão
  precisa ser refeita — e o teste de rajada é o que vai apontar isso.
