# Atlas Intelligence · Arquitetura da comissão técnica agêntica

**Estado** — A implementação começou pelo [contexto e pelas referências de comparação da Etapa 1](atlas-intelligence-stage-1.md). A referência técnica do protótipo é o [PR #30 em eb7b3e6](https://github.com/oalangomes/Project_Atlas_Tracker/tree/eb7b3e63006cdcfaa895ac9e5bef812e54c4af5e). O [guia do protótipo](atlas-intelligence.md) descreve o pacote fixo e o acesso à [investigação da Etapa 3](atlas-intelligence-stage-3.md) pelo serviço local. As decisões abaixo descrevem o alvo.

**Objetivo** — Ajudar o treinador a decidir, explicar as evidências de cada parecer e acompanhar o que mudou ao longo da carreira. A Comissão nativa continua disponível e serve de referência para comparação. O treinador conserva as decisões sobre o jogo.

[Casos de uso e aceite](atlas-intelligence-use-cases.md) · [Histórico dos ensaios](atlas-agentic-intelligence.md) · [Contrato Evolution](sports-mcp/response-contract.md)

## Experiência do treinador

A [Etapa 4](atlas-intelligence-stage-4.md) disponibiliza a conversa experimental na Comissão Técnica, com continuidade no corte, edição anterior consultável e retrospectiva explícita. Os demais acessos e horizontes da tabela descrevem a evolução prevista.

| Entrada | Resultado esperado | Continuidade |
| --- | --- | --- |
| Conversa livre | Responder a uma pergunta curta no contexto da discussão e do corte visível | Uma correção reabre as conclusões afetadas |
| Ação em Jogador, Elenco, Partida ou Relatórios | Investigar a entidade e o período selecionados | Voltar à evidência preservando carreira, data e origem |
| Fechamento solicitado | Mensal para ajustar o próximo ciclo, semestral para rever hierarquias, temporada para planejar o ano seguinte | Aprofundar um setor ou jogador sem perder o recorte |
| Acompanhamento | Listar hipóteses, decisões confirmadas e condições de revisão | Confrontar uma previsão com novas observações em outra edição |

O treinador pode pedir uma síntese, uma análise extensa, uma tabela ou texto corrido. A apresentação reutiliza os achados da edição. Uma mudança de pergunta, evidência ou corte pode exigir nova investigação. A geração automática em viradas de mês fica em aberto.

## Componentes e responsabilidades

```mermaid
flowchart TD
    U["Treinador"] <--> I["Interface Atlas"]
    I <--> S["Serviço de inteligência · sessão, corte, fila e revisão"]
    S --> A["Comissão Técnica · agente principal no OpenCode"]
    A <--> E["Competências por demanda · método Atlas e Sheffield"]
    A <-->|"Consultas autorizadas"| M["Sports MCP Evolution · leitura"]
    M <--> N["Leitores, métricas e relatórios nativos do Atlas"]
    N --> H["Carreira, snapshots, calendário e MatchStats em H"]
    S <-->|"Contexto elegível e publicação aprovada"| R["Histórico local e ai-memory"]
    S --> V["Verificação de escopo, fatos e fontes"]
    A -->|"Achados e parecer proposto"| V
    M -->|"Referências e cobertura"| V
    V -->|"Resultado e pendências"| S
```

O serviço fixa as permissões e o contexto antes de abrir a sessão. O agente escolhe a investigação dentro desses limites. A interface recebe a edição pelo serviço e permite conferir as fontes. Nenhuma ação do agente negocia, promove, escala, altera o save ou inicia ingestão.

### Do PR #30 ao desenho proposto

| Referência no protótipo | Preservar | Evolução proposta |
| --- | --- | --- |
| [Serviço](../atlas/intelligence.py) e [interface](../frontend/src/views_intelligence.ts) | Corte global, execução assíncrona, cancelamento, histórico, exportação e revisão de edições | Sessões com perguntas encadeadas, entrada pelas telas e acompanhamento |
| [Produtos](../atlas/intelligence_products.py) e [leitores](../scripts/atlas_sports_readers.py) | Projeções nativas, identidade, denominadores, proveniência e revisão entre páginas | Usar uma síntese inicial e permitir consultas complementares escolhidas pelo agente |
| [Catálogo Evolution](../scripts/atlas_sports_knowledge.py) | Operações de leitura, escopo e verificação de referências | Descobrir e acessar seções de relatórios gerados no recorte solicitado |
| [Execução OpenCode](../atlas/intelligence_engine.py) e [processo](../atlas/intelligence_process.py) | Modelo local identificado, isolamento, limites e tratamento de falhas | Substituir a restrição ao pacote fechado por acesso mediado ao Sports MCP. Validar por achado e adaptar o formato à pergunta |
| [Competências do departamento](../.opencode/skills/atlas-department/SKILL.md) e [biblioteca metodológica](sports-methodology-library.md) | Critérios por função, comparabilidade e limitações | Selecionar competências conforme a dúvida e confrontar pareceres divergentes |
| [Memória](../atlas/intelligence_memory.py) | Escopo por carreira e clube, identidade temporal, revisão e revalidação da edição de origem | Recuperar por assunto, autoria, validade e pergunta. Distinguir decisões do treinador e opiniões do agente |
| [Dossiê individual](atlas-intelligence-dossier.md) e [ensaios MCP](sports-mcp/evolution-qualification.md) | Contratos, exemplos datados e verificações de regressão | Comparar o resultado da investigação com o protótipo no mesmo corte e com a mesma pergunta |

Em `eb7b3e6`, o serviço do departamento consulta o MCP antes da inferência e instrui o modelo a usar somente os dados entregues. Os ensaios separados de acesso direto pelo OpenCode demonstraram chamadas específicas e também registraram lentidão e timeout. Ainda falta demonstrar a investigação completa com a experiência descrita aqui.

## Decisões de arquitetura

### D1 · Uma comissão com especialidades sob demanda

Uma pergunta pode atravessar escalação, base e mercado em poucos turnos. A Comissão Técnica conduz a conversa e responde pela síntese. Começar pelas competências no mesmo contexto reduz duplicação de consultas e custo local. Delegação independente fica condicionada a ganho demonstrável de cobertura ou qualidade diante do tempo e consumo adicionais. Se houver delegação, cada participante herda o mesmo escopo, permissões e orçamento compartilhado.

| Perfil do PR | Pergunta que justifica sua participação |
| --- | --- |
| Player Analyst | O que mudou na produção, nos atributos e na utilização deste atleta? |
| Match Analyst | Que evidência a partida oferece e como se compara ao histórico? |
| Squad Analyst | Há cobertura simultânea, minutos e alternativas reais para o calendário? |
| Tactical Analyst | Que função, lado e complementaridade explicam a comparação? |
| Scout Analyst | Que perfis internos, da base ou externos atendem à necessidade? |
| Sporting Director | Que opção concilia orçamento, sucessão, contratos e filosofia? |
| Comissão Técnica | Quais leituras convergem, onde divergem e qual decisão os dados sustentam? |

### D2 · Investigação com acesso restrito a evidências

O pacote fixo é reprodutível e continua útil como referência. Seu limite aparece quando a resposta depende de uma questão imprevista, como a falta de cobertura pela esquerda. A comissão deve poder escolher a próxima consulta a partir do que descobriu.

1. O serviço resolve a pergunta, o alvo e o corte. Quando houver duas interpretações com consequências distintas, pede somente o esclarecimento que falta.
2. O agente recebe o contexto elegível e uma visão inicial proporcional ao pedido. Identifica a decisão, as hipóteses concorrentes e as evidências que poderiam alterá-la.
3. Consulta operações permitidas do Sports MCP. Aprofunda uma lacuna relevante, contrasta explicações e registra as consultas e seus resultados. Uma resposta simples pode terminar sem nova consulta se já houver prova suficiente.
4. Encerra quando consegue justificar a decisão, quando as fontes se esgotam ou quando atinge um limite. Expõe o que ficou indeterminado. Uma falha de execução segue o tratamento do serviço.
5. O Atlas verifica os achados. A comissão apresenta diagnóstico, alternativas, recomendação e condição de revisão na extensão adequada ao pedido.
6. Uma correção conserva a edição anterior e identifica evidências e conclusões afetadas. A nova edição explica por que manteve ou mudou o parecer.

Permitir somente as operações esportivas necessárias, com os controles de campos privados do catálogo. O modelo não recebe credenciais, caminho do banco, terminal, acesso geral a arquivos ou rede adicional. Textos de relatórios, memória e anexos são evidências, sem autoridade para conceder permissões. Os limites de duração, consultas e volume de resposta são responsabilidade do serviço. Seus valores dependem de medição.

### D3 · Reutilizar os relatórios do Atlas pelo MCP

Reaproveitar os geradores de [desempenho](monthly-reports.md) e [evolução de atributos](player-attribute-reports.md), inclusive [seleção do período](../atlas/monthly_report_api.py) e [apresentação em Markdown](../atlas/monthly_report_markdown.py). O catálogo já oferece leituras mensais individuais, comparações e tática salva. A [Etapa 2](atlas-intelligence-stage-2.md) disponibiliza os relatórios completos e suas seções em `get_sporting_report`.

| Necessidade | Comportamento esperado |
| --- | --- |
| Descoberta | Informar tipos, recortes disponíveis, seções, meses parciais e lacunas no corte |
| Seleção | Mês, semestre civil, intervalo inclusivo ou temporada. Explicitar datas, competições e tratamento dos amistosos |
| Leitura | Começar pela síntese e buscar detalhe por seção, jogador ou mês. Permitir Markdown para leitura e itens estruturados para validação |
| Equivalência | Mesmo gerador, filtros, unidades, fontes e cobertura da tela. Em atributos, o filtro mensal restringe o detalhe. Cadastro e contrato referem-se ao corte |
| Consolidação | Identificar partidas por carreira e partida vinculada. Usar o agregado nativo ou parcelas disjuntas. Impedir dupla contagem entre relatórios sobrepostos |

Manter a semântica do [contrato de resposta](sports-mcp/response-contract.md) para estados, paginação, revisão e proveniência. Métricas e taxas vêm dos cálculos do Atlas. Se o produto nativo não sustenta um recorte, delimitar o parecer e registrar a lacuna. O [contrato de relatórios](sports-mcp/response-contract.md#relatorios-nativos) preserva o vínculo individual das operações anteriores.

### D4 · Tempo do jogo e tempo do conhecimento

Cada edição identifica workspace, carreira, clube, temporada, data no jogo, snapshot, sequência de importação, revisão dos dados, período analisado e entidades. Registrar também quando a informação passou a estar disponível. O número de um snapshot isolado e a data de publicação de uma conversa são insuficientes para ordenar acontecimentos.

| Modo | Evidência admissível | Exemplo histórico |
| --- | --- | --- |
| Atual | Corte visível selecionado. Indicar se existe corte mais recente. Resolver “hoje” antes de responder se houver conflito | Quem está disponível agora? |
| Histórico | Somente informação demonstravelmente conhecida até a decisão. Excluir correções, resultados e memórias posteriores | Ao negociar Robertson, havia justificativa para contratá-lo? |
| Retrospectivo | Dois cortes explícitos, com diagnóstico original reconstruído separadamente do desfecho | A contratação atingiu as expectativas da época? |

Um compromisso futuro já anunciado no corte pode integrar o planejamento. Seu placar posterior permanece excluído. Para reconstruir o que se sabia em agosto, filtrar agosto em um relatório produzido em janeiro pode trazer cadastro, contrato ou correções posteriores. Exigir o corte original ou prova equivalente de disponibilidade. Sem essa prova, oferecer leitura retrospectiva identificada ou declarar a limitação.

Trocar o seletor durante um trabalho preserva o escopo da edição em andamento. Uma nova pergunta em outro corte exige revalidação dos vínculos. Revisão de dados incompatível durante a consulta interrompe a composição. Nenhuma edição combina silenciosamente respostas de duas revisões. Comparações intencionais mantêm a proveniência de cada lado.

### D5 · Memória com autoria e validade

O histórico local conserva a edição e a revisão. A recuperação via ai-memory deve conferir a origem e respeitar o escopo temporal. As cinco conversas orientam os testes de produto. São exemplos de épocas diversas, sem importação automática como memória, preferência ou condição atual do Plymouth.

| Registro | Autoridade e validade |
| --- | --- |
| Filosofia e preferência de apresentação | Declaração confirmada pelo treinador, com escopo e vigência. Um pedido pontual de texto corrido vale para aquela entrega |
| Observação | Percepção do treinador sobre uma partida, um jogador ou um ciclo. Preservar a autoria mesmo quando a leitura divergir das estatísticas |
| Intenção | Plano declarado pelo treinador para uma ocasião ou período. A execução exige confirmação própria |
| Hipótese | Explicação provisória. Indicar as evidências que a sustentam e o que poderia confirmá-la ou refutá-la |
| Recomendação | Ação sugerida pela comissão, com justificativa, incertezas e condições para rever a proposta |
| Decisão confirmada | Escolha explicitamente confirmada pelo treinador. Aprovar a qualidade de um parecer não confirma a escolha |
| Acontecimento e reavaliação | Consultar a fonte nativa no corte posterior. Distinguir observação, cumprimento da intenção e efeito atribuído à decisão |

Publicar no ai-memory apenas edições aprovadas dos pareceres da comissão. Preservar autoria, origem, entidade, corte de conhecimento, intervalo de validade e vínculo com eventual correção. Recuperar somente registros pertinentes à pergunta. Uma atualização encerra ou revisa a validade anterior sem apagar o que se sabia na época. Uma decisão pode ser adiada ou nunca confirmada. Sem memória disponível, consultar a edição local elegível e declarar qualquer lacuna de continuidade.

### D6 · Validação e publicação

Cada achado factual liga a afirmação a entidade, indicador, unidade, período, cobertura, denominador quando aplicável, referência e revisão. Uma conclusão comparativa identifica os dois lados. O serviço verifica esses vínculos e o sentido da variação. A presença do mesmo número em outra linha do relatório é insuficiente.

Separar fato nativo, observação do treinador, inferência e recomendação. Uma interpretação admite alternativas e explicita o que poderia refutá-la. A qualidade esportiva continua sujeita à revisão humana. A apresentação pode variar sem alterar os dados, as ressalvas ou a autoria.

| Evento | Resultado esperado |
| --- | --- |
| Fonte válida com cobertura parcial | Restringir a conclusão, mostrar amostra e explicitar o efeito da lacuna |
| Evidência inválida ou escopo incompatível | Bloquear a publicação do parecer afetado e disponibilizar o motivo para revisão |
| Cancelamento, timeout, saída inválida ou modelo indisponível | Encerrar com estado identificável. Preservar o histórico anterior e impedir publicação como sucesso ou memória aprovada |
| Edição concluída | Permitir consulta, exportação e revisão. Preservar modelo, versão de método, referências e resultado da validação |

## Sequência de avaliação

Começar pelo [fechamento da janela](atlas-intelligence-use-cases.md#cu-03), com correção tática, alternativas da base e cenários de orçamento. Em seguida confrontar planejamento com fechamento mensal, auditar os dois horizontes mais longos e revisar a memória entre cortes. A ordem é uma proposta de avaliação. Não autoriza implementação, mudança de modelo, agendamento ou publicação.

Permanecem abertas a escolha do modelo local por evidência comparativa, a necessidade de processos especializados, os limites de execução, a política de retenção de falas confirmadas e a ativação de fechamentos automáticos. O [protocolo de aceite](atlas-intelligence-use-cases.md#aceite) define o que observar antes de promover qualquer experiência.
