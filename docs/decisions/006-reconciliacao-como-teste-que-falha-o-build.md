## Decisão 006: Reconciliação como teste que falha o build
**Status:** substituída por 017 (2026-12-22)

**Contexto:** rastreabilidade — nada some sem registro.

**Decisão:** `audit.reconciliation` por lote e entidade com a conta lidas = marts + quarentena + rejeitadas na carga; diferença ≠ 0 falha o `dbt build`.

**Alternativas:** só contagem informativa no dashboard — descartado: não impede publicar número errado.

**Consequências:** toda nova regra ou filtro precisa entrar na conta.
