# Importação canônica e Storage V2

> Registro histórico do desenho das Fases 2 a 5. O comportamento atual está na [arquitetura consolidada](architecture.md) e no [guia operacional](save-ingestion-operations.md).

**Recorte implementado na Fase 2B.** Um [importador de posse em cópias descartáveis](possession-import-lab.md) reusa a admissão do Storage V2 e a prova do leitor legado. O diário externo conserva a intenção e permite confirmar o efeito após encerramento do processo. A solução de escritor único usa triggers instalados só nas cópias da bancada. O desenho de adoção operacional abaixo permanece condicionado à homologação.

**Proposta.** As quatro fronteiras conceituais são suficientes como componentes. Duas interfaces precisam ficar explícitas: aquisição de bytes verificados antes do extrator e aplicação ao Storage após normalizar e reconciliar. A validação estrutural pertence ao contrato compartilhado. A verificação dos invariantes da evidência, como dois percentuais de posse que somam 100, antecede a publicação do pacote. As regras de vínculo e a autoridade para aplicar o pacote pertencem ao importador. Auditorias podem consumir pacotes sem serem escritoras.

```mermaid
flowchart LR
    Source["Save de uma geração do jogo"] --> Acquire["Infraestrutura compartilhada: fila, estabilidade, hash"]
    Acquire --> Adapter["Adapter do jogo: parsing e evidência"]
    Adapter --> Package["Manifesto e registros por domínio"]
    Package --> Validate["Validação de integridade, versão e cobertura"]
    Validate --> Normalize["Importador: normalização e vínculo"]
    Normalize --> Guard["Admissão do workspace e geração"]
    Guard --> Apply["Transação: reconferir prova, conflitos e aplicar"]
    Apply --> Storage["Storage V2 na geração vigente"]
    Apply --> Receipt["Decisão e recibo de aplicação"]
    Storage --> Read["Leitores lógicos e consumidores"]
```

```mermaid
sequenceDiagram
    participant Q as Fila e artefatos
    participant E as Adapter do jogo
    participant I as Importador canônico
    participant A as Autoridade Atlas
    participant S as Adaptador A ou H
    Q->>E: Bytes fixados e opções versionadas
    E-->>Q: Observações e limitações com locators
    Q->>I: Pacote validável e intenção de escopo
    I->>I: Validar e preparar dados sem vaga de escrita
    I->>A: Admitir geração do workspace
    A-->>I: Guarda ou recusa
    I->>S: Abrir uma transação sob guarda
    I->>S: Resolver prova vigente e aplicar regra de domínio
    S-->>I: Commit ou rollback
    I-->>Q: Registrar resultado recuperável
```

## Fronteira transacional

