# Atlas Intelligence

**Guia do protótipo experimental do PR #30.** A evolução para uma comissão conversacional com investigação pelo MCP está em [arquitetura e decisões](atlas-intelligence-architecture.md) e [casos de uso e aceite](atlas-intelligence-use-cases.md). A [Etapa 1](atlas-intelligence-stage-1.md) registra o contexto por edição e a referência de comparação para a janela.

Em **Desempenho → Atlas Intelligence**, selecione a carreira e a data no seletor global. Confira clube e snapshot no cabeçalho. Escolha o especialista e o modelo instalado. Solicite o dossiê e continue usando as demais telas do Atlas. A página acompanha os trabalhos ativos e oferece cancelamento, histórico por carreira, download em Markdown e consulta das evidências. O atalho é `/?view=intelligence`. A Comissão Técnica nativa continua disponível na mesma navegação.

Na **Comissão Técnica**, **Conversar com a Comissão** abre a [Etapa 4 experimental](atlas-intelligence-stage-4.md). Ela permite encadear perguntas, correções e prioridades no mesmo corte e abrir uma retrospectiva a partir de uma edição anterior.

## Produtos e leitura

A [Etapa 2](atlas-intelligence-stage-2.md) disponibiliza relatórios pelo catálogo Evolution. A [Etapa 3](atlas-intelligence-stage-3.md) permite à Comissão investigar uma pergunta pelo serviço local. O formulário continua solicitando o pacote fixo.

| Especialista no OpenCode | Solicitação | O que conferir antes de usar |
| --- | --- | --- |
| Player Analyst | Jogador do elenco e alternativa opcional | Cadastro e funções, produção na posição observada, forma na Comissão, janelas e exposições de cada taxa. |
| Match Analyst | Partida encerrada do clube | Resultado, adversário, pós-jogo, XI inicial, comparação com histórico. Um registro parcial restringe a análise. |
| Squad Analyst | Elenco do corte | Profundidade, hierarquia de utilização, rotação, equilíbrio por setor e jovens. Grupos posicionais podem compartilhar atletas. |
| Tactical Analyst | Equipe do corte | Folha e presets gravados, funções, foco, produção e contexto defensivo estimado. Uma folha salva não prova a execução em campo. |
| Scout Analyst | Nome ou ID EA no corte e alternativa interna opcional | Atributos, evolução, adequação e lacunas de observação fora do elenco. Verificar o clube de cada fonte. |
| Sporting Director | Planejamento do clube | Prioridades, alternativas internas e riscos de sucessão. Confirmar disponibilidade e contrato por outra evidência antes de agir. |
| Comissão Técnica Agêntica | Parecer integrado | Confrontar a Comissão nativa com as leituras individuais, coletivas, táticas e de partida disponíveis. |

**Os sete agentes são experimentais.** A conclusão da execução habilita revisão de uma edição. Para aprovar ou reprovar, registre responsável e justificativa. A aprovação editorial atesta a qualidade do parecer. Somente o treinador pode confirmar a decisão esportiva. Na justificativa, indique as decisões que ele confirmou, as condições de revisão e as hipóteses confirmadas ou refutadas. A revisão é definitiva para essa edição. Uma nova solicitação cria outra edição. A qualificação do agente continua experimental. Nenhum parecer altera escalação, transferências ou ingestão.

## Configuração local

Use o Atlas normal vinculado à geração H do workspace. A aplicação lê o registro de autoridade habilitado pelo launcher. A bancada utiliza uma cópia H selada e independente. O navegador e a API precisam estar no mesmo host local. Não exponha a API à rede. O nome do revisor é autodeclarado no Atlas local.

Configure no ambiente do processo antes de iniciar o Atlas. A interface continua acessível para consulta de edições quando o modelo está indisponível. Os executáveis locais são opcionais para a aplicação principal.

