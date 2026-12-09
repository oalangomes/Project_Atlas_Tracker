# Estratégia de armazenamento de longo prazo do Atlas

**Status:** proposta arquitetural (05/12/2026), condicionada a evidências. Não autoriza migração, mudança de schema ou alteração de banco ativo. O [backlog consolidado](backlog-consolidado.md) define prioridade e estado.

## Contexto e evidência

O [inventário de armazenamento](atlas-storage-optimization.md) de 03/12 registra 22.259.601.408 B, 126 snapshots e uma temporada. As três tabelas abaixo concentram 86,5% do arquivo, sem seus índices.

| Objeto | Bytes ocupados |
| --- | ---: |
| player_dynamic_states | 10.788.696.064 |
| player_states | 5.525.979.136 |
| atlas_simulated_player_stats | 2.931.769.344 |

A média de 177 MB por snapshot não é taxa marginal medida. Dez temporadas ao mesmo volume hipotético seriam 222,6 GB, excluindo exports, mídia e backups. Folga interna não é freelist nem economia garantida de VACUUM.

No recorte de 16/11, snapshots 79/80 apresentaram 20.927/21.373 estados de jogadores iguais, 17.479/17.728 resultados mundiais iguais e 5.444/21.373 dinâmicas iguais; no par 80/81 os dois primeiros conjuntos eram integralmente iguais. Não extrapolar a taxa de dois pares para a carreira inteira.

ARM-01 já dispõe de envelope lossless, protótipo de restore e leitores HTTP experimentais. Em 04/12, 85.376 estados dos cortes 1–4 ocuparam 355.680.256 B TEXT e 128.544.768 B mistos (−63,86%), com igualdade integral e 28 respostas HTTP completas em quatro variantes. Perfil: 985,841 → 1.097,135 ms; scouting filtrado: 1.115,726 → 1.444,642 ms. Outros fluxos tiveram resultados diferentes, sem controle de ordem/cache/atividade da máquina. **Produção permanece TEXT.** Não extrapolar a economia do subconjunto ao banco inteiro.

## Decisão proposta

Manter SQLite operacional, preservar observações temporais e evoluir a representação física incrementalmente: compactação lossless e deduplicação por igualdade efetiva; separação física por temporada somente se os resultados justificarem. Não substituir o banco por PostgreSQL/MongoDB para atacar duplicação; DuckDB/Parquet podem ser pesquisados para leitura analítica futura, sem substituir a fonte da verdade. VACUUM isolado não é política de crescimento.

Invariantes:
- Reconstruir qualquer snapshot exatamente, preservando carreira, temporada, ordem, identidade temporal, valores, ausência de observação, NULL e zero. EA ID reutilizado não representa necessariamente a mesma pessoa.
- Preservar fatos, MatchStats, transferências, relatórios da Comissão, resultados históricos, versões, linhagem, comprovantes e arquivos de reversão. Não recalcular história para economizar disco.
- Dynamics depende de predecessor, sementes, contexto, entradas e versão. Igualdade de atributos não implica igualdade de derivados. Deduplicar saídas apenas após comparação efetiva do conteúdo.
- Corrupção, versão desconhecida e arquivo ausente devem falhar explicitamente, nunca virar estado vazio ou regeneração silenciosa. Comprovantes v1/v2 permanecem históricos e incompatíveis com a certificação v3, sem recarimbo.
- Preservar funcionamento offline, isolamento de workspaces, APIs, UI e captura somente leitura do jogo. Nenhuma redução de frequência, exclusão de jogadores ou consolidação destrutiva de snapshots.

## ARM-01 — compactação lossless

Reaproveitar atlas/json_storage_codec.py (ATJ v1, SHA-256, limite decodificado e compatibilidade TEXT). Comparar zlib e Zstandard, page sizes 4/8/16 KiB e custo de distribuição Windows em bancadas isoladas. Manter colunas escalares usadas em filtros, agregações, ordenação e joins; descompactar apenas detalhes necessários, quando houver prova de equivalência. Mapear os seis pontos de parse já estudados, incluindo finanças, scouting, identidade e predecessor. Medir separadamente alteração de consulta e codec.

