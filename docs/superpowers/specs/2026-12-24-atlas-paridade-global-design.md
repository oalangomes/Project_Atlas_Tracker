# Atlas Intelligence · Paridade global de leitura e evolução da Comissão

**Estado** — Alcance global aprovado pelo usuário em 24/12/2026. Desenho proposto para execução posterior. Esta especificação complementa o [plano das Etapas 2 a 4](../../atlas-intelligence-implementation-plan.md), o [contrato de evidências](../../sports-mcp/response-contract.md) e a [matriz de verificação](../../atlas-intelligence-matriz-paridade.md). A Etapa 5 permanece suspensa.

## 1. O que significa equidade

Para cada pergunta esportiva de leitura permitida pelo Atlas, HTTP e Sports MCP devem conseguir obter o mesmo resultado de domínio, sob o mesmo corte, política efetiva, filtros e versão de cálculo. O sentido inverso também vale para produtos hoje exclusivos do MCP. A granularidade é **capacidade × variante × perfil de acesso**, incluindo listagem, detalhe, pesquisa, seleção, comparação, período, caminho de evidência e exportação textual aplicáveis. A coincidência de nomes das operações é insuficiente.

Toda capacidade entra no inventário, inclusive uma projeção esportiva dentro de um recurso misto. Conteúdo esportivo restrito requer um par autorizado e provas de recusa. Enquanto faltar o par ou o acesso necessário para testá-lo, permanece pendente. Não conceder permissões novas para fazer o teste passar. Binários, credenciais, controle de processos e comandos ficam fora da equivalência esportiva, com justificativa e teste negativo. O perfil remoto do Atlas mantém sua própria lista de acesso. O perfil da Comissão mantém a lista explícita de ferramentas, mesmo quando o catálogo completo oferece mais leituras.

A [rodada real](../../atlas-intelligence-homologacao-real-20261224.md) não identificou a versão carregada pelo HTTP. O registro de 2.774 taxas no H/187 é uma referência histórica. Uma versão diferente torna a comparação da versão atual inconclusiva. Um vazamento de acesso sempre reprova o controle de segurança. As 24 rejeições não permitem pontuar a qualidade de pareceres ausentes.

## 2. Desenho escolhido para o planejamento

| Alternativa | Benefício | Custo e decisão |
| --- | --- | --- |
| Serviço de leitura compartilhado em Python com dois adaptadores | Um cálculo e uma regra de seleção por produto. Mantém o MCP local independente da disponibilidade HTTP | Requer extração gradual das consultas que dependem de estado do servidor. Recomendada |
| MCP consumir HTTP | Reutiliza o servidor durante a execução | Introduz dependência de processo, porta, autenticação e versão. Prejudica o uso local independente |
| Manter duas projeções completas e testar diferenças | Menor mudança inicial | Duplica regras, filtros e correções. Útil apenas durante a transição |

O chamador autentica e limita o escopo. O núcleo recebe uma conexão de leitura já autorizada, um corte resolvido, filtros tipados e a política efetiva fornecida pelo host. Reutiliza os geradores existentes, aplica permissões antes de contagens, textos e cache, preserva fontes e produz o resultado esportivo. O HTTP conserva as rotas e formatos públicos. O MCP conserva schemas tipados, paginação, verificação de revisão e recibos. Nenhum adaptador executa outra requisição de rede para obter o resultado. Evitar uma rota genérica de execução de ferramentas, SQL arbitrário e acesso ao estado do processo por argumentos do usuário.

Não duplicar cálculos de `monthly_reports`, `report_player_statistics`, `comparison_metrics`, `player_comparison` ou `goalkeeper_metrics`. Compartilhar primeiro a seleção e a composição onde houver divergência comprovada. Conservar serviços já adequados. GETs capazes de aquecer cache persistente precisam de variante somente leitura na prova operacional. O MCP nunca aciona escrita como efeito de uma consulta.

## 3. Invariantes verificáveis

1. **Versão e corte.** Separar identificação do artefato carregado de identificação dos dados. Registrar o manifesto do código no início do processo, incluindo árvore local, versões de cálculo e opções de conteúdo. Impedir que um processo antigo pareça atualizado por reler arquivos atuais. Conferir workspace, autoridade publicada e anexada, carreira, clube, temporada, snapshot, sequência, data conhecida, hash de origem e revisões de fontes relevantes. Manter o identificador opaco de revisão por sessão. Invalidar composição, recibos e cache incompatíveis.
2. **Visibilidade.** A autorização determina clube, atleta, teto temporal, campos privados e acesso a documentos. Aliases e ocultação de atletas afetam busca, totalização, ordenação e texto. Não revelar jogador oculto por contagem, erro, referência ou trecho de Markdown. Diferenciar dado observado, reconstruído, simulado, manual e opinião registrada.
3. **Identidade e tempo.** Validar encarnação do atleta e identificação da partida no clube do corte. Impedir informação posterior em reconstrução histórica. Normalizar mês isolado, intervalo, união por partida, temporada e semestre civil. Uma comparação entre períodos exige intervalos disjuntos. Uma união sobreposta deduplica antes de agregar.
4. **Equivalência semântica.** Chaves, tipos, valor, unidade, população, denominador, amostra, precisão, origem, ordenação relevante, indisponibilidade e motivo. Comparar os conjuntos nos dois sentidos. Ausência, nulo, zero, falso e vazio são distintos. Operações confirmadas com o mesmo idioma e perfil também devem produzir o mesmo Markdown. Metadados de transporte seguem verificadores próprios. Toda exceção precisa de caminho exato, teste e motivo.
5. **Integridade.** Percorrer todas as páginas, validar partes, ordens, vínculos, recibos e ausência de duplicação. Provocar falhas apenas em testes controlados. Conferir valores com exemplos calculados independentemente do serviço comum. Não alterar o limite de 60 KiB da resposta MCP nem presumir que uma página representa o universo.
6. **Cobertura.** Todo novo GET, variante esportiva ou ferramenta deve ser classificado. O inventário inclui lacunas exclusivas de cada lado. Uma ausência de amostra real não vale como aprovação. Exibir contagens separadas por família, perfil e estado. Exigir zero capacidades esportivas sem par, zero divergências de domínio, zero violações de acesso e todas as provas obrigatórias concluídas para declarar paridade global.

