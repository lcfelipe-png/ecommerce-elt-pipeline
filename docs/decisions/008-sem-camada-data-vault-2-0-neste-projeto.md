## Decisão 008: Sem camada Data Vault 2.0 neste projeto
**Status:** aprovada (2026-12-21)

**Contexto:** Felipe domina DV 2.0, mas a maioria das vagas de freela de ELT pede dbt com modelo estrela; DV aumentaria o escopo em pelo menos uma etapa.

**Decisão:** staging → intermediate → marts (estrela), sem raw vault.

**Alternativas:** raw vault (hubs/links/satélites) entre staging e marts — descartado aqui: mais tempo e mais difícil de explicar a um cliente em 30 segundos; reservado como diferencial do projeto 5 (migração).

**Consequências:** o projeto fica focado em qualidade e reconciliação; DV aparece no portfólio mais tarde.