1. Antes da guarda, validar hashes e schemas, preparar forma tipada, limites e intenção de escopo. Hash e parsing extensos ocorrem fora da vaga. O contexto declarado na extração é evidência. A autorização deriva do vínculo local do workspace e do registro de autoridade.
2. Sob a guarda de `FencedDatabase`, conferir a geração admitida, carreira, clubes, unicidade da fixture, prova, corte e elegibilidade. Reaproveitar as regras do leitor atual e os serviços de identidade. Prova de Hub mantém o escopo de observação de partida. Em H, consultar pelas projeções lógicas da conexão. Usar `Database.transaction` e helpers que recebem a conexão existente. A unidade do piloto é posse de uma fixture e sua âncora, em commit único. Uma composição futura que exija atomicidade entre domínios define essa unidade antes de escrever. [Entrada do runtime](../../run.py#L260) · [Guarda](../../scripts/atlas_cycle9_authority.py#L179) · [A](../../atlas/db.py) · [H](../../scripts/atlas_cycle6_hybrid.py#L87)
3. Aplicar precedência de domínio e registrar decisão de inserção, igualdade, conflito ou pendência. Para posse preservar primeira âncora, match único e detecção de conflito entre candidatos concorrentes. O candidato unitário precisa da visão do lote de descoberta que afeta a mesma fixture. `ON CONFLICT DO NOTHING` sozinho perde a classificação e pode mascarar divergência. Reusar a identidade longitudinal para atletas e diferenciar corte de leitura, snapshot de observação e sequência reordenável. Um pacote antigo pode ser transportado para outra época apenas mediante revalidação autorizada. `hybrid_writes.epoch` conta transações confirmadas em H, enquanto a época de geração vem do registro. [Storage V2](../storage-v2.md) · [Vínculo e SQL](../../atlas/fc26_save_possession.py#L222) · [Identidade](../player-identity.md)

## Projeções e recibos no schema existente

| Estrutura atual | Papel no desenho |
| --- | --- |
| `careers`, `snapshots`, `fixtures`, `fixture_observations`, `player_match_performances` | Resolução de carreira, calendário, corte, sequência, posição e prova integral. Fingerprint e ID externo/hash de snapshot servem ao contrato daquela fonte |
| `hub_match_results`, `current_fixture_observations`, `match_stat_exports`, detalhe de equipe/atleta | Prova complementar do vínculo, captura, status e supersessão. Reusar as projeções e a [regra de identidade do Hub da PR #22](https://github.com/oalangomes/Project_Atlas_Tracker/blob/05534ea21df30aac4e95b6ce2084e378251d6a1e/docs/data-architecture/hub-overlay-identity-contract.md) |
| `fc26_save_possession` e filhas de passes/comparação/participação | Projeções canônicas e âncora existente de fixture/snapshot/MXIF. Preservar os consumidores e usar colunas pelo significado que já têm |
| `fc26_save_career_feed`, `fc26_save_career_setup`, `transfer_market_events` | Projeções de domínios futuros com recortes e hashes próprios. Feed e tática preservam visibilidade e taxa preserva o evento de movimentação mais a prova da negociação |
| `import_files`, metadados de `snapshots`, `derived_generation_receipts`, `hybrid_writes` | Recibos de snapshot, derivados e contador H. Referenciar como prova quando pertinente. Cada um tem ciclo de vida próprio |

[Inventário físico](../data-architecture/database-inventory.md) · [Linhagem](../data-architecture/source-lineage.md) · [DDL](../../atlas/db.py)

**Implementado na bancada.** A intenção no diário externo precede a escrita e conserva o lote de pacotes, a geração, o domínio, o corte e a âncora esperada. Sob guarda, comparar a projeção e gravar a âncora pela transação atual. Só finalizar o diário depois do commit e leitura da prova. Entre commit e finalização, o diário distingue `verified_existing_effect` de `inserted`. Pode verificar que o efeito canônico esperado existe, enquanto a atribuição exclusiva daquela escrita à tentativa fica indeterminada. Em posse comparar fixture, snapshot, MXIF, dois valores e a elegibilidade da prova. Efeito incompleto, divergente ou geração substituída exige nova reconciliação. O recibo separado da transação SQLite tem janela de falha, coberta por retry e reconferência. As chaves do domínio limitam duplicidade física. Em H uma transação sem alteração de fatos pode avançar o contador interno. Na bancada, a confirmação do efeito existente ocorreu sob guarda, sem abrir nova transação nem avançar o contador H. [Transação H](../../scripts/atlas_cycle6_hybrid.py#L121)

**Decisão pendente para operação.** O schema atual de posse não vincula inequivocamente pacote e execução à linha canônica. A adoção depende de aprovar recibo externo reconciliável com essa limitação ou de autorizar posteriormente uma solução transacional com semântica própria. A arquitetura do piloto independe de DDL. Preservar estes campos do recibo: pacote e domínio, revisão do importador, hash e referência de fonte, workspace/carreira/epoch, fixture/snapshot/sequência, revisão de prova, ação, contagens, data e motivo. A associação ao pacote deve sobreviver a backup/restore e nunca inventar linhagem para uma linha legada.

## Seis ferramentas do Sports MCP

**Fato comprovado por código.** Preservar leitura lógica e escopo atual sem mudanças de API ou ferramenta. O piloto entrega no mesmo destino de posse utilizado pela leitura do Atlas. `match_stats` do MCP expõe o resultado e um conjunto estrito de métricas de equipe do export elegível. A tabela de posse não passa a aparecer ali automaticamente. [Leitor do MCP](../../scripts/atlas_sports_mcp.py#L115) · [Consumidores](../data-architecture/consumer-dependencies.md#sports-mcp-e-opencode)

| Ferramenta | Compatibilidade a demonstrar |
| --- | --- |
| `career_context` | Mesmo workspace, carreira, temporada e corte visíveis, com revisão correspondente |
| `recent_form` | Mesmas fixtures/placares elegíveis e proveniência de resultado |
| `match_stats` | Export elegível continua governado por corte, completude, captura e supersessão. A recuperação parcial existente conserva origem e estado parcial |
| `data_coverage` | Enriquecimento por save conserva distinção entre cobertura parcial e export completo |
| `player_progress` | Continua lendo observação de atributos por encarnação e corte |
| `verify_evidence` | Verifica escopo e hash da projeção retornada. Rastrear evidência até o pacote depende do recibo e da associação ao fato, sem alterar o cálculo existente nesta fase |

Agentes podem usar natureza, unidade, cobertura, revisão e referências das projeções já suportadas. Qualquer exposição futura de novos domínios ou da linhagem do pacote exige uma decisão de contrato e revisão dos consumidores. [Contrato de qualidade](../data-architecture/data-quality-contracts.md) · [Testes das ferramentas](../../tests/test_atlas_sports_mcp.py)

## Persistência integrada na bancada H

A coorte reusa `resolve_possession_link` e a mesma função de mutação que o scan legado. Os parsers e o Storage V2 se comunicam por evidências versionadas. Nenhuma parte do importador de coorte usa dados binários para resolver a taxa. Ele compara trincas de negociação normalizadas com os movimentos que já eram elegíveis pelas regras de mercado. A tabela canônica continua acessada pela conexão lógica do Storage V2, inclusive a visão de `player_states`.

O identificador de importação sela workspace, época, carreira, corte, revisão do importador e IDs dos pacotes ordenados. A admissão serializa a decisão, escrita e publicação do recibo. O caminho em disco contém intenção e recibo. Um testemunho privado da bancada, na mesma transação dos dados, determina se o commit terminou. Antes do commit, rollback deixa somente a intenção e permite nova tentativa no mesmo corte. Depois do commit, um retry reconstitui o recibo sem nova mutação. O recibo identifica pacotes, hashes, extrações, vínculo e fixtures modificadas. A associação de uma fixture ao lote não atribui a mutação a um pacote específico quando vários pacotes contribuíram.

A troca de escritor instala ou retira as guardas em uma única transação sob admissão e confirma a definição completa. O dono é a presença verificável do conjunto de triggers. Escritores ordinários da coorte em outras conexões ficam bloqueados quando a bancada possui o recurso. Esse teste cobre os caminhos cooperantes; ferramentas com acesso irrestrito ao schema SQLite continuam fora do modelo. A testemunha e as guardas foram instaladas apenas nas cópias da bancada. [Importador](../../scripts/atlas_save_cohort_lab.py) · [Plano de transição](operational-cutover-plan.md)

## Controlador e versão da prova

A validação do contrato normalizado FC26 é separada do produtor binário. O motor de transação recebe uma decisão de domínio do adapter e a admissão da geração H. O teste sintético usa o mesmo motor para gravar sua própria projeção, com origem, versão e campos indisponíveis explicitados.

O controlador registra a seleção pendente antes da importação. A identidade combina os pacotes, a época, o corte e a revisão da prova de vínculo. Um retry reaplica a seleção congelada ou reconstitui seu recibo a partir da testemunha. A chegada de Hub ou MatchStats no mesmo corte muda a revisão e permite reconciliar as mesmas evidências. Se a prova ou o corte mudar antes de um commit, a seleção anterior fica registrada como superada. Uma seleção confirmada continua recuperável na revisão em que foi admitida.

A ordem entre arquivos com o mesmo MXIF usa o SHA-256 do save para fixar a origem de uma taxa corroborada. O critério vale para inserções novas. As observações históricas continuam a seguir a preservação por identidade que o leitor já usava.

[Controlador FC26](../../atlas/fc26_save_cohort_reader.py) · [Autoridade das tabelas FC26](../../atlas/fc26_save_writer.py) · [Diário e testemunha](../../atlas/save_cohort_import.py)
