# Evolução de atributos e contrato atual

Em **Relatórios → Evolução de atributos**, o Atlas mostra os jogadores do elenco
profissional no snapshot selecionado. O grupo pode ser alterado para a base atual,
emprestados pelo clube ou todos os atletas vinculados ao clube na temporada,
incluindo quem saiu. A busca aceita nome ou ID EA, sem distinção de acentos.

O resumo de cada jogador mostra posição cadastrada, idade no corte, GER/POT e
suas diferenças na temporada, contagem de atributos que aumentaram/diminuíram,
salário semanal importado e vencimento. Expandir a linha abre os 34 atributos
detalhados do perfil, o contrato e o histórico mensal. O link para o perfil usa
a navegação existente; voltar recupera corte, grupo, busca, período, painéis,
foco e rolagem. Não há geração de IA ao abrir o relatório.

## Valores atuais e evolução

O extrator de atributos e seus 34 campos são compartilhados com a Comparação
em `atlas/player_attributes.py`. DAD-06 separou a referência de crescimento na
Comparação; este relatório mantém a regra de usar apenas valores observados no
player atual, sem crescimento como preenchimento ou data-base inferida.

- **Atual** é sempre o snapshot do cabeçalho. Um corte antigo não usa atributos
  ou contrato posterior. A data efetiva do relógio entre capturas não substitui
  a data do snapshot para esses campos.
- **Inicial da temporada** é a primeira observação disponível daquele atleta
  na mesma carreira/temporada, até o corte. Uma primeira observação tardia é
  identificada como histórico parcial. Observações anteriores ao vínculo com
  o clube podem compor a temporada; esse caso recebe indicação própria.
- Os atributos detalhados vêm de `player_states.raw_json`; GER/POT da academia
  usam `youth_player_states` no mesmo snapshot quando houver registro juvenil.
  A tabela `player_growth_states` não é fallback de atributos atuais: ela pode
  conservar valores de uma referência anterior.
- A diferença é o valor final menos o inicial, em pontos, sem arredondamento,
  porcentagem, score composto ou atribuição causal a treino/partidas. Faltando
  um extremo, a diferença fica indisponível. Uma única observação não comprova
  evolução, mesmo quando permite mostrar o valor atual.
- Os campos aceitam inteiros observados entre 0 e 99. Zero real continua zero;
  campo vazio, não numérico, fora da faixa ou negativo permanece ausente.
- Um atleta histórico sem observação no corte não recebe atributos antigos
  rotulados como atuais. Sua última observação é informada separadamente.

O detalhamento mensal não depende de partidas concluídas. O painel inclui meses
de pré-temporada e meses sem jogos. Para cada mês com observação, compara a
última observação anterior ao mês com a última observação dentro dele. Sem ponto
anterior, compara a primeira e a última daquele mês e sinaliza parcialidade.
Sem observação dentro do mês, mostra **Sem registro**, sem fabricar evolução zero.
Datas e IDs dos dois snapshots acompanham as tabelas.

**Toda a temporada** é o padrão. Mês, semestre e intervalo personalizado afetam
somente os detalhes mensais: o resumo da temporada e o contrato atual continuam
vinculados ao corte. Cada grupo de atributos possui valores inicial, atual e
diferença; no detalhe mensal, a coluna final é identificada como final do mês.
Os detalhes mensais são renderizados quando expandidos para reduzir trabalho
desnecessário na primeira abertura.

## Contrato e informações financeiras

O contrato usa somente registros do snapshot selecionado, sem reaproveitar
silenciosamente um contrato antigo quando faltar o atual.

| Informação | Fonte / apresentação |
| --- | --- |
| Clube contratante | ID e nome de `contract_states`, quando registrados |
| Salário semanal | `contract_states.wage`, importado; não substituir pelo salário do modelo |
| Equivalente anual | Salário semanal × 52, identificado como conversão |
| Assinatura | `contract_date` em data reconhecida pelo importador |
| Duração informada | `duration_months`; não representa o tempo restante no corte |
| Vencimento | `player_states.contract_valid_until`; preservar a precisão original |
| Tempo restante | Data completa: dias em relação à data da carreira no corte. Apenas ano: diferença de anos aproximada, sem supor dia/mês |
| Papel contratual | Código conhecido de `player_role`; não cria promessa de minutagem |
| Bônus de assinatura | `signon_bonus`, com zero real preservado e sentinelas negativas omitidas |
| Empréstimo | Clubes de origem/destino, término e opção de compra registrada no mesmo snapshot |
| Valor de mercado | Estimativa Atlas calculada com o estado dinâmico já existente naquele corte, com modelo e data |

