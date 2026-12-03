# Evolução de atributos e contrato atual

Em **Relatórios → Evolução de atributos**, o Atlas mostra os jogadores do elenco
profissional no snapshot selecionado. O grupo pode ser alterado para a base atual,
emprestados pelo clube ou todos os atletas vinculados ao clube na temporada,
incluindo quem saiu. A busca aceita nome ou ID EA, sem distinção de acentos.

IDs EA reutilizados por novos jovens têm períodos de identidade separados:
o jogador atual não recebe atributos ou deltas do ocupante anterior. Veja a
[regra de identidade e sua verificação](player-identity.md).

O resumo de cada jogador mostra posição cadastrada, idade no corte, GER/POT e
suas diferenças na temporada, contagem de atributos que aumentaram/diminuíram,
salário semanal importado e vencimento. Expandir a linha abre os 34 atributos
detalhados do perfil, o contrato e o histórico mensal. O link para o perfil usa
a navegação existente; voltar recupera corte, grupo, busca, período, painéis,
foco e rolagem. Não há geração de IA ao abrir o relatório.

## PlayStyles e PlayStyles+

O relatório JSON **v3** inclui PlayStyles e PlayStyles+ com listas inicial/atual
e aquisições/remoções na temporada e em cada detalhe mensal. As datas e
snapshots são os mesmos da comparação de atributos; o filtro mensal não
altera o resumo do corte. A tela e o Markdown apresentam os valores em uma
única seção por jogador, conforme as regras de apresentação abaixo.

Os exportadores Snapshot e o Snapshot incorporado no AutoCapture passam a
capturar as quatro colunas opcionais `trait1`, `trait2`, `icontrait1` e
`icontrait2` em `players.csv`, com metadado do exportador Snapshot **1.1.1**.
O monitor AutoCapture passa a **1.1.10** para substituir uma instância antiga
ao executar novamente o script, sem reutilizar o exportador incorporado antigo.
Os nomes de arquivo existentes foram preservados. O importador já conserva
colunas adicionais em `player_states.raw_json`, sem migração ou reimportação.
Execute a cópia atualizada do exportador em uma carreira carregada para gerar
um novo snapshot com esses campos. Não há jogo/Live Editor em execução para
homologar uma nova captura nesta rodada.

