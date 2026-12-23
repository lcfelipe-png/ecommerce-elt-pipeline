## Decisão 014: Testes genéricos próprios em vez do pacote dbt_expectations
**Status:** aprovada (2026-12-21) · altera a linha "Qualidade" da stack do plano

**Contexto:** o plano previa `dbt_expectations` para faixas, regex e datas. O pacote é baixado do dbt Hub (bloqueado neste ambiente) e depende de outro pacote (`dbt_date`). Na E3, as checagens necessárias couberam em macros simples.

**Decisão:** macros de parsing próprias (`parse_decimal`, `parse_timestamp`, `parse_integer`, `clean_*`) que gravam em `_parse_errors` toda coluna que tinha valor e não converteu, mais um teste genérico `empty_list`. Testes nativos do dbt (not_null, unique, accepted_values, relationships) cobrem o resto. Severidade: `error` só para problema estrutural (chave nula); conteúdo é `warn` e vai para a quarentena na E4.

**Alternativas:** `dbt_expectations` via Git — descartado: `dbt deps` ainda buscaria `dbt_date` no Hub; e seria uma dependência externa a mais para quem clona o repo.

**Consequências:** zero pacotes dbt externos (`dbt deps` não é necessário); as macros são testadas uma a uma com `dbt show --inline`. Se o cliente já usa `dbt_expectations`, as regras são fáceis de trocar.
