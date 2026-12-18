# Storage V2

O Storage V2 reduz a ocupação do histórico sem descartar observações. A representação H combina observações estáticas que referenciam versões deduplicadas e dois campos JSON de dinâmica codificados com ATJ/zlib. A decisão aproveita um único SQLite gravável em H por workspace, com leituras lógicas compatíveis. A reversão materializada para A pertence ao histórico da migração. [Estratégia e medições](atlas-long-term-storage-strategy.md) · [implementação](../scripts/atlas_cycle6_hybrid.py) · [codec](../atlas/json_storage_codec.py)

## Representação e autoridade

| Conceito | Contrato |
| --- | --- |
| A | SQLite canônico com estados estáticos por corte e JSON de dinâmica em texto. Arquivo histórico. O launcher normal exige H para abrir um workspace existente. |
| H | SQLite com `cuts`, `observations` e `versions` para estados estáticos. As projeções temporárias `player_states` e `player_dynamic_states` são instaladas por conexão. A tabela estática canônica fica vazia e protegida contra escrita direta. Triggers exigem BLOB nos dois campos dinâmicos codificados. |
| Workspace | `storage-authority.json` fica no perfil e aponta para o diretório absoluto do registro. O ID do vínculo e `workspace_scope` devem coincidir. Arquivos de geração são locais, no volume do registro, com caminhos distintos e de uso único. |
| Época | `authority.sqlite3` escolhe a linha de maior época em `generations`. Um workspace criado em H já abre na época 1. A autoridade preserva as épocas históricas e as ferramentas de bancada ainda exercitam transições entre os formatos. O marcador interno `hybrid_writes.epoch` é um contador de transações do adaptador H. |
| Escritores e leitores | Com `Authority.writer`, escritores cooperantes adquirem a vaga do registro antes de abrir a transação de dados e são recusados se a geração anexada perdeu autoridade. Conexões sem admissão abrem em leitura. Um processo já anexado pode continuar lendo a geração anterior até reabrir. |

Fontes dos contratos: [registro e admissão](../scripts/atlas_cycle9_authority.py) · [implementação de A e leitor lógico](../atlas/db.py) · [implementação de H](../scripts/atlas_cycle6_hybrid.py) · [testes de autoridade](../tests/test_atlas_cycle9_authority.py).

## Do arquivo à API

| Marco | Como comprovar |
| --- | --- |
| Snapshot capturado | O pacote integral traz manifesto e marcador `READY` emitidos pelo Lua. Recibo Hub e diretório MatchStats são artefatos independentes. |
| Snapshot descoberto | O importador enumerou a pasta imediata de `ready` válida para a varredura da raiz configurada. A validação do manifesto e a admissão da identidade ainda determinam se haverá escrita. |
| Snapshot importado | O validador aceitou o pacote, associou a carreira e o SQLite tem o ID externo e o hash de conteúdo. A pasta pode ter sido movida a `imported` após o commit. |
| Corte persistido | A geração aberta contém o ID interno, a ordem da carreira, as observações e, em H, o checkpoint de identidade confirmado na mesma transação. ID e sequência são campos distintos. |
| Corte publicado | A geração que contém o corte é a indicada pelo registro. A importação normal na geração vigente torna o corte visível após commit sem nova época. `Authority.switch` publica uma geração e muda o arquivo autoritativo em transação própria. |
| Captura vinculada | O importador de MatchStats verifica a prova da fixture. Um vínculo apoiado no Hub pode ser promovido para `pipeline_capture_verified` quando chega o snapshot com a observação correspondente. |
| Dados consumidos | Consulte a rota no workspace e corte corretos e confira escopo, fonte e completude. `/api/status` permite distinguir época anexada e publicada. Sports MCP precisa abrir a origem e o limite de corte escolhidos. |

