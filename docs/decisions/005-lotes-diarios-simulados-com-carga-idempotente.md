## Decisão 005: Lotes diários simulados com carga idempotente
**Status:** aprovada (2026-12-21)

**Contexto:** o Olist é estático, mas pipeline real recebe dados por lote e às vezes reprocessa.

**Decisão:** fatiar a origem por data de compra; cada lote tem `_load_id` e hash de arquivo; recarregar um lote substitui (delete+insert), não duplica; fatos incrementais.

**Alternativas:** carga completa a cada run — descartado: não mostra incremental nem idempotência, que é o que cliente de freela pede.

**Consequências:** mais testes (reprocessamento, ordem dos lotes); prova "rodar em lotes = rodar tudo".
