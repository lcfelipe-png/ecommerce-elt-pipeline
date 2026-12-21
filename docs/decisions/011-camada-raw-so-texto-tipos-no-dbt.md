## Decisão 011: Camada raw guarda tudo como texto; tipos, decimais e datas ficam no dbt
**Status:** aprovada (2026-12-21)

**Contexto:** o plano pede um loader que aceite decimal com vírgula e datas BR. Num ELT, converter na carga esconde o valor original e espalha regra de negócio entre Python e SQL.

**Decisão:** o loader resolve só o que impede ler o arquivo (encoding, separador, número de campos) e grava cada valor como texto, exatamente como veio (campo vazio vira NULL). Conversão de tipos, decimal com vírgula e datas BR são feitas no staging do dbt (E3), onde cada falha de conversão vira regra com motivo.

**Alternativas:** converter tipos no Python durante a carga — descartado: o valor original se perde, a regra fica fora do dbt e uma linha "12,50" seria rejeitada na carga em vez de ir para a quarentena com motivo de negócio.

**Consequências:** `raw._rejected` só recebe linhas estruturalmente ilegíveis; problemas de conteúdo aparecem na quarentena (E4). A camada raw pode ser comparada valor a valor com a origem.