Aceite: igualdade byte a byte do texto, leituras mistas, corrupção, limites de expansão, versão desconhecida, escrita transacional, geração em bancada autorizada, paridade de consumidores e reversão. Definir downgrade comprovado ou bloqueio explícito de leitores incompatíveis. Preservar semântica dos hashes lógicos e guardas históricos; se necessário, versionar o contrato sem reemitir comprovantes antigos. Produção só muda após gate operacional e decisão explícita.

## ARM-02 — deduplicação temporal

Ampliar o ARM-03 já entregue, sem refazer o coletor: medir repetição exata, distribuição de payloads, estados únicos, custo de índices/referências e economia líquida em todos os cortes disponíveis. Origem somente leitura, processamento limitado em memória. Comparar baseline, compactação, deduplicação e combinação, sem somar economias sobrepostas.

Modelo lógico ilustrativo (não DDL aprovado):

```text
snapshots(id, career_id, season_id, import_sequence, ...)
player_state_observations(snapshot_id, ea_player_id, identity_reference, state_id, ...)
player_state_versions(state_id, content_hash, scalar_fields, raw_payload, ...)
```

Cada observação referencia conteúdo imutável. Hash localiza candidatos; igualdade completa do conteúdo no contrato e escopo corretos decide reutilização, tratando colisões. Separar identidade e metadados de observação do conteúdo. Inserção e referência atômicas, integridade e isolamento por workspace. Manter referências explícitas por snapshot inicialmente; estudar intervalos de validade só após provar benefício e reconstrução exata, incluindo ausências e importações retroativas. Não compartilhar entre workspaces na primeira versão.

Começar por player_states, depois atlas_simulated_player_stats. Avaliar demais fatos repetidos (clubes, elencos, contratos, estatísticas acumuladas). Dynamics prioriza compactação e só compartilha saídas comprovadamente idênticas sem perder versão/linhagem. MatchStats, eventos e comprovantes mantêm integridade e proveniência; relatórios gerados são preservados. Mapear consumidores SQL, índices e fingerprints; testar cada corte, ausência, reutilização de EA ID, correção retroativa, múltiplas temporadas/carreiras, reset e reversão. Sem vantagem líquida e paridade demonstradas, manter layout atual.

## ARM-04 — armazenamento Hot/Warm/Cold

Pesquisa posterior, não pré-requisito de ARM-01/02. Particionar não reduz bytes por si só.

- Hot: SQLite operacional para temporada atual e dados frequentemente consultados.
- Warm: temporadas encerradas, compactadas e preferencialmente somente leitura, consultáveis sem mudança da UI.
- Cold: exports originais, backups e evidências em pacotes verificáveis, com manifesto versionado e localização explícita.

Um catálogo de armazenamento resolveria carreira/corte para o repositório correto. Avaliar consultas entre temporadas, dependências de fronteira, identidade, reabertura histórica e correções retroativas, reset, disponibilidade de arquivos e isolamento. Não presumir atomicidade de commits entre arquivos SQLite em WAL. Exigir protocolo recuperável de publicação do manifesto, falhas intermediárias testadas e backup consistente do conjunto. Não mover origens externas compartilhadas; identidade de hash não prova exclusividade. Arquivo frio não equivale a backup independente.

## ARM-05 — migração e recuperação

Planejar em conjunto com OPS-02 e PERF-04, reutilizando guardas, preflight, plano explícito, backups e reversão existentes. Primeiro ensaios com subconjuntos autorizados, depois workspace completo em escala com capacidade suficiente. Nunca usar banco ativo como bancada. Não contornar o preflight atual: recuperação de ~22 GB exigiu ~69 GB livres; o limite depende do protocolo real.

Migrar para destino separado em lotes idempotentes, com checkpoint de progresso, versão de schema/codec e manifesto. Fixar origem consistente; coordenar writer guard e watcher para publicação, detectar deriva e recusar corte incompatível. Validar contagens, igualdade lógica de todos os cortes, hashes de payloads, comprovantes e guardas históricos, integrity_check/foreign_key_check, paridade de APIs e isolamento. Testar falta de espaço, interrupção, retomada, corrupção, incompatibilidade de leitores, alteração concorrente e rollback. Só publicar destino após aceite explícito e teste real de restore; conservar origem/backup independente até janela de reversão acordada. Não descartar origem nem reduzir retenção por inferência.

