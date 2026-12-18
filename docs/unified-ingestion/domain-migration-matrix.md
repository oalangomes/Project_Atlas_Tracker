# Migração dos domínios para Storage V2 H

H é o destino operacional da Unified Save Ingestion. A [homologação histórica](integrated-qualification.md) comparou os dois escritores em H. A ingestão nesta candidata usa exclusivamente a coorte de pacotes. O pacote de posse v1 e as evidências A/H anteriores permanecem reproduzíveis. A unidade do novo importador é a seleção completa de saves para uma varredura, em uma carreira e um corte declarados. Separar cada extensão em uma transação mudaria a precedência e a resolução de conflitos do leitor legado. [Inventário de leitores](reader-inventory.md) · [Fase 3](possession-journal-handoff.md)

## Matriz de migração e dependências

| Grupo e domínio | Parser | Produtor | Regra de persistência e origem | Recursos | Dependências e autoridade | Estado |
| --- | --- | --- | --- | --- | --- | --- |
| 1. Posse | `read_saved_possession_match` | Posse v1 e coorte, registro `match` | A coorte aplica a materialização canônica sob guarda | `fc26_save_possession` | Fixture e snapshot ou recibo Hub/MatchStats. Escritor transferido junto com as extensões | Disponível em H pela coorte. Posse v1 homologada anteriormente |
| 1. Passes coletivos | `_passing` | `team_passing` | Upsert aditivo, preservando campos já ancorados | `fc26_save_passes` | FK da posse e mesmo hash MXIF | Disponível em H pela coorte |
| 1. Passes individuais | `_passing` | `player_passing` | Upsert aditivo por jogador, com validação de soma | `fc26_save_player_passes` | FK da posse, lado, IDs, contadores | Disponível em H pela coorte |
| 1. Comparação de passe, chute e defesa | `collect_comparable_*` | `comparison` | Upsert aditivo com as mesmas opções de comparação do legado. MatchStats continua elegível pela regra existente | `fc26_save_passing_comparison` | FK da posse, proveniência, flags e unidade por métrica | Disponível em H pela coorte |
| 1. Participação | `read_saved_participation` | `participation` | `persist_save_participation`, mesma prova de elenco e relógio interno | `fc26_save_participation` | FK da posse e snapshot histórico da âncora | Disponível em H pela coorte |
| 2. Feed | `read_saved_career_feed` | `career_feed` | `persist_save_career_feed`, precedência por data da partida e mtime | `fc26_save_career_feed` | Prova de carreira e data. Visibilidade no corte vinculado à importação. Atraso de pacote requer o corte original | Disponível em H pela coorte |
| 2. Tática e folha | `read_saved_career_setup` | `career_setup` | `persist_save_career_setup`, revisão 2 e upgrade de projeção legada equivalente | `fc26_save_career_setup` | Snapshot provado, fixture, clube gerenciado e precedência por mtime | Disponível em H pela coorte |
| 3. Negociações e taxas | `read_save_transfer_negotiations`, `_located_negotiations` | `negotiation` | `resolve_transfer_fees` cruza candidatos pré-extraídos ou bloco legado com os mesmos movimentos. `persist_transfer_fees` aplica a identidade vigente | Eventos `fc26_save_transfer_fee` / `transfer_fee_observation` | Fixture, carreira/época, entidade, clubes, sequência e movimento confirmado após aceite. Guarda limitada aos eventos do domínio | Disponível em H pela coorte. Qualificação canônica de novas taxas depende de um movimento elegível |
| Leitura viva de PlayStyles | `read_saved_playstyles`, `read_save_manager` | Fluxo atual de consulta | `SavePlayStylesReader` reconcilia em memória no relatório | Projeção viva de perfil/elenco | Identidade do técnico, clube e jogador. Sem recurso canônico gravado pelo Save Reader | Fora do lote de persistência. Adoção de pacotes depende de revisão própria de seleção e visibilidade |
| Diagnóstico de tabelas internas | `saved_management_layout`, catálogo DB interno | CLI existente | Inventário de descritores | Relatório | Tática e técnicos reutilizam parte do catálogo; cobertura juvenil permanece diagnóstica | Fora do lote de persistência |
| Auditorias de paridade e xG | `audit_saved_fields`, `saved_xg_observation`, `reconcile_saved_xg` | CLIs existentes | Relatórios sob demanda | Relatório | MXIF, snapshot e MatchStats. Inferências de equivalência de NPK-xG têm aceite próprio | Fora do lote de persistência |
| Notificações e aquisição | `SaveDirectoryNotifications`, `read_stable_save` | Watcher vigente e extração explícita | Disparo e leitura estável | Arquivo | Um watcher operacional. Reúso de janela, tamanho e assinatura do arquivo | Watcher compartilhado conecta o produtor somente em H admitido |

