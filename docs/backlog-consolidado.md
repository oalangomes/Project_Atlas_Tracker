# Backlog consolidado do Atlas

Revisão de **01/12/2026**, sobre `master` em `39cff82`. Esta é a referência de **prioridade, estado e sequência** das frentes do Atlas. Os documentos especializados continuam definindo contratos e registrando evidências; os planos de novembro preservam os IDs de origem. Havendo divergência de escopo ou ordem, usar este backlog e o contrato implementado mais recente.

**Atualização de 02/12:** FUT-05 entregue no recorte ARGILA/Plymouth, corte 127: atributos, evolução mensal, contrato, ida/volta ao perfil e download Markdown conferidos na aplicação iniciada, incluindo janela estreita. [Contrato, evidências e limites](player-attribute-reports.md).

**Avanço de 02/12:** OPS-01 entregue no recorte, reaproveitando os dois workflows e a ferramenta de build. Commit `0db46f4`, execuções GitHub frontend #27 e backend #31 concluídas com sucesso nos três jobs; [escopo e evidências](continuous-integration.md).

**Catálogo inicial de 02/12:** DAD-01 entregue no recorte de definições e contratos: 447 entradas, 14 consumidores, matriz gerada e API independente de carreira. Publicado em `39c8b96`, com frontend #29 e backend #33 aprovados nos três jobs. [Catálogo, homologação e lacunas](indicator-catalog.md). CAT-01 origina DAD-06; CAT-02 reforça DAD-03; CAT-03 entra no aceite de DAD-05, sem ativar flags ou alegar cobertura de uma carreira.