| Variável | Padrão ou finalidade |
| --- | --- |
| `ATLAS_INTELLIGENCE_OPENCODE` | Caminho do OpenCode 2.4.6. Padrão Windows `.tools/windows/opencode-2.4.6/opencode.exe`. |
| `ATLAS_INTELLIGENCE_MODELS` | Lista de IDs Ollama separados por vírgula. Padrão `gpt-oss:20b,qwen3.5:9b`. Essa lista é de configuração. A execução consulta os pesos instalados, rejeita entradas remotas e registra o digest. |
| `ATLAS_INTELLIGENCE_PORT` | Porta do Ollama em 127.0.0.1. Padrão 11434. Mantenha o serviço local iniciado com o modelo desejado. A fila não baixa pesos e não troca de modelo após erro. |
| `ATLAS_INTELLIGENCE_TIMEOUT` | Limite em segundos da sessão OpenCode, padrão 600. A leitura dos produtos e o acesso ao ai-memory têm orçamentos próprios. |
| `ATLAS_INTELLIGENCE_WORKSPACE` | Se definido, precisa coincidir com o ID do workspace ativo. A configuração antiga do piloto continua independente. |
| `ATLAS_INTELLIGENCE_MEMORY_BINARY` | Caminho do ai-memory 3.7.4. Padrão Windows `.tools/windows/ai-memory-3.7.4/ai-memory.exe`. Requer Git no PATH. Sem o binário, o histórico de edições continua disponível. |
| `ATLAS_INTELLIGENCE_MEMORY_STORE` | Diretório dedicado ao ai-memory. Padrão `intelligence/ai-memory` na pasta do workspace. O serviço usa stdio sem watcher, embeddings ou captura de sessões. |

## Pergunta à Comissão pelo serviço local

Em `POST /api/intelligence`, use `agent` igual a `commission` e inclua `question` com 3 a 1.200 caracteres. Use um modelo local configurado. O exemplo usa o corte de controle da Etapa 3.

```json
{"career_id":1,"snapshot_id":184,"agent":"commission","model":"qwen3.5:9b","question":"Na lateral esquerda, confira os inscritos e os minutos de Jack MacKenzie (ID 258523) em dezembro de 2026. O que recomenda?"}
```

Consulte `GET /api/intelligence/{id}?career_id=1`. O detalhe de uma edição concluída traz a pergunta, fatos, fontes, limitações e `result.investigation`, com as consultas e comparações. Em falha, confira `status`, `error` e, se a sessão iniciou, `consultations` e `investigation_stats`. A investigação dispensa hipóteses anteriores e não aceita `include_experimental`. Sem `question`, vale o fluxo abaixo. A conversa com correções na tela fica para a Etapa 4.

## Caminho de uma solicitação de pacote fixo

