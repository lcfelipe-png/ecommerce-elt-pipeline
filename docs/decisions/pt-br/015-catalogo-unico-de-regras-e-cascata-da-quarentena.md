## Decisão 015: Catálogo único de regras, severidade bloqueia/avisa e cascata da quarentena
**Status:** aprovada (2026-12-21) · as escolhas de severidade são de negócio e ficam abertas a revisão do Felipe

**Contexto:** a Decisão 004 definiu quarentena por regra bloqueante. Faltava dizer onde as regras vivem, como uma linha com várias falhas é registrada e o que acontece com itens, pagamentos e avaliações de um pedido em quarentena.

**Decisão:**
1. Todas as regras ficam num único macro (`macros/quality_rules.sql`): id, entidade, severidade, descrição e condição SQL. Os modelos `int_*__checked` avaliam, `quarantine_*` explica (`rule_ids` + `reasons`), `quality_rules` e `quality_rule_results` publicam o catálogo e as contagens.
2. `block` tira a linha do fluxo limpo; `warn` mantém a linha e registra em `_warn_rules`. Uma linha com 2 falhas = 1 linha na quarentena com 2 motivos.
3. Cascata: pedido com algum item em quarentena vai para a quarentena (pedido parcial distorce receita); itens, pagamentos e avaliações de pedido em quarentena vão junto. Problema só da avaliação não derruba o pedido.
4. Severidades escolhidas: avisos para o que é plausível no negócio e aparece no Olist real (pedido entregue sem data, pedido sem item, pagamento ≠ itens + frete, review_id compartilhado, produto sem categoria ou sem tradução, UF inválida do cliente/vendedor, preço zero); bloqueio para o que torna a linha errada (chave duplicada, órfão, status/tipo desconhecido, valor negativo, entrega antes da compra, valor ilegível).
5. Duplicata: fica a primeira ocorrência (lote mais antigo, menor número de linha); as seguintes vão para a quarentena.

**Alternativas:** (a) regras espalhadas como testes dbt com `store_failures` — descartado: não tiram a linha do fluxo e não dão motivo padronizado; (b) tabela de regras em seed CSV — descartado: a condição SQL precisa existir em tempo de compilação, e o seed só existe depois do `dbt seed`; (c) sem cascata — descartado: os testes de integridade dos marts quebrariam e a receita de pedidos parciais ficaria errada.

**Consequências:** mudar uma regra é editar uma linha num arquivo; os testes `error` do intermediate garantem que nenhuma regra bloqueante está faltando (se faltar, o build para). Reaproveitável em outro projeto copiando os dois macros.
