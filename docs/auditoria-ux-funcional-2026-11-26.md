# Auditoria de UX e análise esportiva do Atlas

> **Auditoria histórica:** a revisão seguinte e as entregas de 28–30/11 estão na [auditoria de 27/11](auditoria-ux-funcional-2026-11-27.md). Prioridade, estado e pendências atuais estão no [backlog consolidado de 01/12](backlog-consolidado.md). As contagens e lacunas abaixo pertencem ao corte auditado.

**26/11/2026 · Atlas v1.2.7 · revisão `78307ed`**

O Atlas já tem dados suficientes para acompanhar uma carreira no FC26 e tomar as decisões mais comuns entre partidas. A melhor evolução é oferecer caminhos curtos para **ver o próximo jogo, entender o último resultado, comparar jogadores e acompanhar a temporada**. O projeto esportivo proposto é de consulta, com dados lidos do FC26 e cálculos do Atlas. Diário, formulários, coleta visual e preenchimento manual de lacunas ficam fora da experiência proposta.

## Base verificada

Consultei o frontend e os contratos da revisão indicada, o SQLite do workspace ARGILA em modo somente leitura e a fonte local já usada pelo leitor de posse do Atlas. O corte é **Plymouth Argyle, carreira 1, temporada 2025/26, snapshot 113, data no jogo 20/03/2026**. As quantidades abaixo descrevem esse corte. O serviço local estava indisponível durante esta revisão. O inventário de telas vem do código e os números vêm das consultas e serviços executados diretamente no banco. A suíte do repositório passou com **225 testes**. [Menu atual](../atlas/static/index.html#L20) · [Rotas de leitura](../atlas/server_http.py#L288) · [Contrato de evidência](../atlas/metric_evidence.py)

| Área | Evidência observada |
| --- | --- |
| Calendário e placar | **55 jogos concluídos**, em cinco competições, e **12 agendados**. Último resultado no corte foi Plymouth **1 × 0** Stevenage, em 17/03. Próximo compromisso era Huddersfield, em 21/03. |
| MatchStats | **50 de 55** partidas com detalhe elegível. Os nove indicadores coletivos do MatchStats no contrato, entre eles NPK-xG, xG derivado, xA e finalizações, estavam disponíveis para o Plymouth nesses 50 jogos. Cinco ficaram sem export detalhado elegível. |
| Ficha detalhada | Plymouth × Stevenage, fixture `1707`, export `53`. O serviço retornou 30 linhas de participantes, finalizações **4 × 0**, NPK-xG **0,93 × 0,00**, e formações iniciais estimadas com níveis diferentes de precisão. |
| Ficha básica | Plymouth × Huddersfield de 11/02, fixture `305786`. O snapshot tem placar e 16 registros com nota e minutos. O serviço não encontrou MatchStats elegível. Esse é um caso de tela útil com dados básicos. |
| Rotação | **50 jogos** com XI identificável pela regra da rotação. **45 comparáveis** ao jogo imediatamente anterior da mesma temporada, em grupos de 15 com 8–11 titulares mantidos e 30 com 0–7. Dez excluídos. O contexto de força pré-jogo estava disponível nos 55. |
| Elenco e base | **30** vínculos do elenco profissional no snapshot, **16** cadastros da base e **34** registros de contrato associados ao clube. Contratos e vínculos têm universos próprios. |
| Relatórios | Consolidado com **55 jogos, nove meses e 61 atletas no universo do período**. Março tinha três jogos, todos detalhados, e estava em andamento. O semestre jan–jun tinha 20 resultados e 18 exports elegíveis. O Markdown de março foi gerado em memória pelo serviço existente. |
| Posse pelo save | **Validada e liberada no Atlas**, conforme confirmação do usuário. Na leitura direta da auditoria, o leitor vinculou ao fixture de Plymouth × Stevenage o registro de **46% × 54%**. Esse exemplo confirma a evidência daquele jogo. A cobertura de toda a temporada precisa ser medida por partida. |

O aviso de importação degradada no snapshot é de valores de lucratividade de equipes. A disponibilidade esportiva foi avaliada por fixture e campo. A leitura da posse refere-se ao último jogo que cada save ainda retém. Uma temporada anterior só ganha esse campo onde houver um registro elegível preservado. [Leitor de posse](../atlas/fc26_save_possession.py) · [Watcher](../atlas/watcher.py#L46) · [Leitura de partidas](../atlas/match_stats.py#L522)

## Inventário das telas atuais

| Grupo atual | Tela | O que entrega hoje | Destino proposto |
| --- | --- | --- | --- |
| Carreira | Visão geral | Clube, sequência recente, próximos jogos, competições, destaques e snapshots. | **Início**. Foco no próximo jogo e no último resultado. |
| Carreira | Linha do tempo | Eventos reconstruídos da carreira, com fontes importadas, derivadas e legadas. | **Temporada › Histórico**, com apenas eventos de fonte elegível. |
| Carreira | Dados históricos | Interface de edição de temporadas, competições, estatísticas e movimentações antigas. | Fora da navegação esportiva proposta. |
| Partidas | Central de partidas | Próximo compromisso, resultados recentes, próximos jogos e estado das competições. | **Partidas**, com atalhos no Início. |
| Partidas | Calendário | Próximos jogos, filtros e fichas. | **Partidas › Calendário**. |
| Partidas | Resultados | Jogos concluídos, placar, competição e selo de detalhe. | **Partidas › Resultados**. |
| Partidas | Competições | Competições detalhadas do jogo e ligas simuladas pelo Atlas. | **Temporada › Competições**. Competição e mundo simulado com origem identificada. |
| Elenco | Elenco | Lista, posição, GER/potencial, produção, indicadores do Atlas e ficha. Já tem prévia de leitura rápida. | **Elenco › Profissional**. |
| Elenco | Contratos | Valores importados, estrutura salarial e lista de contratos. | **Elenco › Gestão › Contratos**. |
| Elenco | Transferências | Histórico derivado e registros legados por temporada. | **Elenco › Gestão › Movimentações**. Eventos observados e mudanças de vínculo. |
| Elenco | Empréstimos | Entradas, saídas, prazos disponíveis e histórico. | **Elenco › Gestão › Empréstimos**. |
| Elenco | Base FC26 | Cadastro de academia, desenvolvimento e áreas de plano/relatório. | **Elenco › Base**. Cadastro e trajetória observada. |
| Análises | Comissão técnica | Perfis, forma, comparação por posição, evidências e interpretação de IA. Já está também dentro de Análises. | Estatísticas em **Desempenho** e **Elenco**. Texto gerado na ficha ou no relatório correspondente. |
| Análises | Análises | Visão geral, dados de partidas, rotação, comissão, elenco e comparação entre temporadas. | **Desempenho**, com equipe, jogadores e rotação. Comparação histórica em Temporada. |
| Análises | Recordes | Marcas de partidas, jogadores, sequências e movimentações. | **Temporada › Recordes** para dados com origem elegível. |
| Análises | Relatório da temporada | Resumo, semestre, competições, elenco, transferências, prêmios e qualidade. Oferece impressão/PDF e resumo em CSV/PNG. | **Temporada › Relatórios**. Mês, semestre e temporada com recorte explícito. |
| Análises | Comparar snapshots | Variação de elenco, desenvolvimento, contratos, placares e estatísticas. | **Temporada › Histórico › Comparar datas**. |
| Análises | Snapshots | Histórico de importação, arquivos, capacidades e estado da evidência. | **Dados › Cobertura e snapshots**. |
| Sistema | Importações | Estados de captura, MatchStats, pulsos, revisão de vínculo e log. | **Dados › Importações**. O resumo esportivo é acessível a partir da partida. |
| Sistema | Biblioteca de mídia | Associação visual de clube, competição, jogador e estádio. | **Dados › Mídia**. Fora do fluxo de coleta esportiva. |
| Sistema | Configurações | Workspaces, diretórios, dados de referência, status e provedores. | **Dados › Configurações**. |

Há cinco fichas acessíveis a partir de listas e atalhos. **Partida** reúne placar, dados coletivos, participantes, eventos, evidência e comissão. **Jogador** reúne atributos, temporada, partidas, desenvolvimento e análises. **Clube** reúne elenco, calendário, competições e trajetória. **Competição** traz classificação ou fase, jogos e líderes quando disponíveis. **Liga simulada** apresenta cálculos próprios do Atlas. Cada ficha deve reter o recorte da lista de origem. [Visão geral e elenco](../frontend/src/views_overview.ts) · [Partidas e competições](../frontend/src/views_matches.ts) · [Jogador, clube e gestão](../frontend/src/views_people.ts) · [Análise e relatórios](../frontend/src/views_analysis.ts) · [Histórico e importações](../frontend/src/views_history.ts) · [Mídia e configuração](../frontend/src/views_media.ts)

## O que os dados permitem mostrar

| Fonte do Atlas | Informações úteis | Limite funcional |
| --- | --- | --- |
| `snapshots`, `fixtures` e `fixture_observations` | Data de jogo, adversário, mando, competição, placar, resultados e próximos compromissos. | O calendário é o disponível até o corte. Um pulso pode avançar a data do jogo sem atualizar todos os dados. |
| `roster_states`, `player_states`, contratos e empréstimos | Vínculo, posição cadastrada, GER/potencial, atributos, salário/prazo observado e empréstimo quando disponível. | Diferença entre snapshots indica mudança observada. Motivo, valor e data exata de negociação exigem registro que os sustente. A tabela `transfer_market_events` tinha zero linhas nessa carreira. |
| `season_stat_states` | Na temporada e competição, jogos, gols, assistências, cartões, defesas e outros totais oficiais disponíveis. | Acumulado da temporada não é distribuição por jogo, semana ou mês. Um delta só é apresentado como reconstruído se o serviço puder atribuí-lo a um único fixture novo entre cortes consecutivos. |
| `player_match_performances` | Notas, minutos e posição registrada quando há origem confiável. | Posição cadastrada serve para agrupar elenco. Posição observada serve para descrever registros de partidas. Ambas têm limites para inferir titularidade e função tática. |
| MatchStats coletivo e individual | Finalizações, NPK-xG, xA, passes, desarmes, interceptações, duelos, recuperações e métricas de goleiros conforme cobertura. | Exibir **N/D** em falta de observação e **0** para zero registrado. xG total da equipe é uma derivação quando há contexto de pênaltis. Taxa por 90 precisa de minutos da mesma amostra do indicador. |
| XI e contexto competitivo derivados | Continuidade do XI; formação inicial estimada quando elegível; contexto de força e liga antes da partida. | As comparações descrevem os resultados de cada grupo no jogo inteiro. Formação final, efeito de substituições, tempo de dupla em campo e causalidade exigem dados adicionais. |
| Posse no save FC26 | Percentual mandante/visitante por partida com vínculo validado. | Cobertura independente de MatchStats. Recuperações e perdas são contagens, e posse percentual não mede pressão, momentum ou controle territorial. |
| `youth_player_states` | Cadastro de jovens, GER, potencial, posição e mudanças observadas ao longo dos snapshots. | Jogos, minutos e desempenho competitivo 5x5 da base ficam fora da proposta. |
| Modelos do Atlas | Força estimada, nível de rival, valor de mercado, dinâmica e simulação mundial conforme a tela. | Identificar origem visualmente. Separar estimativas, inclusive forma/moral do modelo, das medidas observadas. |

A navegação e as exportações devem distinguir **importado do FC26**, **calculado a partir dos registros** e **estimado pelo Atlas**. Campos como minuto de eventos, mapa de ações e instruções táticas ficam indisponíveis com as fontes verificadas. A cobertura por campo pode diferir do estado geral do pacote. [Mapa do banco](database_map.md) · [Reconstrução de partidas](../atlas/match_stats.py#L77) · [Posições](../atlas/positions.py) · [Formação estimada](../atlas/match_lineups.py#L51) · [Contexto competitivo](../atlas/match_competitive_context.py#L49)

## Reformulação da experiência

A navegação principal passa a ter cinco destinos esportivos e **Dados** como acesso secundário. O cabeçalho mostra **carreira, temporada e dados até a data do snapshot**. O pulso, quando mais recente, aparece como **data atual no jogo**. O corte padrão acompanha a carreira. Um corte histórico fica fixo até o usuário voltar para **Últimos dados**. Abrir um jogo ou atleta a partir de um filtro preserva o mesmo corte. Voltar recupera lista, filtro e foco.

| Área | Primeiro nível | Detalhe |
| --- | --- | --- |
| **Início** | Próximo jogo, último resultado e sequência recente. | Atalhos para a ficha correspondente e classificação quando disponível. Na primeira abertura, status simples da integração e orientação de configuração. |
| **Partidas** | Calendário e Resultados na mesma área. Filtros por competição, data e mando. | **Pré-jogo** com rival, mando, data e contexto anterior elegível. **Pós-jogo** com placar, cobertura, estatísticas coletivas, jogadores de cada lado e eventos exportados. |
| **Elenco** | Profissional, Base e Gestão. Seleção por posição e ordenação por minutos, nota, GER ou potencial. | A ficha abre em **Resumo**, com abas de jogos, temporada e evolução. Comparação de dois jogadores no mesmo recorte, com minutos, aparições e origem. Jogos e atletas abrem por link direto. |
| **Desempenho** | Equipe, Jogadores e Rotação. Filtros de período e competição nos recortes suportados. | Equipe lê produção e concessão de chances. Jogadores oferece comparáveis por posição e amostra. Rotação mostra grupos, placares, saldo de chances e os jogos incluídos/excluídos. |
| **Temporada** | Visão de campanha, Competições, Relatórios e Histórico. | Seleção de mês, semestre ou temporada. Recordes e comparação de datas ficam a um nível de profundidade. Listas completas acessíveis depois de qualquer resumo. |
| **Dados** | Situação atual da captura, arquivos e evidência por jogo. | Identidade da carreira, importações e motivo de exclusão. Um link na partida abre o diagnóstico técnico correspondente. |

### Jornadas de uso

1. **Abrir a carreira.** O Atlas acompanha a pasta de exportação quando o Live Editor e AutoCapture estão configurados. O treinador abre o Início e vê de que data são os dados. A confirmação inicial da carreira e a configuração operacional continuam explícitas. A jornada diária segue de forma automática depois da configuração.
2. **Preparar a próxima partida.** Início → próximo jogo → ficha pré-jogo. Para Huddersfield de 21/03, mostrar data, competição, mando e contexto do rival disponível até o corte. Um resultado anterior contra o mesmo rival abre como jogo separado.
3. **Rever a partida.** Ao voltar do FC26, o placar fica disponível assim que o snapshot elegível chegar. MatchStats e posse complementam a ficha à medida que cada origem vincula a partida. Em Plymouth 1 × 0 Stevenage, o primeiro bloco pode mostrar finalizações **4 × 0**, NPK-xG **0,93 × 0,00** e posse **46% × 54%**, cada métrica com sua origem.
4. **Comparar opções do elenco.** Elenco → dois jogadores → minutos, notas e produção em um recorte comum. Diferenciar **jogos avaliados** de **jogos com detalhes**. A decisão sobre escalação continua dentro do FC26. A ficha esportiva funciona sem solicitar perfil tático, hierarquia ou dados adicionais.
5. **Rever um período.** Temporada → Relatórios → mês, semestre ou temporada → abrir jogo ou atleta. Março no snapshot 113 mostra **três jogos, três com detalhe e período em andamento**. A exportação usa o mesmo corte e navegação de volta mantém o mês escolhido.

### Estados de dados que a interface precisa tratar

| Estado | Comportamento |
| --- | --- |
| **Agendado** | Prévia do compromisso. Somente contexto disponível antes do jogo. |
| **Concluído com dados básicos** | Placar e notas/minutos disponíveis. Métricas detalhadas em N/D. Distinguir ausência de campo de uma captura ainda em processo. |
| **Detalhes de partida disponíveis** | Mostrar dados por campo, evidência do vínculo e origem da posse quando presente. Formação aparece como estimada. |
| **Captura em andamento, parcial ou sem vínculo** | Indicar a situação se identificada pelo pipeline. Pacote sem fixture confiável fica em Importações. Nenhuma estatística entra nas agregações até o vínculo elegível. |
| **Amostra curta** | Mostrar os registros e o denominador. Em Rotação, comparações exigem três jogos por grupo segundo o contrato atual. |
| **Mudança de carreira ou corte** | Atualizar o contexto visual e descartar respostas da seleção anterior. A mensagem de erro fica no bloco que falhou. |

[Configuração e captura existentes](../README.md#quick-setup) · [Consulta de partida](../frontend/src/views_matches.ts#L143) · [Rotação](../atlas/rotation_analysis.py#L95)

## Relatórios e propostas de evolução

| Relatório atual ou capacidade | Melhoria proposta | Requisito de dados |
| --- | --- | --- |
| **Ficha de partida** com números e interpretação | Cabeçalho legível de imediato e detalhe por demanda. A leitura da Comissão corre separada da ficha esportiva. | Partida e corte válidos. Cada campo usa a sua própria origem. Relatos da Comissão com contexto digitado ficam fora do produto proposto. |
| **Forma recente** e tendências em Análises | A sequência no Início leva a uma lista de últimos jogos e aos números disponíveis. Na ficha do atleta, mostrar últimas aparições válidas com links. | Data do fixture, placar, e amostra de minutos/notas ou MatchStats quando disponível. |
| **Defesa e goleiros** na análise de desempenho e na ficha | Colocar finalizações e NPK-xG sofridos na visão da equipe. Na ficha do goleiro, destacar defesas registradas e abrir os jogos que compõem a amostra. | Atribuir finalizações sofridas e gols ao goleiro apenas quando a atribuição individual é sustentada pelo serviço. Em caso de troca ambígua, apresentar o contexto no nível da equipe. |
| **Rotação e profundidade** | Manter o comparativo entre partidas e mostrar exclusões. Ligar posição e utilização do elenco sem deduzir hierarquia. | XI elegível para a comparação. Posição cadastrada e observada continuam com rótulos próprios. |
| **Períodos** no relatório de temporada | Recolocar o **mês** na interface usando a API e o Markdown existentes. Manter semestre civil e temporada, com exportações identificadas pelo recorte que produzem. | Data esportiva, corte, partidas concluídas e MatchStats elegível. Um mês parcial não vira fechamento de temporada. |
| **Histórico e recordes** | Concentrar na temporada os fatos, marcos e registros suportados. | Consultas atuais integram registros manuais em alguns caminhos. A origem precisa ser filtrada antes de agregar, deduplicar ou ranquear. |
| **Comissão e relatórios gerados** | A informação objetiva fica inteira sem IA. Quando houver interpretação automática, ligar cada observação aos jogos e métricas de origem. | Limitar o contexto a fontes importadas e saídas determinísticas admitidas. Resumos antigos que incluem contexto manual exigem um novo recorte de evidência antes de reutilizar cache. |

A posse do save faz parte da ficha quando o vínculo está disponível no corte. Na revisão auditada, a rotação e a Comissão ainda não consumiam essa origem. Ao integrar a métrica a um relatório por período, mostrar quantos jogos têm posse e quantos compõem o recorte. Exibir o percentual por partida e usar somente jogos elegíveis em qualquer média. [API mensal](../atlas/server_http.py#L308) · [Relatórios mensais](monthly-reports.md) · [Semestre](../atlas/semester_report.py) · [Contexto atual da Comissão](../atlas/commission.py#L1107) · [Consultas agregadas](../atlas/server_query_analysis.py)

Para uma leitura rápida, basta destacar o que ajuda a entender o período. Na partida, **quanto criamos e quanto cedemos?** Use finalizações e NPK-xG a favor e contra. Na temporada, **quem está jogando mais e produzindo?** Use minutos observados, aparições avaliadas e produção da mesma janela. Compare com os jogos anteriores elegíveis e mostre o denominador. Na base, **quem evoluiu no cadastro?** Compare dois snapshots do mesmo atleta e indique as datas. [Contexto de defesa](../atlas/defense_context.py) · [Métricas de goleiros](../atlas/goalkeeper_metrics.py)

## Entregas em ordem de valor

| Ordem | Entrega | Aceite observável |
| --- | --- | --- |
| **1** | **Corrigir o acesso e o recorte dos relatórios.** Integrar a aba mensal, vincular respostas ao contexto da navegação e alinhar o snapshot da Comissão com a seleção. | Selecionar março de 2026 no snapshot 113 mostra três jogos e estado em andamento. Markdown usa o mesmo período. Trocar de tela com o relatório pendente mantém conteúdo e breadcrumb da tela nova. Selecionar corte histórico na mesma temporada usa e mostra esse corte. |
| **2** | **Refazer Início e Partidas.** Unir calendário e resultados, dar primazia ao pré e pós-jogo e aproveitar os estados do pipeline. | Abertura direta do próximo jogo e do último resultado. A ficha de Stevenage mostra placar, estatísticas e a posse do save mesmo com falha ou atraso da Comissão. O jogo de 11/02 mantém notas e minutos com MatchStats em N/D. Cada origem pode atualizar a ficha de forma independente. Nenhuma tela pede ao treinador que complete dados. |
| **3** | **Reorganizar Elenco, Desempenho e Temporada.** Reusar prévia de elenco, comparação, agregadores e serviços existentes. Adotar fonte automática de ponta a ponta nos caminhos que hoje aceitam legado. | Duas fichas podem ser comparadas no mesmo recorte. As 16 fichas da base do corte aparecem com os campos realmente presentes. Nos testes, adicionar registros legados de histórico, prêmio, transação ou contexto não muda os dados nem as conclusões dos relatórios automáticos. |

As prioridades 1 e 2 endereçam problemas visíveis no código atual. O relatório de temporada ainda não oferece mês nem valida se a navegação mudou antes de aplicar a resposta. A consulta da Comissão envia temporada sem snapshot. A ficha concluída espera a resposta do cache antes do primeiro render e o perfil do jogador abre por padrão na Comissão. As otimizações já existentes nas consultas e na prévia do elenco dão base para essa reorganização. Esta revisão entrega análise e critérios de aceite. A validação visual desta revisão e a captura ao vivo ficam pendentes. [Relatório e Comissão](../frontend/src/views_analysis.ts#L399) · [Perfil de jogador](../frontend/src/views_people.ts#L198) · [Otimizações existentes](atlas-read-performance.md)
