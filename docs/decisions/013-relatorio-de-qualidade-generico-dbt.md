## Decisão 013: Relatório de qualidade genérico a partir dos artefatos do dbt
**Status:** aprovada (2026-12-21, adendo 1 do plano; implementação prevista na E6b)

**Contexto:** o projeto antigo previa um `dq_report` "vendável", reutilizável em outros clientes.

**Decisão:** ler apenas `manifest.json` e `run_results.json`, que todo projeto dbt gera em qualquer banco, e produzir um HTML estático com nota de 0 a 100 por tabela (testes aprovados, ponderados por severidade), testes que falharam, linhas em quarentena e reconciliação. O relatório não copia o SQL compilado (que pode conter o sal da decisão 012).

**Alternativas:** (a) Elementary (pacote dbt de observabilidade): descartado, depende do hub do dbt, cria tabelas no banco do cliente e é pesado para o portfólio; (b) Great Expectations: descartado, seria um segundo motor de testes duplicando os testes do dbt.

**Consequências:** o relatório só enxerga o que o dbt testa; a nota depende de os testes terem severidade bem definida.
