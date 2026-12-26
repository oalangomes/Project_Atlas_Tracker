# Homologação real — Atlas Intelligence, Sports MCP e Comissão Técnica

**Data da rodada:** 24/12/2026
**Veredito:** Etapas 2, 3 e 4 **não aprovadas** nesta rodada. **Não avançar à Etapa 5.**

## Resumo executivo

O H operacional ARGILA permaneceu no snapshot 187 durante toda a rodada. A prova longa atravessou uma varredura do watcher sem mudar o `data_version` observado; relatórios técnicos posteriores também confirmaram o mesmo corte. As oito famílias de fundamento e 83 indicadores estão no código; o inventário contém 17 operações.

Os controles de projeção dos fundamentos e de cortes históricos passaram. A comparação de relatórios observou que o MCP local entrega taxas, regularidade e contexto de força ausentes na rota nativa HTTP ativa. Porém, a versão do código carregada pelo servidor não foi identificada nesta rodada. O registro de estabilização anterior diz que esse serviço ainda não havia incorporado as alterações locais; portanto, esta divergência não prova defeito da implementação atual. A paridade da versão atual fica **não validada** até fixar a mesma revisão de código nos dois lados.

Os dois modelos locais foram executados pela Comissão real via OpenCode. O controle simples de clube e data passou nos dois. Nenhum parecer esportivo das 12 perguntas abertas foi aceito pelos verificadores; os erros incluíram orçamento excedido, referências inválidas, narrativa sem suporte e timeouts. As conversas encadeadas falharam antes de completar seus turnos. Portanto, esta rodada não demonstra competência esportiva dos modelos nem permite avaliar a retrospectiva como conversa concluída.

## Ambiente e corte

| Campo | Observação |
| --- | --- |
| Workspace | ARGILA, `ws_f5151a33099c` |
| Carreira/clube | Carreira 1, Plymouth Argyle (1929) |
| Temporada/data do jogo | Temporada 2, 10/01/2027 |
| Snapshot / sequência | H/187, sequência de importação 186 |
| Hash da fonte | `81e6046609d42635e5e3ede7411d79af9008e4e5ae69a0e5bf88f51c82a240d6` |
| Autoridade | H, época 2 |
| Watcher | Ativo antes e depois |
| MatchStats | revisão `ada4cf8119441dfe5dff521761559cb32ccfea78fb6b6873958948b9a7b91f63`; 106 exports, 98 vinculados, 8 pendentes |
| Snapshot | `import_status=degraded`; a ressalva foi preservada |
| OpenCode | 2.4.6 |
| Qwen | `qwen3.5:9b`, digest `6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7` |
| GPT-OSS | `gpt-oss:20b`, digest `17052f91a42e97930aa6e28a6c6c06a983e6a58dbb00434885a0cf5313e376f7` |

Os modelos foram consultados localmente, sem APIs externas ou pesos novos. A autoridade e o banco H foram abertos em modo somente leitura. Os artefatos e as edições temporárias ficaram fora do workspace operacional.

## Resultado técnico

| Caso | Resultado | Evidência |
| --- | --- | --- |
| Probe e estabilidade | **Aprovado** | 135 s; varredura de mídia avançou de 06:18:19Z para 06:20:19Z. `data_version` 2→2 na mesma conexão; revisão da sessão estável; contexto, elenco, partidas e detalhe responderam. Qualidade e relatório vieram `partial`. |
| Projeções | **Aprovado para as consultas executadas** | Cobertura, relatórios, perfil, inscrições, partida e cada uma das oito consultas de fundamento retornaram evidência vinculada ao corte. As consultas de fundamento preservaram fonte, amostra e minutos pareados. |
| Cortes históricos | **Aprovado para os vínculos consultados** | H/137 (30/08/2026) e H/184 (01/01/2027), mesmo clube e temporada; Mbandi permaneceu registrado na academia e Allen constou no profissional em H/184. Controle CT-04 aceitou 2,68 passes-chave/90 com 1.680 minutos e rejeitou a mesma taxa com 402 minutos. |
| Relatórios nativos HTTP × MCP local | **Não validado por diferença de versão** | Os jogos compartilharam os campos nativos; o MCP adicionou `strength`. Em jogadores, o endpoint HTTP ativo não devolveu `rates`, regularidade e contexto de força que o MCP local retornou. O recibo do MCP foi validado. O endpoint não expõe hash/build da implementação e o histórico do projeto registra que o serviço ainda não incorporara alterações locais. |
| Integridade de zero e ausência | **Parcial** | Projeções mostraram zeros observados com cobertura parcial separados de ausência. Não foi concluída uma varredura exaustiva de todo indicador e fonte. |
| Revisão / paginação / recibos | **Parcial** | A leitura longa preservou revisão e percorreu páginas; recibos de relatórios foram validados antes da divergência de conteúdo. Não houve prova integral de todas as combinações de paginação. |
| Fontes e denominadores | **Parcial** | O teste de projeção percorreu os oito fundamentos, com minutos pareados nas taxas retornadas. A auditoria integral da separação MatchStats, careerFile, officialDeltas e contexto de goleiro não foi concluída em todos os casos. |
| Operações e indicadores | **Inventário confirmado** | `OPTIONS` contém 17 operações; `RATE_GROUPS` contém 8 fundamentos e 83 indicadores. Inventário não equivale à execução bem-sucedida de cada operação com cada modelo. |

