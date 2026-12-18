# Ciclo de vida proposto

> Registro histórico do ciclo proposto na Fase 1. O comportamento atual está na [arquitetura consolidada](architecture.md) e no [guia operacional](save-ingestion-operations.md).

**Recorte implementado.** A Fase 2A grava, valida e publica um pacote completo a partir de staging mediante rename. READY é o último arquivo escrito. O fluxo de fila, leases e aplicação representado abaixo é um desenho posterior. [Publicação v1](extraction-package-contract.md#publicação)

**Proposta.** A fila guarda o estado durável de cada trabalho e tentativa. `Extracting`, `Validating` e `Importing` são atividades sob lease com token de tentativa. `Extracted` é a existência de artefato publicado, representada em `Validating`. `Retry Pending` cobre falhas recuperáveis e espera por prova, com razões distintas. `Failed` é falha técnica esgotada. `Rejected` registra decisão determinística de incompatibilidade. `Quarantined` isola evidência íntegra com conflito a revisar ou artefato com integridade comprometida.

```mermaid
stateDiagram-v2
    [*] --> Discovered
    Discovered --> Extracting: fonte estável e lease
    Extracting --> Validating: publicação do pacote
    Validating --> Ready: integridade e schema aceitos
    Ready --> Importing: admissão do escopo
    Importing --> Imported: commit confirmado ou efeito reconfirmado
    Extracting --> RetryPending: lock ou interrupção
    Validating --> RetryPending: erro recuperável de I/O
    Importing --> RetryPending: lock, epoch ou prova pendente
    RetryPending --> Extracting: fonte disponível
    RetryPending --> Validating: pacote íntegro disponível
    RetryPending --> Ready: contexto elegível ou novo lease
    RetryPending --> Failed: orçamento técnico esgotado
    Validating --> Rejected: versão ou contrato incompatível
    Importing --> Rejected: escopo expressamente incompatível
    Validating --> Quarantined: falha de integridade
    Importing --> Quarantined: conflito sem precedência segura
```

| Etapa | Sucesso observável e recuperação |
| --- | --- |
| Descoberta e extração | Registrar candidato e reagendar arquivo em mudança. O adapter lê os bytes da aquisição fixada. Escrever em staging, fechar/sincronizar dados, validar manifesto e publicar o diretório no mesmo volume. Consumidor só aceita o diretório final. Crash antes da publicação deixa tentativa incompleta recuperável. Crash após publicação permite redescobrir o pacote por ID e validar com hashes |
| Validação e pronto | Verificar versão, caminhos, hashes, contagens e cobertura mínima do domínio. Um domínio opcional indisponível pode coexistir com posse válida segundo a regra declarada. Um pacote mutado volta a quarentena. Materialização validada serve de entrada imutável da tentativa |
| Admissão e commit | Revalidar autoridade, carreira, prova e conflito dentro da transação. Lease organiza o trabalho e o token evita publicação tardia do estado da fila. Idempotência de negócio e guarda do Storage defendem contra tentativas repetidas. A aplicação só termina após commit e verificação do recibo ou efeito persistido |
| Espera por prova | Dar retry quando houver alteração pertinente de snapshot, Hub ou MatchStats, ou reavaliação explícita. Guardar revisão e motivo. Essa espera segue política de retenção separada do número de retries técnicos |
| Falhas técnicas | Persistir fase, classe, tentativas, próxima data e último erro sanitizado. Lock, I/O e interrupção com lease vencido admitem backoff limitado. Falha técnica esgotada exige reabertura explícita com histórico preservado |
| Rejeição e quarentena | Conservar motivo e hashes. Uma revisão de contrato, nova configuração autorizada ou resolução de conflito cria tentativa rastreada. Artefato corrompido é substituído por nova extração verificada |

```mermaid
flowchart TD
    Failure["Falha ou lease vencido"] --> Commit{"A tentativa chegou à escrita?"}
    Commit -- "Sim" --> Probe["Reabrir escopo e verificar recibo ou efeito"]
    Probe --> Proven{"Commit ou aplicação idempotente comprovados?"}
    Proven -- "Sim" --> Finish["Imported com decisão registrada"]
    Proven -- "Prova pendente" --> Context["Aguardar mudança de prova ou autoridade"]
    Proven -- "Ausência confirmada" --> Retry["Retry com backoff e revalidação"]
    Proven -- "Conflito ou efeito indeterminado" --> Quarantine["Quarentena para reconciliação"]
    Commit -- "Não" --> Format{"Integridade e versão verificáveis?"}
    Format -- "Falha de integridade" --> Quarantine
    Format -- "Versão incompatível" --> Rejected["Rejected com diagnóstico"]
    Format -- "Falha transitória" --> Retry
    Retry --> Budget{"Ainda há tentativas técnicas?"}
    Budget -- "Sim" --> Acquire["Novo lease e retomar do último artefato válido"]
    Budget -- "Não" --> Failed["Failed com histórico"]
```

**Retenção e reprocessamento.** Fixar por ambiente orçamento de espaço, vida útil da fonte e do pacote, mínimo de diagnóstico para rejeições e política de quarentena. Reter pacotes e recibos referenciados durante homologação ou investigação. Expiração de fonte limita novas extrações. Novo importador pode consumir pacote antigo compatível mantendo vínculo com a decisão anterior. Novo adapter reextrai a partir da fonte e produz pacote novo. Mudanças de interpretação passam por comparação e política de revisão. A mudança de época exige nova admissão e conferência do efeito migrado. Nenhuma transição muda a autoridade. [Importação e recibos](canonical-import-architecture.md) · [Precedente do incremental](../incremental-ingestion.md)
