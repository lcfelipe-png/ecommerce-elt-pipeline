## Decisão 007: Streamlit para o dashboard
**Status:** aprovada (2026-12-21)

**Contexto:** dashboard precisa rodar em Docker, com os mesmos dados, sem licença.

**Decisão:** Streamlit + Plotly, só leitura do DuckDB.

**Alternativas:** Power BI — descartado como entrega principal: não roda em Docker/Linux nem no "run in 3 commands" (ver pergunta 3); Evidence.dev — descartado: adiciona Node.js ao projeto só para isso; Metabase — descartado: configuração fica no banco dele, difícil de versionar.

**Consequências:** dashboard em Python, versionado no repo; visual menos "BI corporativo" que Power BI.
