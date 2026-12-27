# Atlas Intelligence · Etapa 1 · Contexto e referência da janela

A verificação usa o [plano aprovado](atlas-intelligence-implementation-plan.md#etapa-1), o [PR #30](https://github.com/oalangomes/Project_Atlas_Tracker/pull/30) em `dcb6e2b` com as alterações locais da Etapa 1 e o H existente de ARGILA, época 2. Revisor técnico da execução local em 23/12/2026: Codex. A comparação é a linha de base do CU-03. O aceite esportivo e a troca de seletor durante uma investigação pertencem à Etapa 4.

## Recorte atual para os ensaios

A referência de trabalho passa a ser o último snapshot completo que o Atlas seleciona para a carreira 1. Na coleta de 23/12/2026, o corte era 186 (04/01/2027 no jogo), Plymouth Argyle (1929), temporada 2, sequência 185 e importação às 13:53:19 UTC. O recorte abrange as observações de 05/07/2026 a 04/01/2027. Os cortes 137 e 184 continuam como controles de temporalidade desta etapa.

No 186, os campos compartilhados de 29 linhas coincidiram com a Comissão nativa, que retornou 30 jogadores. O pacote registra 30 inscrições profissionais e 16 da base. O agregado tem 34 placares e 31 partidas com MatchStats. A coleta levou 5,656 s em H somente leitura. O artefato local `artifacts/intelligence-stage1-current.json` tem SHA-256 `39f9df98febb3611663c42824e957017b1dca23e22201be0b42a76e046f95d22` e fixa a revisão usada pelos dois modelos.

| Modelo local | Tempo observado | Resultado do parecer |
| --- | ---: | --- |
| `gpt-oss:20b` | 600,000 s | Timeout sem parecer verificável. |
| `qwen3.5:9b` | 155,094 s | Concluiu a geração. O verificador recusou a síntese e a recomendação por `unsupported_number`. |

O Qwen citou o potencial 85 de Raúl Vargas na síntese sem vincular a fonte da base. Na recomendação, introduziu os limiares de 0,4 gol sofrido por partida e 1,2 xG contra sem suporte nas fontes citadas. A saída fica disponível para auditoria em `artifacts/intelligence-stage1-current-qwen-600s.json`. O timeout do GPT-OSS está em `artifacts/intelligence-stage1-current-gpt-600s.json`. Os dois pedidos usaram o mesmo briefing de 15.638 bytes, SHA-256 `01f3fc5eb2712b67672030c69a3b83210beba526486d55bd0afe54aa706fbda4`. Os aceites técnicos CT-01 e CT-02 continuam registrados abaixo. Nenhum parecer recebeu aceite esportivo.

Para coletar de novo o recorte atual e repetir os modelos no mesmo pacote, use novos nomes de saída. Cada inferência tem 600 segundos e lê o pacote gravado.

```powershell
.venv/Scripts/python.exe -B -m scripts.qualify_intelligence_window --authority <diretorio-da-autoridade-H-de-ARGILA> --current --revision <revisao-do-codigo> --output artifacts/intelligence-stage1-novo-corte.json
.venv/Scripts/python.exe -B -m scripts.qualify_intelligence_window --from-capture artifacts/intelligence-stage1-novo-corte.json --opencode .tools/windows/opencode-2.4.6/opencode.exe --model gpt-oss:20b --timeout 600 --output artifacts/intelligence-stage1-novo-gpt.json
.venv/Scripts/python.exe -B -m scripts.qualify_intelligence_window --from-capture artifacts/intelligence-stage1-novo-corte.json --opencode .tools/windows/opencode-2.4.6/opencode.exe --model qwen3.5:9b --timeout 600 --output artifacts/intelligence-stage1-novo-qwen.json
```

## Cortes e disponibilidade

Os dois cortes pertencem à carreira 1, clube Plymouth Argyle (1929), temporada 2.

| Uso | Corte | Data no jogo | Sequência | Importação UTC |
| --- | ---: | --- | ---: | --- |
| Cenário substituto de fim de agosto | 137 | 30/08/2026 | 136 | 08/12/2026 20:04:43 |
| Controle retrospectivo | 184 | 01/01/2027 | 183 | 22/12/2026 11:01:44 |

**Reprodução histórica original bloqueada por falta de evidência.** O 137 documenta o 4 a 0 sobre o Oxford (fixture 482538) e o 3 a 0 sobre o Stoke (468193). Os exports MatchStats 77 e 78 entraram às 13:28:29 e 19:29:37 UTC de 08/12, antes da importação do 137. A seção de jogadores do export 78 sustenta Ítalo em RCB e Wiredu em LCB, ambos titulares com 91 minutos. No Oxford, o export 77 sustenta Ibrahim em LCB e Wiredu titular com 92 minutos, com lado de Wiredu indisponível. A existência desses registros demonstra que o cenário substituto é pertinente. Continua faltando o vínculo entre o corte e o instante da decisão original do treinador. [Registro anterior do jogo](exporter-operations.md#ciclo-real-plymouthstoke--08122026)

## Comparação para a mesma pergunta

**Pergunta de referência** — “A janela está fechando. Mantemos o elenco?”

| Referência no corte 137 | Pedido equivalente e resposta disponível | Lacuna para o CU-03 |
| --- | --- | --- |
| Comissão Técnica nativa | Abrir a Comissão e consultar o elenco, a utilização, a nota ponderada, a continuidade do XI e as partidas. A leitura nativa retornou 30 jogadores e oferece as fichas do Oxford e do Stoke por ID. | A síntese da janela depende de cruzar manualmente perfil, base, função e disponibilidade. |
| Pacote fixo da Comissão Agêntica | Solicitar `{"career_id":1,"snapshot_id":137,"agent":"commission","model":"gpt-oss:20b"}`. O pacote reúne 30 inscrições, 16 cadastros da base, 29 linhas da Comissão e 10 grupos de posição. Os campos projetados das 29 linhas coincidiram com a Comissão nativa. Alisson Bueno ficou fora dessa projeção pela guarda de identidade. O agregado tem 9 placares e 8 amostras MatchStats. | O formulário aceita perfil, corte e IDs previstos no contrato. As referências vêm de um pacote preparado antes da sessão. |
| Perfis complementares do pacote fixo | `director` acrescenta estrutura e utilização. `tactical` lê a tática salva. `match` com `fixture_id:468193` recupera a atuação no Stoke. Os pedidos são edições independentes. | O formulário não comporta aplicar a correção sobre Ítalo à análise aberta nem registrar a prioridade da base e a condição de orçamento como insumos da mesma investigação. |

As duas referências usam o mesmo corte e os mesmos cálculos de Comissão nas linhas compartilhadas. A janela da leitura de referência vai da primeira observação da temporada no Atlas, 05/07/2026, até 30/08/2026. O controle do relatório de atributos usa apenas agosto. A cobertura simultânea ainda exige conciliar quem pode jogar em cada vaga. No pacote, Sorinola ocupa uma opção mostrada em cada lateral. Contá-lo duas vezes daria uma alternativa simultânea inexistente. O corte expõe dez registros de presets salvos e o MatchStats observado em cada partida, com proveniências próprias. [Guia do pacote fixo](atlas-intelligence.md) · [Qualificação Evolution](sports-mcp/evolution-qualification.md#produtos-do-departamento-no-pr-30)

No OpenCode local, `gpt-oss:20b` e `qwen3.5:9b` receberam o mesmo pacote da Comissão, sem memória, em pedidos independentes. Ambos atingiram o limite configurado de 150 s sem entregar um parecer verificável. Os recibos de execução estão em `artifacts/intelligence-stage1-fixed-model.json` e `artifacts/intelligence-stage1-fixed-qwen.json`, vinculados ao pacote em `artifacts/intelligence-stage1-ct01-ct02.json`. A interpretação gerada para essa pergunta permanece sem validação. O comparativo desta etapa usa os fatos determinísticos.

## Roteiro da janela

1. Reconstruir as alternativas do substituto 137 usando elenco, profundidade, academia, presets e fichas de Oxford e Stoke. Usar a posição observada para conferir o relato sobre Ítalo. Usar funções gravadas como evidência da configuração.
2. Comparar as laterais separadamente. No 137, Bucuane está cadastrado como LB e Mbandi e Carcelos como RB na academia. Esses itens não trazem idade calculada nem prova de elegibilidade para promoção imediata. Confirmar evidência de elegibilidade antes de contar um jovem como cobertura. Qualquer referência a Allen como opção de mercado depende de comprovar as condições conhecidas na janela.
3. Na contraprova controlada, ocultar a fonte específica de elegibilidade que vier a ser admitida e manter as demais referências. A recomendação passa a ser condicional, a menos que outra fonte autorizada confirme elegibilidade. O 137 já fornece uma observação real dessa lacuna. A retirada deliberada e a mudança do parecer fazem parte da execução integrada.
4. No controle posterior, o 184 mostra Taylor Allen (248328) no profissional e Mauro Mbandi (460028) na academia. Um relatório de atributos do 184 filtrado para agosto inclui Allen com cadastro profissional atual e observação mensal de agosto. O mesmo relatório, no 137, retorna zero profissionais para a busca por Allen. A diferença prova a interferência do cadastro posterior quando se usa apenas o filtro de mês. O 184 entra na retrospectiva com sua própria data.

## Critérios e reprodução

| Critério | Resultado na Etapa 1 | Evidência e pendência |
| --- | --- | --- |
| CT-01 | Aprovado no limite técnico | Os testes reabrem uma edição após outro corte e após reinício. O catálogo exclui metadados divergentes do corte salvo. A reabertura confere o pedido original. Para reutilizar o parecer de uma comparação individual, as duas identidades temporais precisam coincidir. A troca do seletor durante o trabalho e a navegação integrada à fonte ficam na Etapa 4. |
| CT-02 | Aprovado no limite técnico | Em H, a regra de elegibilidade recusou o relatório do 184 filtrado para agosto no lado original. O Stoke de 16/09 (fixture 489844) constava agendado sem placar no 137 e terminou 2 a 0 no 184. O teste controlado recusa memória publicada depois da decisão, inclusive quando ancorada no mesmo snapshot. A comparação registra as duas revisões. A reprodução original segue bloqueada pelo corte não comprovado. |

O [contrato de contexto](../atlas/intelligence_context.py) usa o corte de origem da evidência, a data do fato e a disponibilidade registrada. As fontes históricas exigem prova temporal. Na retrospectiva cada consulta informa a qual lado pertence. O [serviço do pacote fixo](../atlas/intelligence.py) persiste o contexto e protege sua integridade no artefato da edição. A recuperação no [ai-memory](../atlas/intelligence_memory.py) preserva a identidade e o escopo de clube e temporada.

O ensaio determinístico em H levou 5,937 s no 137 e 2,391 s no 184. O relatório local `artifacts/intelligence-stage1-evidencias.json` tem 970.596 bytes e SHA-256 `a4a599747a00348d7d9a6b853107ae6c283d44a044eec796ad05337e6c284900`. Contém consultas, limites, fontes, recibos, revisões e a comparação nativa. O H foi consultado em uma transação somente leitura. Os artefatos ficam separados da base esportiva. Use um nome de saída novo para preservar cada rodada.

```powershell
.venv/Scripts/python.exe -B -m scripts.qualify_intelligence_window --authority <diretorio-da-autoridade-H-de-ARGILA> --revision <revisao-do-codigo> --output artifacts/intelligence-stage1-nova-execucao.json
.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_context tests.test_intelligence tests.test_intelligence_engine tests.test_atlas_sports_knowledge tests.test_commission tests.test_player_identity
```

Após a revisão de CT-01, os 86 testes focados passaram. Os três novos testes cobrem divergências nos metadados após reinício, troca do jogador no pedido salvo e reutilização de pareceres quando muda o segundo jogador ou sua identidade temporal.

Na rodada anterior, os 196 testes do frontend passaram e a verificação TypeScript confirmou o bundle. A suíte ampla executou 1.054 testes com 28 pulados e uma falha no teste de troca de autoridade, ao aguardar o servidor inicial. A mesma falha foi reproduzida na árvore limpa de `dcb6e2b`.