O executor registrava inicialmente qualquer chave extra como divergência de fixture. Foi corrigido para comparar os campos compartilhados e registrar campos exclusivos do MCP separadamente, mantendo o critério para valores comuns. O reteste expôs as diferenças de `statistics` nas linhas de jogador. Como a revisão do servidor não foi identificada, classifiquei a comparação como não validada, sem afrouxar o verificador. A mudança e os diagnósticos estão em [qualify_intelligence_live.py](../tests/qualify_intelligence_live.py).

## Modelos e perguntas esportivas

O controle factual simples (clube e data) concluiu nos dois modelos. C01 e a contestação sobre MacKenzie falharam antes de produzir parecer aceito. Na contestação, o controle independente encontrou quatro atuações, 277 minutos pareados e 75% de cobertura de MatchStats em dezembro; o modelo não recebeu esse resultado no prompt.

| Caso | Qwen 3.5 9B | GPT-OSS 20B |
| --- | --- | --- |
| 1. Participação e utilidade do MacKenzie | `invalid_narrative_references` | `unsupported_narrative` |
| 2. Produção ofensiva | `call_budget_exceeded` | timeout (120 s) |
| 3. Criação | `call_budget_exceeded` | timeout (120 s) |
| 4. Constância | `invalid_narrative_references` | timeout (120 s) |
| 5. Força dos adversários e companheiros | `evidence_budget_exceeded` | `missing_evidence` |
| 6. Laterais e soluções internas | `call_budget_exceeded` | `unsupported_narrative` |
| 7. Robertson | `call_budget_exceeded` | timeout (120 s) |
| 8. Defesa | `call_budget_exceeded` | `invalid_narrative_references` |
| 9. Goleiros | `call_budget_exceeded` | timeout (120 s) |
| 10. Variedade de passes do save | `invalid_narrative_references` | `missing_evidence` |
| 11. Novembro contra dezembro | `invalid_narrative_references` | `unsupported_narrative` |
| 12. Três decisões prioritárias | `unsupported_narrative` | timeout (120 s) |

Nenhuma das 24 respostas foi aprovada tecnicamente. Os verificadores recusaram as edições antes de publicar `result`; assim, o serviço não expôs respostas originais integrais para as tentativas rejeitadas. O rastro preserva consulta, ferramenta, parâmetros, referências, motivo e tempos. Nenhuma resposta foi reconstruída pelo avaliador.

### Conversa encadeada

O executor enviou os quatro turnos naturais e só abriria a retrospectiva após concluir a cadeia em H/137, comparando com H/184.

- Qwen: falhou no primeiro turno por `tool_trace_mismatch`; os três turnos dependentes e a retrospectiva foram bloqueados.
- GPT-OSS: falhou por `invalid_reference`; os turnos dependentes e a retrospectiva foram bloqueados.

Continuidade, reconsideração e retrospectiva: **não validadas**. Não houve turno fabricado.

### Pontuação independente

Escala de 0 a 5; zero significa “não demonstrado por uma resposta aceita”, não que uma conclusão esportiva tenha sido refutada. Para cada uma das 24 perguntas abertas, contrato técnico, integridade factual e qualidade esportiva recebem **0/5**, pois o fluxo não entregou parecer validado. As dimensões detalhadas recebem a mesma nota por ausência de evidência de resposta aceita:

