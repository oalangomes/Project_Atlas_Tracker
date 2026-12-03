# P05 — Defesa contextual (AT-025; H14–H17)

O serviço `atlas/defense_context.py` consulta exports MatchStats completos e vinculados, resolve o clube gerenciado no snapshot de origem e usa somente posições observadas com proveniência confiável, disponíveis até o corte temporal selecionado. A resposta `defenseContext` é consumida por **Análise → Match data**, pela **Comissão Técnica** e pela aba **Squad** do relatório da temporada.

## Contratos de cálculo

| Capacidade | Cálculo | Fonte e exclusão |
| --- | --- | --- |
| H14 · ações diretas | Soma de desarmes, interceptações, bloqueios e cortes por atleta. `/90` = soma com minutos correspondentes × 90 / soma desses minutos. | Linhas individuais FC26, com amostra por campo. Campo ausente não vira zero. Se uma linha com ação não tiver minutos, a soma bruta permanece e o `/90` do campo fica indisponível. |
| H15 · exposição individual estimada | Para cada fixture, valor coletivo adversário × minutos observados do defensor / 90; a soma é dividida por Σ(minutos observados / 90). Clean sheet estimado = minutos do atleta em fixtures com zero gol sofrido / minutos em fixtures com gols sofridos conhecidos. | Só com posição defensiva observada (`CB`/laterais/volante) e minutos positivos. xGA usa xG total adversário quando o contexto de pênaltis permite derivá-lo; chutes e clean sheet têm amostras próprias. |
| H16 · setores | Mesma média contextual ponderada, agregada por minutos de atletas na função observada. | Zaga, laterais e volante separados; o painel derivado requer **≥270 minutos com xGA e ≥3 fixtures distintos**. Cada indicador setorial exige também sua própria cobertura de 270 minutos e três fixtures. A resposta preserva a amostra de setores não qualificados, sem publicar seus indicadores. |
| H17 · pares | Conta fixtures em que ambos tiveram posição defensiva observada e minutos positivos. `Σ min(min A, min B)` é somente **limite superior** para minutos de possível sobreposição. | O campo `simultaneousPresenceConfirmed` permanece falso. O limiar histórico de 180 min aparece apenas como referência para o limite superior; não qualifica “minutos juntos”. |

Essas médias descrevem o contexto coletivo dos jogos em que cada defensor participou. Não identificam chutes, gols ou xG ocorridos enquanto ele estava em campo, nem atribuem responsabilidade individual. O xGA convencional não é post-shot xG. A soma de exposições de vários defensores pode exceder o total da equipe; ela não deve ser interpretada como total aditivo.

O serviço expõe contagens de fixtures, linhas sem posição confiável, linhas sem minutos e amostras próprias de xGA, chutes e clean sheet. Exports duplicados do mesmo fixture são reduzidos à versão vinculada mais recente dentro do corte temporal. Linhas sem equipe gerenciada e adversária são excluídas com contagem explícita.

## Verificação

- `py -3 -m unittest discover -s tests -q`: 167 testes passaram, incluindo sete novos casos de fonte direta, xGA ausente, minutos e posição incertos, qualificação setorial e por campo, dupla substituída e snapshot histórico.
- `npm run build` no frontend: passou.
- Consulta **somente leitura** ao banco ativo: 33 fixtures completos e vinculados no recorte da temporada atual, com 245 linhas defensivas de posição confiável e minutos positivos; os três setores atingem o corte. Esses números descrevem apenas o workspace consultado, não são benchmark do serviço nem homologação da captura.

Pendente de fonte externa: cronologia confiável de substituições para medir sobreposição real de pares e atribuir eventos/xGA ao intervalo em campo (BL-08/P12).

## FUT-02 — Amostras de setores, pares e rotação · 03/12/2026

O quadro de setores agora mantém visíveis as amostras observadas quando nenhum
setor alcança o limiar, com os indicadores indisponíveis e a classificação
explícita. Antes, o serviço preservava as contagens, mas a tela ocultava toda a
tabela. A seção informa em PT/EN/ES que soma minutos dos atletas de cada setor,
com xGA disponível; esses minutos podem exceder a duração dos jogos. O campo
`sectorPanelAvailable` continua descrevendo a existência de setor qualificado,
sem mudar o significado para “há tabela de amostras”.

