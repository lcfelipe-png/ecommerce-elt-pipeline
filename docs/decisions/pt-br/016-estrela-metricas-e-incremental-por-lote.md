## Decisão 016: Modelo estrela, definição das métricas e incremental por lote
**Status:** aprovada (2026-12-21) · definições de métrica são de negócio e ficam abertas a revisão do Felipe

**Contexto:** a E5 entrega os marts. Era preciso fixar o grão de cada tabela, o que conta como venda e como os fatos se atualizam quando um lote é recarregado.

**Decisão:**
1. **Grãos:** `dim_customer` = pessoa (`customer_unique_id`; o Olist cria um `customer_id` por pedido), localização do pedido mais recente; `dim_product`, `dim_seller`, `dim_date`; `fct_orders` = pedido, `fct_order_items` = item, `fct_payments` = parcela de pagamento.
2. **Métricas:** venda válida = status diferente de `canceled`/`unavailable`; receita (GMV) = itens + frete das vendas válidas; ticket médio = receita / pedidos; no prazo = data de entrega ≤ data estimada (comparando datas, não horas); prazo = dias de calendário da compra à entrega; nota = média das avaliações do pedido. Pedido entregue sem data fica fora das métricas de prazo. UF inválida vira `unknown`; categoria sem tradução usa o nome em português.
3. **Incremental por lote:** um lote com linhas (re)carregadas depois da última construção é apagado (pre-hook) e reconstruído inteiro; lotes que não mudaram não são tocados. Mudança no lote `reference` (produtos, vendedores...) faz o pipeline rodar `--full-refresh`, porque afeta pedidos de todos os dias.

**Alternativas:** (a) `incremental_strategy='delete+insert'` com `unique_key=_batch_id` — descartado: se um lote recarregado ficar sem linhas válidas (tudo em quarentena), nada é apagado e a linha velha fica no fato; (b) incremental por `order_id` (merge) — descartado: mesmo problema para pedidos que somem; (c) tabela completa sempre — descartado: não mostra incremental, que é o que o cliente pede.

**Consequências:** os testes provam que carregar os lotes aos poucos dá exatamente o mesmo resultado que reconstruir tudo, inclusive depois de recarregar um lote alterado. No Olist, o incremental sem mudança leva quase o mesmo tempo do completo (~13 s × ~15 s), porque as camadas anteriores são views; o ganho aparece em volumes maiores.
