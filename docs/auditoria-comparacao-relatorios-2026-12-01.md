# Auditoria de comparação e relatórios — 01/12/2026

## Resultado

A comparação apresentou coerência de cálculo nas dez famílias de posições do
elenco profissional. Foram executados 756 cenários com dados reais: 30 pela API
da aplicação e 726 diretamente pelo serviço Python, lendo o SQLite real. Não
foram encontradas divergências nas 389.760 verificações de métricas e 18.144
verificações de resumos. Esses números representam verificações automatizadas,
não partidas ou inspeções visuais independentes.

Foram corrigidos um arredondamento antecipado nos relatórios por período e a
reutilização de três análises salvas da Comissão que não satisfaziam as regras
atuais de evidência. A precedência diferente de notas/minutos entre relatórios
e comparação foi explicitada na interface, nos três idiomas, e no Markdown.

## Ambiente e limites do corte

- Workspace **ARGILA**, `ws_f5151a33099c`; Plymouth Argyle, clube 1929, carreira 1,
  fingerprint `fc26v2-e7050151`, temporada interna 1.
- Snapshot **126**, data da carreira **01/05/2026**, sequência de importação 125.
- Banco ativo: `%LOCALAPPDATA%/ProjectAtlasTracker/workspaces/ws_f5151a33099c/atlas_tracker.sqlite3`.
- A temporada contém 66 partidas concluídas. O relatório tem 63 atletas históricos,
  incluindo vínculos além dos 33 profissionais presentes no corte.
- Base do código no início da auditoria: `3525f0ba7deb8048cedb2c6ccc61c655a94f399a`.
  A revisão esportiva permaneceu estável entre o início e o fim da bateria.

Consultas de conferência usaram SQLite `mode=ro` e GETs locais. Não houve geração
de texto por modelo, alteração de save, exclusão de cache, migração, dependência
nova ou alteração de exportadores. O Atlas foi reiniciado para carregar as
correções e mantido em janela desktop, com watcher ativo. O watcher mantém seu
comportamento normal de importação; a auditoria não escreveu dados esportivos.

## Famílias e jogadores conferidos

| Família | Quantidade | Jogadores no corte |
|---|---:|---|
| Goleiros | 3 | Conor Hazard, Luca Ashby-Hammond, Miloš Stepanović |
| Zagueiros | 6 | Bradley Ibrahim, Brendan Galloway, Brendan Wiredu, Issa Mane, Mathias Ross, Pleguezuelo |
| Laterais direitos | 2 | Matthew Sorinola, Thomas Aquilina |
| Laterais esquerdos | 2 | Jack MacKenzie, Stopira |
| Volantes | 5 | Haitham Al Qarawli, Ibrahim Mbow, Italo, Joe Ralls, Malachi Boateng |
| Meias centrais | 1 | Caleb Roberts |
| Meias ofensivos | 3 | Caleb Watts, Jamie Paterson, Teko Keita |
| Pontas/meias esquerdos | 3 | Alisson Bueno, Nishan Velupillay, Ruben Providence |
| Pontas/meias direitos | 4 | Ayman Benarous, Flávio Brandao, Ronan Curtis, Xavier Amaechi |
| Atacantes | 4 | Bim Pepple, Christian Carvalho, Lorent Tolaj, Owen Oseni |

Todos os 33 profissionais entraram na bateria, inclusive os sem atuação. As
famílias de pontas incluem LM/RM e LW/RW, preservando a posição cadastrada
individual. Há apenas um CM cadastrado; esse caso foi comparado com outra posição
e exercitado nos filtros observados do meio-campo. Não existe um par de dois CMs
cadastrados nesse elenco para validar com dados reais. A bateria não corresponde
a todas as combinações possíveis de pares e filtros.

## Cenários e conferência das fontes

