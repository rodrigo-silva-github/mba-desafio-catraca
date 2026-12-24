# Errata — dois relatórios de avaliação de F2 afirmam algo que o contrato não dizia

**Data:** 2026-12-24 · **Vale para os commits:** até `8471776` (os dois relatórios de F2) ·
**Ferramenta/modelo:** Hermes Agent (revisão de artefatos por agente de contexto vazio, o mesmo
mecanismo da auditoria externa) · **Origem:** achado 3 da auditoria integral de 2026-12-24.

**Por que esta errata existe e não uma edição.** `AGENTS.md` (passo 5 de "Como escrever um relatório
de avaliação") manda: relatório commitado não se edita, nem para corrigir uma vírgula. A correção de
um relatório errado é **esta errata, fora dele**, mais uma avaliação nova posterior.

## O que está errado

Dois relatórios de F2 afirmam que o **segundo `curl` do F2-C5 não tem `-w`**:

| Relatório | Trecho |
|---|---|
| `features/F2-contas/relatorios/2026-12-23-avaliacao.md:205` | "o comando que envia `papel=organizador` só faz `-o /dev/null` sem `-w`, então não imprime código algum" |
| `features/F2-contas/relatorios/2026-12-23-avaliacao-rodada-3.md:273` | "o contrato pede arquivar 'os códigos HTTP', mas o comando que envia `papel=organizador` só faz `-o /dev/null` sem `-w`" (+ "mesma observação da rodada anterior; segue sem correção") |

O comando em questão, **já no contrato avaliado pela rodada 3**, tem o `-w`:

```
--data-urlencode "papel=organizador" -o /dev/null -w '%{http_code}\n'
```

## A prova

O commit avaliado pela rodada 3 é `48dacb5`. O contrato **naquele commit** trazia o `-w`:

```
$ git show 48dacb5:features/F2-contas/contrato.md | grep -n 'papel=organizador'
125:  ... --data-urlencode "papel=organizador" -o /dev/null -w '%{http_code}\n'
```

O `-w` está no mesmo comando desde o commit em que o contrato nasceu — a observação é
**factualmente errada**, não um defeito que tenha sido corrigido depois. O comando **imprime** o
código, e imprimia na data das duas avaliações.

## Como ficou

- Os dois relatórios **não foram editados**: seguem como estavam, porque descrevem o que o avaliador
  viu e escreveu naquele momento.
- A alegação já havia sido tratada como achado na validação da auditoria externa e **refutada** lá
  (`docs/evidencias/auditoria-externa-validada.md`, achado F2-C5) — mas o efeito de ter sido refutada
  **depois** do commit dos relatórios é que a rodada 3 **repetiu** a observação errada.
- A rodada 4 de avaliação de F2 (`relatorios/2026-12-23-avaliacao-rodada-4.md`, mesmo contrato
  vigente) é o documento que passa a valer; esta errata é o registro do que estava errado nos
  anteriores.
