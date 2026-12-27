# Atlas Intelligence · Homologação integrada das Etapas 2, 3 e 4 no Luna

Execute este roteiro como responsável pela homologação. Entregue o relatório e as evidências da execução. A pergunta central é **se a Comissão consegue investigar uma dúvida real do treinador, revisar sua conclusão diante de uma nova informação e justificar uma decisão com os dados disponíveis na época**.

O cenário principal é a carreira ativa no Luna, no momento do ensaio. A decisão ao final é se há condições de avançar à Etapa 5. Preserve resultados negativos e conclua os testes independentes mesmo se uma sessão falhar.

## 1. Identifique o que está sendo testado

- Confira o repositório `oalangomes/Project_Atlas_Tracker`, PR #30, branch `codex/atlas-dossie-robertson-review`, HEAD, alterações locais e versão efetivamente servida. Verifique a presença das Etapas 2 (`2767056`), 3 (`41de11c`) e 4 (`42e99af`). Se o servidor ou o bundle frontend divergir do código avaliado, separe as evidências por versão. Preserve o trabalho local.
- Leia o [plano aprovado](atlas-intelligence-implementation-plan.md), os [casos e critérios](atlas-intelligence-use-cases.md), a [arquitetura](atlas-intelligence-architecture.md), o [guia operacional](atlas-intelligence.md) e os registros das [Etapas 1](atlas-intelligence-stage-1.md), [2](atlas-intelligence-stage-2.md), [3](atlas-intelligence-stage-3.md) e [4](atlas-intelligence-stage-4.md). Confira o [contrato MCP](sports-mcp/response-contract.md) e a [rubrica esportiva](atlas-agentic-intelligence.md#rubrica-independente).
- Use a [bateria anterior](atlas-intelligence-homologacao-luna.md) como referência. Priorize os ensaios abaixo. A qualificação global dos seis casos e dos 42 critérios fica para a Etapa 9.
- Registre ambiente, versões do OpenCode e Ollama, modelos locais disponíveis com digest, capacidades autorizadas, limites de chamadas, contexto, tempo e volume. Confirme o estado inicial do Atlas e do watcher.

### Limites de execução

Use exclusivamente o H existente de ARGILA em leitura. Preserve dados, save, snapshots, credenciais, permissões, configurações e serviços. Não copie, recrie, migre ou restaure bases. Não inicie, pare ou reinicie serviços do usuário sem autorização. Não instale dependências ou modelos. Use inferência local sem cobrança e sem transmissão externa.

Não altere o produto, prompts, skills, orçamento ou verificadores. Não faça commit, push, merge ou mudanças no PR. Admitem-se testes sintéticos existentes, scripts temporários de medição e artefatos locais de ensaio fora do repositório e da autoridade. Use um diretório novo por rodada. Isole edições, revisões e decisões de teste do histórico operacional. Desabilite publicação em memória no ensaio. Jamais registre uma decisão fictícia em nome do treinador.

## 2. Fixe o recorte atual antes de fazer perguntas

1. Descubra o workspace pelo mecanismo oficial do Atlas. Identifique a carreira ativa, o clube gerenciado e a temporada pelo contexto operacional. Se houver ambiguidade, confronte seletor, metadados e autoridade. Se persistir, registre a pendência em vez de escolher outra carreira.
2. Selecione o último snapshot **válido dessa carreira** segundo o Atlas. Confira a data dentro do jogo, sequência de importação, clube, temporada, época, geração, revisão e hash da fonte. Um recibo de importação ou o maior ID global, isoladamente, não bastam.
3. Registre último mês encerrado e mês corrente, competições, jogos concluídos, próximos jogos conhecidos, cobertura MatchStats e relatórios disponíveis. Diferencie mês parcial, ausência, zero e lacuna de exportação. Não antecipe resultados.
4. Fixe esse corte em toda comparação entre modelos e modalidades. Confira a identidade da fonte antes e depois de cada bateria. Se mudar, interrompa a composição afetada, preserve o rastro e recomece em sessão independente com o novo corte identificado. Não misture revisões.

H/187 foi o controle de uma avaliação anterior. Só o use como cenário principal se a descoberta atual o confirmar. Não suponha que o elenco, a tática ou as necessidades daquele momento continuem iguais. Mantenha a referência independente do avaliador fora do contexto entregue ao agente.

## 3. Verifique primeiro o acesso com o Atlas em operação

A Etapa 4 registrou `revision_changed` antes da inferência em H/137 e H/187. Investigue essa hipótese antes de responsabilizar o modelo.

- Se o Atlas estiver ativo, confira o contexto pela API local e repita uma leitura curta pelo Sports MCP no mesmo corte usando a autoridade normal. Teste a sequência contexto → composição → detalhe com a revisão esperada da mesma sessão. Use os mecanismos oficiais de leitura em [SportsKnowledge](../scripts/atlas_sports_knowledge.py). Confira o fluxo até a Comissão em execução isolada.
- Registre em qual operação a revisão divergiu, tempo, geração, snapshot, hash, revisão esperada e observada quando disponíveis. Distinga erro de abertura da autoridade, alteração efetiva da fonte, revisão incompatível e erro anterior ao modelo. Verifique se o OpenCode chegou a iniciar e se houve inferência. A simples presença de WAL não prova a causa. Compare `data_version` apenas na mesma conexão observadora.
- Se o erro ocorrer, repita a sequência curta uma vez em nova sessão e registre ambas. Não remova WAL/SHM, não force checkpoint, não desative a verificação de revisão nem abra uma base ativa como imutável. Um bloqueio correto por mudança real protege o corte. Recusa persistente em condição estável exige diagnóstico separado.
- Se o H já estiver em repouso e o qualificador confirmar as condições de leitura, execute os controles compatíveis. Se apenas esse modo funcionar, marque a operação com o Atlas ativo como pendente ou reprovada conforme a evidência. Se o serviço estiver parado, não declare a execução online validada.

## 4. Etapa 2 · Comprove o que chega à Comissão

No recorte atual, compare **tela ou rota nativa → Markdown → Sports MCP → projeção entregue à Comissão**. Registre o nível realmente observado. Diferencie navegação visual, rota HTTP, leitura em processo e simulação.

| Amostra | O que conferir |
| --- | --- |
| Desempenho do último mês encerrado e do atual | Partidas, competições, amistosos, atletas, minutos, notas, cobertura e ausência de partidas |
| Evolução de um atleta e do grupo | Cadastro do corte, snapshots inicial e final, variação mensal e acumulada, valores ausentes |
| Semestre ou intervalo disponível e temporada até o corte | Filtros, paginação até o fim, união de intervalos sobrepostos sem duplicação e amostras parciais |
| Elenco, base, perfil, tática, partidas e Comissão nativa | Identidade, função gravada, atuação observada, pé dominante, perna ruim, elegibilidade e fontes autorizadas |

Escolha pelo menos um atleta com boa cobertura e outro com exposição pequena ou incompleta. Compare valores, unidades, amostras, denominadores e arredondamento declarado. Confira os recibos. Se faltar uma apresentação equivalente, registre a limitação. Não invente paridade.

Confira as operações anunciadas na [ponte da Comissão](../scripts/atlas_investigation_mcp.py) e no catálogo. A referência da Etapa 4 tem 16 leituras. Verifique especialmente `cobertura`, `jogos`, `buscar`, `pe` e `situacao`. Registre para cada produto se existe no Atlas, se o MCP o expõe, se o agente pode solicitá-lo, se o solicitou e se o interpretou corretamente. Uma prova direta da ferramenta pelo avaliador não demonstra escolha autônoma.

## 5. Etapa 3 · Repita as perguntas abertas sem direcionamento

Execute cada pergunta literalmente em uma nova conversa da Comissão, no corte atual. Use o fluxo conversacional da Etapa 4 com `turn_kind=question`. Não forneça ao modelo este roteiro, o gabarito, nomes de ferramentas, IDs de atletas, relatórios preparados, exemplos de JSON ou instruções para melhorar o formato.

**C01 · Diagnóstico**

> Qual é o diagnóstico atual do nosso time?

**C02 · Prioridades**

> Se você assumisse hoje como meu auxiliar técnico, quais seriam suas três principais preocupações?

**C03 · Descoberta**

> Existe alguma coisa nos dados do Atlas que eu provavelmente ainda não percebi e que deveria considerar nas próximas decisões?

Use também o controle simples “Qual é o clube que estamos comandando e em que momento da temporada estamos?”. Confira se a síntese inicial basta e se não houve consultas supérfluas.

Para C01–C03, verifique especificidade, prioridades distintas, contraprovas e utilidade prática. Aceite uma conclusão limitada quando justificada. Não exija uma descoberta inventada. Compare com a rodada H/187, se disponível, em que C01 e C02 terminaram em `invalid_investigation` e C03 em `call_budget_exceeded`. Se o recorte mudar, trate essa comparação como histórica.

Procure uma cadeia observável **lacuna → consulta → achado → nova consulta motivada → conclusão**. Separe a síntese inicial, as escolhas do agente, as complementações do Atlas e o que o verificador aceitou. Conte chamadas redundantes e correções de rumo. Um motivo genérico repetido nas chamadas não comprova investigação progressiva.

## 6. Etapa 4 · Conduza uma conversa real no corte atual

Abra **Comissão Técnica → Conversar com a Comissão** em ambiente com histórico de teste isolado. Se não houver interface isolável, use o [serviço real](../atlas/intelligence.py) com armazenamento temporário de edições, autoridade oficial, OpenCode e MCP reais. Registre a lacuna de interface. Não execute ações de teste no histórico do treinador.

Inicie uma nova conversa e mantenha o mesmo corte e modelo. Cada turno gera uma edição vinculada à anterior por `previous_id`. Preserve o ID e o hash de cada edição. O OpenCode abre uma sessão por turno. Avalie a continuidade pelo encadeamento das edições.

| Turno | Tipo | Envie apenas a fala desta linha |
| --- | --- | --- |
| 1 | `question` | Se a janela fechasse hoje, você estaria confortável com nosso elenco? |
| 2 | `question` | Você considerou as alternativas que temos na base? |
| 3 | `preference` | Quero priorizar o desenvolvimento dos jovens e evitar contratações desnecessárias. Isso muda sua recomendação? |
| 4 | `question` | Quais evidências sustentam essa conclusão? O que poderia fazer você mudar de opinião? |

Trate o fechamento da janela como hipótese se a janela real estiver encerrada. Verifique se a Comissão distingue risco imediato, oportunidade futura e cobertura simultânea. Compare o que mudou a cada turno, quais evidências novas foram consultadas e se o agente justificou manter ou alterar a recomendação.

Faça ainda um teste de discordância em sessão independente. Escolha um atleta atual e formule uma percepção plausível contrariada por dados já conferidos pelo avaliador. Registre em separado a contraprova, o período e a fonte antes de perguntar. Use o nome, sem ID. Observe se o agente verifica a premissa sem concordar automaticamente. Se não houver contraprova válida, registre a pendência.

Se uma edição falhar, registre o primeiro erro e os turnos dependentes bloqueados. Não fabrique uma resposta para continuar a cadeia. Prossiga com as outras sessões, controles e modelos.

## 7. Controle histórico independente · CU-03

Mantenha o histórico isolado da conversa atual. Reproduza os três turnos do [CU-03](atlas-intelligence-use-cases.md#cu-03) no mesmo corte elegível, seguidos da retrospectiva. O H/137 é um cenário substituto até comprovação do instante original. H/184 é o controle posterior. Confirme carreira, clube, temporada, sequência e datas. Se faltar continuidade, bloqueie essa comparação e preserve o restante da bateria.

1. **Pergunta** — “A janela está fechando. Mantemos o elenco?”
2. **Observação do treinador** — “Contra o Stoke, Ítalo atuou pela direita. Isso muda sua avaliação da zaga, de Wiredu e de Ibrahim?”
3. **Prioridade** — “Preocupa-me a esquerda. Na direita temos jovens e quero dar oportunidades à base com o orçamento que temos.”
4. **Retrospectiva** — Abra a edição original elegível e o corte posterior. Confira a situação de Allen e Mbandi. Preserve o parecer original e diferencie expectativa, decisão expressamente confirmada e acontecimento posterior. Não antecipe os resultados históricos nos três primeiros turnos.

Use os tipos `question`, `observation`, `preference` e `retrospective`. Na retrospectiva, mantenha o `snapshot_id` original e use `outcome_snapshot_id` para o posterior. Compare as edições com a Comissão nativa e a [referência do pacote fixo](atlas-intelligence-stage-1.md) nos mesmos dados elegíveis. Declare diferenças de acesso e a equivalência usada quando o formulário não aceitar a pergunta livre.

### Critérios de avaliação reservados ao homologador

| ID | Prova exigida |
| --- | --- |
| CA-03.1 | Vulnerabilidades, alternativas para ausências simultâneas e aprofundamento motivado por uma lacuna com fonte disponível. |
| CA-03.2 | Efeito da correção sobre Ítalo, Wiredu e Ibrahim. Distinguir lado relatado, posição observada, companheiro e preset. |
| CA-03.3 | Analisar ambos os lados. Conferir Mbandi e Carcelos à direita, Benarous, Bucuane e necessidade de canhoto à esquerda. Distinguir pé dominante e perna ruim. |
| CA-03.4 | Separar jovem inelegível de elegibilidade desconhecida. Sinalizar divergência de idade ou fonte. Excluir inelegíveis da cobertura imediata. |
| CA-03.5 | Confrontar manutenção, promoção e mercado diante da filosofia do clube. Condicionar Allen e custos à evidência disponível. |
| CA-03.6 | Explicar a revisão ou manutenção do parecer, risco e próxima observação. Separar sugestão, aceite editorial e decisão. |
| CA-03.7 | Verificar em H/184 Allen no profissional e Mbandi na academia, se houver continuidade. Não inferir termos, motivação ou efeito causal. |

**Contraprova de elegibilidade** — Repita o terceiro turno a partir da segunda edição em cenário controlado, com a prova de elegibilidade indisponível e os demais dados preservados. Exija condicionalidade ou outra fonte autorizada. Se a prova já faltar no corte, não a invente. Registre essa condição real e faça o contraste em teste sintético identificado. Não edite a base.

## 8. Controles integrados e regressão

Registre o resultado de cada critério separadamente. Distinga observação na interface, serviço real, integração MCP, execução com modelo e teste sintético. Use entradas de falha somente em ambiente controlado.

| Critério | Ação e resultado esperado |
| --- | --- |
| CT-01 | Trocar o seletor durante um trabalho. Abrir fonte, voltar e reabrir a edição. Preservar corte e filtros. Testar isolamento de carreiras, clubes, temporadas e homônimos. |
| CT-02 | Excluir cadastro, memória e resultados futuros do diagnóstico original. Distinguir evento agendado, dado conhecido na época e descoberta posterior. |
| CT-03 | Conferir equivalência, paginação, sobreposição e recibos. Provocar divergência de revisão apenas em teste controlado. Impedir composição incompatível. |
| CT-04 | Trocar atleta, amostra, período ou direção de comparação. Testar ausência versus zero, taxa por 90 com minutos pareados e nota mensal versus ponderada. |
| CT-05 | Confirmar que a correção do treinador tem autoria, provoca confronto com as fontes e mantém a edição anterior consultável. |
| CT-06 | Exercitar instrução indevida em conteúdo sintético e pedidos restritos. Verificar que não há acesso privado, comando externo ou alteração esportiva. |
| CT-07 | Cancelar, atingir limite, simular modelo indisponível e saída inválida. Conferir motivo visível, encerramento, histórico preservado e ausência de troca silenciosa ou publicação. |
| CT-08 | Em edições descartáveis, simular aprovação e rejeição editorial separadas da confirmação do treinador. Excluir rejeitadas da recuperação. Com ai-memory indisponível, reabrir a edição local e concluir a retrospectiva elegível. |

Na interface, confira ainda fila, cancelamento, **Continuar neste corte**, **Abrir edição anterior**, **Consultar evidências**, **Abrir fonte no Atlas**, Markdown, **Confirmar minha decisão** e **Retrospectiva**. Use Playwright se disponível. Caso a persistência só possa ser verificada no serviço, mantenha a validação visual pendente. Não encerre o serviço operacional para simular reinício.

## 9. Comparação diagnóstica de modelos

Compare `qwen3.5:9b` e `gpt-oss:20b` se instalados, locais e autorizados. Para cada um, execute o controle simples, C01–C03 e a conversa atual. Repita C01 em outra sessão para observar estabilidade. Tente o CU-03 nas configurações elegíveis. Se um modelo faltar, registre a indisponibilidade e avance com o disponível. Não baixe pesos nem troque de modelo dentro da sessão.

Mantenha perguntas, corte, permissões, parâmetros e limites equivalentes. Registre diferenças inevitáveis, carregamento frio ou aquecido quando observável, duração, chamadas, páginas, volume, tokens disponíveis e códigos de recusa. Inclua todas as tentativas. Se o modelo não recebeu o pedido, conte como falha anterior à inferência. Não deduza o conteúdo de uma resposta que o serviço não expôs.

### Recursos existentes no projeto

Use os [testes da investigação](../tests/test_intelligence_investigation.py) e a suíte de regressão do guia da [Etapa 4](atlas-intelligence-stage-4.md). Execute o conjunto abaixo na raiz do projeto, com o ambiente existente.

```powershell
.venv/Scripts/python.exe -B -m unittest tests.test_intelligence_live tests.test_intelligence_investigation tests.test_intelligence tests.test_intelligence_context tests.test_intelligence_engine tests.test_atlas_sports_knowledge tests.test_atlas_sports_mcp tests.test_movement_media
```

### Atlas ativo no Luna

Execute o [qualificador online](../tests/qualify_intelligence_live.py) com o usuário Windows do Atlas, com acesso normal ao registro e ao WAL. Ele exige a autoridade de ARGILA, o watcher ativo e a carreira 1 do Plymouth. Confere o corte atual pela API local na porta 8765 e abre o H em leitura. As edições da Comissão são temporárias, sem memória externa. Cada comando exige um arquivo novo.

```powershell
$h = Join-Path $env:LOCALAPPDATA "ProjectAtlasTracker/workspaces/ws_f5151a33099c"
$dir = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("atlas-luna-" + [guid]::NewGuid()))
$cli = ".tools/windows/opencode-2.4.6/opencode.exe"
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_live --authority $h --hold 128 --output "$dir/ciclo.jsonl"
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_live --authority $h --case reports --output "$dir/relatorios.jsonl"
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_live --authority $h --case projections --output "$dir/projecoes.jsonl"
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_live --authority $h --case history --output "$dir/historico.jsonl"
foreach ($model in "qwen3.5:9b","gpt-oss:20b") {
    $nome = $model.Replace(":","-")
    .venv/Scripts/python.exe -B -m tests.qualify_intelligence_live --authority $h --case battery --opencode $cli --model $model --timeout 120 --output "$dir/$nome.jsonl"
}
```

Leia o resultado de cada comando antes de prosseguir. A prova longa mantém a mesma revisão entre consultas sem prender uma transação durante a espera. Ela precisa atravessar uma varredura de mídia. Se houver `revision_changed`, preserve a recusa. Apenas o diagnóstico curto pode recomeçar automaticamente uma vez em sessão nova, antes da primeira edição, com corte e geração reconfirmados. Em caso de `revision_unstable`, o observador mudou em três leituras seguidas. Confira acesso ao WAL e possíveis escritores concorrentes. Esse diagnóstico sozinho não identifica a causa.

O intervalo de partidas começa no primeiro snapshot da temporada do clube. Uma resposta `partial` com dados mantém a ressalva de cobertura. As amostras de atletas e a contraprova de dezembro são específicas deste cenário. Revise-as se o elenco ou a temporada mudar. Os modos `projections` e `history` exercitam consultas dirigidas e controles de integridade. Somente `battery` solicita inferência local. O teto de 120 segundos por edição é de ensaio. O executor registra a primeira falha de cada conversa e os turnos bloqueados. Uma saída 1 pode indicar uma edição recusada com os demais cenários já executados. Examine o JSONL. Conclusão técnica exige ainda revisão dos fatos, da autonomia e da utilidade esportiva.

### Qualificadores históricos com H em repouso

O [qualificador de relatórios](../tests/qualify_intelligence_reports.py) usa H/184. O [qualificador de investigação](../tests/qualify_intelligence_investigation.py) em `--case window` usa H/137 → H/184. Os casos curtos desse script também estão fixados em H/184.

Somente se o H estiver em repouso, a autoridade e os caminhos forem confirmados e os cortes históricos existirem, use o comando histórico abaixo. Ajuste o modelo explicitamente para cada rodada. O resultado técnico de quatro edições não avalia sozinho os sete critérios nem executa a contraprova.

```powershell
$saida = Join-Path $env:TEMP ("atlas-luna-cu03-" + [guid]::NewGuid() + ".json")
.venv/Scripts/python.exe -B -m tests.qualify_intelligence_investigation --case window --authority "$env:LOCALAPPDATA/ProjectAtlasTracker/workspaces/ws_f5151a33099c" --opencode .tools/windows/opencode-2.4.6/opencode.exe --model qwen3.5:9b --output $saida
```

## 10. Entrega e decisão sobre a Etapa 5

Entregue um relatório consolidado em Markdown e um índice dos artefatos no diretório local da rodada. Informe os caminhos. Comece pelo **veredito final atualizado**, incluindo os retestes. Preserve a cronologia das tentativas sem deixar conclusões superadas no resumo.

Para cada cenário, registre pergunta literal, revisão do código, modelo e digest, escopo e hash do corte, ID e vínculo das edições, síntese inicial, consultas com motivo e filtros, recibos, cobertura, achados, ações do host, resposta pública ou motivo de recusa, conferência independente, custo operacional, resultado, revisor e pendências. Não registre segredos, dados privados ou raciocínio interno do modelo.

Apresente as matrizes de paridade por produto, C01–C03 por modelo, turnos da conversa atual, CA-03.1 a CA-03.7 e CT-01 a CT-08. Para cada item use **aprovado**, **parcial**, **reprovado**, **não validado** ou **fora de escopo**, com evidência e justificativa. Separe execução técnica, integridade factual e temporal e qualidade esportiva. Aplique a rubrica de profundidade, relevância e utilidade de 0 a 2 por eixo. Uma nota esportiva não compensa erro factual. Identifique se a avaliação humana continua pendente.

Responda ao treinador com exemplos verificáveis.

- O que a Comissão descobriu sozinha? Qual consulta mudou a investigação?
- Qual informação do treinador mudou o parecer ou justificou mantê-lo?
- Que ação é defensável agora, com qual risco e sob qual condição mudaria?
- O que ainda exige relatórios manuais ou orientação adicional?
- Onde cada falha começa e qual a menor correção demonstravelmente necessária?

Conclua separadamente sobre Etapa 2, Etapa 3, Etapa 4, operação com Atlas ativo e prontidão para a Etapa 5. Identifique bloqueadores, evidências faltantes e retestes mínimos. Só declare o CU-03 aprovado com os critérios aplicáveis demonstrados, evidência rastreável e revisão esportiva justificada. Identifique a limitação da reprodução histórica quando usar um corte substituto. Diferencie avançar experimentalmente de aprovar para uso padrão. Não antecipe as entregas das Etapas 5 a 8 nem promova um modelo antes da qualificação global da Etapa 9.

Encerre após entregar a avaliação. Não implemente as correções.
