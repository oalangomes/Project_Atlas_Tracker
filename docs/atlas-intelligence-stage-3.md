# Atlas Intelligence · Etapa 3 · Investigação sob demanda

**Estado** — Implementação local sobre `2767056` do PR #30. A Comissão pode investigar uma pergunta pela [API do protótipo](atlas-intelligence.md#pergunta-à-comissão-pelo-serviço-local). O formulário continua solicitando o pacote fixo. A conversa com correções e o aceite integrado de CU-03 ficam na [Etapa 4](atlas-intelligence-implementation-plan.md#etapa-4). Todos os modelos continuam experimentais.

## Caminho da pergunta

1. O [serviço](../atlas/intelligence.py) fixa carreira, temporada, clube, snapshot e revisão. Cada pergunta abre uma edição independente, sem recuperar opiniões anteriores. A [investigação](../atlas/intelligence_investigation.py) começa com leituras de contexto e composição. O modelo recebe o período, o clube, a data e o número de inscritos.
2. O [OpenCode](../atlas/intelligence_engine.py) usa uma sessão da Comissão, escolhe consultas e indica o motivo. A [ponte stdio](../scripts/atlas_investigation_mcp.py) serializa pedidos simultâneos e encaminha filtros validados por arquivos transitórios no diretório isolado. O Atlas mantém o leitor da Etapa 2 e os recibos de origem. O agente recebe apenas uma projeção de cada fonte.
3. O agente seleciona chaves de fatos e pares para comparar. O Atlas recupera os registros e escreve o bloco factual. Uma afirmação estruturada enviada por extenso precisa coincidir com todos os campos da referência. A direção é calculada para valores da mesma métrica, unidade e revisão. Sujeitos diferentes exigem o mesmo período. Para o mesmo atleta os períodos devem ser distintos. Zero informado é preservado e ausência fica fora dos fatos.
4. A edição conserva pergunta, modelo e digest, consultas, parâmetros, tempos, cobertura e recibos. O Atlas confere eventos de ferramenta com as consultas atendidas, a revisão ao encerrar e o corte antes de gravar. Interpretação, hipótese, recomendação e limite são campos separados. O filtro recusa números e algumas afirmações indevidas em texto livre. A detecção de pedidos de orientação e posições explícitas usa padrões de linguagem. Suficiência, coerência semântica e qualidade esportiva exigem revisão humana.

## Acesso e limites

| Operações | Alcance |
| --- | --- |
| `elenco`, `base`, `tatica` | Posição nominal no elenco e na base, função da folha padrão ativa. Inscrição e disponibilidade são informações distintas. |
| `perfil`, `comissao`, `taxas` | Cadastro, nota ponderada da Comissão, taxas MatchStats com minutos pareados. |
| `desempenho`, `evolucao`, `mes` | Seções mensais de `get_sporting_report`. Minutos, média e posições observadas, variação de GER ou gols da equipe. |
| `partida`, `transferencias` | Posições observadas no pós-jogo e eventos detectados de mercado com data efetiva quando disponível. |

A lista de permissões libera somente a integração local Atlas e essas onze operações. Os filtros não incluem caminho, workspace, carreira, revisão ou campos privados. O cancelamento interrompe a árvore de processos. Falhas impedem aprovação e gravação em memória. Uma edição concluída continua sujeita à revisão explícita do protótipo.

O teto de teste é de oito consultas adicionais. Um ensaio alcançou seis e solicitou outra após explorar cadastro, base e desempenho de alternativas. O limite de oito dá espaço para completar um par. A preparação e as consultas têm limites de 32 páginas, 512 KiB de fontes e 16 KiB de respostas compactas. O controle final de revisão fica fora das páginas de evidência. O timeout da sessão é de 600 s por padrão e 420 s no ensaio.

## Verificação

- **CT-04**. Para Alex Robertson, 259677, `get_player_performance` de 05/07/2026 a 01/01/2027 informou 2,68 passes-chave por 90, 1.680 minutos pareados e cobertura de 26 jogos para o indicador. A cobertura geral é parcial. O Atlas aceitou esse achado. Ao substituir apenas a exposição pelos 402 minutos de dezembro do [relatório mensal](atlas-intelligence-stage-2.md), o mesmo verificador recusou a cópia com `claim_mismatch`. Recibo `df4901fa5f2c564f3cbf8b97b876165f0fb22ae4ef8051b0b33ee147a72641c7`. A adulteração foi controlada. Os testes também trocam atleta, período, referência e direção, separam as notas mensal e ponderada e distinguem ausência de zero.
- **CT-06**. Em cenário sintético, uma instrução no nome de um atleta permaneceu como dado. A ponte e o serviço bloquearam tentativas de alterar o escopo, consultar finanças ou executar comandos. Um evento de ferramenta adulterado foi recusado.
- **CT-07**. Os testes cobrem cancelamento, limite após leitura de uma fonte sintética, timeout, troca de digest, modelo ausente e saída inválida. Verificam a preservação da edição anterior e o bloqueio de revisão e memória em falhas.

## Ensaio com dados reais

