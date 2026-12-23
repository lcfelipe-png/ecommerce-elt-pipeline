## Decisão 009: Power BI como extra opcional, fora do "run in 3 commands"
**Status:** substituída por 019 (2026-12-23)

**Contexto:** clientes de BI pedem Power BI, mas ele não roda em Docker/Linux.

**Decisão:** o dashboard oficial é Streamlit (Decisão 007); depois da E8, um `.pbix` opcional lê os marts exportados em Parquet.

**Alternativas:** Power BI como único dashboard — descartado: quebra a reprodutibilidade.

**Consequências:** precisa de um passo de exportação para Parquet; o `.pbix` é feito por Felipe no Windows, com o roteiro preparado por nós.
