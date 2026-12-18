# Arquitetura da Unified Save Ingestion

A partir das Fases 7 e 8, a ingestão de saves do Atlas usa pacotes FC26 validados e um escritor admitido em H. A Fase 6 qualificou essa cadeia no ARGILA. Os importadores de snapshot e MatchStats ainda fornecem cortes e prova de fixture e mantêm seus próprios formatos e contratos. A fronteira de leitura viva de PlayStyles e os diagnósticos de binário têm escopo explícito na [matriz](domain-migration-matrix.md).

## Premissa de exportação dos dados do save

**Tudo o que o Save Reader extrair do save e disponibilizar ao Atlas deve ir para os exports do workspace.** Isso vale também para dados hoje lidos sob demanda, como PlayStyles. Cada observação entregue a um consumidor deve ter um artefato de exportação rastreável, com origem no save, versão do leitor, identificação do workspace e da carreira e vínculo ao corte ou à partida quando comprovado.

A ingestão em H e as projeções da interface devem usar os dados exportados. A publicação usa o contrato de pacotes com manifesto, payload e marcador `READY`. A premissa cobre os dados extraídos e disponibilizados. O save binário permanece como fonte.

Esta é uma premissa de evolução. Hoje os pacotes da ingestão unificada ficam em `save-ingestion/packages`, junto à autoridade de storage, e PlayStyles ainda tem leitura direta documentada. A publicação na raiz de exports e a migração dos leitores sob demanda ficam para a implementação, com testes de proveniência e reprocessamento. [Contrato de pacotes](extraction-package-contract.md) · [Matriz de domínios](domain-migration-matrix.md)

## Fluxo e responsabilidades

```mermaid
flowchart LR
    Save["Save binário FC26"] --> Adapter["Adapter FC26 e parsers"]
    Adapter --> Extraction["Infraestrutura de extração"]
    Acquisition["Detecção, cache e leitura estável"] --> Extraction
    Extraction --> Package["Manifesto JSON + payload JSONL + READY"]
    Package --> Engine["Motor de ingestão"]
    Snapshots["Snapshots, Hub e MatchStats"] --> Engine
    Engine --> Contracts["Contratos lógicos de persistência"]
    Contracts --> H["Storage V2 H"]
    H --> Consumers["Hub, MatchStats, Perfil, Comissão e Sports MCP"]
```

| Fronteira | Implementação e responsabilidade |
| --- | --- |
| Adapter FC26 | `fc26_save_match`, `fc26_save_observations` e parsers auxiliares conhecem layout, limites, IDs e unidades do FC26. `fc26_save_extraction` mapeia observações para registros e declara a cobertura. |
| Extração | `save_file` verifica assinatura, idade, tamanho e estabilidade. `fc26_save_cohort_reader` coordena seleção e cache, com opção e versão na chave. `extraction_package` escreve staging, manifesto, JSONL e READY, verificando tamanho, contagem, hashes e serialização. O produtor e seu validador podem funcionar sem SQLite. |
| Motor | O controlador congela uma seleção por carreira/corte. `fc26_save_package` valida o envelope e a semântica. `fc26_save_cohort_import` e `fc26_save_reconciliation` resolvem prova, conflitos, precedência e os efeitos. `save_cohort_import` protege escopo, guarda, intenção, transação e recibo. |
| Contratos lógicos | As oito projeções mantêm âncoras, IDs, unidades e cortes. `FencedHybrid` fornece a conexão lógica de H, com época e workspace do registro. `hybrid_writes.epoch` é contador de transações, enquanto a época da geração vem da autoridade. |
| Consumidores | As consultas usam fixtures, cortes e proveniência persistidos. Hub e MatchStats fornecem evidências com critérios próprios. O Sports MCP mantém seis operações e o mesmo escopo lógico. PlayStyles pode ler o save diretamente na consulta viva documentada. |

## Ciclo de vida

```mermaid
flowchart LR
    Detect["Detectar"] --> Settle["Estabilizar"]
    Settle --> Extract["Extrair"]
    Extract --> Validate["Validar manifesto e JSONL"]
    Validate --> Admit["Admitir workspace, época e corte"]
    Admit --> Reconcile["Reconciliar fixture e fonte"]
    Reconcile --> Persist["Persistir fatos e testemunha"]
    Persist --> Receipt["Emitir ou recompor recibo"]
    Receipt --> Confirm["Confirmar seleção"]
    Persist --> Available["Disponibilizar fatos no H após commit"]
```

