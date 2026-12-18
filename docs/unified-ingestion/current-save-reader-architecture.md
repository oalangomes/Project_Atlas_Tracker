# Arquitetura atual dos leitores de save

> Registro histórico do arquitetura examinada no discovery. O comportamento atual está na [arquitetura consolidada](architecture.md) e no [guia operacional](save-ingestion-operations.md).

**Fato comprovado por código.** O caminho automático é um enriquecimento da última partida do save. O mesmo scan coordena posse, passes, comparações opcionais, participação, feed, tática e taxas. PlayStyles tem uma aquisição independente, sob demanda. As auditorias recebem bytes de entradas explícitas. A Fase 2A também disponibiliza um [produtor de posse sob demanda](possession-extraction-pilot.md), com geração de artefato independente da prova de fixture. A matriz documenta as validações de cada bloco. [Watcher](../../atlas/watcher.py#L18) · [Orquestrador](../../atlas/fc26_save_possession.py#L166) · [Inventário](reader-inventory.md)

```mermaid
flowchart TD
    Native["Mudança no diretório Windows"] --> Watch["HotFolderWatcher"]
    Ready["Snapshot pronto e MatchStats / Hub"] --> Watch
    Watch --> Proof["Importa snapshot e reconcilia MatchStats"]
    Proof --> File["CmMgr, espera e stat antes/depois"]
    File --> Cache["Cache em memória por path e assinatura"]
    Cache --> MX["MXIF + MHAM, posse e passes"]
    MX --> Optional["MFLP, feed, tática e negociações opcionais"]
    MX --> Link["Vínculo por fixture e prova de participantes"]
    Optional --> Link
    Link --> Write["Transação no adaptador de banco"]
    File2["CmMgr selecionado sob demanda"] --> PS["Técnico e jogadores, hash integral"]
    PS --> Report["PlayStyles em memória no relatório"]
    Input["Bytes passados às auditorias"] --> Audit["Layout, paridade e xG"]
    CLI["Save passado à CLI de posse"] --> Shared["Mesma aquisição estável e gate de posse"]
    Shared --> Package["Manifesto, posse JSONL e READY"]
    MX -. "Funções de parsing reutilizadas" .-> Audit
```

## Aquisição e ordem de execução

1. `HotFolderWatcher` serializa scans. O worker opcional de snapshot trabalha antes da guarda do processo pai. Na guarda do scan, a ordem é snapshot, MatchStats e então save. Os gatilhos do save são scan explícito, snapshot novo, novo vínculo, mudança confirmada no diretório ou reconciliação manual via `match_changed`. A rotina periódica chama `scan_once(read_save=False)`. Em Windows, a inscrição observa nome, tamanho e última escrita. Na inicialização agenda a varredura de arquivos já presentes e, ao restabelecer a inscrição, procura alterações perdidas. Fora de Windows, os demais gatilhos continuam disponíveis. [Watcher](../../atlas/watcher.py#L34) · [Notificação Win32](../../atlas/save_directory_notifications.py) · [Pipeline](../incremental-ingestion.md)
2. O importador procura `CmMgr*` em `%LOCALAPPDATA%/EA SPORTS FC 26/settings`, ou na raiz injetada, ignora CSV e exige arquivo regular, tamanho positivo até 64 MiB e mtime com pelo menos um segundo de idade. O debounce usa relógio monotônico. A leitura tem limite e confere tamanho, mtime e inode antes/depois, incluindo o comprimento lido. A assinatura do cache acrescenta as opções de comparação. Arquivos removidos ou ignorados saem do cache na próxima varredura. Metadados iguais permitem reaproveitar inclusive um resultado de parsing ausente. Na Fase 2A o scan e a CLI compartilham a assinatura, o limite de leitura e a comparação posterior. O cache permanece no scan. [Aquisição compartilhada](../../atlas/save_file.py) · [Scan](../../atlas/fc26_save_possession.py#L176)
3. `read_saved_match` valida `FBCHUNKS`, fronteiras de MXIF/MHAM, contagens, data repetida, clubes e placar do primeiro registro de histórico. Decodifica inteiros little-endian, separa lados e calcula SHA-256 do bloco de fatos MXIF. `read_saved_possession_match` exige soma 100. `decode_save_possession` usa o mesmo gate e filtra contadores de passe por limites, coerência dos pares e somas com atletas quando exigidas. As opções habilitam comparações de passe e de finalização/defesa. Só após o gate de posse são invocados os leitores opcionais. O SHA-256 integral aparece em taxas quando há bloco de negociações válido e em caminhos de relatório/auditoria específicos. [MXIF e MHAM](../../atlas/fc26_save_match.py#L104) · [Composição e passes](../../atlas/fc26_save_possession.py#L89) · [Taxas](../../atlas/fc26_save_transfer_fees.py#L79)

## Vínculo e escrita

```mermaid
flowchart TD
    Scope["Data, mandante, visitante e clube gerenciado"] --> Unique{"Fixture única?"}
    Unique -- "Não" --> Pending["Sem vínculo nesta revisão"]
    Unique -- "Sim" --> Snap{"Snapshot concluído, placar e atletas comprovados?"}
    Snap -- "Sim" --> Anchor["Fixture e snapshot de observação"]
    Snap -- "Não" --> Hub{"Hub elegível + MatchStats completo vinculado?"}
    Hub -- "Não" --> Pending
    Hub -- "Sim" --> Both{"Participantes únicos e compatíveis nos dois lados?"}
    Both -- "Não" --> Pending
    Both -- "Sim" --> Anchor
    Anchor --> Tx["Resolve taxas e aplica conflitos por domínio"]
    Tx --> Commit["Confirma transação e memoriza revisão"]
    Pending -. "Nova prova ou novo scan elegível" .-> Scope
```

- A busca recusa múltiplas fixtures mesmo se apenas uma casar o placar. O ramo integral exige fixture concluída, placar e pelo menos 11 participantes do clube gerenciado, com minutos positivos e `joined_by_date`, contidos nos slots do save. O ramo Hub exige mesmo corte, carreira, captura e fixture em export completo elegível, sem supersessão nem placar integral contraditório. Por lado, exige IDs distintos com minutos positivos, contidos no save e mínimo de 11 para o gerenciado e sete para o adversário. A primeira prova integral válida em ordem cronológica precede a prova Hub. Esse vínculo é contextual. Na Fase 2B a rotina de prova foi extraída sem trocar suas regras. O scan e o importador de bancada chamam a mesma rotina. O save pode ter slots de suplentes que nunca entraram. [Vínculo compartilhado](../../atlas/possession_link.py#L28) · [Cenários Hub](../../tests/test_save_hub_capture.py)
- `_last_scan` compara observações decodificadas, mtimes pertinentes para feed/tática e uma revisão de ligação composta por campos selecionados de snapshots, recibos Hub e exports. O importador relê essa revisão dentro da transação antes de decidir e atualiza a memória após sair dela com sucesso. Essa revisão é uma otimização por projeção. Sua cobertura de mudanças em todas as linhas usadas pela prova não é garantida. Os testes exercitam chegada tardia de recibo e alterações de prova específicas. [Revisão e transação](../../atlas/fc26_save_possession.py#L204) · [Revisões provocadas em teste](../../tests/test_save_hub_capture.py#L41)
- A granularidade da escrita é o scan. Posse usa unicidade de fixture. Divergência entre fontes da mesma fixture suprime a gravação de posse daquele grupo. A taxa é avaliada na etapa anterior do loop. Passes e comparações precisam do MXIF da âncora e de concordância entre candidatos. O `json_patch` dá precedência às chaves antigas e o update exige aumento de comprimento. A participação compara evidências de fontes ancoradas e persiste só após checagem própria. Feed/tática têm desempate temporal e recusam gravar estado de carreira proveniente de partida posterior à data do snapshot da prova. [Escrita e conflitos](../../atlas/fc26_save_possession.py#L222) · [Políticas por leitor](reader-inventory.md)
- `OSError` durante leitura deixa o arquivo para um scan posterior. Um erro de banco sai da transação com rollback e sem atualizar `_last_scan`. O watcher registra exceção do save e mantém o loop ativo. Uma tentativa disparada por evento consome o deadline, então a nova leitura depende de outro gatilho elegível. A inscrição Win32 tem retry de 15 s em falha de inicialização e rearme quando detectada parada. A fila operacional de snapshot tem regras separadas e duráveis por pasta. O save conserva cache/revisão só em memória e evidências por linha ou log. [Tratamento de erros](../../atlas/watcher.py#L49) · [DB](../../atlas/db.py) · [Checkpoint de diretório](../incremental-ingestion.md)

## Caminhos paralelos de leitura

- PlayStyles seleciona o arquivo compatível mais recente por nome do técnico normalizado e clube. Cache de até 16 arquivos sob lock, com assinatura tamanho/mtime/ctime. Guarda SHA-256 integral, valida os bytes relidos para decodificar o candidato e confere metadados mesmo ao reutilizar máscaras. Empate, escrita em curso ou layout recusado tornam a fonte indisponível. O relatório cruza identidade do jogador quando há nascimento/nacionalidade para comparação. O resultado é observação viva com `snapshotId` e `careerDate` ausentes, mesmo em consulta histórica. Novo pedido é a oportunidade de retry. [Seleção e cache](../../atlas/save_playstyles_report.py#L46) · [Identidade](../../atlas/save_playstyles_report.py#L157) · [Casos](../../tests/test_save_playstyles_report.py)
- As ferramentas de auditoria usam entradas explícitas. Layout de gestão retorna inventário de limites e contagens sem vincular o binário ao corte. Paridade e xG confrontam a extração com evidência elegível de um corte, reportando lacunas. As CLIs escrevem diagnóstico apenas se solicitado. O retry é manual e a prova de validade permanece específica do leitor. A recuperação histórica `partial_save_recovery` é um status consumido do export, com status e limites próprios. A varredura automática de posse escreve suas tabelas complementares e eventos de taxa. [Gestão](../../scripts/inventory_management.py) · [Paridade](../../scripts/audit_save_fields.py) · [xG](../../scripts/reconcile_saved_xg.py) · [Export parcial](../../atlas/match_stats.py#L486)

| Entrada explícita | Leitura, falha e saída |
| --- | --- |
| Auditoria de PlayStyles | Lê até 64 MiB mais um byte, compara tamanho e mtime, recusa layout ambíguo ou inválido. Em sucesso escreve JSON com hash integral e contagem de jogadores, sem corte associado. [CLI](../../scripts/audit_save_playstyles.py) |
| Inventário de gestão | Abre a origem SQLite em leitura e aceita save opcional. Lê com limite e compara metadados. Mostra layout de save desvinculado do corte, com fontes e saídas protegidas contra sobreposição. [CLI](../../scripts/inventory_management.py) |
| Paridade por campo | Abre SQLite diretamente em leitura com `query_only`, limita e confere metadados do arquivo e preserva escopo. A auditoria usa savepoint e reporta ausências/divergências. A compatibilidade das CLIs de diagnóstico com projeções temporárias do H requer verificação própria. [CLI](../../scripts/audit_save_fields.py) · [Auditoria](../../atlas/save_field_parity.py#L66) · [Projeções H](../../scripts/atlas_cycle6_hybrid.py#L18) |
| Reconciliação de xG | Abre SQLite em leitura, inicia uma transação de leitura e compara tamanho/mtime/inode em cada save. Publica observações e matriz de cobertura sem alterar a fórmula produtiva. [CLI](../../scripts/reconcile_saved_xg.py) · [Reconciliação](../../atlas/save_xg_reconciliation.py#L52) |