Os cinco recursos ligados à posse têm relações de cascata com fixtures ou snapshots. O fluxo de reset e restauração pode afetá-los indiretamente. As guardas de admissão também bloqueiam essas mutações enquanto o importador detém os recursos. A operação deve drenar a ingestão e exercer reset/restore sob procedimento próprio. O mercado compartilha `transfer_market_events` com outros caminhos. A guarda restringe a proveniência das taxas do save e protege mudanças de origem em ambos os lados de um UPDATE. [Schema](../../atlas/db.py) · [Reset](../../atlas/career_reset.py) · [Guardas](../../atlas/fc26_save_writer.py)

```mermaid
flowchart LR
    Adapter["Adapter FC26 e parsers binários"] --> Acquire["Aquisição estável e SHA-256"]
    Acquire --> Package["Manifesto JSON, registros JSONL e READY"]
    Package --> Engine["Validação e importação da coorte"]
    Observations["Fixtures, snapshots, Hub e MatchStats"] --> Engine
    StorageIdentity["Autoridade da época e admissão"] --> Engine
    Engine --> Anchor["Posse no snapshot provado"]
    Anchor --> Children["Passes, comparação e participação"]
    Anchor --> Career["Feed por corte e tática por snapshot"]
    Engine --> Market["Negociações mais movimentos elegíveis"]
    Anchor --> Commit["Transação lógica no Storage V2 H"]
    Children --> Commit
    Career --> Commit
    Market --> Commit
    Commit --> Receipt["Testemunho transacional e recibo"]
    Commit --> Consumers["Consumidores canônicos"]
```

## Ordem e conflitos

A reconciliação usa as chaves originais de jogo, o placar, a data, a posição dos clubes e a prova dos participantes. Transferências exigem candidato de fixture, independem da inserção da posse e são examinadas antes do conflito entre percentuais. Passes e participação exigem a âncora e o MXIF coincidente. Feed usa a prevalência cronológica, com recusa de empate divergente. Tática usa o snapshot provado e preserva upgrade no mesmo mtime apenas para a projeção legada equivalente.

A bancada usa a guarda de geração do Storage V2 e vincula o corte à tupla `(snapshot_id, import_sequence, content_hash)`. Sem nova escrita, o replay devolve o recibo transacional existente mesmo após avançar o corte. Novas tentativas com corte vencido são recusadas. Link provado em outra carreira deixa o pacote sem vínculo no escopo fornecido. O controlador congela a coorte antes da escrita. O estado pendente é retomado pelos IDs publicados, inclusive após a indisponibilidade do save original. Para uma coorte sem testemunho, mudança de corte ou da revisão da prova registra a seleção anterior como superada. O mesmo pacote pode receber nova decisão quando o Hub ou MatchStats completa a prova dentro do mesmo corte. [Plano de ativação](operational-cutover-plan.md)

## Aceite por grupo

| Grupo | Caso positivo | Limites e conflito | Prova de aceite |
| --- | --- | --- | --- |
| 1. Partida | Southampton preserva a âncora 161. O replay com remoção controlada cria posse, passes coletivos e individuais, comparação e participação no snapshot 162 | Coorte com percentuais conflitantes preserva a posse. O Hub pode completar a prova no mesmo corte. As extensões usam o hash da âncora | Clone H com evidência arquivada, fixtures com conflito e avanço de prova, comparação integral |
| 2. Carreira | Tática real e feed sintético percorrem o mesmo importador e a mesma seleção de estado prévia | Campos vazios e zeros mantêm a representação do parser. Feed e tática seguem precedência temporal, com recusa quando a prova do corte mudou antes do commit | Projeções de Elenco e Histórico, replay H no corte avançado e regressões do produtor legado |
| 3. Mercado | A coorte de Middlesbrough e Leicester confirma 16 taxas iguais, com a mesma origem depois do desempate determinístico | Aceite candidato exige movimento elegível. O dono do pacote impede alteração da origem reservada, e o escritor de outras origens continua admitido | Ingestão real e sintética em H, comparação de Mercado e regressão da guarda |

Os três grupos compartilham os gates de estabilidade da entrada, validação de schema e hash, commit transacional, interrupção e recuperação. Uma tentativa tem identidade de pacote, revisão do produtor, escopo e recibo. O replay confirmado é idempotente. A chegada de uma prova nova tem nova decisão auditável. [Regressões da coorte](../../tests/test_atlas_save_cohort_lab.py) · [Ensaios H](integrated-qualification.md)
