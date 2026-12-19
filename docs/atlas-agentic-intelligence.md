# Atlas Agentic Intelligence

O [perfil metodológico do Player Analyst](player-analyst-methodology.md) reúne o procedimento de investigação v2, as skills nativas e a comparação experimental com o perfil anterior.

O [marco 1 do Player Analyst](atlas-intelligence-m1.md) registra a rota opt-in, os contratos e a homologação da integração por OpenCode CLI. Os ensaios e propostas anteriores continuam abaixo como histórico.

## Marco 2 · Qualificação do Player Analyst

O modo `parameters.depth: "assessment"` usa o mesmo agente, rota, CLI e schema v1. O modo `brief` mantém a solicitação curta. O agente escolhe e ordena propostas conforme `focus`, usando itens de uma consulta direta ao Sports MCP. O Atlas vincula operação, métrica e referências e redige as propostas aceitas. O relatório oferece resumo por ordem de relevância e seções preenchidas conforme a cobertura. Cada conclusão tipada identifica observação, cálculo, hipótese ou recomendação. A Comissão nativa permanece como referência.

### Discovery e reuso

- `master` local e remota estavam em `42e999c`, merge do PR #25. O diff local já continha o Marco 1 e sua correção. O modo detalhado acrescenta evidência ao `player_dossier` vinculado. O catálogo geral mantém as seis ferramentas. [PR #25](https://github.com/oalangomes/Project_Atlas_Tracker/pull/25) · [Capability Matrix](sports-mcp/capability-matrix.md)
- `qualification-3.json` e `run3-2.ndjson` mostram uma consulta ao dossiê de 3.343 bytes, uma hipótese recuperada e 27,097 s entre o primeiro e o último evento CLI, dentro de 95,250 s totais. A afirmação que comparou escalas veio do texto livre do agente após a consulta válida. O Marco 1 corrigido passou a exigir propostas tipadas. A regressão foi preservada. O histórico carece de medição separada de startup e teardown. [Homologação original e revalidação](atlas-intelligence-m1.md#homologação)
- No checkout Sheffield `f70f31d01ad7467c319b53656db83533bc6dc330`, `universe_intelligence.individual` separa qualidade, performance, cobertura e forma. `match_positions` exige vínculo inequívoco da atuação. `politica_amostra_esportiva.py` usa jogos e minutos por indicador. `universe_development.py` compara eixos em datas distintas com cobertura equivalente. `comissao_tecnica_core.py` distingue hierarquia estrutural e momento. Reaproveitamos essas distinções e denominadores. As regras numéricas e o sistema tático do Sheffield continuam próprios daquele projeto. [Sheffield Hub](https://github.com/oalangomes/ea-fc-sheffield-hub) · [Mapa de reuso](sports-mcp/consumer-integration.md#sheffield-hub-no-checkout-inspecionado)

### Metodologia e lacunas

| Dimensão | Evidência e limite |
| --- | --- |
| Identidade, equipe, idade, posição nominal e contrato | Perfil no snapshot. Idade deriva da data registrada. Data contratual não implica renovação. Mercado e salário aguardam projeção autorizada da fonte financeira. Prioridade posterior, Matrix H. |
| Atributos técnicos, físicos e mentais | Campos disponíveis do perfil. Evolução exige o mesmo atributo em dois cortes da encarnação. Overall e potencial usam pontos próprios. Forças e fragilidades relativas exigem pares comparáveis. Prioridade alta, Matrix C/I/J. |
| Utilização e desempenho | Até quatro MatchStats individuais completos. Minutos têm denominador de partidas observadas. Zero observado é válido. Nota descreve uma partida. Forma e comparação de janelas exigem amostras equivalentes. Prioridade alta, Matrix C/J/K. |
| Posição e função | Folha gravada descreve o snapshot. Posição efetiva exige vínculo da atuação e fonte confiável. Função, adequação tática e hierarquia habitual exigem contexto do elenco e partidas. Prioridade alta, Matrix D/E. |
| Movimentações | O histórico do dossiê é intratemporada. Uma trilha entre temporadas exige estados de clube, eventos de transferência e precisão de data. Prioridade posterior, Matrix C/G/J. |
| Hipóteses | O acompanhamento cita a métrica observada e conserva sua origem. No modo detalhado, após verificar a consulta do agente, o Atlas confere a mesma métrica em um corte posterior comparável. Igualdade ou mudança são pontuais. Cobertura incompatível mantém a hipótese inconclusiva. |

### Rubrica independente

| Eixo | Verificação |
| --- | --- |
| Correção factual, rastreabilidade, temporalidade e contrato | Determinística. Conferir dossiê, referências, escopo, identidade, operações, schema, Markdown e integridade da cópia. Resultado conforme ou divergente. |
| Método e dados ausentes | Determinística para escala, tipo, denominador e campo ausente. Revisão qualitativa para pertinência da comparação e impacto da ausência. |
| Profundidade, relevância e utilidade | Revisão humana. 0 insuficiente, 1 útil com ressalvas, 2 acionável com cobertura. Comparar com a Comissão no mesmo corte usando a seleção de evidências e a decisão apoiada. |
| Memória longitudinal | Conferir origem, referência e confronto. Revisão humana avalia se alterou a próxima observação de modo útil. |

A comparação da Comissão usa o mesmo provedor local, entidade e corte. O tamanho do texto não compõe a rubrica.

### Corpus e reprodução

Checkpoint independente ARGILA H, época 2, carreira 1, temporada 2. A cópia de bancada foi conferida pelo SHA-256 do checkpoint. O corte principal é 179, de 17/12/2026. O corte anterior 174 é o ponto da memória. A fonte do jogo permanece isolada da execução. Os arquivos JSON da bancada guardam solicitação, escopo, ferramentas, memória, evidência, JSON, Markdown e tempos por tentativa.

| Caso | Motivo de seleção no dossiê |
| --- | --- |
| Alex Robertson, 259677 | CAM na folha e perfil. Overall 73 no corte 174 e 74 no corte 179. Quatro partidas com 262 minutos cobertos no corte final. Repetição com o mesmo pedido. |
| Conor Hazard, 242289 | GK na folha e perfil. Quatro partidas com 368 minutos cobertos. O caso exige manter a nota observada separada do overall. |
| Flávio Brandao, 460020 | Aos 17, constava como SUB na folha. Quatro partidas com 76 minutos cobertos. A amostra restringe conclusões de uso e forma. |
| Hamza Abdelkarim, 86106 | Aos 18, constava como RES na folha. Perfil com overall 66 e potencial 87, além de 97 minutos na amostra. Potencial é um campo do jogo, sem inferência de rendimento futuro. |
| Péter Szappanos, 268099 | Duas partidas com 183 minutos cobertos. Clube registrado mudou de Passes Livres no primeiro ponto intratemporada para Plymouth Argyle no corte atual. |
| Luca Ashby-Hammond, 242382 | Perfil e atributos registrados, sem MatchStats individual elegível no dossiê. Controle real de falta de minutagem. |
| Jogador sintético 7, snapshot 4 | Mesmo controle do Marco 1. Rejeição de escala incompatível, valor ausente, texto livre e referência inválida permanece na suíte de regressão. |

```powershell
.venv/Scripts/python.exe -m tests.qualify_player_analyst_m2 `
  --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 `
  --opencode .tools/windows/opencode-2.4.6/opencode.exe `
  --ai-memory .tools/windows/ai-memory-3.7.4/ai-memory.exe `
  --output artifacts/atlas-intelligence-m2/corpus.json
```

O executor compara, na mesma base lógica e no mesmo corte, o caminho nativo para Robertson e Hazard em leitura com persistência desabilitada. O agente continua recebendo somente escopo, parâmetros e memória curta. A sonda de latência registra a verificação do binário, recuperação e escrita de memória, duração externa do CLI, span entre eventos, validação, quantidade de consultas e bytes de contexto. O span contém eventos de modelo e ferramenta e serve como indicador, sem isolar inferência ou processamento que antecede o primeiro evento. O limite nativo de três etapas foi adicionado após observar consultas repetidas ao mesmo dossiê nos ensaios longos. O modo breve usa só as instruções aplicáveis ao seu escopo. [Etapas no OpenCode 2.4.6](https://github.com/anomalyco/opencode/blob/v2.4.6/services/site/src/docs/content/agents.mdx)

### Evidências de regressão e reprodução de prontidão

A suíte focada exercitou a comparação proibida entre nota de jogo e overall, o bloqueio de narrativa sem evidência, referência e identidade incorretas, isolamento de corte e carreira, hipóteses obsoletas, falhas de MCP e ai-memory, timeout e encerramento de subprocesso. O caso de prontidão de autoridade operacional voltou a falhar aos 30 s em teste separado, no mesmo ponto já reproduzido em `42e999c` limpa. Ele fica fora do aceite de banca do agente. Teste focado na bancada local (`artifacts/atlas-intelligence-m2/focused.log`) · Reprodução de prontidão na bancada local (`artifacts/atlas-intelligence-m2/readiness.log`) · Baseline limpa na bancada local (`artifacts/atlas-intelligence-probe/baseline-authority.log`)

### Primeira rodada e comparação pareada

| Caso | Tempo observado | Parecer metodológico da bancada |
| --- | ---: | --- |
| Robertson | 22,703 s | Selecionou overall 74 para acompanhamento e aceleração 83. Uma proposta com métrica incompatível foi rejeitada. Útil como ponto de partida, com uso esportivo limitado. |
| Robertson, repetição | 22,485 s | Mesmo dossiê e uma hipótese diferente, sobre nota de jogo 8,5 na partida 573819. O Atlas rejeitou comparação e métrica incompatíveis. A seleção de prioridades variou. |
| Hazard | 180,610 s | A primeira execução encerrou com erro e sem avaliação. A trilha da bancada registrou duas chamadas ao dossiê antes do encerramento. |
| Brandao | 31,672 s | A segunda tentativa validou acompanhamento do overall 60. A primeira devolveu JSON inválido em 138,297 s. O nível de profundidade foi baixo diante da cobertura do perfil e da folha. |
| Abdelkarim | 81,766 s | Acompanhamento do overall 66 sustentado. A avaliação deixou oportunidades de desenvolvimento e utilização sem exploração suficiente. |
| Szappanos | 19,718 s | Recomendou nova observação da nota 6,1 numa partida identificada. O contexto de clube e a amostra curta continuam relevantes para revisão. |
| Ashby-Hammond | 27,344 s | Idade, clube e estabilidade do overall entre cortes. O relatório explicitou a ausência de MatchStats individual elegível e omitiu conclusão sobre desempenho. |

A Comissão teve inferência local real nos dois casos comparados. Para Robertson, respondeu em 27,110 s e o resumo factual informou 980 minutos em 15 atuações, nota média 7,85. Para Hazard, 27,610 s e resumo com 1.350 minutos em 15 atuações, nota média 6,47. A cobertura da Comissão é mais ampla para esses acumulados. O dossiê do Player Analyst expõe a amostra MatchStats com origem por partida. Avaliação pareada de recomendação, adequação posicional e uso para escalação segue para revisão humana.

Na rodada, os sucessos do agente consumiram 3.925 a 6.082 tokens de entrada e 784 a 1.104 de saída. A Comissão reportou 6.067/1.459 para Robertson e 5.741/1.525 para Hazard. Ambos usaram Ollama local com `qwen3.5:9b`. O agente reportou custo de API 0. O consumo elétrico não foi medido e os contadores têm interfaces distintas.

No primeiro Robertson, 309 ms foram de verificação do CLI, 493 ms de leitura da memória, 21.809 ms de CLI e 20 ms de validação. Houve uma chamada com 11.074 bytes de dossiê e 16.864 ms entre eventos. Em Abdelkarim, a janela CLI levou 81.128 ms, com 19.946 ms entre eventos. A diferença aponta para investigar a execução fora dos eventos visíveis, além do modelo. A latência variável e as propostas rejeitadas impedem generalizar a melhora registrada em alguns casos. Corpus real e comparação nativa na bancada local (`artifacts/atlas-intelligence-m2/corpus.json`)

### Reexecução com instruções mais específicas e limite de etapas

Hazard voltou com quatro conclusões válidas em 29,938 s. O agente escolheu duas notas de jogo, a minutagem dos quatro MatchStats e o acompanhamento do overall 72. O Atlas preservou essas métricas separadas. Houve uma única chamada ao dossiê e nenhuma proposta rejeitada. A Comissão cobriu mais partidas e sustentou um resumo de utilização mais amplo. O caso qualifica a separação de escalas e a apresentação da amostra.

Na primeira tentativa longitudinal com Robertson, o ai-memory recuperou a proposta de acompanhar overall 73, registrada no corte 174 a partir da referência verificada. A segunda chamada ao MCP falhou após uma consulta válida. O adaptador manteve a avaliação fechada com `mcp_error`. Reexecução no checkpoint isolado na bancada local (`artifacts/atlas-intelligence-m2/followup.json`)

O controle independente reaplicou a regra de confronto à hipótese efetivamente recuperada e ao perfil diretamente consultado no Sports MCP no corte 179. O overall registrado passou de 73 para 74 e a hipótese de estabilidade recebeu `revised_at_cut`. Esse controle é determinístico. A validade da memória e a mudança do valor ficam verificáveis mesmo quando uma chamada agêntica falha. Controle do confronto na bancada local (`artifacts/atlas-intelligence-m2/memory-review-control.json`)

Outros controles determinísticos confirmaram a aceleração 85 nos dois cortes de Brandao, a mudança de clube observado de Szappanos sem interpretar o tipo de movimentação e a rejeição de uma proposta de minutos para Ashby-Hammond sem referência à amostra. São provas do contrato e dos dados, independentes das escolhas do modelo. Controles metodológicos na bancada local (`artifacts/atlas-intelligence-m2/method-controls.json`)

O teto experimental de duas etapas produziu duas respostas fora do JSON. O modo JSON do provedor produziu duas respostas sem consulta ao MCP. As duas alternativas foram retiradas e o limite nativo de três etapas foi mantido. O confronto de memória agora tem saída própria, derivada dos dois pontos verificados. Ele pode ser registrado mesmo quando o Atlas rejeita o texto da avaliação, com referência separada para o corte atual. Ensaio de duas etapas na bancada local (`artifacts/atlas-intelligence-m2/longitudinal.json`) · Ensaio do modo JSON na bancada local (`artifacts/atlas-intelligence-m2/longitudinal-json.json`) · [Campos do OpenCode](https://github.com/anomalyco/opencode/blob/v2.4.6/services/site/src/docs/content/models.mdx) · [Modo JSON e ferramentas no Ollama](https://docs.ollama.com/api/openai-compatibility)

### Repetição do controle do Marco 1

O mesmo jogador sintético 7 retornou JSON válido e Markdown no snapshot 4 em 58,672 s, ante 95,250 s no ensaio original. O item aceito mostrou overall de 61 a 63. O Atlas rejeitou outra proposta por métrica incompatível. A Comissão trouxe resultado em 12,344 s. Foi uma comparação de tempos observados com condições diferentes. O seed no corte 2 terminou com JSON inválido, por isso a reexecução do snapshot 4 ocorreu com memória vazia. Parte da rodada coincidiu com o ensaio de memória.

No CLI, o primeiro evento chegou após 42,502 s, houve 15,190 s entre eventos e 88 ms até a saída. Esse recorte separa a espera anterior ao primeiro evento do encerramento. Ele não distingue inicialização interna do serviço, agendamento e espera no provedor. A validação no Atlas levou 5 ms e o dossiê de 3.343 bytes foi consultado uma vez. Registros e SHA-256 da base sintética ficaram iguais. O replay do resultado original rejeitou as três conclusões em texto livre e a tentativa tipada de cruzar nota e overall. Controle vivo na bancada local (`artifacts/atlas-intelligence-m2/m1-control.json`) · Replay das conclusões originais na bancada local (`artifacts/atlas-intelligence-m2/m1-regression.json`)

### Confronto longitudinal homologado

Na execução `d71e16173d4e4fbc93b7d02b1b3d9f2c`, o Atlas recuperou do ai-memory a hipótese de acompanhar o overall 73 de Robertson no corte 174. O agente consultou uma vez o Sports MCP no corte 179. O overall 74 do novo perfil revisou a hipótese de estabilidade no corte, com referência para cada observação. O JSON e o Markdown registraram o mesmo confronto. A avaliação aceitou evolução 71 → 74 entre os snapshots 128 e 179, 262 minutos em quatro partidas da amostra e uma recomendação de coletar mais finalizações. Duas propostas com métricas incompatíveis ficaram fora da avaliação.

A execução levou 27,125 s, com 616 ms de verificação do CLI, 336 ms de recuperação da memória, 26,044 s de CLI e 22 ms de validação. O primeiro evento chegou em 7,803 s. Foram 6.314 tokens de entrada, 986 de saída e 1.920 leituras de cache. A gravação inicial dessa rodada foi um controle de bancada com referência real verificada. A revisão do corte posterior ocorreu durante uma execução real do agente. Recibo longitudinal na bancada local (`artifacts/atlas-intelligence-m2/longitudinal-final.json`)

Seis perfis reais produziram avaliações fundamentadas. No perfil de Robertson, a repetição manteve as fontes e variou as conclusões selecionadas. Em outras tentativas, o Atlas recusou respostas com erro de MCP, formato inválido ou evidência incompatível. Os 38 testes focados passaram e o SHA-256 da cópia do checkpoint permaneceu igual. A capacidade técnica está demonstrada em bancada. A profundidade das avaliações e a utilidade das recomendações para decisões esportivas seguem para revisão humana. Caderno de revisão na bancada local (`artifacts/atlas-intelligence-m2/revisao-esportiva.md`)

> Os ensaios agênticos descritos aqui têm escopo experimental. O
> [contrato Sports MCP v1](#atlas-sports-mcp-v1--14122026) é a superfície
> implementada de consulta. A ordem das futuras integrações está no
> [roadmap](roadmap.md#próximas-frentes).

**Proposta experimental P2 · 08/12/2026.** Esta etapa define interfaces,
limites operacionais e um ensaio comparativo. O resultado esperado é uma decisão
fundamentada sobre a próxima implementação, preservando a Comissão e a operação offline.

## Viabilidade dos componentes

| Componente verificado | Uso candidato e dependências a provar |
| --- | --- |
| OpenCode 2.4.6, MIT | Executar uma sessão esportiva com modelo explícito e MCP local por stdio. ACP permite um cliente separado do servidor e MCP vinculado ao diretório da sessão. O SDK embutido seria uma opção para hospedeiro TypeScript; a passagem por um processo isolado evita adicionar esse runtime ao núcleo Python do Atlas. A distribuição oferece instalação Windows e Linux. A política de pareamento de 2.4.6 ajuda a restringir acesso remoto, mas o ensaio deve verificar rede, ferramentas internas, plugins e diretório efetivos no sistema. [Release](https://github.com/anomalyco/opencode/releases/tag/v2.4.6) · [licença](https://github.com/anomalyco/opencode/blob/v2.4.6/LICENSE) · [ACP](https://opencode.ai/docs/cli/acp/) · [SDK](https://opencode.ai/docs/sdk/) · [instalação](https://opencode.ai/docs/) |
| ai-memory 3.7.4, MIT | Avaliar recuperação e consolidação de um wiki local e continuidade por handoffs. A integração OpenCode seleciona o plugin TypeScript por versão principal. No V2, o checkpoint é por turno concluído porque o serviço pode sobreviver ao terminal. A documentação de Windows descreve binário nativo e WSL2, e ressalta a validação de hooks no host. A combinação 2.4.6/3.7.4 ainda requer ensaio. [Release](https://github.com/akitaonrails/ai-memory/releases/tag/v3.7.4) · [licença](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/LICENSE) · [integração e código de geração](https://github.com/akitaonrails/ai-memory/blob/main/docs/support-matrix.md) · [Windows](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/docs/windows.md) |

Começar com um processo experimental e um diretório dedicado de fixtures na
mesma plataforma do MCP. Na bancada Windows e na bancada WSL2, confirmar
início e encerramento de processo, descoberta do MCP, caminhos com espaços,
cancelamento, sessão independente e execução sem credenciais globais. Em WSL2
usar cópia consistente em armazenamento local da bancada. Evitar abrir o banco
ativo Windows por caminho compartilhado. Os custos novos de suporte são
processos e dados de sessão adicionais, dependências por plataforma, controle
de egress e validação das versões em conjunto.

Na revisão de código, o serviço ACP da variante Rust de OpenCode usa o
diretório de sessão ao anexar servidores MCP. A documentação ACP descreve
compartilhamento entre sessões com o mesmo diretório durante a vida do processo.
Por isso a POC usa processo e diretório próprios por execução. No ai-memory
fixado, o instalador escolhe a geração do plugin V2 e o teste upstream exercita
eventos de sessão, handoff e compaction. Esses achados são de código e contrato
upstream. [Serviço ACP](https://github.com/anomalyco/opencode/blob/v2.4.6/packages/cli-rs/crates/acp/src/service.rs) · [instalador do hook](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/crates/ai-memory-cli/src/commands/install_hooks.rs) · [fixture do plugin](https://github.com/akitaonrails/ai-memory/blob/v3.7.4/crates/ai-memory-cli/tests/fixtures/opencode2-plugin.mjs).

## Fluxo e fronteira da Comissão

O diagrama representa a proposta de integração agêntica. A Comissão nativa
já prepara e valida fatos, executa geração pelo provedor configurado e
reconfere a fonte ao publicar. As chamadas ao Sports MCP e à memória
mediada pertencem ao desenho planejado. [Comissão nativa](comissao-tecnica-atlas.md) · [roadmap](roadmap.md#próximas-frentes)

```mermaid
flowchart LR
    Q[Fila persistida do Atlas] --> P[Preparar fatos e revisão do corte]
    P --> R[Invocar runtime configurado]
    R --> V[Validar afirmações e revalidar evidências]
    V --> C[Publicar em transação com o resultado da fila]
    R --> M[MCP esportivo somente leitura]
    M --> S[Leitores, catálogo e fontes do Atlas]
    R -. consultas mediadas .-> A[Memória esportiva opcional]
```

Em `get_commission_report_for_database`, o ponto de extensão é a chamada de
modelo entre prompt/schema e validação. Preservar preparo, claims, retentativas,
retomada, rechecagem e publicação do Atlas. O runtime recebe briefing limitado,
escopo, revisão, orçamento e cancelamento. Entrega o relatório candidato,
identidade efetiva de runtime/provedor/modelo, sessão e consumo observado.
Inferência ocorre fora da transação. Antes de publicar no cache existente,
reabrir a evidência, comparar revisão e conferir o claim e o corte dentro da
guarda. Se houver deriva, repetir pela fila existente dentro do orçamento.
O runtime nativo segue como padrão. Introduzir uma interface nomeada somente
quando o segundo runtime precisar desse ponto de extensão. [Implementação da Comissão](../atlas/commission.py) · [fila](../atlas/automatic_match_reports.py).

## Contrato inicial do Atlas Sports MCP

Este registro preserva a proposta original de ferramentas, campos e limites.
O [contrato implementado da v1](#atlas-sports-mcp-v1--14122026) registra o
catálogo disponível e as consultas verificadas.

Entrada comum `career_id`, `season_index`, `snapshot_id`, cursor e limite.
O processo recebe a identidade autorizada do workspace e verifica a relação
carreira–temporada–snapshot. Cada chamada usa transação read-only. A revisão
do conjunto consultado compõe a chave do cursor. Se a revisão mudar entre
páginas, devolver `revision_changed` para o cliente reiniciar a leitura.

| Ferramentas propostas | Fontes que devem existir no Atlas |
| --- | --- |
| `career_context`, `data_coverage`, `verify_evidence` | Escopos, auditoria de cobertura e catálogo de indicadores |
| `match_stats`, `competition_context` | Observações, MatchStats verificado, fontes do Hub e leitores de competições |
| `player_history`, `player_progress`, `recent_form`, `compare_players` | Identidades temporais, participações, atributos, forma e comparação existentes |
| `scouting`, `financial_context` | Serviços esportivos e financeiros com dados realmente disponíveis no corte |

A resposta proposta tem `scope` (workspace, carreira, temporada, snapshot e
sequência), `source_revision`, `items`, `next_cursor` e `limitations`. Cada
item traz `temporal_identity`, `origin`, `evidence_kind`, `coverage`, `unit`,
`denominator`, `metric_id`, `metric_version` e `evidence_refs` resolvíveis no
Atlas. Estado indisponível, zero conhecido e amostra parcial têm semânticas
distintas. Referências contêm identificadores de artefato, corte e hash quando
existente. A revisão inclui identidade/hash do lote Hub efetivo, vínculo e
artefatos da partida quando relevantes, versões do produtor e assinatura das
entradas consumidas. Se um leitor não consegue comprovar a revisão necessária,
a ferramenta fica fora do ensaio. Usar teto proposto de 50 itens e 64 KiB por
resposta, paginação determinística e erro tipado para corte ou fonte ausente.

Usar leitores existentes com conexão SQLite `mode=ro` e `query_only`, catálogo
e fórmulas compartilhados. Testar a impossibilidade de gravar caches e derivados
com banco e diretório isolados. A rota de perfil chama `ensure_snapshot` e
precisa de leitura especializada antes de integrar. A inicialização `Database`
e o leitor de cache da Comissão, que resolve configuração de provedor, ficam
fora do MCP. O catálogo de ferramentas é fechado e limita os argumentos a IDs
esportivos. [Perfil](../atlas/server_query_entities.py) · [catálogo](indicator-catalog.md) · [cobertura](coverage-audit.md).

## Memória, escopo e temporalidade

Separar perfis, credenciais e dados operacionais da engenharia e do esporte.
No esporte, usar escopo por workspace e carreira, com testes negativos entre
projetos e não apenas uma instalação separada. O Atlas mantém as evidências e
os fatos. O registro de memória contém tipo, hipótese/recomendação, referências,
identidades, corte de observação, revisão, corte em que ficou disponível,
contradições, revisão/supersessão e status. Estados previstos incluem
hipótese aberta, corroborada ou contradita, fato com referência verificada,
recomendação, decisão observada, resultado posterior e conteúdo desatualizado.

Começar com cartões selecionados e sanitizados, via ferramenta mediada, sem
repassar snapshots ou respostas extensas. A recuperação só retorna cartão
conhecido e comprovado até o corte pedido, com filtros aplicados fora do modelo.
Texto recuperado é entrada não confiável. Conferir vínculos no Atlas antes de
publicar. Usar sucessão explícita ao revisar uma hipótese, preservando a versão
conhecida em cada corte. Novo resultado esportivo pode restringir uma hipótese
sem reescrever o que se sabia no passado.

O wiki, hooks, handoffs, compactação, consolidação e retenção têm valor
potencial, mas exigem medição de conteúdo e bytes de prompts, spool, wiki e
backups. O ensaio C começa com hooks automáticos, Dreaming e consolidação por
modelo desativados. Habilitar individualmente em teste sintético posterior para
verificar caminhos de transmissão e retenção. A configuração upstream de
escopo, filtros de captura e projetos restritos é defesa adicional ao isolamento
de processo, diretório, credencial e rede. [Captura e retenção](https://github.com/akitaonrails/ai-memory/blob/main/DATA_HANDLING.md) · [arquitetura e Dreaming](https://github.com/akitaonrails/ai-memory/blob/main/docs/ARCHITECTURE.md) · [isolamento e spool](https://github.com/akitaonrails/ai-memory/blob/main/SECURITY.md).

## Ensaio comparativo antes de integrar

A usa a Comissão atual. B usa OpenCode e Atlas Sports MCP. C acrescenta a
B acesso à memória mediada. Fixar versões, modelo, orçamento de tokens e tempo,
questões e cortes. Executar A/B/C com a mesma cópia e mesma disponibilidade de
fatos. Registrar configuração efetiva, sementes quando suportadas e ordem
alternada. Iniciar B e C com as mesmas instruções. Em C, os cartões são gerados
internamente nas sessões iniciais do próprio ensaio, sob os cortes então
disponíveis. B pode consultar a mesma evidência factual pelo MCP. Cada rodada abre
uma sessão nova para avaliar continuidade, com memória vazia no início do bloco C.

Preparar pelo menos 12 casos em pares de cortes e três repetições por cenário.
Incluir pós-jogo parcial/completo, avaliação tática com lacunas, adversário com
forma, desenvolvimento longitudinal, scouting, planejamento e finanças.
Usar métodos explícitos por domínio: verificar cobertura e amostra, formular
hipótese falsificável, comparar evidência concorrente, sugerir uma ação e
declarar como reavaliá-la. Incluir hipótese posteriormente contradita, EA ID
reutilizado, alteração Hub no mesmo corte e tentativa de acessar outro projeto
ou informação futura. Usar o [auditor esportivo](../scripts/audit_commission_reports.py)
e revisão cega para precisão, referências verificáveis, reconhecimento de
lacunas, profundidade, utilidade e revisão de hipóteses. Separar métricas de
publicação das notas humanas. Registrar p50/p95, tokens, custo de inferência e
operação, bytes por sessão e tarefas de manutenção.

Critérios propostos para aceitar a POC: zero vazamentos ou escritas pelo MCP,
zero afirmações críticas sem evidência, ao menos 95% de afirmações verificadas
e referências válidas, B com qualidade esportiva pelo menos equivalente a A.
C deve recuperar ou revisar corretamente pelo menos dois casos longitudinais
adicionais sem aumento de erro ou acesso privilegiado. Alertas de p95 acima
de 1,5× B ou de tokens acima de 1,25× B exigem decisão explícita sobre custo.
Fixar teto de disco e custo em moeda antes do ensaio. A implantação depende de
compatibilidade comprovada, reprodutibilidade e revisão da publicação.

## Ciclo 2 — bancada Sports MCP por stdio

O servidor experimental em `scripts.atlas_sports_mcp` oferece
`career_context`, `data_coverage`, `match_stats`, `player_progress` e
`verify_evidence`. A seleção exige workspace, carreira, temporada e corte.
O processo autoriza uma carreira e limita a leitura pelo corte configurado.
A paginação segue ordem estável, com cursor autenticado e vinculado à revisão
efetiva. Uma página entrega até 50 itens, limitada a 60 KiB de resultado MCP.
A revisão abrange o snapshot, os itens publicados e as fontes Hub vigentes.
Uma cópia anterior à view de acumulados declara essa lacuna. A cobertura de
MatchStats usa os jogos gerenciados completos do snapshot integral. Métricas
de recuperação MXIF apresentam cobertura parcial e xG de origem.

```text
python -B -m scripts.atlas_sports_mcp --database <copia.sqlite3> --workspace lab --career-id 1 --through-snapshot 127 --immutable
```

O caminho imutável é para cópia parada e com WAL vazio. O transporte comum
aberto em `mode=ro` lê na mesma transação com `query_only` e authorizer
SQLite. O protocolo suporta `initialize`, listagem, chamada e cancelamento de
um trabalho ativo. As consultas reutilizam evidência de partidas, export
e resolução de identidade do Atlas. `player_progress` lê overall e potencial
observados, preservando NULL e zero. Os status por item trazem unidade,
denominador quando aplicável, fonte, versão de métrica e referência verificável
no mesmo corte.

A rota HTTP de perfil convencional chama `ensure_snapshot`. O modo
`derived=stored` usa SQLite somente leitura e informa a disponibilidade dos
derivados. Leituras da Comissão podem
gravar cache de métricas, resolver credenciais ou preparar geração. A ficha
HTTP pode publicar formações. A POC usa os leitores esportivos puros em vez
dessas três superfícies, e o teste verifica que a conexão rejeita escrita,
`ATTACH` e desativação de `query_only`. O subprocesso em bancada preservou
o SHA-256 e a lista de arquivos da fixture, abrangendo cache e derivados.
Na cópia de 126 cortes, a coleta conferiu o resultado de Bradford, rejeitou
sua referência no corte anterior e paginou as 69 partidas completas do
calendário do corte 127, incluindo lacunas de MatchStats. [Testes](../tests/test_atlas_sports_mcp.py).

### Runtimes exercitados

Em WSL2, o OpenCode **2.0.31** instalado iniciou via ACP com ambiente de
usuário vazio, projeto e sessão dedicados e namespace de rede apenas com
loopback. Descobriu as cinco ferramentas e chamou `career_context`. O
provedor sintético local recebeu o modelo configurado `atlas-transport-fixture`
e somente as ferramentas Atlas nas requisições que incluíram ferramentas.
Uma inferência simulada em andamento terminou com `cancelled`, e fechar
stdin encerrou o processo com código 0. A primeira requisição após abrir a
sessão pode preceder a disponibilização das ferramentas. O ensaio conferiu
o catálogo efetivamente enviado ao provedor antes de considerar o transporte
aprovado. [Protocolo ACP](https://opencode.ai/docs/cli/acp/).

O ai-memory **3.4.7** instalado foi iniciado separadamente por stdio em dois
diretórios descartáveis. Um cartão fictício de 311 bytes persistiu após
reinício; duas leituras entre escopos foram recusadas. A referência foi
revalidada no Sports MCP e o filtro do cliente escondeu a hipótese no corte
1 até ficar disponível no corte 2. Hooks e Dreaming ficaram desativados.
O filtro temporal pertence ao mediador do Atlas. A integração dessa mediação
com a sessão OpenCode e a comparação de qualidade A/B/C ainda são pendentes.
As evidências são `opencode-acp.json`, `ai-memory-isolation.json` e
`sports-evidence.json`, em `artifacts/atlas-cycle2-2026-12-08/`.

O [Ciclo 4](atlas-cycle4-benchmarks.md#ia-02--fundamentação-e-memória) reproduziu
a atribuição incorreta observada no piloto real e ensaiou a vinculação
semântica das afirmações, com revisão limitada e memória versionada.

O [Ciclo 5](atlas-cycle5-benchmarks.md#ia-02--fundamentação-e-hipótese-anterior)
aplicou o contrato a seis situações e mediu a contribuição de uma hipótese
gerada em sessão anterior. A cobertura e a revisão longitudinal ainda bloqueiam
a avaliação A/B/C completa.

## Retomada da inteligência agêntica · 14/12/2026

| Componente | Estado e ponto de entrada |
| --- | --- |
| Sports MCP | Implementado e testado em stdio com seis ferramentas e uma origem configurada. [Servidor](../scripts/atlas_sports_mcp.py) · [Regressões](../tests/test_atlas_sports_mcp.py). |
| OpenCode via ACP | Protótipo funcional reexecutado com OpenCode 2.0.31, WSL e inferência local isolada. O relé admite apenas o modelo fixado e as ferramentas esportivas. Falta o adaptador da Comissão. [Piloto](../scripts/atlas_sports_opencode_pilot.py). |
| ai-memory e mediação | Protótipo funcional no 3.4.7 com persistência, isolamento, corte, revalidação e supersessão. Hook, Dreaming e captura ficaram desativados no piloto. Faltam integração à sessão agêntica, retenção durável, teto de volume e orçamento de contexto. [Mediação](../scripts/atlas_sports_memory_pilot.py) · [Ciclo 4](atlas-cycle4-benchmarks.md#ia-02--fundamentação-e-memória). |
| Validação de afirmações | Implementada e testada. A Comissão tem filtros de publicação e reuso de cache. O piloto valida projeções tipadas, valor, origem, identidade, revisão, cobertura e denominador contra a fonte reapresentada. A conclusão esportiva exige avaliação própria. [Validador do piloto](../scripts/atlas_sports_grounding.py) · [Comissão](comissao-tecnica-atlas.md). |
| Indicadores e evidências | Implementados e testados. O [catálogo de indicadores](indicator-catalog.md) define o significado das métricas. O [leitor de evidências](../atlas/metric_evidence.py) qualifica por fixture a disponibilidade dos insumos e alimenta o [contrato de cobertura](coverage-audit.md). |
| Comissão nativa, filas e publicação | Implementadas e testadas. A Comissão mantém modos, provedores, revisão, cache revalidado e cancelamento. A fila automática preserva claims, tentativas e recuperação após falha, com publicação condicionada às fontes. [Comissão](../atlas/commission.py) · [Fila](../atlas/automatic_match_reports.py) · [Testes de publicação](../tests/test_commission_report_publication.py). |
| Avaliação | Casos executáveis e amostra nativa existente. A/B/C equivalente, revisão cega e aceite esportivo da Beta permanecem pendentes. [Casos longitudinais](../tests/fixtures/commission_intelligence_cases.json) · [Auditoria por manifesto](comissao-tecnica-atlas.md#ia-02--amostra-fixa-e-revisão-independente--03122026). |

No WSL Ubuntu-A2 foram confirmados OpenCode 2.0.31 em
`~/.opencode/bin/opencode`, OpenCode 1.19.5 em `~/.local/bin/opencode`
e ai-memory 3.4.7 em `~/.local/bin/ai-memory`. Para reproduzir o piloto,
informar os binários explícitos ao harness. A escolha pelo PATH pode
carregar outra instalação. Nesta instalação, o relé ACP alcança o
Ollama Windows pelo gateway do adaptador WSL. O processo OpenCode
permanece em namespace com loopback e acessa somente o relé.

### Acervo e reprodução

A limpeza removeu as bancadas antigas em `artifacts/`, incluindo os bancos
do piloto. O acervo privado conserva por hash `opencode-acp.json`,
`ai-memory-isolation.json`, `sports-evidence.json`, `grounding.json`,
`grounding-method.json` e os exercícios de revisão. O índice registra seus
caminhos originais. O utilitário privado `read_evidence.py` verifica o
SHA-256 de cada objeto ao extraí-lo de `evidence.zip`. Um backup existente em leitura permite
reproduzir as consultas nos cortes 118, 119 e 126. As fixtures pequenas
cobrem isolamento de carreira, EA ID reutilizado e revisão Hub.

O cartão arquivado foi recusado porque a revisão da fonte mudou, apesar
de a referência do item e o escopo continuarem válidos. Em três novas
sessões ai-memory 3.4.7 com um cartão de controle baseado na revisão
vigente, a mediação recuperou a revisão 1 no corte 118 e a revisão 2
no 119. Também recusou carreira cruzada, corte futuro, elo de supersessão
inválido e revisão obsoleta. O exercício ocorreu em WSL isolado, com o
backup 151 em leitura e a instância temporária. O traço está no acervo
local em `agentic-resumption/memory-governance-replay-2026-12-14.json`.

### Sessão ACP com o Sports MCP v1

O OpenCode 2.0.31 concluiu uma sessão sem memória em 139,44 s.
O provedor observou `qwen3.5:9b` em 11 requisições, com 38.569
tokens de entrada e 3.709 de saída. As requisições com ferramentas
ofereceram somente as seis do Sports MCP. O agente consultou contexto,
cobertura e partida nos cortes 118 e 119 e verificou a referência
do placar. As sete chamadas foram aceitas e a cópia permaneceu estável.

O texto final identificou a transição de indisponível para Bradford 0–1
Plymouth. Também afirmou disponibilidade de métricas de posse e citou
uma métrica ausente do catálogo, embora a partida tivesse apenas placar
na consulta. A sessão comprova transporte, seleção de ferramentas e
inferência. A fundamentação esportiva da conclusão reprova. O traço
está no acervo local em `agentic-resumption/opencode-acp-v1-retry-2026-12-14.json`.

### Diagnóstico local dos três casos pendentes

O backup 151 apresentou as mesmas entradas esportivas registradas no Ciclo
6. O Ollama 0.40.8 rodou com cloud desativada, modelo `qwen3.5:9b`,
digest `6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7`,
seed 1723, temperatura zero e até 900 tokens gerados por tentativa. Em seis
tentativas foram observados 3.146 tokens de entrada e 687 de saída. A
primeira geração levou 21,02 s. As demais levaram de 1,80 s a 2,92 s.

| Caso | Fato confirmado | Falha reproduzida |
| --- | --- | --- |
| Evolução individual · 118 e 126 | Mesmo jogador, overall 71 → 72, potencial 74 nos dois cortes, datas 28/03 e 01/05/2026. | A decisão `available` passou. Nos dois pedidos, ambas as afirmações omitiram as datas e foram recusadas. |
| Revisão longitudinal · 118 e 119 | A partida passou de não concluída a 0–1. As duas afirmações passaram. | A resposta manteve `limited` nas duas tentativas, apesar de o novo corte já permitir revisar a hipótese. |
| Limite temporal · 118 | O placar de 119 ficou inacessível no corte anterior. A afirmação sobre a ausência foi aceita. | A decisão `refuted` tratou a ausência de placar como refutação. A decisão esperada é `limited`. |

O traço está no acervo local, em
`agentic-resumption/grounding-method-replay-2026-12-14.json`.
Para reproduzir no checkout histórico indicado no
[índice PR15](evidence-index.md#pilotos-arquivados-na-pr-15), use
`scripts.atlas_cycle5_grounding`, `--explicit-method`,
`--expected-model-digest` e os casos `player_evolution`, `longitudinal`
e `future`, repetindo `--case` para cada um. A rodada usou fatos
rematerializados com uma revisão das respostas. A seleção autônoma de
ferramentas e a contribuição da memória continuam para a avaliação pareada.

## Atlas Sports MCP v1 · 14/12/2026

```powershell
python -B -m scripts.atlas_sports_mcp --database $AtlasSource --workspace $AtlasWorkspace --career-id $AtlasCareer --through-snapshot $AtlasCut
```

O operador preenche as quatro variáveis com o arquivo publicado, o workspace,
a carreira e o ID do maior snapshot admitido. A
transação confere carreira e temporada no SQLite e compara o corte por
`(import_sequence, id)`. Usar `--immutable` somente com um backup estático
e checkpointado. A origem ativa exige abertura somente leitura convencional.
Se a abertura do journal em leitura for recusada, usar um backup
checkpointado com o mesmo corte e configuração. Para uma geração H, passar
o arquivo publicado da época desejada. A conexão instala a projeção lógica
local antes de ativar `query_only` e o autorizador. [Qualificação Storage v2](atlas-storage-v2-qualification.md).

| Ferramenta | Contrato vigente |
| --- | --- |
| `career_context` | Data, clube gerenciado e contagem observada de partidas no snapshot. |
| `data_coverage` | MatchStats das partidas gerenciadas concluídas no snapshot integral, com estado e razão por fixture. |
| `match_stats` | Placar, disponibilidade e origem no corte. Export completo elegível acrescenta chutes, passes e NPK-xG por equipe. MXIF parcial preserva a cobertura parcial e o xG de origem. |
| `player_progress` | Overall e potencial observados por snapshot na temporada, no mesmo segmento de identidade, com a data de cada medição. |
| `recent_form` | Partidas gerenciadas concluídas e datadas até o corte, da mais recente para a mais antiga. Usa a regra de fonte e placar de `match_stats`. O ID da fixture permite consultar indicadores. |
| `verify_evidence` | Materializa novamente o item e confere a referência. A resposta inclui a revisão atual para que o consumidor confirme o conjunto de fontes usado na análise. |

Cada chamada exige `workspace`, `career_id`, `season_index` e
`snapshot_id`. Partida pede `fixture_id` e evolução pede `player_id`.
As listas aceitam `limit` de 1 a 50, padrão 20, e `cursor`. O cursor
está vinculado à consulta, sessão e revisão. Uma alteração de fontes retorna
`revision_changed`. O limite de resultado MCP é 60 KiB. Há uma chamada
ativa por vez e o servidor descarta a resposta de uma chamada cancelada.

Os itens registram natureza, unidade e denominador quando aplicáveis,
e referência verificável no mesmo corte. `null` com cobertura ausente
representa dado indisponível. Um zero observado conserva sua cobertura.
Uma partida sem conclusão mantém o placar ausente. Quando o Hub vigora,
pênaltis ausentes nessa fonte permanecem ausentes. A forma recente entrega
observações datadas. Taxas e tendências que exijam uma amostra mínima
continuam fora do seu contrato.

O catálogo usa observações, leitores de MatchStats e o resolvedor de
identidade. O authorizer bloqueia escrita, `ATTACH` e mudança de
`query_only`. As consultas independem de estimativas de mundo e dinâmica
e de qualquer geração ou cache da Comissão. Para publicar futuros
derivados, exigir leitura armazenada com revisão auditada e controles de
ausência, obsolescência e corte anterior.

A sessão real em stdio conferiu placar e métricas com MatchStats, paginou
a forma e revalidou referências de forma, partida e evolução. As consultas
cruzadas de escopo e corte foram recusadas. O resultado por partida e o
registro original em JSON ficam no acervo privado da validação.