Foram verificados totais e por 90, taxas e razões, derivados, regularidade,
diferenças absolutas/relativas, inversão dos jogadores e coberturas. O conferente
independente recompôs fórmulas e conjuntos elegíveis pelos registros originais;
não usou o agregador da comparação para produzir o valor esperado.

Os cenários incluíram meses, competições, posições observadas, titular/reserva
utilizado, divisões do adversário e suas interseções; cortes históricos; amostras
vazias ou pequenas; ausência de MatchStats; zeros reais e denominadores zero.
Cinco pedidos inválidos também tiveram o erro esperado. Os testes automatizados
do projeto complementam esses casos com componentes ausentes, conflitos de
proveniência, regularidade nas fronteiras e isolamento de carreira/corte.

A reconciliação com os relatórios por período cobriu 290 registros jogador/mês,
3.040 totais compartilhados e 2.475 taxas comparáveis, além da renderização dos dez
meses e do consolidado Markdown. Uma conferência adicional de restrições lógicas
nos dados originais realizou 13.880 verificações, sem violações: por exemplo,
passes completos não excederam tentados e finalizações no alvo não excederam o
total. Essa conferência verifica consistência interna, não a fidelidade do
exportador ao que aconteceu no jogo.

### Arredondamento por 90 corrigido

O relatório mensal calculava por 90 depois de arredondar os totais do agregador.
Em novembro/2025, Oseni teve 94 minutos com a métrica disponível e NPK-xG original
de 2,449428. A comparação retornou `2,345197021276596`, apresentado como **2,35**;
o relatório apresentava **2,34** ao usar antecipadamente o total público `2,449`.

O relatório agora acumula com `aggregate_detailed_stats(..., precise=True)` para
calcular por 90 e arredonda somente o resultado. Os totais públicos e a regra de
cobertura dos demais relatórios foram preservados. Após a correção, 2.843 valores
por 90 dos relatórios foram recalculados sobre os registros originais, sem
divergências. Na API real, após reiniciar, Oseni passou a **2,35**. A regressão está
em `tests/test_monthly_reports.py::test_monthly_per90_rounds_once_from_source_totals`.

### Diferenças explicadas pela origem

Em 229 registros jogador/mês houve diferença em algum resumo de notas ou minutos
entre comparação e relatório. A reconstrução independente confirmou a regra
existente: a comparação prioriza o histórico da carreira; o relatório por período
prioriza MatchStats, usando histórico quando faltam os registros correspondentes.
Isso não autoriza misturar as fontes para melhorar a cobertura de um indicador.

A nota explicativa foi acrescentada à evolução temporal em PT/EN/ES e ao Markdown.
Totais e taxas só foram exigidos iguais quando fonte, amostra e regra de cobertura
eram comparáveis. O relatório pode exigir cobertura completa onde a comparação
apresenta uma amostra parcial identificada.

## Coerência dos textos da Comissão

Foram inventariados **1.695 relatórios salvos**, em oito modos, com 7.188 itens.
O reprocessamento local de validação examinou 5.926 itens do modelo usando seus
catálogos originais, sem chamar um provedor. As 1.262 entradas determinísticas
restantes não foram tratadas como afirmações geradas pelo modelo.

Em 596 relatórios alguma afirmação não passou pelas regras atuais. Grande parte
é legado ou mudança de contrato, incluindo tipos antigos de afirmação; esse
número não significa que 596 relatórios estejam atualmente visíveis ou que todos
contenham números falsos. Versões antigas já eram excluídas da reutilização.
Foram encontrados exemplos históricos de confusão entre porcentagem de passes e
dribles e de atribuição invertida de gols sofridos ao visitante. Eles não foram
apresentados como falhas da versão atual.

Na versão atual, v37, havia **192 relatórios**, com 530 afirmações do modelo.
527 passaram na revalidação; três mencionaram atuação no **terço final** sem
coordenadas ou evidência segmentada no catálogo:

