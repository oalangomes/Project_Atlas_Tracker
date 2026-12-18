# Fase 3 — Diário e transferência da âncora de posse

O ensaio cobre `backup_possession_journal`, `restore_possession_journal` e `transfer_possession_writer`. Essas operações exigem um workspace de laboratório, SQLite próprio em diretório temporário e uma geração admitida pela autoridade. O watcher, as APIs e o Storage V2 operacional continuam no fluxo vigente. [Diário](../../scripts/atlas_possession_journal.py) · [Transferência](../../scripts/atlas_possession_lab.py)

## Backup e restauração

O backup captura intenção, recibo e a projeção atual das âncoras correspondentes enquanto detém a admissão de escrita. O arquivo verificado inclui versão, workspace, época, representação, escritor, hash de cada entrada e SHA-256 do corpo completo, calculado sem o próprio ID. Um recibo finalizado precisa corresponder à intenção e à linha presente. Uma intenção sem recibo preserva o estado observado no backup, incluindo ausência da âncora.

A restauração verifica o selo, as entradas, o escopo, o escritor e os efeitos da geração aberta. Restaura somente em diretório de diário ausente. As entradas são preparadas em uma pasta irmã e publicadas juntas por rename sob a mesma guarda. Uma divergência deixa o diário ausente. O restore recompõe a trilha do importador sem regravar a âncora ou alterar o contador de transações de H.

| Situação | Comportamento esperado |
| --- | --- |
| Intenção com âncora já confirmada e recibo ausente | Restaurar a intenção. O retry produz `verified_existing_effect` após revalidar a prova e o efeito. |
| Intenção e recibo completo | Restaurar os dois arquivos byte a byte. Reaplicar devolve o recibo existente. |
| Selo, hash de entrada ou efeito atual divergente | Recusar antes de publicar o diário. |
| Escritor, época, representação ou workspace incompatível | Recusar um backup de outro escopo. |
| Diário já presente | Recusar a restauração para preservar o diário ativo. |

O backup deste ensaio cobre o diário e a prova de pareamento com a geração. Ele não inclui o arquivo SQLite. Uma política de backup operacional precisa reter também a cópia correspondente do banco. O selo verifica integridade local. Recuperação após perda de energia e transplante para outra geração exigem ensaios próprios.

## Transferência de escritor

A cópia tem dois estados reconhecíveis. O legado é admitido quando os três triggers da bancada estão ausentes. O importador de pacotes é admitido quando os três triggers de insert, update e delete correspondem à definição esperada. Um conjunto parcial ou modificado é recusado. A transferência exige o proprietário esperado e aplica os três DDLs sob uma única transação com admissão de autoridade. Em H, essa transação é contabilizada. O procedimento não copia, converte nem substitui a linha histórica.

O teste com um escritor legado já admitido verifica que a transferência aguarda a liberação da vaga. Após a troca, uma nova tentativa do antigo proprietário é recusada. No sentido inverso, a remoção atômica dos triggers reabre a escrita legada e fecha a entrada do importador de pacotes. A bancada prova exclusão para os caminhos cooperantes exercitados, sem proteger contra programas com acesso irrestrito ao arquivo SQLite e seu schema.

## Reprodução

Na raiz do checkout, com perfil e diretórios temporários isolados:

```powershell
python -m unittest -v tests.test_atlas_possession_journal
```

O ensaio real usa a cópia de recuperação A e a cópia H de qualificação do corte 166, ambas arquivadas. O save é o de Southampton 0 × 1 Plymouth preservado após a partida no acervo da quarta tentativa. A fixture é `468309` e o vínculo autorizado pertence à carreira 1. O par de arquivos é copiado para as raízes temporárias antes de abrir SQLite em modo de escrita. As fontes arquivadas são somente leitura e sem WAL pendente. [Origem dos bancos arquivados](../evidence-index.md#operação-no-workspace)

No caso real, a âncora arquivada tem posse 52–48 e snapshot 161. A observação integral torna o snapshot 162 a prova preferida atual. A passagem preserva a âncora 161 diante dessa divergência. O teste de inserção usa uma ausência controlada da linha da fixture na cópia, com remoção das extensões dependentes por FK. Depois de provar o commit e restaurar dois checkpoints do diário, transfere a escrita de volta e repõe a âncora pela entrada legada, ainda na cópia. Os outros vínculos de posse são comparados com o estado inicial da cópia.

## Evidência observada

**Homologado no recorte de posse em cópias integrais A e H do corte 166.** Os arquivos clonados tinham 28.301.836.288 e 12.605.026.304 bytes. Os SHA-256 dos clones coincidiram com os bytes lidos das origens, e o A também coincidiu com o selo histórico do backup. As origens arquivadas conservaram tamanho e mtime, sem sidecars ao final. Os processos do ensaio usaram perfis isolados e abriram para escrita somente as cópias.

| Prova nas duas cópias | Resultado |
| --- | --- |
| Transferir legado → pacote com a âncora histórica presente | A guarda barrou o leitor legado. O conflito entre o snapshot 161 arquivado e o 162 atualmente provado foi preservado. A âncora histórica e as extensões permaneceram iguais até a preparação controlada. |
| Restaurar após interrupção entre commit e recibo | A cópia de backup tinha uma entrada, a intenção. O diretório restaurado foi idêntico byte a byte e o retry confirmou a âncora 162 como `verified_existing_effect`. |
| Restaurar diário finalizado | O backup tinha duas entradas, intenção e recibo. A restauração reproduziu os dois arquivos exatamente e o replay devolveu o recibo já gravado. |
| Transferir de volta ao legado | O importador de pacotes foi recusado. O legado voltou a materializar a âncora no snapshot 162, com os mesmos 52–48, hash MXIF e leitura canônica. As outras 27 âncoras de cada cópia permaneceram iguais. |

O contador H avançou uma vez no commit de posse e permaneceu estável durante a restauração e o retry. A comparação das **99 tabelas canônicas** do par integral terminou com igualdade. O `quick_check` global da simulação separada de publicação A→H foi interrompido e não é declarado aprovado nesta rodada. Para o ensaio da âncora, a cópia H pré-qualificada recebeu uma autoridade nova e privada no formato nativo, sem publicação de geração operacional. A transferência aguardou um processo legado já admitido antes de efetivar a troca nas duas cópias integrais e nos recortes derivados das mesmas linhas reais.

A regressão selecionada passou em **74 testes**. Adoção em produção, restauração coordenada de banco e diário e outras partidas continuam com critérios próprios.
