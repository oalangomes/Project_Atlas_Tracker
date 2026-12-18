# Fase 2B — Importador de posse em cópias descartáveis

O ensaio importa pacotes de posse da Fase 2A por entrada explícita e grava somente a âncora `fc26_save_possession`, em cópia A ou H construída para a bancada. O vínculo usa a mesma regra de fixture consumida pelo legado. O laboratório usa um registro de autoridade próprio, com admissão por workspace e geração, e cria os bancos a partir de sementes sintéticas em uma pasta temporária privada. O importador não tem entrada no launcher, watcher, API ou Sports MCP. [Laboratório](../../scripts/atlas_possession_lab.py) · [Regra compartilhada](../../atlas/possession_link.py) · [Testes](../../tests/test_atlas_possession_lab.py)

## Entrada, escopo e conflitos

O chamador fornece os pacotes verificados de uma única partida, incluindo todos os concorrentes conhecidos. Os pacotes desta fase têm contexto Atlas nulo. A carreira, a época e o workspace vêm da admissão à bancada. O plano reavalia os lados, o placar, a unicidade da fixture e a prova de participantes. Reconhece tanto a observação integral quanto o ramo de recibo Hub com MatchStats elegível. Pacotes sem prova ficam pendentes. Carreira incompatível é recusada. Posse discordante entre candidatos elegíveis retorna conflito antes de gravar.

Se os valores concordarem, a primeira âncora segue a ordenação do legado por hash MXIF. Se já houver uma âncora exatamente compatível com algum candidato elegível, ela é preservada. Divergência em relação a uma âncora existente é registrada como conflito. Uma tentativa é identificada por workspace, época, representação, carreira, domínio, revisão do importador e conjunto de pacotes. A prova no diário inclui snapshot, corte, origem do vínculo e um hash sobre os campos da resolução e os participantes efetivamente usados. Alterar essa prova após registrar a intenção exige nova reconciliação. A bancada não retargeta a intenção para outro corte.

## Recuperação e fronteira de escrita

```mermaid
sequenceDiagram
    participant C as Importador explícito
    participant R as Autoridade da cópia
    participant J as Diário da cópia
    participant D as SQLite A ou H descartável
    C->>R: Admite workspace e época
    C->>D: Revalida vínculo e âncora
    C->>J: Sincroniza a intenção e publica por rename
    C->>D: Reconfere prova na transação e insere uma âncora
    D-->>C: Commit
    Note over C,J: Encerramento do processo antes do recibo é testado
    C->>D: Reabre e verifica a prova e o efeito
    C->>J: Registra o resultado verificado
    C-->>R: Libera a admissão
```

- **Antes do commit.** A interrupção real do subprocesso causa rollback. Na tentativa seguinte, intenção e prova continuam válidas, a âncora está ausente e ocorre um único commit.
- **Após o commit, antes do recibo.** A intenção permanece e uma nova execução lê a âncora completa. Com a mesma prova e o mesmo efeito, grava `verified_existing_effect`, sem nova transação de dados ou avanço do contador H. Esse recibo prova o efeito presente. A atribuição causal daquele commit a uma tentativa específica permanece indeterminada.
- **Escritor único na bancada.** Três triggers instalados somente na cópia protegem insert, update e delete da âncora. A função autorizadora existe apenas na conexão que o importador usa sob a guarda da autoridade. Um processo com o escritor legado e uma conexão comum tentam gravar e são recusados. Dois processos com pacotes equivalentes, mas IDs distintos, disputam a vaga e produzem uma inserção e uma verificação de efeito existente. O ensaio verifica o estado final e o contador H. A regra demonstra exclusão para os caminhos exercitados. Uma conexão arbitrária com poder de alterar schema ou registrar funções fica fora desse controle. As guardas de produção e o schema entregue pelo runtime permanecem como estavam.
- **Durabilidade observada.** Diário e recibo são arquivos distintos, sincronizados e publicados por rename. O ensaio testa encerramento de processo no Windows. A [Fase 3](possession-journal-handoff.md) testa backup/restore pareado e transferência do escritor em cópia real. Queda de energia e transferência no runtime conservam aceites próprios.

## Reprodução

Na raiz do checkout, execute os testes com perfil e temporários isolados. O comando monta suas próprias cópias, bancos de controle, saves sintéticos e artefatos da Fase 2A.

```powershell
python -m unittest -v tests.test_atlas_possession_lab
```

A comparação física usa a linha completa de posse. A comparação de leitura usa `snapshot_save_possession` e verifica integridade referencial. O controle legado e as variantes A/H convergem para os mesmos valores e âncoras em provas integral e Hub, ordem de candidatos, posse discordante, placar incompatível, falta de prova e ambiguidade entre carreiras. O ensaio separado de admissão rejeita carreira ou época incompatível e recusa concluir um recibo quando a prova anteriormente registrada muda.

Esse aceite é de bancada e cobre somente posse. A adoção operacional exige homologar a transferência no runtime com os consumidores de passes, comparação e participação, além de política de retenção e recuperação coordenada do diário e do banco. [Migração](migration-strategy.md) · [Fronteira de armazenamento](canonical-import-architecture.md)