`trait1`/`trait2` são máscaras de PlayStyles; `icontrait1`/`icontrait2` são
máscaras de PlayStyles+. O banco 1 usa os 30 estilos de linha do FC26; apenas
os seis primeiros bits do banco 2 são estilos de goleiro. Traits ocultos e de
CPU do segundo banco ficam excluídos das listas e dos deltas. A API conserva
as máscaras e os bits excluídos para auditoria. A referência semântica é o
`playstyles_enum.lua` do Live Editor v26.3.5 instalado e o
[script oficial do Live Editor](https://github.com/xAranaktu/FC-26-Live-Editor/blob/main/lua/pap_all_playstyles.lua).
Os nomes permanecem na grafia inglesa da referência; os rótulos do relatório
seguem o idioma escolhido. Não são traduções presumidas dos nomes no jogo.

- Dois bancos válidos com zero significam **Nenhum registrado**.
- Campos ausentes/inválidos significam **Não capturado neste snapshot**.
- Um único banco válido produz **Captura parcial**, preservando os estilos
  comprovados; não recebe lista vazia como se a captura fosse completa.
- Aquisições e remoções exigem dois snapshots distintos e completos para o
  nível em questão. Um único registro, lacuna ou campo parcial não comprova
  mudança. Sem observação no corte, não se reaproveita uma lista antiga.

### Leitura automática do save, separada do histórico

Ao abrir/recarregar o relatório ou baixar seu Markdown, a API também consulta
os arquivos `CmMgr*` de `%LOCALAPPDATA%\EA SPORTS FC 26\settings`. A observação de
PlayStyles do save é independente do corte: pode compor a seção unificada
mesmo em um corte antigo e nunca preenche a comparação dos snapshots, os
contratos, aquisições/remoções ou os detalhes mensais. O grupo/busca do
relatório determina os jogadores apresentados nas duas fontes.

No front, a apresentação é uma única seção **PlayStyles e PlayStyles+** por
jogador, sem divisão por arquivo/snapshot, tabela vazia duplicada, metadados,
avisos de fonte ou tooltips técnicos. Cada nível usa a leitura válida do save
quando disponível e com identidade compatível; faltando essa leitura, usa o
valor registrado no corte. Valor ausente mostra **Sem registro**; zero
observado mostra **Nenhum registrado**. A seleção visual não modifica os
dados históricos nem calcula deltas com o save. Nos detalhes mensais, a tabela
de estilos só aparece quando há registros históricos, com título genérico.
O Markdown também tem uma única seção **PlayStyles e PlayStyles+** por jogador,
com a mesma escolha de valores do front, sem tabelas por fonte, metadados,
avisos técnicos ou repetição nos meses. A API conserva a origem completa,
a separação temporal e o SHA-256; não se publica o mapa global de jogadores
do save. A unificação da apresentação não altera as comparações do JSON.

Verificação da unificação do Markdown em 02/12/2026: 21 testes específicos
aprovados (13 do relatório e 8 da integração). Após recarregar o servidor no
workspace ARGILA, o download HTTP do corte 127 trouxe exatamente 33 seções
de PlayStyles para 33 jogadores, sem cabeçalhos por fonte, nome do save,
SHA-256 ou notas técnicas. O filtro Velupillay trouxe uma única seção, com
**Low Driven Shot, Quick Step** e **Nenhum registrado** para PlayStyles+.
Evidências locais: `artifacts/playstyles/unified-markdown-verification.json`
e `artifacts/playstyles/unified-markdown-velupillay.md`.

Para não atribuir estilos de um ID reciclado à pessoa errada, a integração
confronta nascimento (`WVIU`, 20 bits) e nacionalidade (`enmm`, 12 bits) da
tabela `CZUM` com o último estado elegível da pessoa no relatório. Os campos
foram confrontados com os presets locais do Live Editor: respectivamente
17.975 e 18.060 valores iguais entre 18.327 IDs comuns. Atualizações de base
e mudanças da carreira impedem exigir igualdade de todos os IDs do catálogo.
Uma contradição explícita suprime as listas e mostra identidade incompatível;
campos ausentes não viram contradição. A API distingue conferência dos dois
campos, conferência parcial e correspondência apenas por ID. Neste último
caso, o JSON preserva a limitação da conferência de identidade. Nenhuma
dessas verificações cria um vínculo temporal com o corte.

A seleção lê os campos de treinador/clube da tabela `mPrV` e exige nome de
treinador e clube gerenciado compatíveis com a carreira e o clube selecionados
no Atlas. Entre esses candidatos, usa a maior data de modificação do arquivo.
Essa correspondência é **candidata, não um GUID de carreira**: duas carreiras
com mesmo treinador/clube ainda podem coincidir. A API preserva
essa limitação e o arquivo escolhido. Uma troca de clube pode deixar cortes do
clube anterior sem save compatível; não se presume que o clube novo era o
clube daquele corte.

Datas do arquivo não viram datas da carreira. No JSON, a origem é
`savePlayStyles.source.kind=fc26_save_players`, com `snapshotId=null` e
`careerDate=null`, `identityMatch=manager_and_managed_team_candidate` e a regra
de seleção registrada. Cada `players[].savePlayStyles` é separado de
`players[].comparison.playStyles` e `players[].months[].comparison.playStyles`.
O enriquecimento ocorre após fechar a transação SQLite somente leitura.

Arquivos instáveis ou em gravação, erros de leitura, estrutura não suportada,
identidade incompatível e empate na data dos candidatos geram estado explícito
de indisponibilidade. Um candidato mais recente com máscaras ilegíveis não
é silenciosamente substituído por um candidato antigo. Arquivos não
utilizáveis são contados na origem. O relatório de atributos/contratos continua
disponível quando a leitura do save falha.

O serviço [save_playstyles_report.py](../atlas/save_playstyles_report.py)
mantém cache somente em memória, limitado a 16 arquivos e invalidado por
tamanho/mtime/ctime. Somente o candidato selecionado tem as máscaras dos
jogadores decodificadas. O arquivo precisa estar estável por pelo menos um
segundo, e seus metadados são conferidos antes/depois da leitura. Uma
atualização da página reconsulta os metadados; o instante de leitura exibido
permanece o da leitura dos bytes quando o cache é reutilizado. Não há nova
tabela, migração, serviço de fundo ou escrita no save/banco.

Os [testes da integração](../tests/test_save_playstyles_report.py) cobrem
seleção entre carreiras/clubes, invalidação de cache, remoção do arquivo,
gravação em curso, empate, candidato inválido sem fallback, jogador ausente,
histórico intacto e paridade JSON/Markdown após filtros de visibilidade.

**Validação da integração automática — 02/12/2026:** 328 testes Python e
32 testes frontend aprovados; TypeScript estrito, equivalência do bundle,
sintaxe JavaScript e `git diff --check` aprovados. A leitura real do diretório
de saves selecionou um candidato compatível, `CmMgrC20261202140316963`, em
1,060 s na primeira consulta e 0,002 s na consulta com cache, nesta execução.
Esses tempos medem apenas o leitor de saves, sem a consulta/renderização do
relatório.

O servidor foi reiniciado controladamente no workspace **ARGILA**, mantendo
watcher ativo e o banco desse workspace. A API HTTP em execução entregou
relatório v3 no corte 127: 33 profissionais, 32 IDs encontrados no save,
14 com PlayStyles, nenhum dos 32 com PlayStyles+, um jogador ausente no save.
Os 33 continuaram sem captura de estilos na origem snapshot. A invariância
de comparações, meses e contratos foi conferida antes/depois do enriquecimento
na mesma execução do serviço, usando o banco ativo somente leitura. Isso não
compara versões diferentes do relatório: havia alterações paralelas na
resolução de identidades por ID, que foram preservadas.

Na janela real do Chrome, o percurso Temporada → Evolução de atributos →
busca **Velupillay** mostrou os dados de origem no cabeçalho e as listas
**Low Driven Shot, Quick Step** / **Nenhum registrado** em um bloco próprio.
A tabela histórica permaneceu com **Não capturado neste snapshot** e sem
aquisições/remoções. O download real filtrado, de **25.777 bytes**, foi
encontrado em Downloads e seu conteúdo foi idêntico ao Markdown da API,
incluindo arquivo, horários, SHA-256 e aviso de separação. A espera automática
pelo evento de download expirou na ferramenta; o arquivo efetivamente salvo
e a equivalência foram conferidos no disco, sem presumir falha do produto.

Evidências locais ignoradas pelo Git:
`artifacts/playstyles/live-http-verification.json`,
`live-http-report.json`, `live-http-velupillay.md` e
`browser-download-velupillay.md`. Esta rodada valida uma carreira e o percurso
em português; não amplia a homologação a todos os idiomas/navegadores nem
converte a seleção candidata por treinador/clube em identidade única de save.

Após a proteção contra IDs reciclados: **26 testes Python específicos**
(13 de máscaras/integração e 13 do relatório) e **32 testes frontend**
aprovados. A API ativa confirmou nascimento/nacionalidade compatíveis nos
32 IDs encontrados, nenhuma contradição e um ID ausente. A suíte geral
naquele checkout executou **337 testes, com duas falhas fora desta alteração**:
`test_snapshot_evidence_does_not_project_optional_saved_shooting` e
`test_team_profile_uses_paired_passes_and_reports_field_sample`, em mudanças
paralelas de `metric_evidence.py`/`commission.py`. Portanto, não se apresenta
a suíte geral final como aprovada. A equivalência JSON/Markdown e a compilação
foram novamente conferidas após a proteção. Evidência HTTP final:
`artifacts/playstyles/final-live-http-verification.json`.

**Estado operacional durante o recálculo de 02/12:** depois das validações HTTP e
da interface, uma operação paralela iniciou
`scripts/recalculate_reused_estimates.py`, que exige o Atlas parado e mantém
uma transação de reparo no banco. As tentativas normais de reinício encontraram
`database is locked`; não houve encerramento forçado dessa operação, remoção
de WAL/SHM ou alteração do banco por esta integração. A reabertura do Atlas
fica condicionada ao término desse recálculo. A validação bem-sucedida acima
é anterior a essa manutenção, não uma afirmação de disponibilidade durante ela.

**Verificação após o recálculo — 02/12/2026:** o arquivo
`reused-estimates-20261202T225815547352Z-result.json` confirmou `applied=true`,
522 registros em 68 snapshots, 57 registros com mudança numérica e duração
de 612,413 s. O arquivo foi concluído às **20h08**, horário de São Paulo.
O processo terminou e o servidor já havia sido restabelecido por outra
operação; ele foi reutilizado, sem iniciar instância duplicada. O status
confirmou **ARGILA**, banco desse workspace e watcher ativo.

Na API após o reparo: relatório v3/corte 127, 33 profissionais, 32 IDs do save
com nascimento/nacionalidade compatíveis, um ausente, 14 com PlayStyles e
nenhum dos 32 com PlayStyles+. JSON e Markdown continuaram equivalentes.
Na interface real reaberta no Chrome, Velupillay mostrou **Low Driven Shot,
Quick Step** na seção do save e **Nenhum registrado** em PlayStyles+; a seção
dos snapshots permaneceu **Não capturado neste snapshot**, sem deltas de
estilos. Arquivo, gravação/leitura UTC e aviso de separação estavam visíveis.
A aba ficou aberta com esse jogador expandido.

Evidências locais desta confirmação:
`artifacts/playstyles/post-recalculation-verification.json` e
`artifacts/playstyles/post-recalculation-velupillay.md`.
Esta checagem operacional substitui a pendência de reabertura registrada acima.

### Verificação do save e dos exports — 02/12/2026

Foram lidos os cabeçalhos de **143 arquivos `players.csv`** locais; nenhum
continha os quatro campos. O estado importado do corte **127**, de
**28/06/2026**, também não os contém. A versão ampliada do relatório sinaliza
essa ausência; não há preenchimento retroativo nem modificação desses dados.

A leitura binária, sem escrita, do save `CmMgrC20261202140316963` encontrou
**21.577 jogadores**, dos quais **8.812** têm PlayStyles e **285** têm
PlayStyles+. São contagens globais do save, não do elenco do Plymouth.
O leitor encontra a tabela `CZUM` pela estrutura da DB e usa seus descritores
de campo, sem offsets fixos de registros: `ykFq` é o ID direto; `juxV`, `inAr`,
`OjQY` e `PqtG` correspondem às quatro máscaras. A associação foi confrontada
com os presets locais do Live Editor e exemplos conhecidos, incluindo os
quatro campos; não se subtrai 1 dos IDs/máscaras dos jogadores.

Dos 33 IDs do elenco do corte 127, **32** foram encontrados nesse save:
**14** tinham PlayStyles e **nenhum dos 32** tinha PlayStyles+. O ID ausente
permanece sem registro, sem ser convertido em ausência de estilos. A tabela
local `artifacts/playstyles/plymouth-save-playstyles.md` conserva nomes/IDs e
listas, com o aviso de que os valores pertencem ao save consultado.

**Limite:** o estado atual desse save não possui vínculo temporal comprovado
com o snapshot 127. Data do arquivo e data da última partida não datam o
estado dos jogadores. Por isso, o leitor de auditoria não injeta esses dados
em snapshots históricos. Uma nova captura com o exportador ampliado fornece
o vínculo de carreira/data/corte necessário ao histórico. Academia sem
registro correspondente em `players.csv` continua com cobertura ausente.

Reprodução da leitura, com fonte e SHA-256 no JSON de saída:

```powershell
python -B scripts/audit_save_playstyles.py CAMINHO_DO_SAVE --output artifacts/playstyles/save-audit.json
```

Componentes: [máscaras](../atlas/player_playstyles.py),
[leitor binário](../atlas/fc26_save_playstyles.py),
[auditoria](../scripts/audit_save_playstyles.py) e
[regressões](../tests/test_player_playstyles.py). A auditoria é independente
do relatório e não altera o save, os exports ou o banco ativo.

Verificação da ampliação: **321 testes Python e 31 testes frontend aprovados**;
TypeScript estrito, equivalência com o bundle e sintaxe JavaScript aprovados.
Após o incremento da versão do monitor, suas seis regressões também passaram.
Os testes de interface usam o ambiente simulado existente. A leitura real do
relatório v2 no corte 127 encontrou 33/33 profissionais sem captura dos dois
níveis, com tamanho/mtime do banco preservados. Não houve nova homologação
visual ou execução do Lua no jogo nesta ampliação.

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
