## Decisão 018: Dashboard offline, conexão curta e nota guardada com o warehouse
**Status:** aprovada (Felipe, 2026-12-23)

**Contexto:** a decisão 007 escolheu Streamlit + Plotly. Na implementação, três pontos pediram escolha: (1) mapa por UF precisa de contorno dos estados ou de tiles de mapa, ambos baixados da internet; (2) o DuckDB deixa um único processo escrever, e uma conexão de leitura aberta em outro processo já bloqueia a carga; (3) a nota de qualidade vinha de `dbt/target`, que guarda a última execução do dbt, inclusive a de outro warehouse (o sintético dos testes): o painel do Olist mostrou a nota do sintético.

**Decisão:**
1. "Mapa" sem tiles: um ponto por região de CEP de 3 dígitos, nas coordenadas já arredondadas da E5b; o contorno do Brasil sai dos próprios dados. Roda sem internet.
2. O painel abre o DuckDB só leitura e só durante a renderização de uma página; fecha em seguida. Um teste mantém o painel aberto num processo e carrega dados em outro.
3. O pipeline grava os resultados dos testes do dbt em `audit.dq_test_results`, no mesmo warehouse; o painel lê de lá.
4. O período padrão deixa de fora os meses ralos das pontas (o Olist começa com poucos pedidos em 2016 e termina com 1 pedido em set/2018): sequência mais longa de meses com pelo menos 10% do mês mais movimentado. O controle alcança todos os meses e a legenda avisa.

**Alternativas:** (a) choropleth por UF com GeoJSON baixado: descartado, depende de internet e de um arquivo de terceiros; (b) conexão em cache (`st.cache_resource`): descartado, trava `make run` enquanto o painel estiver aberto; (c) mostrar o período inteiro por padrão: descartado, a queda para 1 pedido no último mês parece um colapso de vendas.

**Consequências:** cada página faz as consultas de novo a cada interação. O mapa é aproximado de propósito (privacidade).