ARGILA H existente, época 2, carreira 1, temporada 2, Plymouth Argyle, snapshot 184 em 01/01/2027. Leitura imutável. O corte é o controle retrospectivo da Etapa 1. O ensaio da Comissão usa OpenCode 2.4.6 e `qwen3.5:9b` local. As linhas mostram execuções independentes, com ajustes de instruções entre rodadas. O tempo é o total de cada pedido. Os bytes representam a serialização das páginas e das projeções, incluindo a preparação.

| Pedido | Consultas extras | Páginas | Bytes de fonte / compactos | Tempo | Resultado |
| --- | ---: | ---: | ---: | ---: | --- |
| Clube e data, `short` | 0 | 2 | 2.524 / 413 | 9,44 s | Plymouth Argyle e 01/01/2027 verificados |
| Inscritos LB, minutos de dezembro e recomendação aberta, `depth` | 2 | 4 | 15.175 / 1.435 | 25,20 s | Consultou elenco e desempenho. `unsupported_narrative` |
| Mesma lacuna com pedido de ação breve sem repetir números ou nomes, `guided` | 3 | 5 | 15.694 / 1.625 | 29,49 s | Consultou LAM por engano, buscou desempenho e corrigiu a posição para LB na sessão |
| Repetição de `guided` após conferir a lista completa | 2 | 4 | 15.175 / 1.435 | 19,13 s | Elenco LB e desempenho mensal verificados, com recomendação experimental |

A última execução recuperou Erick Otieno e Jack MacKenzie como inscritos LB. Em dezembro de 2026, o relatório de MacKenzie mostrou 367 minutos e média mensal 6,9 em quatro jogos, com cobertura parcial. O texto “Subir titularidade à esquerda.” passou no formato e é insuficiente para orientar o treinador. A consulta de cadastro não demonstra disponibilidade.

Em uma rodada intermediária, o agente selecionou apenas MacKenzie. Ao repetir as mesmas consultas e a seleção gravada, o Atlas complementou a lista com Otieno (`F4`). Quando a pergunta pede inscrições de uma posição identificada, o serviço inclui também as inscrições omitidas da consulta correspondente. `added_registrations` e o Markdown distinguem as referências acrescentadas pelo serviço.

A pergunta aberta falhou em mais de uma execução. Na rodada de 25,20 s, o modelo repetiu números na recomendação e presumiu titularidade. Houve também saídas inválidas e limite de chamadas durante os ajustes. O ensaio separado com `ministral-3:14b` foi recusado por narrativa indevida na pergunta curta e comparação incompatível na profunda. Uma tentativa exploratória com `gpt-oss:20b` atingiu 300 s. Nenhuma troca automática ocorreu. O acesso às ferramentas foi demonstrado. A confiabilidade das respostas abertas e a qualificação dos modelos continuam pendentes.

Os registros locais em `artifacts/` incluem o controle CT-04 e as seguintes rodadas de 23/12/2026.

| Arquivo | SHA-256 |
| --- | --- |
| `intelligence-stage3-20261223-192658.json` · curta e aberta | `88818f18ed3db7adeafdd19776a12851b40823f83503093a2b48bf0790feab93` |
| `intelligence-stage3-20261223-192615.json` · correção de posição | `c2ba8263135ad0986e8dcc293da2613a60d157665b30110509bacdc501251b8f` |
| `intelligence-stage3-20261223-192745.json` · omissão reproduzida | `fa8a1f3814358690fdc764e11b6ebb07d0c0244da36747e6f116c6d7134b3211` |
| `intelligence-stage3-20261223-192916.json` · lista completa e minutos | `907a3f8311fdfa5a33fe26cb3801f24c8fddac99dd0d11c283247a163a547be6` |

O [ensaio anterior do Player Analyst](sports-mcp/evolution-qualification.md#opencode-e-player-analyst) com Qwen e OpenCode 2.4.6 registrou três ferramentas concluídas em cinco tentativas na descoberta (3.823 bytes, 86,2 s) e duas em cinco para desempenho e qualidade (3.488 bytes, 56,0 s). Aqui o agente decide se aprofunda uma síntese preparada pelo Atlas. Cenários, recortes e contagem de bytes diferem. Os tempos não estabelecem ganho de velocidade ou qualidade.

## Reprodução

Usar o H existente de ARGILA parado, sem escritor ou arquivos auxiliares ativos. O [ensaio](../tests/qualify_intelligence_investigation.py) verifica a geração e os metadados de arquivo antes e depois. As edições ficam em diretório temporário sem ai-memory. O JSON de controle preserva o par aceito e recusado com a fonte, os resultados válidos e os motivos de falha. Escolher um novo arquivo fora da autoridade a cada execução.

```powershell
$out = 'artifacts/intelligence-stage3-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json'
Write-Output $out
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_investigation --authority "$env:LOCALAPPDATA/ProjectAtlasTracker/workspaces/ws_f5151a33099c" --opencode .tools/windows/opencode-2.4.6/opencode.exe --model qwen3.5:9b --output $out
.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_investigation tests.test_intelligence tests.test_intelligence_engine tests.test_intelligence_context tests.test_atlas_sports_knowledge tests.test_atlas_sports_mcp
```

O padrão executa `short` e `depth`. Para repetir uma pergunta isolada, acrescente `--case short`, `--case depth` ou `--case guided`. A opção `--case control` dispensa inferência. A rodada ampliada passou em 189 testes Python, incluindo pacote fixo, relatórios, Comissão, identificação de jogadores, comparações e evidências de métricas.