Um vencimento anterior ao corte recebe indicação de vencido. Se apenas o ano
for conhecido e coincidir com o ano do corte, não se presume que o contrato já
venceu. A duração original continua separada do restante. Contrato ausente
mostra **Contrato não registrado neste corte**; se apenas o ano/data cadastrado
estiver disponível, o painel preserva o vencimento e sinaliza ausência dos
detalhes. Códigos sem semântica comprovada de bônus de desempenho e divisão
salarial não viram números financeiros interpretados.

A estimativa de mercado reutiliza o serviço financeiro já usado na comparação
individual. A consulta de entradas foi agrupada e o contexto do clube é
reutilizado por requisição. O relatório não chama `ensure_snapshot`: sem estado
dinâmico existente, a estimativa fica indisponível e o salário importado segue
visível. Não há criação de simulação, negociação, alteração de contrato ou
escrita no save.

## API, exportação e componentes

```text
GET /api/careers/{career_id}/sporting-reports/attributes
    ?season_index={season_index}&snapshot_id={snapshot_id}
    &scope=professional|youth|loans|season
    &q={nome_ou_id}
    &month=AAAA-MM
    &format=json|markdown&language=pt-BR|en-GB|es-ES
```

`season_index` e `snapshot_id` são obrigatórios. O grupo padrão é
`professional`. Em vez de `month`, pode-se usar `start_month` e `end_month`
juntos, inclusivos. Parâmetros conflitantes, mês inválido, início posterior ao
fim e corte de outra carreira/temporada são rejeitados. Intervalos sem snapshots
retornam detalhe mensal vazio, preservando o resumo do corte.

O JSON inclui a versão do relatório, identidade do corte, meses disponíveis,
grupo/busca/período, catálogo de grupos/rótulos, jogadores, comparações,
contratos e cobertura. A resposta Markdown é `{fileName, content}`. O botão
**Baixar Markdown** inclui a busca atual, o grupo, o corte, o período e o idioma,
com os mesmos valores exibidos. Rótulos são compartilhados entre API e exportação.
Preferências existentes de visibilidade e nomes de clubes são aplicadas antes
de gerar JSON ou Markdown, mantendo contagem e conteúdo equivalentes.

O endpoint abre SQLite com `mode=ro`, mantém uma transação consistente e fecha a
conexão ao terminar. Não há migração, nova tabela, dependência, alteração de
exportador ou cache persistente próprio.

Implementação: [consulta](../atlas/player_attribute_reports.py),
[rótulos](../atlas/player_attribute_labels.py),
[Markdown](../atlas/player_attribute_markdown.py),
[interface](../frontend/src/views_attribute_report.ts), integração com o HTTP,
abas de Relatórios e histórico de navegação existentes.

## Verificação de 02/12/2026

No workspace ARGILA/Plymouth, carreira 1, temporada interna 1, corte **127**,
data **28/06/2026**, a leitura encontrou **33 profissionais, 16 jovens,
quatro emprestados e 65 atletas históricos**. Os grupos podem se sobrepor;
não somar suas contagens como pessoas distintas. Todos os 33 profissionais
tinham uma estimativa de mercado disponível naquele corte.

Oseni teve GER **61 → 65**, finalização **62 → 67**, passe curto **54 → 58** e
controle de bola **58 → 62**, com referência inicial em **01/07/2025**. Seu
contrato do corte registrava salário semanal de **€ 1.000**, prazo informado de
**36 meses**, assinatura em **30/06/2025** e vencimento no ano **2028**. O
relatório não converte esses 36 meses em tempo restante nem inventa dia de
vencimento.

O conferente comparou **55.224 conjuntos inicial/atual/diferença** com os campos
originais dos snapshots, sem divergências. São verificações de valores, com
repetição de atletas entre grupos; não equivalem a 55.224 jogadores, casos
visuais ou validação da fidelidade do exportador ao jogo. Os períodos e estados
ausentes são cobertos por regressões específicas. Tamanho e data de modificação
do banco permaneceram iguais. A leitura local usou `mode=ro&immutable=1` somente
após confirmar ausência de WAL/SHM; isso não altera o modo normal do endpoint.

Os quatro relatórios foram montados diretamente pelo serviço em **1,597 s no
total**, em uma execução local. Esse número não mede abertura fria da tela,
rede ou renderização. Artefatos locais ignorados pelo Git:
`artifacts/attribute-report/verify.py`, `audit.json`, `report.json` e `oseni.md`.

Comandos de regressão:

