# Virada operacional do ARGILA para Storage v2

Em 16/12/2026, o launcher reabriu o ARGILA em `atlas_storage_v2.sqlite3` às 00h25, no horário de São Paulo. O registro e o processo em execução confirmaram H na época 2, corte 166, sequência 165, esquema 5 e revisão legada `-2`. Foram preservados 165 snapshots e 65 comprovantes. O A congelado já correspondia à candidata H. A publicação confirmou a transferência pelo SHA-256, a paridade de 99 tabelas canônicas e 189 checagens do SQLite.

O watcher e seu processo de importação retomaram a varredura com fila vazia. Painel, Elenco, partida, Competições, Perfil, diagnóstico de captura e Comissão responderam em H. A abertura da Comissão no corte 165 gravou o cache de métricas em H. O SHA-256 de A permaneceu idêntico após a gravação, e o registro recusou admissão de escrita para a época 1. Uma sessão Sports MCP em stdio validou as seis ferramentas e suas referências no H operacional, em leitura com o corte 166. A latência da primeira abertura do Perfil permanece em acompanhamento.

## Abertura pelo launcher

Mantenha o bloqueio da instalação até gravar o vínculo da época publicada. Libere-o com os escritores ainda parados antes de chamar `run.py --workspace ws_f5151a33099c --verify-storage`, pois o verificador adquire seu próprio bloqueio. Após verificar formato, caminho, época, corte e comprovantes, inicie o launcher e confirme a autoridade anexada e o avanço da varredura em `/api/status`.

Na primeira tentativa, a verificação offline encontrou o bloqueio ainda ocupado. O vínculo foi arquivado e A reabriu temporariamente antes de qualquer gravação em H. A captura da saída do launcher expirou enquanto A já respondia na API. A retomada direcionou a saída a arquivo e liberou o bloqueio antes da verificação. Com os arquivos ainda iguais aos da auditoria, o launcher reabriu a mesma época H.

## Reversão após gravações em H

Pare o Atlas e drene os escritores. Consolide o WAL de H e registre o hash, o corte e os comprovantes. Use o H vigente como origem de `prepare-reversal` para materializar um A novo em D:. Verifique a paridade e a integridade, transfira o A fechado para C: com `restore_checkpoint` e publique uma nova época com `Authority.switch`. Verifique a época pelo launcher antes de reativar os escritores.

Após a gravação de controle, D: tinha 51,41 GB livres para uma reserva de 44,86 GB. C: tinha 43,53 GB livres para uma reserva sequencial de 32,13 GB, usada para temporários e depois para receber o A fechado. Recalcule as reservas para o H vigente quando houver reversão. O A original, o backup independente do corte 166, os backups anteriores, a candidata de D: e os arquivos de reversão foram preservados.

As provas detalhadas da janela ficaram no acervo local `artifacts/atlas-storage-v2-operational-cutover/`. Os arquivos `preflight.json`, `publication-audit.json` e `operational-verification.json` registram os selos, as verificações e a primeira gravação. `sports-mcp.json` registra a sessão em leitura, e `events.jsonl` registra a publicação, a retomada e a validação final.