1. [HTTP local](../atlas/server_http.py) recebe somente IDs esportivos, agente, modelo e a opção de confrontar hipóteses. A fila em [intelligence.py](../atlas/intelligence.py) admite até 16 trabalhos entre espera e execução. Há um consumidor por servidor. Uma reinicialização marca trabalhos interrompidos e preserva o histórico. Use um servidor por workspace.
2. [O adaptador de produtos](../atlas/intelligence_products.py) resolve a temporada no snapshot, usa o catálogo Evolution em processo e fixa a revisão entre páginas. A base é aberta para leitura. O host confere a consulta, a revisão e cada recibo com o item e a fonte originais. A [qualificação do MCP](sports-mcp/evolution-qualification.md#produtos-do-departamento-no-pr-30) explica as exposições nativas. A prova de transporte stdio é independente.
3. [OpenCode](../atlas/intelligence_engine.py) recebe dados, hipóteses e a [skill do departamento](../.opencode/skills/atlas-department/SKILL.md) diretamente nas instruções do perfil. Player e Scout recebem também [a skill individual](../.opencode/skills/atlas-player-dossier/SKILL.md). O método segue a [biblioteca Atlas e Sheffield](sports-methodology-library.md). O host consulta o MCP antes da inferência. O perfil isolado não concede comandos, arquivos, rede adicional ou ferramentas ao modelo.
4. O roteiro associa fontes a síntese, diagnóstico, comparação, evolução, hipótese e recomendação. Cada seção lista as fontes que o Atlas vinculou ao tema. O verificador procura valores ausentes nessas fontes, associações explícitas incorretas de taxas com suas amostras e certas comparações numéricas contraditórias. Uma coincidência numérica não prova sujeito, período, sentido causal ou interpretação. O leitor deve conferir essas relações. A apresentação do bloco factual usa valores nativos sem calcular novas taxas.
5. Um texto estruturado com falha factual fica separado como candidato recusado. A tela permite inspecioná-lo, sem aprovação ou reutilização. Saída malformada, sessão incompleta, cancelamento e timeout não geram um parecer. Para corrigir indisponibilidade, confira o binário, porta e modelo local. Para uma falha de revisão da base, confirme o corte e solicite outra edição. A fila não repete solicitações automaticamente.
6. [ai-memory](../atlas/intelligence_memory.py) recebe apenas edições aprovadas, com escopo, diagnóstico, hipótese, ação, fontes, hash da edição e nota de revisão. A recuperação confronta a página com a edição local. O histórico do piloto individual continua elegível apenas após reabrir o corte original e confirmar identidade e recibo. Uma indisponibilidade do serviço deixa o produto local consultável e sinaliza a falha de memória.

A recuperação seleciona a edição aprovada mais recente por especialidade dentro da mesma carreira, clube e temporada, respeitando a data e a ordem de importação do corte. A leitura individual exige a mesma identidade temporal, e a de partida exige a mesma fixture. Para uma síntese coletiva, os outros especialistas entram no mesmo snapshot. No mesmo corte, o Atlas pode ler os produtos diretamente. Entre cortes depende do ai-memory. Direção e Comissão podem, por opção explícita, confrontar também hipóteses de edições experimentais do mesmo corte. As reprovadas ficam excluídas. O texto de um parecer nunca substitui o fato atual.

## Contratos e portabilidade

- `GET /api/intelligence?career_id=1&snapshot_id=179` lista perfis, modelos configurados e histórico da carreira. O histórico inclui outros snapshots, identificados no leitor.
- `POST /api/intelligence` recebe JSON como `{"career_id":1,"snapshot_id":179,"agent":"player","player_id":259677,"model":"gpt-oss:20b"}`. Player e Scout exigem `player_id` e aceitam `comparison_id`. Match exige `fixture_id`. Os demais usam o clube gerido no corte. Os IDs são `player`, `match`, `squad`, `tactical`, `scout`, `director` e `commission`. Só os dois últimos aceitam `include_experimental` booleano.
- `GET /api/intelligence/{id}?career_id=1` consulta a edição. Os estados são `queued`, `running`, `completed`, `failed`, `timeout` e `cancelled`.
- `POST /api/intelligence/{id}/cancel` exige `career_id`. A rota `/review` no mesmo recurso exige também `decision` (`approved` ou `rejected`), `reviewer` e `note`.

Dentro do workspace, `intelligence/editions/{id}/` guarda `job.json`, `dossier.md` e `dossier.json`. O documento complementar registra `atlas-intelligence/v1`, escopo, hashes, agente, modelo, fontes, cobertura e revisão. As chaves em `evidence.*.facts` ligam os rótulos aos itens e recibos Evolution. Uma recusa objetiva gera `candidate.md` e `candidate.json` separados. A página renderiza texto escapado. Ao preparar publicação futura, exporte apenas edições autorizadas, trate o Markdown como entrada não confiável e revise os dados de carreira. O Atlas não publica automaticamente.

As novas edições incluem `context_version` e `context` na validação de integridade. O contexto guarda clube, data no jogo, sequência e horário de importação, revisão dos dados, intervalo, identidades e modo da edição. O formulário de pacote fixo usa o modo atual no corte selecionado. Edições antigas continuam consultáveis com os metadados registrados na época.

O [piloto Robertson](atlas-intelligence-dossier.md), a entrada HTTP individual anterior e seus testes permanecem históricos e compatíveis. O novo fluxo substitui o formulário de cinco seções da bancada na interface. Os relatórios nativos continuam independentes da fila.

## Validação

Use as dependências de teste de `requirements-intelligence.txt`. Um diretório de saída novo mantém as sessões de cada bancada separadas. O comando de qualificação recusa uma cópia que não corresponda ao hash estabelecido do H/179. Sem `--case`, exercita os dez casos, incluindo os quatro setores do campo, Forest, Cantwell e os coletivos. A hipótese factual do corte 174 é um controle explícito de acompanhamento do overall.

```powershell
.venv/Scripts/python.exe -B -m unittest tests.test_intelligence tests.test_intelligence_engine tests.test_atlas_sports_knowledge
npm --prefix frontend test
npm --prefix frontend run check
.venv/Scripts/python.exe -B -m tests.qualify_department --database artifacts/atlas-intelligence-m2/argila-checkpoint.sqlite3 --opencode .tools/windows/opencode-2.4.6/opencode.exe --memory-binary .tools/windows/ai-memory-3.7.4/ai-memory.exe --output artifacts/department-review --case robertson --case forest --model qwen3.5:9b --model gpt-oss:20b
```

Confira `qualification.json` e cada edição. O sucesso do processo indica que a bateria terminou. O aceite de cada sessão exige inspeção do estado, dos achados e do texto. Compare modelos apenas quando os hashes de instrução e briefing coincidirem. O arquivo opcional `stop-after-current` na pasta de saída encerra a bancada após a sessão corrente.