**DAD-06 em 02/12:** separação publicada seletivamente em `a96447b`; [frontend #31](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002836) e [backend #35](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46987002869) aprovados nos três jobs. Homologação visual posteriormente concluída na aplicação real: Oseni/Pepple com finalização atual 67/70, referência separada 62/64 e data-base não informada. Alterações paralelas preservadas. [Contrato e evidências](player-comparison.md).

**DAD-05 em 02/12:** conferência entregue no recorte da carreira 1 / snapshot 127: **69 fixtures**, 63 completos, 1 parcial e 5 ausentes, com amostras comparáveis coincidentes entre Partida, Comissão, Rotação e Relatórios. API somente leitura, botão sob demanda em Snapshots, JSON/Markdown, denominadores e CAT-03 reconciliado sem ativar a flag real; catálogo v3 conserva 481 definições. Cópia isolada: 326 testes Windows, 320 + seis skips Linux e 34 frontend. [Contrato, lacunas e limites](coverage-audit.md). Commit local seletivo; sem push ou nova CI nesta etapa; inspeção visual real permanece em UX-01/02.

O objetivo é acompanhar a carreira com dados automáticos, explicar partidas e evolução e apoiar decisões no FC26. Preservar o produto existente, os dados históricos e o funcionamento sem IA. Não entram como dependências diário, formulário do treinador, prints, OCR ou preenchimento manual. A configuração operacional da captura e ações explícitas de consulta continuam possíveis.

## Como interpretar os estados

| Estado | Significado e regra de saída |
| --- | --- |
| Entregue no recorte | Implementação com evidência registrada no cenário indicado. Fica no inventário de entregas; novas lacunas recebem itens próprios. Não significa homologação universal. |
| Homologar | Há implementação; falta evidência operacional ou abrangência explicitada no aceite. Não recriar o recurso. |
| Planejado | Trabalho ainda necessário, com resultado e aceite definidos abaixo. Não representa defeito reproduzido automaticamente. |
| Pesquisa condicionada | Falta fonte, paridade ou viabilidade comprovada. Primeiro produzir evidência; só depois decidir implementação. |
| Fora do ciclo / cancelado | Sem execução na fila atual. Reentrada exige nova justificativa ou mudança de escopo. |

**P0** protege integridade, segredos e a alegação de captura confiável; **P1** fecha o uso cotidiano e a verificação; **P2** amplia valor ou eficiência após os contratos; **P3** é pesquisa opcional. Prioridade não significa vulnerabilidade ou falha atual comprovada. Os códigos `P01–P12` antigos são pacotes de planejamento, não prioridades nem números de PR real.

Cada item abaixo representa a **diferença restante**, não toda a funcionalidade. O responsável indicado é o componente que deve conduzir o trabalho, sem atribuição presumida a uma pessoa. Não há prazo ou estimativa de horas: dependem da medição e do tamanho efetivo do corte.

**Fila consolidada: 20 itens em nove frentes** — um planejado, 11 de homologação e oito de pesquisa condicionada. São dois P0, sete P1, oito P2 e três P3. Cancelamentos e entregas comprovadas ficam fora dessa contagem.

## Base da revisão e limites

Foram cruzados as duas auditorias de UX, a auditoria de comparação/relatórios de 01/12, os seis documentos de entrega, P03–P11, a matriz H01–H35, BL-01–BL-13, governança, performance, armazenamento, Comissão, relatórios, comparação, mapa do banco, operação dos exportadores e os dois workflows existentes. Código e testes atuais foram consultados para distinguir propostas de implementações.

Nesta revisão foram executados **287 testes Python** e **23 testes de seleção/navegação do frontend**, todos aprovados. São regressões automatizadas; os testes do frontend usam ambiente simulado. Não houve nova inspeção visual, leitura do banco ativo, partida no FC26, chamada de provedor, benchmark ou homologação de instalação. Os números de carreira e os tempos citados nas fontes continuam resultados históricos, com data e recorte próprios.

O snapshot **126** é o corte da auditoria de comparação de 01/12; **113/119** são cortes das auditorias e homologações anteriores. Eles não foram reconsultados nesta revisão. Não transformar diferenças entre cortes em perda de dados, nem totais históricos em cobertura atual.

## Entregas que saem da fila de construção

| Capacidade existente | Evidência e alcance | O que continua na fila |
| --- | --- | --- |
| FUT-01 · Pré-jogo e XI sugerido | [Contrato e aceite de 03/12](comissao-tecnica-atlas.md#aceite-de-fut-01--03122026). Calendário inclui compromissos ainda agendados sem projetar minutos. Carreira 1/corte 120: liga/G6, FA Cup e intervalo curto conferidos em fontes, API e navegador; 32 atletas por cenário com forma/carga reconstruídas e XI com 11 IDs únicos e vagas compatíveis. Seis regressões Python novas e uma frontend; 406 Windows, 400 Linux + seis skips, 53 frontend e build/paridade. | Aceite no recorte, sem previsão de condição física, atuações futuras ou resultado. IA real não foi acionada; revisão inválida/válida e cache usam teste de contrato existente. UX-01/02 e SEG-02 conservam os próprios gates. |
| FUT-02 · Goleiros, defesa e rotação | [Papel, cobertura e aceites reais](plano-evolucao-2026-11-10/p04-goleiros.md#fut-02--papel-observado-e-universos-de-cobertura--03122026); [perfil por papel na partida](plano-evolucao-2026-11-10/p04-goleiros.md#aceite-do-perfil-por-papel-na-partida--fut-02--03122026); [setores, pares e rotação](plano-evolucao-2026-11-10/p05-defesa-contextual.md#fut-02--amostras-de-setores-pares-e-rotação--03122026). Perfil usa evidência da partida mesmo com cadastro atual divergente/ausente; setores mostram amostras abaixo do limiar, sem publicar indicadores; rotação protege grupos e cobertura por métrica. Cortes 7/9/11/120 reconciliados; API real e UI dos recortes anteriores preservadas. 429 Windows, 423 Linux + seis skips, 57 frontend e build/paridade. | Cadastro divergente/ausente e dois goleiros validados com schema integrado e renderização simulada; os 40 goleiros reais dos 53 exports do corte 120 têm cadastro GK. Hazard mantém JSON integral anterior; Italo permanece sem contexto de goleiro. EXT-06 conserva cronologia, simultaneidade e post-shot xG; UX-01/02 conservam amplitude visual/idiomas. Sem atribuir mérito causal nem inferir minutos conjuntos. |
| IA-01 · Elegibilidade do cache da Comissão | [Contrato, operação e evidência de 03/12](comissao-tecnica-atlas.md#elegibilidade-e-legado--ia-01--03122026). Legado incompleto é ignorado sem interromper busca ou apagar cache. Oito modos e PT/EN/ES em regressões; leitura SQLite somente leitura com ready/stale/missing e isolamento de carreira/corte/temporada. Auditoria real: 1.695 linhas, 192 v37, 189 elegíveis/três incompatíveis, sem mudança de registros, chamadas de provedor ou novos jobs. 400 testes Windows, 394 Linux + seis skips. | Acervo v37 real em cinco modos; demais modos e EN/ES validados em fixtures. Não mede utilidade esportiva nem libera replay ou nova geração. IA-02/03 conservam seus gates. |
| ARM-03 · Inventário operacional de armazenamento | [Ferramenta, operação e medição real de 03/12](atlas-storage-optimization.md#6-inventário-operacional-de-armazenamento--arm-03). Origem e cópia: 22,26 GB, 126 snapshots; freelist, WAL/SHM, espaço livre, comparação e manifesto de backup existente. `dbstat` real no Linux: 225 objetos em 1.115,580 s, com folga interna separada. 388 testes Windows, 382 Linux + seis skips; nenhuma limpeza ou migração. | Objetos ocupam espaço compartilhado do banco, sem rateio por carreira. Folga não prevê ganho de `VACUUM`; ARM-01/02 mantêm codec/deduplicação e OPS-02 a restauração. Tempo de backup de 261 s é histórico do preparo PERF-01, sem novo backup alegado. |
| PERF-01 · Linha de base das oito jornadas | [Matriz de navegador, primeira passagem após reinício e metas de 03/12](atlas-read-performance.md#oito-jornadas-no-navegador--03122026). Carreira 1, corte 120, cópia consistente de 22,26 GB; Início, Elenco, Clube, Pré-jogo, Partida, Comparação, Relatórios e Rotação com DOM, frame, rede/cache e payload discriminados. Repetições reais e calibração SQL separada. | Derivados já persistidos, sem mídia populada, cache do sistema sem controle e reinício por sequência, não por rota. PERF-02 cobre geração pendente; PERF-03 cobre jornadas legadas; PERF-05 entregou o recorte de Rotação medido. Metas locais não são SLA nem ganhos implementados. |
| PERF-05 · Espera de Rotação | [Candidatos antes da ordenação e aceite de 03/12](atlas-read-performance.md#perf-05--candidatos-do-clube-antes-da-ordenação-temporal--03122026). Janela temporal reduzida de 437.170 para 6.967 observações sem remover correções posteriores. HTTP mediano 5,279 → 2,119 s (−59,9%); navegador pronto em 2.414,4 ms, oportunidade de frame em 2.452,5 ms e GET de rede 200. Vinte respostas com JSON integral preservado em seis casos, incluindo Partida, cortes 7/11/120, casa e todas as temporadas. 443 Windows e 437 Linux + seis skips. | Meta local de 4 s atingida no recorte da carreira 1/corte 120. Cache do sistema e demais atividades não controlados; sem generalizar abertura fria ou outras carreiras. PERF-02/03 mantêm os fluxos restantes; PERF-04 mantém invalidação. Nenhum índice, migração ou cache novo. |
| PERF-02 · Derivados pendentes | [Geração e recuperação de 03/12](atlas-read-performance.md#perf-02--geração-pendente-e-recuperação-na-interface--03122026). Cópia consistente de 22,26 GB; dinâmica v13/mundo v6, carreira 1, cortes 1–4. Reuso de pesos e competição restrito à chamada, preservando sementes e predecessores. HTTP completo de um corte 19,022 → 14,302 s; quatro cortes 76,814 → 58,920 s. Prévia de quatro cortes respondeu em 1,643 s. JSON integral e 151.082 registros dos modelos iguais; UI conservou busca/posição/ordem na prévia, no erro de escrita injetado e após `Try again`. 452 testes Windows, 446 Linux + seis skips e 57 frontend; build/paridade aprovados. | Uma amostra por versão/cenário, sem controle do cache do sistema. Interface conferida funcionalmente; download do coletor falhou e não há tempo DOM/frame desse caso. Recorte de quatro cortes, sem extrapolar atualização dos 126 snapshots ou outra carreira. Origem e configuração preservadas. PERF-03 mantém consultas legadas e PERF-04 invalidação. |
| EXT-02 · Diagnóstico de capturas | [Contrato e aceite real de 03/12](plano-evolucao-2026-11-10/p03-contrato-evidencias.md#diagnóstico-de-capturas--ext-02). Consulta sob demanda em Importações e JSON baixado: carreira 1, corte 127, 69 fixtures (63 completas, uma parcial e cinco ausentes), quatro pacotes sem carreira, um substituído. Cobertura histórica separada da operação atual; placar, registros com minutos/nota e valores disponíveis conservam sua fonte. Duas revarreduras reais na cópia mantiveram os vínculos, sem notificações novas. 377 testes Windows, 371 Linux + seis skips, 46 frontend e build/paridade aprovados. | Cinco ausências e uma parcial continuam explícitas; não foram gerados detalhes faltantes. EXT-01/03 e DAD-02 mantêm os próprios gates. Reinício normal preservou configuração, watcher e snapshots; não equivale a novos ciclos nativos no FC26. |
| DAD-01 · Catálogo de indicadores e fontes | [Contrato e homologação de 02/12](indicator-catalog.md); [matriz gerada](indicator-catalog-matrix.md). Commit `39c8b96`: [frontend #29](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586996) e [backend #33](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46981586975) com sucesso. 13 regressões novas; Windows 312 aprovados, Linux 306 + seis skips esperados, frontend 28. Campos, fórmulas, unidades, universos, cortes e consumidores com registros existentes reutilizados. | DAD-06 homologou a separação visual; DAD-03 corrigiu famílias posicionais; DAD-05 conferiu cobertura real no corte 127. Catálogo v4 com 483 definições e 14 consumidores reconferidos. Não prova presença de valores em outras carreiras nem calibração de modelos. |
| DAD-06 · Proveniência dos atributos na Comparação | [Contrato, CI e homologação visual de 02/12](player-comparison.md). Atributos atuais usam somente `player_states.raw_json`; `growthAttributes` mantém referência separada. No corte 127, Oseni/Pepple exibem finalização atual 67/70 e referência 62/64. Avisos de separação, ausência e data-base desconhecida conferidos na janela real. | UX-01/02 ampliam jornadas e idiomas; a referência não preenche atributos atuais nem comprova sua data-base. |
| DAD-04 · Reconciliação histórica | [Regras e aceite](player-identity.md#reconciliação-de-histórico-e-movimentos-dad-04). Perfil respeita sequência do corte também para movimentos; empréstimo/retorno e ID reciclado não viram transferências presumidas. Auditoria adicional protegeu evolução e atuações da Comparação contra IDs reciclados, com regressão de MatchStats antigo e consulta dos dois profissionais afetados no corte 127. Aliases, promoção, competição e evolução multitemporada conferidos com schema real. 357 testes Windows e 351 + seis skips Linux; consulta ativa: 17 movimentos, 8 empréstimos, 6 candidatos academia/elenco, sem observação futura. | A carreira ativa contém somente índice 1; virada validada em fixture integrada, sem alegar ciclo real do FC26. Ausência de evento não é preenchida. Negociação/valor não são inferidos de alteração cadastral. |
| DAD-03 · Famílias posicionais | [Contrato e validação](monthly-reports.md#famílias-posicionais-dad-03): famílias canônicas existentes compartilhadas com Comparação; JSON, tela e Markdown distinguem CAM/LAM/RAM, centroavantes e desconhecidos. 353 testes Python e 37 frontend, build/paridade e catálogo aprovados. Carreira 1, corte 127: 597 jogador/mês, 57 registros CAM classificados como meias ofensivos. | Posição natural, observada e histórico preservados; família é exibição, não função tática nem aptidão. Não altera filtros ou fórmulas esportivas. |
| DAD-05 · Conferência de cobertura entre consumidores | [Contrato, API/CLI, interface e validação local](coverage-audit.md). Reuso do catálogo e produtores das quatro frentes; 69 fixtures reais no corte 127; CAT-03 corrigido, CAT-05 explicitado. 11 regressões Python e quatro frontend; validação isolada Windows/Linux, build e paridade aprovados. | Cinco fixtures sem export elegível e uma parcial permanecem identificadas, sem preenchimento por acumulados. Posse disponível em 8/69. EXT-03 conserva paridade/flag; UX-01/02 ampliam aceite visual/esportivo; FUT-02 está entregue no recorte documentado. Consulta completa observada em 15,515 s; PERF-01 mede linha de base. Sem nova CI remota nesta etapa. |
| UX-03 · Manutenção histórica em Dados | [Entrega de 04/12](auditoria-ux-funcional-2026-11-27.md#ux-03--prêmios-e-nota-em-dados--entrega-do-recorte--04122026): movimentos, estatísticas/evolução do perfil, nomes de clubes, prêmios e nota reunidos na administração existente. Perfil e relatórios conservam leitura/fontes; temporadas explícitas, bloqueio de prêmios e acervo preservados. UI real no corte 127, relatório HTTP integralmente igual, nota antiga conservada e 1.695 caches sem alteração; 487 Windows, 481 Linux + seis skips e 86 frontend. | Idiomas, larguras/foco e estados gerais permanecem em UX-01/02; formatos de fechamento em FUT-04. Sem nova gravação manual na cópia grande nem mudança das regras automáticas; manutenção contratual validada em bancos temporários. |
| OPS-01 · Regressão contínua do Atlas | [CI e homologação de 02/12](continuous-integration.md), commit `0db46f4`: [frontend #27](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892439) e [backend #31](https://github.com/oalangomes/Project_Atlas_Tracker/actions/runs/46952892485) com sucesso. 28 testes frontend/Node 22, 299 Python Windows, 293 + seis skips esperados Linux; build estrito e paridade do bundle aprovados. | Novos cenários funcionais seguem seus itens próprios. Gatilhos PR/manual configurados; esta homologação executou push. Proteção de branch não foi alterada. |
| OPS-03 · Distribuição, instalação e ativação dos exportadores | [Ativação observada em 04/12](exporter-operations.md#ativação-observada-e-snapshot-importado--04122026). Backup e instalação preservados; inventário instalado `--check` 0, três arquivos iguais à origem e cinco regressões aprovadas. Novo `monitor_started` às 09:15:13: 1.1.10 / 1.1.1 / 1.1.2, LE v26.3.5. Snapshot de inicialização completo validado e importado no ARGILA como 128, carreira 1, temporada 2, data 05/07/2026, hash e avisos coincidentes; 24 arquivos preservados. | Ativação histórica observada, sem certificação de processo vivo por log. Importação `degraded` mantém 78 valores brutos de Profitability fora de faixa. EXT-01 exige os ciclos pós-jogo e DAD-02 seus pares reais; não repetir a instalação nem promover armação a captura completa. |
| FUT-05 · Relatório de atributos e contrato atual | [Contrato e homologação de 02/12](player-attribute-reports.md): quatro grupos conferidos nos snapshots, interface real no corte 127, Oseni na temporada/janeiro, contrato, retorno do perfil e Markdown baixado; correções responsivas conferidas em janela de 393 px | UX-01 amplia teclado/idiomas e DAD-04 amplia outras carreiras e transições; não reabrir a construção do relatório. |
| Corte compartilhado, posse orientada ao clube, descarte de respostas tardias e exclusão do contexto manual no fluxo automático | [UX, homologações de 28–29/11](auditoria-ux-funcional-2026-11-27.md); regressões atuais de seleção, relatórios e análise | DAD-05 e UX-01/02 ampliam cobertura; SEG-01 mantém o gate específico de segurança. |
| Partida e jogador abrem pelos dados; leitura assistida sob demanda; grupo de equipe desconhecida | Entrega 2 da mesma auditoria; `frontend/tests/selection.test.cjs` | UX-02 e IA-02; não reintroduzir geração ao navegar. |
| Período → jogo → atuação → perfil com retorno; pré-jogo com confrontos e XI salvo | Entrega 3 da mesma auditoria; testes de pré-jogo e navegação | FUT-01 amplia a homologação da sugestão de XI, que é uma capacidade adicional. |
| Menu agrupado, comparação individual e trajetória da base no expansível | Entrega 4; [comparação](player-comparison.md); [P09](plano-evolucao-2026-11-10/p09-base-transicao.md) | UX-01, DAD-03 e FUT-03. Preservar menu e expansível existentes. |
| Referências acionáveis, distinção de resumo determinístico e interpretação, amostra de utilidade da IA | Entrega 5 da auditoria de UX | IA-02/03: a amostra não libera replay completo nem comprova qualidade de todos os modos. |
| Coerência da comparação e relatórios; arredondamento por 90; revalidação do cache | [Auditoria de 01/12](auditoria-comparacao-relatorios-2026-12-01.md): 756 cenários documentados; testes atuais de comparação, relatórios e cache | DAD-02/03 e IA-01/02, sem repetir a bateria completa por rotina. |
| Cobertura por fixture/campo, goleiros, defesa contextual e rotação descritiva | [P03](plano-evolucao-2026-11-10/p03-contrato-evidencias.md), `goalkeeper_metrics.py`, `defense_context.py`, `rotation_analysis.py` e testes atuais | DAD-05 e FUT-02. Co-presença permanece distinta de minutos juntos reais. |
| Relatórios de mês, semestre, intervalo e temporada com Markdown | [Relatórios](monthly-reports.md) e [P11](plano-evolucao-2026-11-10/p11-comissao-semestre.md); regressões atuais | DAD-03/04/05 entregues nos recortes; FUT-03/04 ampliam jornadas. Não construir outro agregador. |
| Leitor de save, posse, passes, participação, predefinições e feed | [Contrato de extração](plano-evolucao-2026-11-10/p03-contrato-evidencias.md), módulos `fc26_save_*` e testes atuais | EXT-03/04/05/06: existência do leitor não prova paridade total ou cobertura dos dois lados. |
| Projeções de Análise, consultas em lote de Elenco/Clube, prévia do elenco e relógio resumido | [Performance, medição de 26/11](atlas-read-performance.md) | PERF-01/02/03/04. Resultados aquecidos não encerram a primeira abertura. |
| Proteção de credenciais, consentimentos e corte temporal das posições | [Entrega 0](plano-evolucao-2026-11-10/entrega-0-estabilizacao-seguranca-contratos.md); testes atuais de credenciais, proteção e temporalidade | SEG-01/02 e OPS-01; homologação integral antiga continua específica. |

As cinco entregas da auditoria de UX de 27/11 têm registros posteriores de entrega. Isso encerra a proposta original **nos recortes registrados**, sem apagar achados históricos ou dispensar as ampliações abaixo.

## Fila por frente

### Dados, evidência e semântica

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| DAD-02 · P1 · Pesquisa condicionada | [Conferência reproduzível de xG](saved-xg-reconciliation.md) implementada e testada, com CLI somente leitura, vínculo por fixture/participantes e matriz explícita. **Extração/métricas**; AT-006, BL-02. | Faltam pares reais save/MatchStats com pênalti/gol contra e mando fora. Sete saves inventariados; somente Sheffield fixture 1593/export 6 corresponde ao banco histórico, sem pênalti ou gol contra. | Uma de seis células reais coberta. Faltam sem pênalti fora, com pênalti em casa/fora e gol contra em casa/fora. Sete regressões novas validam a ferramenta, não substituem esses casos. Séries/rótulos e fórmula de produção preservados; nenhuma equivalência alegada com um jogo sem pênalti. |

**Conferência final da frente DAD — 02/12:** DAD-01/03/04/05/06 entregues nos
recortes documentados. A rodada integrada passou 365 testes Windows, 359 Linux
e seis skips esperados, 37 frontend, build/paridade e matriz do catálogo. Após
reinício gracioso no workspace ARGILA, a API confirmou catálogo v4, 597
jogador/mês e cobertura de 69 fixtures sem divergência entre amostras
comparáveis. Issa Mane e Alisson Bueno têm evolução de +2 GER cada, com histórico
restrito à identidade atual, corrigido em `e1b8fa5`. A homologação visual de
DAD-06 foi concluída. Os commits desta rodada são locais, sem nova CI remota.

DAD-02 é a única pendência da frente: uma das seis células reais foi observada.
A pasta de saves indicada pelo usuário foi reconferida; os mesmos sete arquivos
não acrescentaram pares elegíveis. Os diagnósticos de sentinelas dos dois saves
sem fixture reconciliada estão no [relatório de pesquisa](saved-xg-reconciliation.md).
O encerramento da frente depende dos cinco casos reais faltantes, sem atribuir
equivalência de xG a testes sintéticos ou a um único jogo sem pênalti.

### Extração, captura e ingestão

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| EXT-01 · P0 · Homologar | Fechar AT-003/P12 no fluxo completo do AutoCapture. **Exportador/importador/watcher/UI**. | FC26 e Live Editor compatíveis, uma cópia segura do save e versão efetivamente carregada. | Registrar ciclos reais: armar antes do jogo → export final → recibo do hub → importação → vínculo → atualização visual → rearmar próximo jogo. Incluir empate/derrota, gols contra, identidade repetida e captura iniciada tarde. Sem crash observado nos ciclos descritos; testes textuais Lua não substituem isso. |
| EXT-03 · P1 · Homologar | [Conferência por campo de 04/12](plano-evolucao-2026-11-10/p03-contrato-evidencias.md#conferência-por-campo-entre-save-e-matchstats--ext-03--04122026) implementada em CLI somente leitura, JSON/Markdown e motivos por campo. Ampliar pares reais. **Leitor `fc26_save_*`**; BL-03/04/05/10. | Banco/carreira/corte explícitos e pares da mesma fixture; DAD-02 somente para equivalência de xG. Flags de comparação/fallback preservadas, sem ativação. | Sheffield histórico, corte 14/fixture 1593/export 6: 436 valores iguais de passes/finalizações/defesa, 28 taxas indisponíveis, 24 participantes e 16 slots não confirmados. Onze atletas têm 90 min internos versus 96 no MatchStats; diferença explícita, relógios não declarados equivalentes. Controle Plymouth/corte 127 não mistura carreiras ID 1. Nove novas regressões: ambos os mandos, identidade, corte/supersessão, campo divergente, fonte única, reset/salto sem delta inventado e substituições simultâneas sem par deduzido. 503 Windows e 497 Linux + seis skips aprovados; sete saves preservados. Restam outros pares reais, mando fora/substituições/limites de layout e semântica dos relógios. Não promover casos sintéticos ou a amostra antiga de Wycombe a nova homologação ampla. |
| EXT-04 · P2 · Pesquisa condicionada | [Inventário de gestão de 04/12](plano-evolucao-2026-11-10/p03-contrato-evidencias.md#inventário-de-gestão--ext-04--04122026) implementado: CLI somente leitura, JSON/Markdown, seis blocos e layouts por campo. **Extração/gestão**. | Leitores de escalação/preset e feed reutilizados; faltam significados, identidades, unidades e estados dos campos novos, não a estrutura binária. | Carreira 1, cortes 7/119/127: tática exata, feed elegível com data de observação, códigos de lesão e cadastro juvenil sem contar promovidos como academia ativa. Sete saves preservados, cinco tabelas/62 campos, unidades e transformações não mapeadas explícitas; zero registros não vira tabela ausente. Sem vínculo temporal inferido para saves anexados. 494 Windows e 488 Linux + seis skips aprovados. Restam diagnóstico/datas/duração de lesão, identidade/datas do técnico, jogador/destino/datas/moeda/estado de pré-contrato e fonte de resultados juvenis. Publicar só famílias comprovadas; preset não é execução e código de feed não é notícia. |
| EXT-05 · P2 · Pesquisa condicionada | Avaliar snapshot do save como alternativa ao snapshot Lua. **Extração/contrato de snapshot**. | Inventário de campos obrigatórios, EXT-03/04 conforme a família. | Executar ingestões em base isolada e comparar identidade, calendário global, elenco, contratos, empréstimos, base e temporada por competição em carreiras/temporadas distintas. Só propor liberação após paridade; manter MatchStats complementar. |
| EXT-06 · P3 · Pesquisa condicionada | Investigar cronologia de eventos, posição por trecho, sobreposição real, xA e demais campos avançados ausentes. **Extração**; BL-05/08/09. | Fonte binária ou payload comprovado e captura estável. | Spike limitado com bytes/payload, identidade, unidade e casos reproduzíveis. Não deduzir minuto, titularidade ou coordenada por contagem. Sem fonte, registrar indisponível e encerrar o spike; não bloquear rotação atual. |
| EXT-07 · P3 · Pesquisa condicionada | Avaliar se há fonte real para torneios da base. **Extração/base**; H23, BL-11. | Nova evidência além do `YouthTournamentProbe`. | A sonda atual registra eventos, não gols, notas ou minutos. Só reabrir produto 5x5/11x11 após provar campo e vínculo; até lá preservar a exclusão de score/prontidão. |

**Entrega de EXT-02 em 03/12:** API conferida na cópia real: 69 fixtures (63
completas, uma parcial e cinco ausentes), quatro pacotes sem carreira atribuída,
um substituído e uma falha. Interface em PT/EN/ES usa consulta explícita e separa
operação atual do corte histórico. Sete regressões Python, integração ampliada
de reconciliação e quatro regressões frontend; 46 testes frontend e build/paridade
aprovados; suíte final com 377 testes Windows e 371 Linux + seis skips esperados.
A interface real e o download JSON de 871.009 bytes foram conferidos no corte
127; os fatos preservados e a separação dos escopos constam no contrato. O Atlas
normal reiniciou com configuração preservada. O item saiu da fila nesse recorte.

### Performance de leitura e processamento

**Início de PERF-01 em 03/12:** primeira coleta HTTP repetida no workspace
ARGILA, corte 127, reutilizando as rotas de leitura existentes. [Método,
resultados e limites](atlas-read-performance.md#início-de-perf-01-03122026).
O item permanece aberto: ainda faltam as jornadas completas, renderização e
abertura fria em cópia isolada. O bloqueio de DAD-02 não é dependência de
PERF-01, EXT-02 ou UX-01/02; somente a equivalência de xG segue condicionada
aos pares reais faltantes. As dependências próprias das demais frentes continuam
valendo, inclusive PERF-01 antes das otimizações de PERF-02/03.

**Instrumentação de PERF-01 em 03/12:** coletor opcional `?atlas_perf=1` entregue
com exportação JSON, separação da prévia/conclusão do Elenco, GET de rede/cache,
ação da Comparação e conferência de cobertura. Cinco regressões novas; 42 testes
frontend, TypeScript e paridade aprovados. [Operação e limites](atlas-read-performance.md#coletor-opcional-de-navegação-perf-01).
A ativação, o download JSON e a ausência do botão sem o parâmetro foram
conferidos no navegador real. Início no corte 127: 1.127,4 ms até conteúdo DOM,
com API/contexto confirmados no arquivo exportado. A matriz completa e os
cenários frios continuam abertos; esta entrega não muda a contagem nem encerra
o aceite restante de PERF-01.

**Ambiente de PERF-01 em 03/12:** ferramenta `performance_workspace.py` prepara
backup consistente com origem somente leitura e servidor em caminhos isolados,
sem watcher/importação e com mutações HTTP bloqueadas. Cinco regressões passaram
no Windows e Linux; suíte Windows com 370 testes aprovada. A cópia real de
22.259.601.408 bytes preservou 126 snapshots em 261 s. [Operação e contrato](atlas-read-performance.md#ambiente-isolado-para-perf-01-e-perf-02).
O corte 119 tem partidas concluídas/futuras e estados derivados já persistidos;
não confundir esse cenário com geração pendente de PERF-02. A medição das oito
jornadas e os gates restantes de PERF-01 continuam abertos.

A cópia real passou no `PRAGMA quick_check` em 615 s. Foram conferidos 21.359
estados de dinâmica e um registro de simulação mundial no corte 127, zero assets
de mídia e ausência da configuração de provedor. A validação não é um tempo de
abertura da aplicação. A instância isolada usa a porta 8876; a origem continuou
na 8765, com watcher ativo e hashes de configuração preservados.

**Entrega de PERF-01 em 03/12:** oito jornadas conferidas no navegador, com duas
passagens e JSON baixado, no corte efetivo **120** (29/03, opção `#2`). Elenco:
prévia em 1,210 s e conclusão em 5,135 s; Relatórios em 6,995 s e Rotação em
10,585 s na primeira passagem. Repetições distinguem rede de memória do
frontend. [Tabela, calibração SQL e limites](atlas-read-performance.md#oito-jornadas-no-navegador--03122026).
Uma terceira passagem após reinício isolado confirmou as oito jornadas com
estados persistidos e mídia vazia; cache do sistema sem controle, sequência
documentada e metas locais definidas. O item saiu da fila nesse recorte;
PERF-02 e PERF-05 registram os ensaios de geração pendente e Rotação no inventário.

**Entrega de PERF-02 em 03/12:** ensaios de um e quatro cortes pendentes
concluídos em nova cópia isolada, com dinâmica v13, preservação integral dos
resultados e recuperação real de erro na interface. [Método, tempos e limites](atlas-read-performance.md#perf-02--geração-pendente-e-recuperação-na-interface--03122026).
O recorte sai da fila ativa; não estima o custo de atualização de todo o acervo.

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| PERF-03 · P1 · Planejado | Isolar e reduzir o custo restante do agregado legado de Análise sem `view`, mantendo a resposta ampla e os movimentos globais. **Consultas de histórico/gestão**. | PERF-01; [vínculos compactos globais](atlas-read-performance.md#perf-03--vínculos-compactos-antes-dos-detalhes-globais--03122026); [Linha do tempo](atlas-read-performance.md#perf-03--comparação-de-elenco-compartilhada-com-linha-do-tempo--03122026); [partidas compartilhadas em Análise](atlas-read-performance.md#perf-03--candidatos-de-partidas-em-análise-e-comparação-de-temporadas--03122026). Reutilizar as entregas; cache depende de PERF-04. | Transferências: mediana 9,889 → 6,782 s; Linha do tempo: 8,860 → 0,546 s, com percursos reais conferidos. Visão geral: 4,750 → 1,818 s, janela 437.170 → 6.967 observações; mesmo JSON. Agregado: 44,568 → 36,376 s, ainda lento. 35 respostas integrais iguais em nove casos, cortes 7/120/127, projeções e todas as temporadas. Resumo e comparação de temporadas na UI mantêm 58 jogos, 51/7/0 e 172:38. [Primeira observação de empréstimos](atlas-read-performance.md#perf-03--primeira-observação-dos-empréstimos-antes-dos-metadados--03122026): metadados consultados em 1.775 grupos, após consolidar 204.907 observações; contrato histórico preservado. HTTP Empréstimos 4,309 → 1,138 s e agregado 34,857 → 23,240 s neste ensaio; 30 respostas completas iguais, UI real com 3/5 e 1.709 registros globais. [Vínculos globais pelos índices existentes](atlas-read-performance.md#perf-03--vínculos-globais-pelos-índices-existentes--03122026): IDs e clubes associados pelo rowid local da observação, sem novo índice/cache. Neste novo ensaio, agregado 22,176 → 7,334 s e Transferências 6,751 → 4,381 s; 24 respostas integrais iguais e 813 eventos brutos preservados. Uma regressão integrada adicional; 465 Windows, 459 Linux + seis skips e 66 frontend aprovados. [Cursor compacto de 04/12](atlas-read-performance.md#perf-03--cursor-compacto-dos-vínculos-globais--04122026): cursor próprio sem linhas nomeadas nos pares ID/clube, conservando a fábrica da conexão e os índices existentes. Leitor alternado: 4,929 → 3,569 s; CPU 4,844 → 3,484 s, com 813 eventos integrais iguais. 22 respostas HTTP completas iguais em sete cenários, cortes 7/120/127 e todas as temporadas; forte dispersão HTTP impede atribuir todo o ganho de ponta a ponta à mudança. 487 Windows e 481 Linux + seis skips aprovados na candidata. [Denominadores compartilhados de MatchStats](atlas-read-performance.md#perf-03--denominadores-de-matchstats-em-uma-leitura--04122026): união e contagens por temporada em uma leitura, sem somar fixtures repetidas entre temporadas ou alterar a população. Leitor alternado 0,874 → 0,463 s; HTTP Desempenho 1,484 → 1,206 s e agregado 7,082 → 6,665 s nesta rodada. Dez chamadas diretas e 28 respostas HTTP completas iguais em dez cenários, quatro regressões novas e 1.695 relatórios preservados. Sem índice/cache novo. Resta custo residual do agregado e abrangência das jornadas; não extrapolar o ganho do componente, retirar campos, refazer o já otimizado ou generalizar outras carreiras/cache frio. |
| PERF-04 · P2 · Pesquisa condicionada | [MatchStats](atlas-read-performance.md#perf-04--invalidação-da-dinâmica-após-vínculo-de-matchstats--04122026), [importação histórica](atlas-read-performance.md#perf-04--dinâmica-após-importação-histórica--04122026), [visibilidade](atlas-read-performance.md#perf-04--visibilidade-global-e-contexto-dos-derivados--04122026) e [nomes](atlas-read-performance.md#perf-04--nomes-de-clubes-como-entrada-do-mundo--04122026) têm invalidação para novos eventos. [Auditor de identidade de fixtures](atlas-read-performance.md#perf-04--auditoria-da-identidade-de-fixtures--04122026) disponível em JSON/Markdown. Capacidades do helper são neutras (50). **Dados/simulação/cache**. | PERF-01 e contrato temporal v13; ARM-02 para deduplicação. Reutiliza seleção de export, geração e invalidação temporal; modelos/seeds/esquema iguais, sem novo cache. | Quatro eventos cobertos por 28 regressões: identidade/corte/carreira preservados, propagação temporal, notas/idioma/idempotência, concorrência, rollback e Comparação sem estimativa antiga ou geração. Auditor com onze regressões e proteção de saídas; 551 testes Windows e 545 Linux + seis skips na candidata. Auditoria real: 4.511 fixtures/463.096 observações, zero conflitos; parcial por 526 chaves com times zero (34.424 observações não concluídas/não gerenciadas). Estádio/competição estática vazios em todas as observações; não inferir captura de zero variação. Origem e 1.695 relatórios preservados; três respostas HTTP legadas iguais ao baseline no recorte de visibilidade. [Proteção na ingestão](atlas-read-performance.md#perf-04--proteção-da-identidade-na-ingestão--04122026) implementada nas duas fronteiras: colunas presentes coerentes com chaves reconhecidas, IDs inteiros exatos, rollback e pacote preservado, incluindo CSV não listado no manifesto. Seis regressões novas; regra reaplicada a 463.096 observações reais, zero rejeições/divergências e 1.695 relatórios preservados. Entradas de calendário sem times e campos ausentes continuam compatíveis; chaves opacas ficam sem comprovação. [Metadados no corte observado](atlas-read-performance.md#perf-04--metadados-da-partida-no-corte-observado--04122026): lista/detalhe leem competição estática e estádio apenas da observação selecionada, sem herdar o upsert compartilhado; fallback do clube continua identificado. Cinco regressões novas reproduzem mudança posterior, ausência, precisão, outra carreira e Hub; seis respostas HTTP reais iguais, origem e 1.695 relatórios preservados. [Identidade das competições](atlas-read-performance.md#perf-04--identidade-das-competições-no-contexto-selecionado--04122026) isolada no corte explícito: ausência não busca outra carreira/futuro; automáticos são derivados sem escrita ou confiança em mapas legados, com preferência manual preservada e reconstrução explícita disponível. Dez regressões novas; 12 respostas HTTP reais 200, nove payloads prévios iguais, quatro mapas e 1.695 relatórios preservados. As três listagens de mapas passaram sob a proteção somente leitura do ensaio. [Auditor dos derivados](atlas-read-performance.md#perf-04--conferência-somente-leitura-dos-derivados--04122026) disponível em JSON/Markdown, sem geração: compara IDs/versões, identidade reciclada, marcadores/linhas e contexto explícito. No acervo real de 126 cortes: quatro dinâmicas v13 alinhadas, 119 v12 e três ausentes; mundo com 24 marcadores alinhados, 100 cortes com linhas sem marcador e dois vazios. Zero incoerências estruturais detectadas; preferência legada e ausência de assinatura completa impedem certificar atualidade. Doze regressões novas, origem/configuração/24 marcadores e 1.695 relatórios preservados. [Assinaturas das entradas atuais](atlas-read-performance.md#perf-04--assinaturas-das-entradas-atuais-sem-regeneração--04122026) disponíveis no auditor, opcionais por corte/configuração explícitos: fontes, histórico, identidade, MatchStats elegível, mundo e predecessor armazenados. Hashes repetidos do corte 4 iguais; corte 127 cobre 463.096 observações/63 exports, sem gerar ou certificar o legado; custo offline 53,452 s. Doze regressões novas, 612 Windows e 606 Linux + seis skips; resultados dos modelos iguais na fixture anterior e origem/configuração/relatórios preservados. Resta persistir/comparar comprovantes na geração com predecessor/mundo verificados, definir revisão/recuperação dos derivados legados e custo adequado ao uso automático, além das demais entradas/fallbacks. Identidade coerente ou hash atual não certificam a geração antiga. |

### Armazenamento e crescimento

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| ARM-01 · P2 · Pesquisa condicionada | [Envelope/restore do subconjunto e leitores reais em 04/12](atlas-storage-optimization.md#8-arm-01--leitores-reais-em-processo-experimental--04122026). Receita experimental reproduzível; produção permanece TEXT. **Persistência/dinâmica**. | PERF-01/02, cópia consistente e mapa de consumidores reaproveitados. A adaptação só existe em memória no subprocesso; nenhum produtor/leitor do Atlas foi ativado para BLOB. | 85.376 estados v13 dos cortes 1–4 preservados. Sete casos HTTP em quatro variantes com respostas completas iguais; corrupção dos dois campos resulta em HTTP 500 explícito. Histórico anterior/rollback e EA ID reutilizado passaram em fixtures, sem regeneração real. Subconjunto 355.680.256 → 128.544.768 B (−63,86%); tempos ponta a ponta mistos, sem ganho geral demonstrado: perfil 985,841 → 1.097,135 ms e quadro filtrado 1.115,726 → 1.444,642 ms. Decisão: manter TEXT. 512 testes Windows e 506 Linux + seis skips aprovados. Adoção requer política de escrita/versão, reversão operacional, restauração completa e medição controlada; este ensaio não conclui OPS-02. |
| ARM-02 · P3 · Pesquisa condicionada | Avaliar deduplicação temporal de fatos e resultados mundiais. **Persistência/consultas**. | ARM-01 comparado como alternativa menor; PERF-04. | Mapear consumidores SQL e reconstruir qualquer snapshot exatamente. Comparar espaço, escrita e leitura com baseline. Não reutilizar dinâmica só porque `player_states` coincide; sem vantagem demonstrada, não mudar esquema. |

**Entrega de ARM-03 em 03/12:** [inventário somente leitura](atlas-storage-optimization.md#6-inventário-operacional-de-armazenamento--arm-03)
com páginas, WAL/SHM, snapshots por carreira, capacidade livre, comparação entre
coletas e vínculo do manifesto de backup existente. Origem real e cópia com
22.259.601.408 bytes e 126 snapshots; backup anterior de 261 s reutilizado como
evidência histórica, sem executar outro. 388 testes Windows, 382 Linux + seis
skips. `dbstat` indisponível no SQLite Windows; varredura real na cópia offline
concluída no Linux em 1.115,580 s: 225 objetos e 6,38 GB de folga interna,
distinta de freelist zero. O item saiu da fila nesse recorte; nenhuma migração,
limpeza ou retenção foi aplicada.

### UX, navegação e legibilidade

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| UX-01 · P1 · Homologar | Ampliar teclado, foco, largura estreita e idiomas além dos percursos já registrados. **Frontend**. | Menu e histórico atuais; [contenção de Transferências](auditoria-ux-funcional-2026-11-27.md#ux-01--transferências-em-390-px--03122026) reutiliza o cabeçalho responsivo do relatório de atributos. | Transferências: conteúdo excedia 627 px em viewport 390; após o ajuste, 375/375 px com cartões/seletor contidos e tabelas de 980 px rolando no próprio contêiner de 325 px. Conferidos também 720 e 1280 px, console sem erros. Restam matriz das demais rotas, tabelas/filtros/erros, foco/teclado, abrir/voltar e PT/EN/ES, incluindo rótulos antigos dessa página. Corrigir falhas reproduzidas, preservando seleção e rolagem. |
| UX-02 · P1 · Homologar | Uniformizar estados e rótulos de fonte/provedor nas superfícies restantes. **Frontend/dados/IA**. | Catálogo DAD-01 entregue; DAD-05; conservar leitura sob demanda. | [Taxas de Transferências](auditoria-ux-funcional-2026-11-27.md#ux-02--taxas-ausentes-zero-e-saldo-parcial--03122026): ausente não vira €0, zero registrado é conhecido, subtotal/saldo parciais e cobertura explícitos em PT/EN/ES; UI real 13/3 movimentos com 0/16 taxas, APIs 120/127 integralmente iguais e 60 testes frontend/build/paridade aprovados. [Origem da Comissão](comissao-tecnica-atlas.md#ux-02--provedor-configurado-e-origem-do-relatório--03122026): configuração separada do provedor efetivo registrado, legado sem inferência pelo modelo, 1.695 caches preservados e UI real conferida; 461 Windows, 455 Linux + seis skips e 66 frontend aprovados. [Importações, instantes e ausência em 04/12](auditoria-ux-funcional-2026-11-27.md#ux-02--importações-instantes-e-estados-indisponíveis--04122026): textos PT/EN/ES, horário local com fuso e ISO preservado, ordenação por instante, zero separado de contagem indisponível e escopo operacional distinto do corte. 93 testes frontend e build/paridade aprovados; 165 registros reais renderizados em VM nos três idiomas, APIs integrais iguais e cache preservado. Reprodução visual anterior confirmada; conferência visual posterior interrompida por Esc e ainda pendente, sem novas ações de interface após a interrupção. Resta ampliar estados/fontes nas demais superfícies, demais datas e cenários de cartão salvo/atualizado; operação real de provedores segue em SEG-02. CAT-04 mantém denominadores/guardas distintos de goleiro; não uniformizar fórmulas por rótulo. Provedor offline mantém os fatos e zero geração ao navegar. Contenção de Transferências em 390/720 px entregue no recorte de UX-01. |

**Recorte de UX-02 entregue em 03/12:** resumos de Empréstimos e Transferências
agora acompanham as listas após a visibilidade, preservando `sourceSummary`
antes do filtro e declarando `summaryScope=visible_records`. Na cópia real,
carreira 1/corte 120, Empréstimos concilia 1.709 visíveis de 1.775 na origem;
Transferências, 764 de 813. Entradas/saídas do clube permanecem 3/5 e 13/3.
O alcance dos cartões de Empréstimos está explicado em PT/EN/ES.
[Contrato e evidências](auditoria-ux-funcional-2026-11-27.md#ux-02--totais-dos-movimentos-e-visibilidade--03122026).
UX-02 continua em homologação pelas demais superfícies da linha acima.

### Análise esportiva, elenco e competições

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| FUT-03 · P2 · Homologar | Ampliar trajetória de atributos, promoção e primeira atuação profissional. **Elenco/base/histórico**; AT-017/018. | DAD-04 e expansível da base existente. | [Cadastro e evidência profissional](plano-evolucao-2026-11-10/p09-base-transicao.md#fut-03--registro-da-academia-e-evidência-profissional--03122026): presença em roster não prova promoção; corrigidas 8/14/16 classificações nos cortes 7/120/127. Tela e Comissão compartilham vínculo/minutos/identidade e fonte da primeira atuação capturada, sem alegar estreia absoluta. UI real conserva Vargas com um ponto e Bucuane com duas datas; Brandão/Stepanović fora da academia, atuações controladas por fixture. Cache com 1.695 entradas preservado; 468 Windows, 462 Linux + seis skips e 69 frontend. [Trajetória no perfil](plano-evolucao-2026-11-10/p09-base-transicao.md#fut-03--trajetória-no-perfil--03122026) implementada na aba Evolução: observações por fase, deltas datados e intervalo de passagem sem data exata inferida. Leitura real de Brandão/Stepanović/Vargas/Bucuane; perfil inicial conferido por HTTP e UI, sem lote de derivados. 472 Windows, 466 Linux + seis skips e 72 frontend. Resta visita real ao perfil profissional após atualização dos derivados da cópia e outras transições/carreiras/atributos. Nunca atribuir minutos profissionais à base nem preencher ausências. |
| FUT-04 · P2 · Homologar | Conferir classificação, fases, recordes e fechamento de temporada em formatos distintos. **Competições/relatórios**; AT-022. | DAD-04/05; regras e calendário atuais. | [Recordes verificáveis](plano-evolucao-2026-11-10/p11-comissao-semestre.md#fut-04--recordes-com-placar-e-partidas-verificáveis--03122026): placar ausente não vira empate/zero; lacunas interrompem sequências e data desconhecida impede marca cronológica. Cobertura e links por observação nos jogos que sustentam cada marca, com abrir/voltar real preservando o corte. Três respostas reais preservadas nos campos anteriores, 174 referências conferidas, catálogo de temporada igual; 477 Windows, 471 Linux + seis skips e 75 frontend. [Tabela reconstruída e cobertura](plano-evolucao-2026-11-10/p11-comissao-semestre.md#fut-04--tabela-reconstruída-placares-parciais-e-empates--04122026): valida clubes/placares sem truncar frações nem gerar linhas falsas; resultados parciais e empates em pontos/saldo/gols deixam posição desconhecida. Contextos atual/pré-jogo compartilham a restrição; fase de liga mantém pontos separados da eliminatória. Avisos PT/EN/ES e payload legado sem cobertura inferida. Sete regressões backend novas e cinco frontend; quatro respostas HTTP reais preservadas nos campos anteriores e 12 renderizações em VM, fonte e 1.695 relatórios intactos. [Grupos do calendário e rodada registrada](plano-evolucao-2026-11-10/p11-comissao-semestre.md#fut-04--grupos-do-calendário-e-rodada-registrada--04122026): código de grupo/fase separado de rodada explícita, com fonte, zero e origem mista preservados; interface PT/EN/ES e payload legado neutro. Quatro respostas reais iguais nos demais campos e 24 renderizações em VM; 600 Windows, 594 Linux + seis skips e 103 frontend. Restam regulamentos específicos de desempate, cobertura global de participantes, fonte/calibração real de formatos híbridos/fases e rodada oficial, homologação visual após o Esc, origem simulada identificada e fechamento em outros formatos. Falta de cobertura mantém posição/fase desconhecida. |

### IA e Comissão Técnica

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| IA-02 · P1 · Homologar | Completar os modos e cenários sem amostra atual e o aceite esportivo da leitura assistida. **Comissão/produto**; AT-021. | [Amostra fixa e revisão independente de 03/12](comissao-tecnica-atlas.md#ia-02--amostra-fixa-e-revisão-independente--03122026); [manifesto](commission-quality-sample.json); UX-02. Reuso de `audit_commission_reports.py`, sem nova geração. | Sete relatórios v37 em cinco modos, 20 frases: 19 passam pelas regras e uma é rejeitada; revisão separada registra sete sínteses descritivas úteis, cinco repetições, duas genéricas, uma não sustentada e cinco para revisão. Identidade, payload e referências fixados por hashes; CLI UTF-8 e leitura sem alteração das 1.695 linhas comprovados. Onze regressões novas; 440 Windows e 434 Linux + seis skips. Faltam v37 reais de `next_match`, `player_form` e `player_season`, reserva com participação comprovada, revisão humana e referências na UI dos novos escopos. Pouca minutagem não comprova reserva; estrutura aprovada não comprova qualidade. IA-03 não foi liberado. |
| IA-03 · P2 · Homologar | Fechar o gate de liberação do replay histórico completo. **Comissão/operação**; AT-021/022/023. | IA-02, SEG-02 quando cloud, OPS-02. | Evidência coletiva e individual aceita no modelo/versão escolhidos; cópia isolada, backup, pausa/retomada, reutilização e progresso. Existência do CLI ou `state=complete` não comprova qualidade. Não iniciar lote nesta reorganização. |

### Segurança, provedores e privacidade

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| SEG-01 · P0 · Homologar | Fechar o aceite operacional de credenciais no Windows. **Configuração/segurança**; AT-001/P01. | Proteção por usuário e API sanitizada existentes. | Instalação com chave nova/legada, falha de proteção e troca de usuário; GET, UI e logs sem segredo. Inventariar exposição legada em backups/páginas antigas sem imprimir valores ou apagar acervo. Testes passam, mas não substituem instalação real. |
| SEG-02 · P2 · Homologar | Fechar contratos reais de provedor, failover, limites e consentimentos. **Comissão/configuração**; AT-004/023. | Provedor configurado e consentimento aplicável; SEG-01. | Rodada externa pequena e identificada, revogação, timeout/429, reserva autorizada, provedor efetivo e custo observado. Não pressupor gratuidade por nome de modelo/free tier; limites e cobrança devem ser verificados no momento. Sem acesso, manter teste real pendente e modo offline funcional. |

### Operação, testes e distribuição

| ID · prioridade · estado | Resultado restante e responsável | Dependência | Aceite verificável |
| --- | --- | --- | --- |
| OPS-02 · P1 · Homologar | Concluir restauração/reset em escala e aceite dos pacotes reais/raiz compartilhada. **Workspaces/SQLite/operação**. | [Proteções e validação isolada de 03/12](plano-evolucao-2026-11-10/governanca-e-validacao.md#recuperação-operacional--ops-02--03122026). Backup consistente e writer guard reutilizados. | Oito regressões com schema completo: WAL com leitor ativo, restore com dump idêntico/integridade, rollback, import concorrente após reset, outra carreira preservada e arquivos externos protegidos. Reset recusa capacidade insuficiente antes do backup. Na cópia real de 22,26 GB, preflight somente leitura pediu 69,00 GB versus 44,96 GB livres; nenhum backup/reset iniciado. Sete referências de pacotes reais sem pastas presentes não comprovam ensaio de arquivos existentes. Falta rodada grande com capacidade e separação da raiz compartilhada; não usar banco ativo como bancada. |

## Ordem de execução e dependências

| Onda | Foco e itens | Saída / limite |
| --- | --- | --- |
| 0 · Confiança operacional | SEG-01 e EXT-01 como homologações específicas; OPS-03 entregue no recorte de instalação/ativação observada. | Evidência do cenário real ou gate nomeado como pendente. Não bloquear análise determinística já disponível por falta do jogo/provedor. |
| 1 · Fechar o uso diário | PERF-01, diagnóstico EXT-02, DAD-01/03/04/05/06 e OPS-01 entregues nos recortes registrados. | Catálogo/cobertura verificáveis, CI rastreável, linha de base e família posicional clara. Cada corte pode ser entregue independentemente quando não alterar contrato alheio. |
| 2 · Homologações dirigidas e latência | UX-01/02, IA-02, EXT-03, PERF-03 e OPS-02; FUT-01/02, PERF-02/05 e IA-01 entregues nos recortes registrados. | Jornadas e amostras além dos recortes antigos; otimizações apenas onde a medição justificar. Casos com pênalti alimentam DAD-02. |
| 3 · Expansão com evidência | FUT-03/04 e EXT-04; UX-03 e ARM-03 entregues nos recortes, avaliar ARM-01 e PERF-04. | Gestão/história mais amplas e decisão medida sobre codec/cache. IA-03 e SEG-02 continuam sujeitos aos gates próprios. |
| 4 · Pesquisa opcional | EXT-05/06/07 e ARM-02. | Primeiro um relatório de viabilidade/paridade; não há promessa de substituir Lua, capturar base ou comprimir produção. |

**Próximo corte independente recomendado:** usar o diagnóstico e as assinaturas offline de PERF-04 para persistir comprovantes na geração e definir a revisão/recuperação dos derivados legados, com predecessor/mundo verificados e custo compatível com os leitores. A auditoria estrutural foi entregue; 122 de 126 cortes têm pendências de versão/estado, sem autorizar regeneração em lote ou certificar os demais como atuais. PERF-03 também mantém trabalho independente nas consultas residuais, com medição e preservação do payload. O resolvedor de competições já isola o corte explícito e não regrava mapas ao navegar; preferências manuais e reconstrução explícita permanecem. Competição estática e estádio na lista/detalhe já usam a observação do corte; isso não certifica todas as entradas dos modelos nem os demais fallbacks de mídia. A proteção semântica no validador/importador já foi entregue, com calendário sem times preservado e replay somente leitura do acervo; os contratos de MatchStats, importação histórica, visibilidade e nomes já existem para novos eventos. Capacidades do helper são neutras, sem sistema editável a reconstruir. Não ampliar cache antes de provar as demais dependências; assinaturas das entradas atuais não reparam nem certificam retroativamente o legado. A varredura offline nova não deve entrar em cada navegação. ARM-01 já tem leitores experimentais e sete fluxos comparados em quatro variantes; a rodada não demonstrou ganho geral e a decisão é manter produção em TEXT. Adoção de BLOB depende de política de escrita/versão, reversão operacional, restauração completa e medição controlada. UX-01/02 mantêm a homologação visual pendente de Importações após a interrupção por Esc, além das outras rotas, larguras e teclado; a implementação e os testes automatizados desse recorte já foram registrados. EXT-03 já tem conferência reproduzível e um novo recorte real; aguarda outros pares/relógios. EXT-04 já tem inventário utilizável e seus campos novos aguardam calibração semântica. O cursor compacto de PERF-03 foi validado em 04/12, mas a latência total continua aberta e precisa de medição mais estável. OPS-03 foi entregue no recorte: instalação com backup e hashes, novo monitor 1.1.10 observado e snapshot de inicialização validado/importado em 04/12. Não repetir a cópia; EXT-01 conserva os ciclos pós-jogo ainda não homologados. PERF-01/02/05 e UX-03 estão entregues nos recortes registrados; reaproveitar suas medições, componentes e administração. DAD-02 continua dependente dos cinco pares reais faltantes. Os P0 mantêm seus cenários operacionais próprios, sem autorizar reconfiguração de chaves, novo jogo ou transmissão externa por inferência.

Não existe dependência geral de Diário/P07 nem de benchmark AT-020. ARM-01 não é pré-requisito para otimizar consultas. EXT-05 não é pré-requisito para aproveitar posse, passes ou participação já comprovados.

## Remapeamento dos identificadores anteriores

### AT e pacotes P

| Origem | Disposição atual |
| --- | --- |
| AT-001 · P01 | Implementação preservada; SEG-01 fecha instalação e legado, SEG-02 fecha operação cloud. |
| AT-002 · P02 | Correção temporal existente; regressões atuais aprovadas. Casos adicionais ficam em DAD-04/05 e FUT-02, sem reabrir correção já entregue. |
| AT-003 · P12 | EXT-01. Recibos e testes de vínculo não encerram homologação nativa repetida. |
| AT-004 · P01/transversal | OPS-01 entregue no recorte: regressão completa e build com evidência remota. SEG-02 mantém contratos reais de provedor, consentimento e limites; CI não homologa jogo ou serviço externo. |
| AT-005/006/007 · P03 | Contrato inicial e catálogo DAD-01 entregues nos recortes registrados; DAD-02/04/05/06 e EXT-02/03 fecham extensões específicas. |
| AT-008/011 · P07 | Diário e contexto manual integrados ao fluxo automático estão **superados pelo escopo automático**. Preservar legado, sem nova entrega manual. UX-03 entregue no recorte de administração; IA-01 e regressões preservam as fronteiras. |
| AT-009 · P07 | Escalação/participação automáticas seguem em EXT-03 e FUT-01/02. A proposta de observação manual não é dependência. |
| AT-010 · P07 | Formação rival confirmada continua condicionada à fonte. EXT-06; estimativa deve manter seu rótulo e não usar a folha do próprio clube como prova. |
| AT-012/013/015 · P08 | Rotação/contexto existentes; FUT-02 e DAD-05 homologam amplitude. Posse já integrada, sem bloqueio genérico BL-10. |
| AT-014/016 · P06 | Profundidade/comparação existentes; FUT-01/02, DAD-03 e UX-01. Comparação individual com amostra pequena usa sinalização; não impor a ela o gate de outro serviço. |
| AT-017 · P06 | Histórico/evolução existentes; DAD-04 e FUT-03. FUT-05 entregue no recorte documentado, com relatório coletivo de atributos e homologação visual. |
| AT-018 · P09 | Expansível e trajetória entregues; FUT-03. H23/prontidão sem fonte continuam excluídos; planos manuais não retornam. |
| AT-019 · P10 | **Cancelado**: simulador de mercado/sucessão não retorna à fila. Histórico automático de movimentações continua em DAD-04. |
| AT-020 | **Fora do ciclo**: benchmark comparativo de modelos. Não confundir com PERF-01 ou testes funcionais de provedor. |
| AT-021 · P11 | Amostra e revalidação entregues; IA-01 fecha elegibilidade no recorte de 03/12, IA-02/03 mantêm qualidade e replay explícitos. |
| AT-022 · P11 | Relatórios temporais entregues; DAD-03/04/05 entregues nos recortes; FUT-04 amplia coerência/formatos. FUT-05 acrescenta atributos e contrato no corte. |
| AT-023 · P11/P01 | Controles existentes; SEG-02 e IA-03 mantêm operação/custo e liberação pendentes. |
| AT-024 · P04 | Goleiros implementados; FUT-02 e DAD-05 ampliam aceite. |
| AT-025 · P05 | Defesa implementada; FUT-02. Minutos conjuntos reais continuam EXT-06, sem impedir contexto estimado. |

### Bloqueios BL

| Origem | Estado do bloqueio e destino |
| --- | --- |
| BL-01 | Contrato por fixture e inventário DAD-01 entregues nos recortes registrados; sai o bloqueio genérico. Cobertura cruzada continua em DAD-05. |
| BL-02 | Semântica distinta preservada; paridade com pênalti segue DAD-02. |
| BL-03 | Há passes detalhados do save, inclusive quebra-linhas no contrato documentado. Não declarar o campo globalmente ausente; ampliar paridade/cobertura em EXT-03. |
| BL-04 | XI salvo e participação automática existem em recortes específicos; não há universalidade nem hierarquia confirmada. EXT-03 e FUT-01/02. |
| BL-05 | Posição observada por atuação existe; segmentos por função continuam sem prova universal. EXT-03/06 e FUT-02. |
| BL-06/07 | Serviços e testes de goleiro/defesa já existem; FUT-02/DAD-05 substituem o bloqueio de construção por homologação dirigida. |
| BL-08 | Co-presença implementada; minutos juntos reais condicionados a EXT-06. |
| BL-09 | Proposta de coleta manual superada; fonte automática/estimativa explícita em EXT-06. |
| BL-10 | Bloqueio genérico de posse **superado** pelas entregas documentadas. Restam cobertura por partida e novas fontes em DAD-05/EXT-03. |
| BL-11 | Restrição de partidas da base mantida. Cadastro/trajetória não dependem dela; FUT-03 e pesquisa EXT-07. |
| BL-12 | Cancelado junto com P10/AT-019. |
| BL-13 | Reconciliação e identidade histórica seguem DAD-04/05, sem presumir toda divergência como falha. |

### Capacidades H

A matriz de novembro continua sendo a origem das fórmulas e alternativas, **não um retrato da implementação atual**. Este mapa cobre H01–H35 sem portar pesos ou scores por padrão.

| IDs de origem | Destino de acompanhamento |
| --- | --- |
| H01/H02/H03/H04/H05/H07/H32 | DAD-01/02/05, EXT-03; agregadores, amostras e fontes existentes preservados. |
| H06/H08/H09/H10/H19/H21/H22 | FUT-01/02, EXT-03/06; função e hierarquia só quando comprovadas. |
| H11/H12/H13/H14/H15/H16/H17 | FUT-02/DAD-05; H17 real condicionado a EXT-06. Não portar índice composto pronto. |
| H18/H20/H35 | EXT-03/06, FUT-01/02; posse disponível não prova intenção tática nem formação rival. |
| H23 | Excluído da construção; pesquisa EXT-07 requer nova fonte. |
| H24/H25/H26/H28 | FUT-03/DAD-04; trajetória automática aprovada, score/prioridade manual superados. |
| H27 | Cancelado com AT-019/P10. |
| H29/H30/H31 | DAD-04/05 e FUT-03/04. |
| H33/H34 | Relatórios existentes e IA-01/02/03, DAD-05. |

## Manutenção e critérios de fechamento

Cada corte de trabalho deve citar os IDs deste backlog e as origens pertinentes. Ao terminar, atualizar a linha correspondente com commit/PR se houver, cenário, comandos, resultado, artefato permanente e limites. Mover para o inventário de entregas somente o escopo comprovado; registrar o restante como delta, sem duplicar a entrega inteira.

Aceite técnico exige o contrato e seus casos negativos; aceite de UI exige o percurso real; captura exige export/log real; qualidade esportiva exige revisão das afirmações. A [governança anterior](plano-evolucao-2026-11-10/governanca-e-validacao.md) continua útil para evidência, backup e reversão, com sequência e escopo substituídos por este documento. Mudanças de arquitetura persistente exigem decisão durável conforme as convenções do projeto; este remapeamento não aprova migração ou novo framework.

### Verificação desta revisão

- Código-base: `39cff82`; árvore inicialmente sem alterações reportadas por `git status --short`.
- `python -B -m unittest discover -s tests -q`: **287 aprovados**, em 10,683 s.
- `node --preserve-symlinks --preserve-symlinks-main --test frontend/tests/selection.test.cjs`: **23 aprovados**.
- Conferência documental: 21 arquivos, 217 destinos locais existentes, 34 IDs únicos e cobertura integral do remapeamento AT-001–025, P01–P12, BL-01–13 e H01–H35. A conferência de destinos não validou URLs externas nem âncoras antigas.
- `git diff --check`: aprovado. As mudanças desta revisão são documentais; os testes não representam inspeção visual ou execução no jogo.

## Fontes de consulta

- [Auditoria UX de 26/11, histórica](auditoria-ux-funcional-2026-11-26.md) e [auditoria de 27/11 com entregas até 30/11](auditoria-ux-funcional-2026-11-27.md).
- [Auditoria de comparação e relatórios de 01/12](auditoria-comparacao-relatorios-2026-12-01.md) e [contrato de comparação](player-comparison.md).
- [Performance](atlas-read-performance.md) e [armazenamento](atlas-storage-optimization.md).
- [Plano anterior e suas seis entregas](plano-evolucao-2026-11-10/README.md), [matriz H](plano-evolucao-2026-11-10/matriz-reaproveitamento-hub-atlas.md), [BL](plano-evolucao-2026-11-10/backlog-metricas-hub.md) e [P01–P12](plano-evolucao-2026-11-10/plano-execucao-integracao-hub.md).
- [Relatórios](monthly-reports.md), [Comissão](comissao-tecnica-atlas.md), [mapa de dados](database_map.md) e [lançador de replay](replay-comissao-tecnica-cli.md).
- [Sonda de torneio juvenil](../exporter/FC26_YouthTournamentProbe_README.md) e [contrato atual de snapshot](../schemas/FC26_CareerTracker_Snapshot_Contract_v1.2.0.json).