[Pipeline incremental](incremental-ingestion.md) · [contratos dos consumidores](architecture.md#contratos-de-integração) · [amostra operacional](evidence-index.md#operação-no-workspace)

## Publicação e recuperação

Workspaces novos são provisionados em H. A abertura normal exige uma geração H vinculada. Uma instalação com um banco nativo sem registro pode convertê-lo com `python -m scripts.atlas_layout_a_retirement --workspace <id> --offline`, com o Atlas encerrado. Para um workspace arquivado e fora da seleção ativa, omita `--offline`. A conversão usa uma única base candidata, aplica a atualização ordinária do esquema, compara os dados lógicos antes e depois da transformação H, verifica os cortes, a integridade e as chaves estrangeiras e vincula a geração apenas após o aceite. A seleção e o estado arquivado são preservados. Autoridades preexistentes em A usam o procedimento de publicação de Storage V2.

A clonagem explícita de um workspace H parte da geração admitida e publica um workspace independente em H. A cópia preserva as provas já gravadas no diário e nos pacotes. O próximo scan usa a identidade do novo workspace. Um lote de save pendente precisa chegar a um estado terminal antes da clonagem.

Para recuperação operacional do ARGILA, use H e o checkpoint único validado. Consulte o [guia de operação](unified-ingestion/save-ingestion-operations.md#checkpoint-único-e-testes-de-argila).

### Procedimentos históricos de migração e reversão

`catch-up` e `sync-frozen-a` atualizam a candidata a partir de A, incluindo gravações fora da importação a cada corte. `Authority.switch` serializa a publicação, exige a geração esperada, confere mudança concorrente da origem e formato/path da candidata, executa a comparação lógica e confirma a nova época. A primeira vinculação do workspace é uma operação separada no sistema de arquivos. [Sincronização](../scripts/atlas_storage_v2_delta.py) · [comparador integral](../scripts/atlas_cycle8_reconciliation.py) · [sequência operacional](atlas-storage-v2-qualification.md#sincronização-e-publicação)

A qualificação histórica materializou A a partir de H congelado em bancada, comparou a paridade e publicou outra época. O [registro de qualificação](atlas-storage-v2-qualification.md#reversão-para-sqlite-a) conserva esse procedimento e seus limites.

## Decisões e trade-offs

| Decisão | Motivação e consequência |
| --- | --- |
| H gravável em SQLite e projeções por conexão | Retém contratos canônicos sem materializar uma segunda cópia estática. A consulta passa pelo adaptador, o codec e a resolução das versões. Scripts de manutenção que abrem A diretamente precisam de um A materializado ou de um adaptador explicitamente compatível. [Alternativas e decisão](atlas-long-term-storage-strategy.md#decisão-proposta) |
| Autoridade persistente com caminhos imutáveis por geração | Evita que dois escritores cooperantes gravem gerações diferentes como se ambas fossem vigentes. Requer coordenação operacional com ferramentas diretas e reabertura de processos. [Autoridade](../scripts/atlas_cycle9_authority.py) |
| Identidade persistida por prefixo e correção do sufixo | Evita repetir o histórico estático ao anexar cortes. Inserções antigas podem reprocessar o sufixo e invalidar derivados, com custo dependente do histórico. [Pipeline](incremental-ingestion.md) |
| Paridade lógica na virada e reversão | A e H diferem em bytes. A comparação usa esquema lógico, linhas e tipos, integridade e chaves estrangeiras. Selos físicos autenticam a cópia do checkpoint identificado. A reversão exige espaço para staging, journal, temporários e novo A. [Verificação](../scripts/atlas_cycle8_reconciliation.py) · [reservas](../scripts/atlas_storage_v2.py) |

## Limites e evidência

O preflight congelado no corte 166 registrou paridade de 99 tabelas canônicas e economia física de 55,46% na janela medida. A evidência posterior registra H na época 2 e o corte 168 importado com Hub e MatchStats. O aviso histórico de 78 índices de lucratividade fora da faixa permaneceu preservado. A primeira abertura do Perfil segue como observação de desempenho. A clonagem normal usa H diretamente. A interface de importação deixa de oferecer o reset de carreira de A. A antiga rota responde HTTP 410. Os reparos de derivados exclusivos de A ficam restritos ao acervo de engenharia e seus ensaios históricos. A recuperação operacional usa o checkpoint H. A reversão para A após gravações tem evidência histórica em bancada. [Qualificação, operação registrada e verificações](evidence-index.md)

## Geração operacional para ingestão de saves

H é o destino operacional da ingestão. Os contratos de leitura lógica e a guarda de admissão da época continuam válidos. O escritor de pacotes usa exclusivamente H. A recuperação de software e de armazenamento preserva H. A publicação A→H permanece para entradas legadas e a reversão física fica no histórico de qualificação. [Arquitetura de importação](unified-ingestion/architecture.md) · [Backlog](backlog-consolidado.md#aposentadoria-do-layout-a)