## Metas e gates de decisão

Metas de planejamento, não resultados: reduzir 50–75% do crescimento por temporada, buscando aproximadamente 5–6 GB/temporada se viável. Medir GB por temporada e MB por snapshot adicional, total de banco/índices/WAL/exports/backups e pico temporário, tempo de importação e backup/restore, latências p50/p95 quentes e frias, CPU/RAM e paridade. Comparar mesma fonte, configurações, hardware e workload; alternar ordem e repetir. Usar a meta PERF-03 de 4 s no cenário definido e acordar tolerâncias por fluxo antes do teste; não declarar ganho geral a partir de microbenchmarks.

| Gate | Evidência necessária |
| --- | --- |
| Pesquisa | ARM-03 ampliado, inventário de consumidores e ganho líquido comparado |
| Candidata | Paridade lógica integral, testes de falha, escrita/leitura e métricas comparáveis |
| Operação | OPS-02 em escala, backup independente, restore e reversão demonstrados |
| Adoção | Decisão explícita registrada, compatibilidade e migração verificadas |

ARM-01/02 passam a P1 de pesquisa condicionada pelo risco de crescimento, não por alegação de implementação entregue. ARM-05 P1 é planejamento operacional e ARM-04 P2 é pesquisa condicionada. ARM-03 permanece entregue no recorte de inventário; sua extensão integra ARM-02. Nenhum item substitui P0 de captura/segredos nem autoriza alteração de produção.

## Medição da série isolada — 08/12/2026

O inventário ganhou `--observations` para contagem por carreira e temporada e
`--player-state-repetition` para igualdade exata em `player_states`. A cópia
PERF-01 existente, aberta em modo somente leitura no Windows com SQLite 3.43.1,
tem uma carreira, uma temporada e 126 cortes. A transação de leitura observou
22.259.601.408 bytes lógicos e físicos no arquivo principal, páginas de 4.096 B,
zero páginas na freelist, WAL de 0 B e SHM de 32.768 B. A distribuição física
por objeto permanece documentada pelo `dbstat` anterior.

| Tabela | Observações | Cortes com linhas |
| --- | ---: | ---: |
| `player_states` | 2.691.279 | 126 |
| `player_dynamic_states` | 2.627.196 | 123 |
| `atlas_simulated_player_stats` | 2.141.882 | 123 |
| `roster_states` | 2.936.853 | 126 |
| `season_stat_states` | 940.644 | 123 |

A contagem levou 6,94 s. A igualdade exata levou 30,56 s e encontrou 197.800
estados distintos, comparando colunas escalares e bytes do payload dentro da
mesma carreira e identidade temporal. Lotes de 256 EA IDs mantêm em memória
as versões das identidades daquela faixa. A comparação contou 3.713.480.958
bytes de payload total e 272.887.123 bytes de payload de estados distintos.
A fração repetida de cerca de 92,65% é uma medida lógica desse recorte. O
cálculo físico precisa incluir as 2.691.279 observações temporais, referências,
índices, páginas, backups e custo de escrita. O inventário atualizado do
runtime e a contagem de estados únicos das demais tabelas seguem em aberto.

Reprodução com `python -B scripts/storage_inventory.py --database <cópia> --observations --player-state-repetition`.
A evidência local está em `artifacts/atlas-audit-2026-12-08/storage-inventory.json`.
O preflight do reset estimou 69.004.764.364 B exigidos, 25.967.763.456 B livres
e déficit de 43.037.000.908 B. O ensaio de escala segue bloqueado. A comparação
TEXT/zlib já registrada fornece a referência do codec. Falta comparar Zstandard,
page size, CPU/RAM de importação e tamanho físico sob as mesmas consultas.

## Referências internas

- [Inventário e protótipos](atlas-storage-optimization.md)
- [Performance, determinismo e comprovantes](atlas-read-performance.md)
- [Governança e restauração](plano-evolucao-2026-11-10/governanca-e-validacao.md)
- [Codec experimental](../atlas/json_storage_codec.py)
- [Backlog consolidado](backlog-consolidado.md)
