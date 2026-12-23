## Decisão 010: Checksums SHA-256 versionados no repo em vez de recibo assinado com HMAC
**Status:** aprovada (2026-12-21)

**Contexto:** o projeto anterior (pasta `pipe`) assinava um recibo do download com HMAC e uma chave local (`BATCH_SIGNING_KEY`). A E1 pede só "download com checksum".

**Decisão:** a lista de SHA-256 dos 9 arquivos fica versionada em `src/ecommerce_elt/sources/olist_sha256.json`; `make data-olist` copia ou baixa e confere cada arquivo (ok, missing, mismatch), saindo com erro se algum não bater.

**Alternativas:** recibo assinado com HMAC — descartado: exige mais um segredo no `.env` e só protege contra quem altera o recibo na própria máquina; para dados públicos, um hash conhecido e versionado já prova que o arquivo é o original.

**Consequências:** se o Kaggle publicar uma nova versão do Olist, a verificação falha de propósito e a lista precisa ser atualizada por commit (com o motivo).
