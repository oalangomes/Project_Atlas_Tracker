# Atlas Intelligence · Player Analyst

O marco adiciona uma rota experimental para avaliar um jogador em um corte explícito. O Atlas inicia o OpenCode CLI em uma sessão privada. O agente consulta o Sports MCP por stdio, recebe dados do jogador e devolve uma avaliação estruturada. A Comissão continua disponível em `POST /api/careers/{career_id}/commission/report`, com `mode: "player"`.

## Descoberta

- A `master` local e a remota estavam em `42e999c170041e98518730b1be54f6cc47c05f6d`. O PR #25 foi fechado por merge nesse commit. A auditoria preservou as seis ferramentas do catálogo padrão do Sports MCP. [Pull request #25](https://github.com/oalangomes/Project_Atlas_Tracker/pull/25)
- A Comissão prepara seus próprios fatos, chama o provedor e valida as afirmações antes de devolver ou armazenar o relatório. O Player Analyst usa uma rota paralela para manter comparáveis as duas abordagens. O leitor anterior `player_progress` expõe overall e potencial. A ferramenta `player_dossier` acrescenta atributos registrados e MatchStats individuais sob a mesma regra temporal. Só fica disponível no catálogo vinculado a um jogador e corte. [Comissão](comissao-tecnica-atlas.md) · [Sports MCP](sports-mcp/README.md)
- O OpenCode nativo Windows `v2.4.6` confirmou `run --standalone --agent --model --format json`. A saída é NDJSON com eventos `tool_use`, `text` e `step_finish`. O binário foi obtido da release e conferido pelo SHA-256 do ZIP `a7419f73dc9c4ec0f12ab13573d13d425346a9ea04dcb6abadda99d9eaf2bfad`. [Release OpenCode 2.4.6](https://github.com/anomalyco/opencode/releases/tag/v2.4.6) · [Comandos da versão](https://github.com/anomalyco/opencode/blob/v2.4.6/services/site/src/docs/content/cli/commands.mdx)
- O MCP HTTP local anunciou ai-memory `3.4.7`. A bancada usou uma instância stdio separada `3.7.4`, com `serve --transport stdio --no-watcher` e escopo explícito. `memory_read_page` retornou o corpo, caminho e sinal de truncamento. `memory_write_page` com `create_only` retornou o checkpoint. O ZIP Windows foi conferido pelo SHA-256 `d8d4ea768919512d695b78f98a209ce27c59ae76e29fbd11f30004fd76420b69`. [Release ai-memory 3.7.4](https://github.com/akitaonrails/ai-memory/releases/tag/v3.7.4)

## Fluxo e limites

```mermaid
sequenceDiagram
    participant A as API do Atlas
    participant M as ai-memory privado
    participant O as OpenCode CLI
    participant S as Sports MCP
    participant D as SQLite do Atlas
    A->>M: Ler páginas de hipóteses elegíveis
    A->>D: Revalidar identidade, corte e referências da memória
    A->>O: Escopo, parâmetros e hipóteses recuperadas
    O->>S: player_dossier do jogador no corte
    S->>D: Consultas somente leitura
    S-->>O: Dossiê factual com referências e limitações
    O-->>A: Eventos da ferramenta e avaliação JSON
    A->>S: Reabrir e conferir o dossiê retornado
    opt Registro solicitado e hipótese elegível
        A->>M: Criar página da hipótese com referências
    end
    A-->>A: Validar contrato e gerar Markdown quando solicitado
```

- Um processo por chamada e uma execução simultânea por processo Atlas. A segunda recebe `busy`. A inferência tem 180 s de prazo, teto de stdout/stderr de 1 MiB por fluxo e ferramentas de leitura limitadas ao jogador, carreira e snapshot. O adaptador encerra a árvore de processos e descarta o diretório temporário. Usa Job Object no Windows e grupo de processos no POSIX.
- OpenCode recebe diretórios de sessão e configuração isolados, ambiente mínimo e permissões que liberam a consulta ao dossiê. O único modelo selecionado é o `qwen3.5:9b` instalado no Ollama local `127.0.0.1:11434`. A configuração recusa modelo remoto. O subprocesso usa o Sports MCP com SQLite read-only, autorizador de leitura e prazo de consulta. O isolamento de ferramentas depende da versão/configuração do OpenCode e da confiança nos binários instalados pelo operador.
- O Atlas valida o dossiê entregue ao modelo contra nova leitura e compara valor, escopo, origem, referência e revisão. A resposta mantém os fatos estruturados em `evidence` e a avaliação em `result.insights`. O modelo escolhe uma operação, uma métrica e os IDs de evidência. O Atlas valida a combinação e redige a frase usando os valores observados. Propostas rejeitadas aparecem somente como códigos em `warnings`.
- A memória contém propostas de acompanhamento com identidade temporal e referências. O Atlas busca até seis cortes recentes elegíveis, refaz a validação no corte de origem e encaminha até três hipóteses renderizadas. As páginas com texto livre do piloto anterior ficam fora da recuperação. O registro é opt-in por requisição e cria no máximo uma hipótese por jogador e corte. A instância dedicada usa páginas privadas, sem watcher, embeddings ou Dreaming. Os hooks e a captura de sessões ficam fora da integração. Falhas de memória geram aviso e permitem análise factual.
- As avaliações são retornadas ao solicitante. Campos de execução incluem ID, sessão CLI, duração, retorno do processo, contagem de bytes de stderr, tokens e custo reportado. O logger `atlas.player_analyst` em nível INFO registra metadados resumidos. As páginas do ai-memory persistem somente hipóteses solicitadas, com referências e corte.

## Instalação e chamada

1. Use Python do Atlas e instale a dependência opcional com `python -m pip install -r requirements-intelligence.txt`.
2. Disponibilize o OpenCode CLI **2.4.6** em caminho absoluto e confirme o modelo local `qwen3.5:9b` no Ollama. Para testar a memória, disponibilize **ai-memory 3.7.4**, Git no PATH e crie um diretório vazio dedicado. O ai-memory usa Git para versionar páginas nesse diretório. Use um diretório de memória distinto por instalação/base e identifique-o com um namespace de workspace estável. O adaptador inicializa os arquivos do ai-memory via stdio ao primeiro uso.
3. No ambiente do processo Atlas, defina `ATLAS_INTELLIGENCE_OPENCODE` e `ATLAS_INTELLIGENCE_WORKSPACE`. Use o ID do workspace em execução, disponível em `GET /api/status`. São opcionais `ATLAS_INTELLIGENCE_MEMORY_BINARY` e `ATLAS_INTELLIGENCE_MEMORY_STORE`, usados em conjunto. No Windows, aponte para os executáveis `.exe`. O endpoint exige conexão loopback e `Content-Type: application/json`. A ausência dos dois parâmetros obrigatórios desabilita a rota. Execute o Atlas pelo launcher habitual com as variáveis no ambiente.
4. Envie o pedido a `POST /api/careers/1/commission/player-analyst`, substituindo os IDs pelos da carreira, temporada, snapshot e jogador na base carregada.

```json
{
  "agent_id": "player-analyst",
  "task_id": "evaluate-player",
  "entity_id": 7,
  "context": {"workspace": "atlas-lab", "career_id": 1, "season_index": 1, "snapshot_id": 2},
  "output_format": "json",
  "output_schema": "player-analyst/v1",
  "parameters": {"focus": "development", "remember": false}
}
```

O [schema v1](../schemas/player-analyst-v1.json) define a solicitação e o envelope HTTP, incluindo o formato público de `result.insights`. `focus` aceita `balanced`, `development` ou `performance`. Com `output_format: "markdown"`, o envelope JSON acrescenta `markdown`, renderizado a partir do mesmo resultado. Os status de análise são `ok`, `insufficient_data`, `not_found` e `error`. `not_found` indica ausência de perfil no snapshot selecionado. Quando nenhuma proposta é sustentada, um perfil existente recebe `insufficient_data` com a lista de conclusões vazia. Erros de execução trazem `error.code`. Falhas do JSON ou do envelope do modelo são `invalid_json` ou `schema_incompatible`. Um único bloco cercado de JSON é normalizado antes da validação.

Internamente, cada proposta tem `operation`, `metric` e `evidence_ids`. A operação `observe` exige um registro que contenha a métrica numérica. A operação `trend` exige dois pontos da mesma encarnação em ordem de corte, com a mesma métrica de evolução, overall ou potencial, disponível nos dois. A operação `follow_up` usa um registro observado para propor acompanhar a mesma métrica. Isso impede que a nota de jogo seja comparada ao overall ou que um registro de passes sustente precisão de passe ou papel tático. Zero observado continua válido. O validador mantém as propostas válidas quando rejeita outras do mesmo lote.

Para comparar no mesmo corte, faça a chamada existente à Comissão com `snapshot_id`, `mode: "player"` e `player_ea_id` equivalentes. Essa rota mantém sua própria política de provedor e cache. O ensaio abaixo força o mesmo modelo local nos dois caminhos somente na bancada.

## Homologação

```powershell
.venv/Scripts/python.exe -m unittest tests.test_player_analyst tests.test_atlas_sports_mcp tests.test_commission_provider_provenance tests.test_commission_cache_coherence
.venv/Scripts/python.exe -m tests.qualify_player_analyst `
  --opencode .tools/windows/opencode-2.4.6/opencode.exe `
  --ai-memory .tools/windows/ai-memory-3.7.4/ai-memory.exe `
  --output artifacts/player-analyst-qualificacao.json
```

O executor de homologação cria três snapshots sintéticos da carreira de teste e um export individual MatchStats. Gera a hipótese no corte anterior, compara os dois caminhos via HTTP no corte seguinte e captura tempo, tokens observados e evidências. Compara os registros e o hash do SQLite antes e depois das chamadas agênticas. A chamada de referência à Comissão pode gravar seu cache apenas na base descartável da bancada. O JSON de evidências é gravado no caminho indicado.

### Resultado original observado em 18/12/2026

Windows nativo, OpenCode 2.4.6, ai-memory 3.7.4 e Ollama local com `qwen3.5:9b`. O teste usou o jogador 7 da carreira 1, temporada 1. No corte 2, o Atlas recebeu JSON válido e registrou uma hipótese em 31,203 s. No corte 4, recuperou essa hipótese com as duas referências verificadas e devolveu JSON e Markdown na mesma resposta. A igualdade dos registros e do SHA-256 confirmou que as duas consultas agênticas preservaram a base descartável.

| Caminho no corte 4 | Tempo observado | Consumo informado | Resultado |
|---|---:|---|---|
| Comissão nativa · `report` | 8,344 s | Ollama · 2.556 tokens de entrada, 510 de saída | Houve inferência. O validador rejeitou as afirmações e retornou o resumo determinístico com amostra sem minutagem. |
| Player Analyst · `player-analyst` | 95,250 s | OpenCode · 2.223 de entrada, 938 de saída, 1.237 leituras de cache | Quatro evidências com referências verificadas, três itens de avaliação e uma hipótese anterior recuperada. |

O OpenCode reportou custo 0. A Comissão usou o mesmo Ollama local, sem cobrança de API. Consumo elétrico e custo de operação ficaram fora da medição. Os contadores vêm de interfaces distintas. Os tempos são de execuções individuais, incluindo inicialização e encerramento do CLI no caminho agêntico. Parte do ensaio coincidiu com a suíte de backend na mesma máquina, o que limita a comparação de latência.

O dossiê recuperou três atributos, overall de 61 a 63 e um MatchStats com 81 minutos, nota 7,25 e uma assistência. A análise trouxe esses dados para a discussão, mas inferiu papel de armador a partir de uma partida e comparou nota de jogo com overall, escalas diferentes. Também citou apenas o perfil ao sustentar uma afirmação de jogo. Essas interpretações não passaram na revisão da bancada. A hipótese do corte anterior foi recuperada e retomada no texto, sem evidência suficiente para concluir que a memória elevou a qualidade da avaliação.

O ensaio registrou as execuções `032542e9ac2b43969d2c464de5278ea7` e `97ce669b6bd746cdab358d114d619687`. O relatório JSON local na bancada local (`artifacts/atlas-intelligence-probe/qualification-3.json`) contém as respostas integrais usadas na comparação. Tentativas anteriores observaram omissão de chamada MCP e texto fora do formato. O adaptador rejeitou esses casos com erros tipados. Os 32 testes focados cobriram o fluxo, o catálogo padrão, o caminho nativo e a validação, incluindo timeout com encerramento real de um processo descendente.

A suíte de backend executou 993 testes, com 24 ignorados e uma falha na prontidão do servidor da bancada de autoridade de armazenamento. O mesmo teste falhou no mesmo ponto em uma cópia limpa de `42e999c`. Suíte de backend na bancada local (`artifacts/atlas-intelligence-probe/backend-suite.log`) · Reprodução na master na bancada local (`artifacts/atlas-intelligence-probe/baseline-authority.log`)

### Revalidação das conclusões esportivas

A regressão usou as três conclusões originais com as respectivas evidências do jogador 7, carreira 1, temporada 1, snapshot 4. O novo validador rejeitou todas porque chegaram como texto livre. Os 34 testes focados passaram. A cobertura inclui comparação entre escalas, métrica citada na fonte errada, campo ausente, referência desconhecida, memória com texto livre e preservação de uma proposta válida no mesmo lote de uma inválida.

Na primeira reexecução via HTTP, o ai-memory recuperou uma hipótese tipada do corte 2. O modelo respondeu sem consultar o Sports MCP no corte 4. O Atlas retornou `mcp_not_called` com avaliação vazia e preservou o hash e os registros da base descartável. Recibo da primeira tentativa na bancada local (`artifacts/atlas-intelligence-probe/qualification-grounding.json`)

A segunda reexecução via HTTP voltou com status `ok` para o mesmo jogador e snapshot. A consulta direta ao Sports MCP recuperou as quatro evidências do ensaio original. O Atlas validou uma proposta de acompanhamento, sustentada pelo overall 63 do perfil, e devolveu JSON e Markdown. A hipótese de acompanhar o overall 62, registrada no corte 2 dessa rodada, foi recuperada e revalidada. Os registros e o SHA-256 da base descartável foram iguais antes e depois das chamadas agênticas.

| Caminho no corte 4 | Tempo observado | Consumo informado | Resultado |
|---|---:|---|---|
| Player Analyst · `player-analyst` | 28,266 s | OpenCode · 2.209 tokens de entrada, 960 de saída, 1.458 leituras de cache | Uma proposta validada e uma hipótese de memória recuperada. Custo de API reportado 0. |
| Comissão nativa · `report` | 10,016 s | Ollama · 2.556 tokens de entrada, 625 de saída | Relatório disponível. |

Nesta rodada, a nota 7,25 ficou no dossiê da partida e o overall 63 sustentou somente o acompanhamento de overall. O teste de regressão também bloqueou a comparação quando ela foi apresentada como proposta tipada com referências válidas de perfil e partida. A melhora medida de tempo descreve apenas esta rodada. Recibo da revalidação na bancada local (`artifacts/atlas-intelligence-probe/qualification-grounding-2.json`)

## Cobertura e próximos passos

O dossiê usa o perfil do snapshot escolhido, até dois pontos de overall e potencial da mesma temporada e até quatro exportações individuais completas vinculadas. Recortes parciais ou vinculados pelo overlay vivo do Hub ficam fora da amostra v1. Dados ausentes permanecem ausentes. A continuidade usa as identidades temporais observadas, com a limitação de fichas indistinguíveis quando o jogo recicla um EA ID sem mudar seus identificadores observados.

A PoC tem entrada HTTP local. A comparação de qualidade exige amostra mais ampla, incluindo cortes com pouca cobertura, EA IDs reutilizados e adversários de níveis diferentes. A equivalência esportiva, o benefício longitudinal consistente e a adequação para exibir avaliações automaticamente exigem validação adicional.
