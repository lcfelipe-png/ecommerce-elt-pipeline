## Decisão 001: Dataset Olist como fonte principal, sintético para testes
**Status:** aprovada (2026-12-21)

**Contexto:** o portfólio pede dados públicos; números do README precisam ser reais; o CI não deve depender de download externo com credencial.

**Decisão:** Olist (público, real, com defeitos reais) para o run de demonstração e os Results; gerador sintético com o mesmo schema e gabarito para testes e CI.

**Alternativas:** (a) só sintético — descartado: "dados de brinquedo" convencem menos o cliente; (b) só Olist — descartado: sem gabarito não se mede se a quarentena acerta, e o CI ficaria dependente do Kaggle.

**Consequências:** manter o gerador em sincronia com o schema; citar licença e atribuição do Olist no README.