```powershell
python -B -m unittest discover -s tests -q
node --preserve-symlinks --preserve-symlinks-main --test frontend/tests/selection.test.cjs
node --preserve-symlinks --preserve-symlinks-main frontend/node_modules/typescript/lib/tsc.js -p frontend/tsconfig.json
node --preserve-symlinks --preserve-symlinks-main --check atlas/static/app.js
```

Os testes cobrem diferenças positivas/negativas, zero/ausência, uma observação,
lacunas mensais, promoção, empréstimo, saída, carreira/temporada/corte,
renovação, precisão do vencimento, leitura HTTP sem escrita, equivalência do
Markdown e cálculo financeiro em lote sem gerar estados. O frontend cobre
busca/exportação, rótulos, contexto histórico e descarte de resposta atrasada.

Resultado final observado: **299 testes Python e 27 testes frontend aprovados**;
compilação TypeScript, sintaxe do JavaScript gerado e `git diff --check` aprovados.
Foram conferidos 227 destinos locais na documentação alterada e a formatação dos
arquivos novos. A validação HTTP também verifica equivalência das preferências
de visibilidade e aliases entre JSON e Markdown.

**Limite da verificação inicial:** naquela rodada, o navegador local estava
indisponível; os testes de interface usaram ambiente simulado e não houve
reinício. A homologação real abaixo complementa essa evidência.

## Homologação na interface — 02/12/2026

O lançador oficial `launch_windows.ps1 -Mode start` compilou e iniciou o Atlas
em `http://127.0.0.1:8765/`, PID 19160. Antes da partida do processo, não havia
listener nem processo Atlas ativo. O workspace confirmado foi **ARGILA**, com
watcher ativo, 126 snapshots cadastrados e corte **127**, de **28/06/2026**.
A navegação foi executada na janela real do Microsoft Edge, pela ferramenta de
controle nativo do Windows, em Temporada → Evolução de atributos.

- A lista abriu com **33/33 profissionais**. A busca por Oseni reduziu para
  **1/33**. No expansível, GER **61 → 65 (+4)**, potencial **70 → 70 (0)**,
  finalização **62 → 67 (+5)**, controle de bola **58 → 62 (+4)** e passe curto
  **54 → 58 (+4)** corresponderam aos dados do endpoint real.
- Janeiro usou **29/12/2025 #77 → 31/01/2026 #93**: GER **63 → 63 (0)**,
  finalização **64 → 65 (+1)** e controle de bola **59 → 60 (+1)**. Selecionar
  janeiro filtrou o detalhe mensal e manteve atributos atuais e contrato no
  corte global de junho, conforme o contrato da tela.
- O contrato exibiu Plymouth, **€1 mil/semana**, equivalente **€52 mil/ano**,
  assinatura **30/06/2025**, duração **36 meses**, vencimento **2028**, restante
  aproximado **2 anos**, papel desconhecido e bônus **€0**. A estimativa Atlas
  foi **€1,5 milhão**, identificada pelo modelo e corte.
- Abrir o perfil e voltar recuperou busca, período e jogador expandido. Não
  houve medição do foco DOM ou da posição exata de rolagem.
- O botão **Baixar Markdown** concluiu um download real de **3.570 bytes**:
  `Atlas_attributes_1_127_professional_2026-01_2026-01.md`. O arquivo contém só
  Oseni e o detalhe de janeiro, com diferenças sazonais e mensais distintas,
  salário, duração e vencimento corretos. Cópia e conferência locais, ignoradas
  pelo Git: `artifacts/attribute-report/downloaded-oseni-january.md` e
  `artifacts/attribute-report/ui-download-check.json`.

A inspeção encontrou e corrigiu deltas quebrados no resumo, título sazonal
indevido no grupo mensal de GER/potencial e recorte horizontal na janela
estreita. A validação final usou janela externa de **393 px** (aproximadamente
390 px úteis): cabeçalho, filtros, resumo, tabelas e contrato permaneceram
dentro da janela; abas deixaram de sobrepor o conteúdo durante a rolagem.
O Atlas ficou aberto e maximizado com o relatório de Oseni expandido.

Após as correções: **11 testes Python do relatório e 28 testes frontend
aprovados**, TypeScript e sintaxe do bundle aprovados, além de
`git diff --check`. O teste frontend novo protege o título mensal. A suíte
Python completa de **299 testes** acima pertence à verificação inicial.
Esta homologação visual cobre o percurso descrito em português e uma carreira;
não representa todos os atletas, idiomas, navegadores ou uma auditoria completa
de teclado e acessibilidade. Essas ampliações permanecem em UX-01 e DAD-04.
