# Storage V2

O Storage V2 reduz a ocupação do histórico sem descartar observações. A representação H combina observações estáticas que referenciam versões deduplicadas e dois campos JSON de dinâmica codificados com ATJ/zlib. A decisão aproveita um único SQLite gravável, com leituras lógicas compatíveis e reversão materializada para SQLite A. [Estratégia e medições](atlas-long-term-storage-strategy.md) · [implementação](../scripts/atlas_cycle6_hybrid.py) · [codec](../atlas/json_storage_codec.py)

## Representação e autoridade

| Conceito | Contrato |
| --- | --- |
| A | SQLite canônico com estados estáticos por corte e JSON de dinâmica em texto. Perfis sem vínculo seguem a resolução legada. |
| H | SQLite com `cuts`, `observations` e `versions` para estados estáticos. As projeções temporárias `player_states` e `player_dynamic_states` são instaladas por conexão. A tabela estática canônica fica vazia e protegida contra escrita direta. Triggers exigem BLOB nos dois campos dinâmicos codificados. |
| Workspace | `storage-authority.json` fica no perfil e aponta para o diretório absoluto do registro. O ID do vínculo e `workspace_scope` devem coincidir. Arquivos de geração são locais, no volume do registro, com caminhos distintos e de uso único. |
| Época | `authority.sqlite3` escolhe a linha de maior época em `generations`. O primeiro A registrado abre a época 1. A publicação bem-sucedida alterna A/H e acrescenta uma época. O marcador interno `hybrid_writes.epoch` é um contador de transações do adaptador H. |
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

## Publicação, recuperação e reversão

`catch-up` e `sync-frozen-a` atualizam a candidata a partir de A, incluindo gravações fora da importação a cada corte. `Authority.switch` serializa a publicação, exige a geração esperada, confere mudança concorrente da origem e formato/path da candidata, executa a comparação lógica e confirma a nova época. A primeira vinculação do workspace é uma operação separada no sistema de arquivos. [Sincronização](../scripts/atlas_storage_v2_delta.py) · [comparador integral](../scripts/atlas_cycle8_reconciliation.py) · [sequência operacional](atlas-storage-v2-qualification.md#sincronização-e-publicação)

Use checkpoint independente para recuperação de um ponto existente. Para **reverter preservando gravações em H**, materialize um novo A a partir do H congelado, verifique paridade, copie para um novo destino no volume do registro e publique outra época. Recuperar backup e reverter formato são decisões diferentes. O [guia operacional](atlas-storage-v2-qualification.md#reversão-para-sqlite-a) registra as condições de parada, o tratamento da virada interrompida e as verificações antes de reabrir escritores.

## Decisões e trade-offs

| Decisão | Motivação e consequência |
| --- | --- |
| H gravável em SQLite e projeções por conexão | Retém contratos canônicos sem materializar uma segunda cópia estática. A consulta passa pelo adaptador, o codec e a resolução das versões. Scripts de manutenção que abrem A diretamente precisam de um A materializado ou de um adaptador explicitamente compatível. [Alternativas e decisão](atlas-long-term-storage-strategy.md#decisão-proposta) |
| Autoridade persistente com caminhos imutáveis por geração | Evita que dois escritores cooperantes gravem gerações diferentes como se ambas fossem vigentes. Requer coordenação operacional com ferramentas diretas e reabertura de processos. [Autoridade](../scripts/atlas_cycle9_authority.py) |
| Identidade persistida por prefixo e correção do sufixo | Evita repetir o histórico estático ao anexar cortes. Inserções antigas podem reprocessar o sufixo e invalidar derivados, com custo dependente do histórico. [Pipeline](incremental-ingestion.md) |
| Paridade lógica na virada e reversão | A e H diferem em bytes. A comparação usa esquema lógico, linhas e tipos, integridade e chaves estrangeiras. Selos físicos autenticam a cópia do checkpoint identificado. A reversão exige espaço para staging, journal, temporários e novo A. [Verificação](../scripts/atlas_cycle8_reconciliation.py) · [reservas](../scripts/atlas_storage_v2.py) |

## Limites e evidência

O preflight congelado no corte 166 registrou paridade de 99 tabelas canônicas e economia física de 55,46% na janela medida. A evidência posterior registra H na época 2 e o corte 168 importado com Hub e MatchStats. O aviso histórico de 78 índices de lucratividade fora da faixa permaneceu preservado. A primeira abertura do Perfil segue como observação de desempenho. Reset e clonagem de H exigem reconciliar para A. A reversão após gravações tem cobertura em bancada e procedimento definido. [Qualificação, operação registrada e verificações](evidence-index.md)

## Geração operacional para ingestão de saves

H é o destino operacional da ingestão. Os contratos de leitura lógica e a guarda de admissão da época continuam válidos. O retorno entre modos de ingestão conserva H e usa transferência de autoridade do conjunto de recursos. A reversão física e a publicação A→H são procedimentos históricos ou de recuperação condicionada; sua permanência como operação de produto será decidida no backlog de aposentadoria de A. [Arquitetura de importação](unified-ingestion/canonical-import-architecture.md) · [Backlog](backlog-consolidado.md#aposentadoria-do-layout-a)
