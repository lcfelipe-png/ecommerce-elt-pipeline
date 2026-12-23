## Decisão 017: Reconciliação por lote com três contas e definição de "publicado"
**Status:** aprovada (Felipe, 2026-12-23) · substitui a 006

**Contexto:** a 006 fixou "lidas = marts + quarentena + rejeitadas, diferença ≠ 0 falha o build". Na implementação apareceram dois pontos que ela não resolvia: (1) produtos, vendedores, clientes, CEPs e traduções não têm fato com o mesmo grão (`dim_customer` é uma pessoa com vários `customer_id`; a geolocalização vira um ponto por CEP), então "marts" não serve como destino para eles; (2) contar linhas não pega um centavo perdido.

**Decisão:** `audit.reconciliation`, uma linha por entidade (as 9 tabelas) e lote diário, com três contas, e o teste `assert_reconciliation_closes` falha o build se qualquer uma não fechar:
1. **Carga:** linhas lidas − rejeitadas = linhas no raw (o que o loader diz ter gravado está lá). Usa a última carga com sucesso de cada arquivo em `audit.load_log`.
2. **Linhas:** lidas = rejeitadas + quarentena + publicadas. Publicado = fato para os dados de pedido (`fct_orders`, `fct_order_items`, `fct_payments`; avaliações = soma de `fct_orders.reviews`); modelo limpo (`int_*` ou `stg_*`) para dados de referência. A coluna `published_in` diz qual.
3. **Dinheiro:** valor no staging = valor em quarentena + valor publicado (itens = preço + frete; pagamentos = valor pago). Entidades sem dinheiro ficam com valor nulo, não 0.

**Alternativas:** (a) manter a 006 ao pé da letra, com dims como destino: descartado, os grãos não batem e a conta nunca fecharia sem truques; (b) só contagem: descartado, não pega dinheiro perdido; (c) reconciliar só o total geral: descartado, não aponta o lote com problema.

**Consequências:** toda nova regra, filtro ou fato precisa entrar numa das três contas. O build do Olist ganha ~8 s (a tabela relê as camadas, inclusive 1 milhão de linhas de geolocalização). A tabela alimenta a página de saúde dos dados (E7) e o relatório da E6b.