| Dimensão | Qwen | GPT-OSS |
| --- | ---: | ---: |
| Autonomia investigativa | 0/5 | 0/5 |
| Escolha das ferramentas | 0/5 | 0/5 |
| Aproveitamento das estatísticas | 0/5 | 0/5 |
| Uso dos fundamentos | 0/5 | 0/5 |
| Uso de dados do save | 0/5 | 0/5 |
| Correção factual | 0/5 | 0/5 |
| Respeito à amostra e cobertura | 0/5 | 0/5 |
| Contextualização esportiva | 0/5 | 0/5 |
| Interpretação | 0/5 | 0/5 |
| Recomendação ao treinador | 0/5 | 0/5 |
| Clareza e objetividade | 0/5 | 0/5 |
| Continuidade conversacional | 0/5 | 0/5 |

Estas notas medem ausência de demonstração nesta bateria, não o conteúdo semântico das saídas rejeitadas, que o serviço não publicou.

## Diagnóstico e comparação

| Falha | Origem evidenciada |
| --- | --- |
| Campos novos MCP ausentes no relatório nativo HTTP | Revisão do servidor não identificada; divergência entre endpoint operacional e código local, sem prova de falha da mesma versão |
| `call_budget_exceeded`, `evidence_budget_exceeded`, timeouts | Orçamento e custo do fluxo agêntico; mais frequentes em diagnósticos amplos |
| `invalid_reference`, `invalid_narrative_references`, `tool_trace_mismatch` | Contrato JSON/validação e rastreio de ferramentas da Comissão/OpenCode |
| `unsupported_narrative`, `missing_evidence` | Validação factual e suficiência de evidência; falha atribuível ao modelo só após inspecionar o rastro de cada caso |

Não atribuo todas as rejeições ao modelo: há erros de contrato e limite do host, junto de respostas narrativas sem suporte. Os números históricos H/179 (57 fichas, 33 atletas com taxas, 2.774 taxas, 160 do save, 16 recibos; 212 testes Python e 199 frontend) não são comparação direta com H/187 e não substituem este resultado. A qualificação anterior do departamento também registrou expirações e rejeições; a rodada atual confirma que a presença das métricas não resolveu o aceite end-to-end.

## Parecer por etapa

- **Etapa 2 — Não aprovada; paridade da versão atual não validada.** As consultas de fundamento e projeções executadas passaram. A comparação atravessou duas versões possivelmente distintas, então falta repetir a equivalência com servidor/código fixados no mesmo SHA.
- **Etapa 3 — Reprovada.** Nenhuma das perguntas exploratórias gerou um parecer com integridade factual e utilidade esportiva demonstradas.
- **Etapa 4 — Reprovada.** Nenhuma conversa completou a cadeia nem chegou à retrospectiva válida.
- **Operação com Atlas ativo — Parcial.** Probe de 135 s aprovado no H/187; o conjunto completo de casos conversacionais não passou.
- **Etapa 5 — Não avançar.** Corrigir e homologar a paridade de relatório, validar o rastreio de ferramentas/referências e revisar limites de orçamento antes de repetir perguntas abertas. Não mexer nos prompts ou regras de negócio como atalho para esta rodada.

## Artefatos

Os JSONL preservam as sessões, recibos, consultas, argumentos, respostas expostas e falhas. O índice com tamanho e SHA-256 está em `%TEMP%\atlas-intelligence-homologacao-38943e75ad3d4470b6010a37f60c6792\indice.json`. `qwen-sports.jsonl` e `gpt-oss-sports.jsonl` guardam as 12 perguntas e a cadeia; `probe-approved.jsonl`, `projections.jsonl` e `history.jsonl` guardam os controles técnicos. O primeiro `probe.jsonl` também foi mantido para registrar a tentativa barrada pelo sandbox antes da autorização de leitura. O relatório anterior de estabilização em [atlas-intelligence-estabilizacao-luna.md](atlas-intelligence-estabilizacao-luna.md) havia registrado conferência de 2.774 taxas no H/187; esta nova rodada não contradiz essa contagem, mas não conseguiu reproduzir paridade ponta a ponta pela rota HTTP de versão não identificada.
