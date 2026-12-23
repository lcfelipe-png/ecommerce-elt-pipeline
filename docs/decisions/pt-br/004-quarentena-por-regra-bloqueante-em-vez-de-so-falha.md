## Decisão 004: Quarentena por regra bloqueante, em vez de só falhar o teste
**Status:** aprovada (2026-12-21)

**Contexto:** teste dbt que falha para o pipeline inteiro por causa de 3 linhas; teste que só avisa deixa linha ruim no relatório.

**Decisão:** regra bloqueante tira a linha do mart e grava em `quarantine.*` com `rule_id` e motivo; regra não bloqueante vira *warn* contado; testes dbt garantem que o mart limpo respeita as regras.

**Alternativas:** `store_failures` do dbt — descartado como mecanismo principal: guarda falhas para análise, mas não tira a linha do mart nem tem motivo padronizado (pode ser usado como apoio).

**Consequências:** cada regra existe em um só lugar (macro) e é usada tanto para filtrar quanto para quarentenar.
