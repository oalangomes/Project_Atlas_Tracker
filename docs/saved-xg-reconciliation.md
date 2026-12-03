# Reconciliação de xG do save — DAD-02

**Pesquisa com aceite real ainda incompleto.** Os dados disponíveis não cobrem
pênalti/gol contra e os dois mandos. Não há nova fórmula de produção nem
equivalência estabelecida entre xG direto, NPK-xG e xG derivado.

## Conferência reproduzível

`atlas/save_xg_reconciliation.py` reutiliza `read_saved_match` para validar o
bloco MXIF/MHAM, data duplicada, clubes e placar. Depois lê apenas os candidatos
float32 de xG no slot de equipe 0 e no offset de jogador `0x74`. O layout já
existente no Atlas fornece cabeçalho, contagem dinâmica de jogadores e larguras
de registros; não há contagem fixa de participantes.

Referência local consultada: Sheffield Hub `scripts/fc26_match_facts.py`,
SHA-256 `bb8350fd9a63c2fb51ab5910d7977d2cf062fe91c2b6d487d648b177c7cb7a2e`,
`TEAM_FIELDS[0]` e `PLAYER_FIELDS[0x74]`. A atribuição semântica continua candidata
até o aceite dos casos exigidos, independentemente do rótulo dessa referência.
O leitor normal, as flags de fonte e os exports não foram alterados.

```powershell
python scripts/reconcile_saved_xg.py --database "BANCO_DA_CARREIRA" --career-id 1 --snapshot-id 14 --save "CAMINHO_CMMGR" --output xg-audit.json
```

Repetir `--save` para vários arquivos. A CLI abre o SQLite em `mode=ro` e uma
transação de leitura consistente. Lê cada save com limite de 64 MiB e verifica
que o arquivo não mudou durante a leitura. Recusa sobrescrever banco, WAL/SHM
ou saves de entrada. O diretório de saída deve existir.

Para comparar, exige uma fixture concluída única no snapshot/carreira pedidos,
com mesma data, clubes e placar; export MatchStats elegível no corte; mesmos
clubes e pelo menos 11 participantes identificados em cada lado, todos presentes
no save e sem IDs duplicados entre lados. Não usa nome de arquivo ou data de
modificação como identidade de partida, nem vincula um save de outra carreira
por proximidade de data.

O JSON mantém fontes/hashes, snapshot/export, valores de equipe e participantes
e diferenças `savedMinusNpk` e `savedMinusDerived`. Zero é um valor. Float
negativo/não finito, campo ausente, soma incompatível ou participação insuficiente
nunca viram zero ou equivalência. A soma de jogadores e equipe é conferida com
tolerância numérica float32, não arredondamento de apresentação. O xG Atlas
derivado vem do produtor existente `detailed_match`, não de outra implementação
da fórmula.

A matriz exige seis células: com e sem pênalti e com gol contra, cada um em
casa/fora, orientados ao clube gerenciado do corte. Contagem de pênaltis ou
gols contra ausente fica desconhecida. Uma fixture/hash repetida não amplia a
amostra. `allCasesObserved` indica somente presença dos casos;
`formulaEquivalenceEstablished` permanece falso: ainda é necessário avaliar
semanticamente os resultados reais, inclusive diferenças legítimas.

## Resultado real de 02/12/2026

Foram inventariados os **sete saves CmMgr existentes** em
`%LOCALAPPDATA%/EA SPORTS FC 26/settings`. Cinco passaram pelo leitor estrutural
MXIF/MHAM; dois não produziram uma fixture reconciliada por esse leitor. Nenhum
arquivo foi editado. Os cinco saves válidos pertenciam ao Sheffield; nenhum se
vinculou ao corte ARGILA 127, por isso não foram importados nessa carreira.

No banco histórico Sheffield, carreira 1, snapshot 14 (01/10/2025), somente um
save coincidiu com uma fixture/export elegíveis:

| Partida | Origem e cobertura | xG salvo candidato | NPK-xG | xG derivado Atlas |
| --- | --- | --- | --- | --- |
| Sheffield 0–10 Southampton, 30/09/2025 | fixture 1593, export 6, snapshot de origem 14; 11 participantes Sheffield e 13 Southampton reconciliados por ID | 0 / 10,306407928466797 | 0 / 10,306408 | 0 / 10,306 |

Ambos os lados registram zero pênaltis cometidos e nenhum gol contra nos
participantes. O candidato salvo acompanha NPK-xG nesse caso, dentro da precisão
float32; o derivado mantém três casas. Isso **não** valida semântica em pênaltis,
gols contra ou no mando fora do clube gerenciado. Save do caso:
`CmMgrC20261111145411197`, MXIF SHA-256
`f101af61a36d7ef87a886c7cc675f546ad3176e15a1be7ee9889d958ef1316bf`.

Matriz observada: **uma célula coberta de seis**, cinco faltantes:
sem pênalti fora; com pênalti em casa/fora; com gol contra em casa/fora.
Outros quatro saves válidos são de 2027/2028, sem fixture correspondente no
corte histórico disponível; não foram associados à carreira por suposição.
Evidência local: `artifacts/dad02/sheffield-reconciliation.json` e inventários.

### Rechecagem do diretório indicado

O caminho informado pelo usuário,
`C:\Users\alang\AppData\Local\EA SPORTS FC 26\settings`, corresponde ao diretório
já inventariado. A rechecagem encontrou os mesmos sete saves, sem novos pares
elegíveis. O save mais recente, `CmMgrC20261202140316963`, tem 36 slots de jogador
e próximo marcador válido, mas as cópias da data de partida são `20080101` e
`4294967295`; ambos os clubes MXIF e clubes/placar do MHAM mais recente são
`4294967295`. São sentinelas, não uma partida identificável. Não associar esse
bloco ao último jogo da carreira por data do arquivo. A presença de dados de
jogadores aproveitáveis por outros leitores não comprova identidade de partida.

No save `CmMgrC20260413085435554`, as datas duplicadas divergem (`20080101` e
`20260516`) e os clubes MXIF também são sentinelas, apesar de MHAM conter clubes
e placar. O leitor exige concordância estrutural; esse arquivo também não
amplia a matriz. Os arquivos originais foram preservados. Evidência:
`artifacts/dad02/indicated-folder-recheck.json` (hashes e campos diagnósticos).

## Verificação e limite de conclusão

Sete regressões novas em `tests/test_save_xg_reconciliation.py` cobrem schema
real, participantes, zeros, pênalti/gol contra sintéticos, ambos os mandos,
ausências, corte futuro, floats inválidos, soma divergente, CLI somente leitura,
proteção de arquivos e matriz completa que ainda não alega equivalência.
A suíte completa passou **364 testes Windows**, **358 Linux + seis skips
esperados**. Esses casos sintéticos verificam a ferramenta, **não substituem os pares reais**.

Para encerrar DAD-02 ainda são necessários saves/MatchStats da mesma partida,
com identidade comprovada, para as cinco células faltantes. Os registros
atuais mantêm fontes e séries separadas, sem trocar a fórmula esportiva.
[Backlog consolidado](backlog-consolidado.md) · [Contrato de evidências](plano-evolucao-2026-11-10/p03-contrato-evidencias.md)