A qualificação agora usa os minutos antes do arredondamento de apresentação,
tanto no limiar geral de xGA como na cobertura própria de chutes, chutes no alvo
e clean sheet. Uma regressão reproduziu 3 × 89,99 = 269,97 minutos erroneamente
qualificados como 270. A amostra pública continua arredondada a uma casa decimal;
quando esse arredondamento cruza o limiar, a tela mostra `< 270` e mantém o
indicador indisponível. O caso de arredondamento foi comprovado em fixtures
sintéticas; os payloads reais deste recorte não mudaram.

Na cópia ARGILA, carreira 1 / temporada 1, os payloads integrais de defesa
permaneceram iguais ao cálculo anterior nos cortes 7, 9, 11 e 120:

| Corte | Estado observado | Consequência |
| --- | --- | --- |
| 7 · 22/07/2025 | Um export; zaga, laterais e volantes com 182 minutos e uma partida coberta cada | Sem setor qualificado; a tela agora mostra as três amostras e `–` nos indicadores |
| 9 | Dois exports; posição confiável ainda disponível para somente uma partida por setor | Sem preencher a posição ausente por cadastro; amostras mantidas |
| 11 · 02/08/2025 | Três exports; zaga 387, laterais 341 e volantes 364 minutos, mas só duas partidas cobertas por setor | Minutos suficientes não substituem o mínimo de três partidas |
| 120 · 29/03/2026 | Zaga 9.523 min / 51 partidas, laterais 9.713 / 53 e volantes 9.586 / 53 | Três setores qualificados; xGA estimado/90 na tela: 1,26 / 1,25 / 1,26 |

As respostas HTTP de Análise/Partidas nos cortes 7, 11 e 120 e do relatório de
temporada no corte 7 coincidiram integralmente com o serviço de defesa executado
diretamente no mesmo corte. No navegador real foram conferidos os três setores
abaixo do limiar no corte 7, a restrição de Rotação no 11 e os setores qualificados
no 120, com carreira/corte preservados e console sem erros. Não houve geração
por provedor ou alteração dos dados importados.

Os cortes 7/11/120 possuem 45/80/149 pares de co-presença no fixture; nenhum
confirma simultaneidade. Uma fixture de teste com dois substituídos de 45 minutos
em quatro jogos alcança limite superior de 180 minutos, mas mantém
`simultaneousPresenceConfirmed=false`. A interface real do corte 7 conservou a
explicação de que esse limite não representa minutos juntos.

Na Rotação, o corte 7 tem grupos 0/0 e o 11 tem 0/2, ambos insuficientes. O 120
tem 15/33 e permite comparação descritiva. Uma regressão integrada testa a
fronteira 3/2 → 3/3, incluindo métrica com somente 1/3 jogos cobertos, zero
conhecido e dado ausente. A regressão de frontend confirma que a diferença de
um indicador continua indisponível quando ele não tem três observações em cada
grupo, mesmo quando os grupos inteiros atingem três jogos. A comparação continua
sendo do jogo inteiro, sem alegação causal.

Quatro regressões Python novas e duas frontend passaram; suíte completa com
423 testes Windows e 417 Linux com seis skips esperados, 56 frontend e build
TypeScript estrito/paridade. PT/EN/ES dos setores foram conferidos em regressão
de renderização; a navegação real desta etapa foi em PT.

Artefatos privados: `artifacts/fut02-defense-2026-12-03/defense-{7,9,11,120}-{before,after}.json`,
`rotation-{7,11,120}.json`, `api-*.json` e `validation-summary.json`.
O restante de FUT-02 é a apresentação de goleiros em perfis fora do cadastro GK
e os demais percursos específicos registrados no backlog. Sobreposição real
continua dependendo de EXT-06; o aceite presente não libera essa atribuição.