O watcher consulta primeiro snapshots e MatchStats, para oferecer ao lote a prova vigente. Uma divergência de nomes ou hashes impede validação. Sem prova suficiente, o pacote pode ser confirmado sem alteração de fixture, e a revisão da prova dispara nova reconciliação quando ela muda. Uma âncora já gravada só recebe extensões elegíveis do mesmo MXIF. Os contratos e a revisão da seleção preservam a distinção entre escopo de pacote, corte do Atlas e prova de fixture.

O manifesto registra a origem e a versão interpretativa. O pacote identifica o artefato completo. O `import_id` identifica o escopo de consumo, com workspace, carreira, época, corte, revisão do importador, IDs dos pacotes e revisão de prova quando disponível. A intenção registra esse escopo antes da transação. O testemunho e o efeito do domínio são publicados no mesmo commit e o recibo confirma esse escopo. A projeção histórica pode conservar origem de save sem uma associação a pacote anterior ao cutover.

## Autoridade e recuperação

```mermaid
flowchart LR
    Binding["Binding do workspace"] --> Registry["Registro de autoridade"]
    Registry --> Gate["Guarda de admissão da geração H"]
    PackageWriter["Importador de pacotes"] --> Gate
    Gate --> Transaction["Transação com função de admissão"]
    Transaction --> Triggers["Triggers dos recursos da coorte"]
    Triggers --> H["H vigente"]
    Other["Outros escritores do Atlas"] --> Independent["Recursos independentes sob guarda"]
    Independent --> H
    Other --> Denied["Mutações nos recursos da coorte recusadas"]
```

```mermaid
flowchart TD
    Ready["Pacotes READY retidos"] --> Pending["Seleção pending"]
    Pending --> Intent["Intenção no diário"]
    Intent --> Tx["Transação de domínio e testemunha SQL"]
    Tx -->|Rollback ou parada antes do commit| Pending
    Tx -->|Commit| Witness["Testemunha em H"]
    Witness --> Receipt["Recibo no diário"]
    Receipt --> Confirmed["Seleção confirmed"]
    Witness -->|Reinício com recibo ausente| Receipt
    Pending -->|Prova ou corte deixou de valer antes do commit| Superseded["Seleção superseded registrada"]
    Superseded --> Ready
    Checkpoint["Checkpoint offline: H, autoridade, pacotes e diário"] --> Restore["Restaurar fronteira em cópia isolada"]
    Restore --> Pending
    Restore --> Witness
```

A transação existe só no SQLite. Se o recibo desaparecer após commit, a testemunha permite recompô-lo sem reescrever os fatos. Uma seleção recuperável pode sobreviver ao sumiço do save de entrada enquanto seu pacote permanece retido. Se arquivo e testemunha divergem, o motor recusa a confirmação. O checkpoint mantém H e o registro na mesma fronteira. [Operação e recuperação](save-ingestion-operations.md)

## Decisões e limites

O desenho inicial previa coordenação de extração desacoplada da vaga de escrita e possível seleção de diversos jogos. O controlador operacional FC26 congela, extrai e termina a seleção sob a guarda da autoridade, inclusive ao ser chamado pelo watcher, para manter a fronteira de replay. A extração explícita funciona de forma independente. O catálogo dinâmico de adapters, uma fila independente por produtor e a retenção automática de pacotes continuam possibilidades futuras. A versão atual usa arquivos locais e suas garantias de publicação; o checkpoint coordenado é a fronteira de recuperação para falha de armazenamento.

Antes havia duas formas de escrever os mesmos domínios no H. O fallback vinha da construção automática do leitor direto, e o procedimento de cutover podia remover as triggers. O entrypoint agora conecta apenas o produtor de pacotes em H admitido. O código mantém a admissão do Storage V2, a admissão transacional do pacote e as consultas às projeções existentes.

[Contrato executável](extraction-package-contract.md) · [Matriz dos domínios](domain-migration-matrix.md) · [Inventário](legacy-retirement-inventory.md) · [Guia para adapters](game-adapter-architecture.md) · [Decision record](architecture-decisions.md)