| Snapshot | Partida | Atleta | Limitação |
|---:|---:|---|---|
| 77 | 1506 | Jamie Paterson (199960) | Passes não comprovam atuação no terço final |
| 113 | 1313 | Tegan Finn (75330) | Duelos ofensivos não comprovam zona do campo |
| 113 | 1653 | Ruben Providence (264311) | Finalizações não comprovam zona de atuação |

A elegibilidade do cache agora reaplica o validador atual às afirmações do modelo
contra os fatos originais, mesmo quando a versão do relatório não mudou. Os
189 relatórios compatíveis continuam elegíveis; esses três ficam ignorados, sem
apagar nem modificar seus registros. A leitura não gera substitutos automaticamente.
Na API real, os três casos passaram de cache reutilizável para `state=missing`,
`cached=false`, sem resultado; o controle válido de Hazard, snapshot 119/partida
1723, continuou reutilizável (`state=stale`, `cached=true`).

As quatro regressões de `tests/test_commission_cache_coherence.py` cobrem afirmação
numérica válida, zona não comprovada, número conflitante e resumo determinístico.
Passar no validador não prova a qualidade de toda interpretação esportiva nem
esgota todas as formas possíveis de afirmação sem suporte.

## Conferência visual e verificações finais

No Chrome servido pelo Atlas real, foi conferido Hazard × Ashby-Hammond: a
cobertura individual diferiu corretamente, os percentuais de defesa usaram seus
denominadores e a diferença apareceu em pontos percentuais. Com **reserva utilizado**,
ambos ficaram sem atuações filtradas: resumo geral preservado, minutos/notas e
métricas ausentes apresentados sem inventar zeros. A evolução temporal exibiu a
nova explicação das fontes. O console dessa sessão não registrou erros.

As verificações anteriores de ida/volta por partida e perfil, filtros combinados
e largura estreita estão registradas em [Comparação de jogadores](player-comparison.md).
Não foram repetidas como se cada uma das 756 consultas fosse uma navegação visual.

- Suíte Python completa: **287 testes aprovados**.
- Frontend: **23 testes aprovados** em `frontend/tests/selection.test.cjs`.
- Compilação TypeScript e regeneração de `atlas/static/app.js`: concluídas.

No ambiente Windows com sandbox, Node exigiu `--preserve-symlinks` e
`--preserve-symlinks-main`. Comandos utilizados:

```powershell
python -B -m unittest discover -s tests -q
node --preserve-symlinks --preserve-symlinks-main --test frontend/tests/selection.test.cjs
node --preserve-symlinks --preserve-symlinks-main frontend/node_modules/typescript/lib/tsc.js -p frontend/tsconfig.json
```

## Limitações que permanecem

- O agrupamento resumido existente dos relatórios coloca CAM/LAM/RAM em `ATT`;
  isso ocorreu em 51 registros jogador/mês conferidos. A posição original continua
  preservada. O grupo é amplo e não deve ser interpretado como prova de atuação
  de centroavante ou familiaridade tática.
- Não foram comprovados PlayStyles, familiaridade tática, distâncias ou o
  denominador de finalizações sem pênalti. Esses campos continuam indisponíveis.
- São conferências do banco e dos exports existentes, sem observação do jogo ao
  vivo. Não se reconstruiu posição por trecho, titularidade por minutos ou dados
  ausentes. O corte selecionado limita as conclusões.

Evidências locais, ignoradas pelo Git, ficam em `artifacts/comparison-coherence/`:
`audit.py`/`audit.json`, `saved-analysis-audit.json`, `replay_saved.py`/
`saved-analysis-replay.json`, `saved-analysis-concrete-findings.json`,
`eligibility-and-source-constraints.json`, `report-rates-after-fix.json`,
`live-before-fix.json`, `live-after-fix.json`, logs de testes e de inicialização.
Os artefatos preservam o resultado detalhado desta execução; as regras e
regressões permanentes ficam nos módulos, testes e documentos vinculados acima.