## 4. Produtos que reduzem o custo da investigação

As seis operações propostas para a Comissão são contratos de intenção. Cada uma usa uma capacidade compartilhada acessível por HTTP e MCP. Preferir extensões compatíveis de ferramentas existentes quando a semântica permitir. Um resumo de elenco deve caber em uma consulta do agente e declarar elegíveis, omitidos e razões. O detalhamento continua consultável por fundamento. Ranking exige indicador, fonte, unidade e direção inequívocos. Não fabricar uma nota composta ou classificar uma amostra curta como confiável.

| Produto | Valor entregue ao treinador |
| --- | --- |
| Ranking por fundamento | Líderes, empates, amostras, exclusões e contraste entre total e produção por tempo |
| Comparação de jogadores | Dois atletas, mesmos filtros, diferenças calculadas e limites de comparabilidade |
| Dossiê individual | Uso, contexto, função, desempenho e referência aos detalhes por fundamento |
| Constância | Mediana, média e frequências cumulativas sobre notas válidas |
| Evolução de desempenho | Antes, depois e diferença com amostras independentes e unidades corretas |
| Contexto competitivo | GER dos participantes dos dois lados e cobertura por atleta ou por equipe, sem atribuição causal |

Preservar as 83 definições existentes e as distinções entre MatchStats, save, diferenças oficiais e contexto de goleiro. Classificação e confiabilidade conservam critérios próprios. O Atlas calcula as magnitudes, o Sports MCP entrega a evidência, o modelo seleciona as referências e interpreta. A Comissão publica apenas afirmações validadas.

## 5. Contrato, investigação e diagnóstico

Preservar as 17 operações existentes. Começar por síntese coletiva quando a pergunta tratar de um conjunto, aprofundar apenas lacunas e buscar contraprova pertinente. Consultas repetidas não ganham novos fatos. Manter os orçamentos iniciais de 8 chamadas, 16.384 bytes de evidências, 32 páginas e 512 KiB de fonte. Registrar separadamente tempo de modelo, leitura, finalização e validação quando mensuráveis.

Avaliar um contrato compacto versionado. Cada afirmação qualitativa deve indicar as referências escolhidas pelo modelo. O host pode expandir estrutura e formatar números já calculados. Não pode adivinhar referências, corrigir conteúdo, ocultar afirmação inválida, inverter comparações ou trocar a identidade. Preservar o leitor de edições anteriores e o caminho de pacote fixo. Uma rejeição não cria parecer aceito, decisão nem memória.

Diagnóstico padrão com fase, caminho conhecido, tipo, motivo, custo e correlação. A [política vigente](../../atlas-intelligence-stage-4.md) exclui valores e saída bruta rejeitada. Para auditoria integral da resposta final rejeitada, prever experimento separado, desligado por padrão, com autorização específica, minimização, acesso local, prazo e descarte definidos. Excluir raciocínio interno, credenciais e dados privados. Se não houver uma forma segura de capturar a resposta final, registrar a limitação.

## 6. Entrega e decisão

As frentes são inventário e prova, migração por domínio, produtos coletivos e investigação. Cada incremento precisa de uma prova por canal, uma contraprova, testes de compatibilidade e uma forma de voltar ao leitor anterior sem misturar edições. Testes de contrato e redação podem começar com casos sintéticos enquanto se resolve a identificação dos processos. A conclusão operacional depende da prova sobre o mesmo código e corte.

Executar os critérios [CU-03 e CT-01 a CT-08](../../atlas-intelligence-use-cases.md). Publicar separadamente equivalência, segurança, custo, aceite estrutural, integridade factual, qualidade esportiva e conversa. Preservar edições anteriores. Sem promoção automática de modelo nem avanço de etapa por taxa de acerto isolada.

**Limites de execução** — Este trabalho é de planejamento. Não alterar o H operacional, criar cópia ou workspace, executar captura, reiniciar serviços, instalar dependências, fazer commit, push ou merge. Uma execução autorizada posteriormente deve respeitar as mesmas restrições operacionais até orientação expressa em contrário.
