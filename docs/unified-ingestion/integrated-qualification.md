# Homologação integrada no Layout H

**Homologação integrada incompleta.** As duas entradas executaram com evidência real e cópias integrais descartáveis. A comparação canônica passou nos cortes 166 e 167. As verificações SQLite do corte 166 passaram e a auditoria de integridade do corte 167 tem resultado próprio. O resultado da bancada não autoriza a Fase 6.

## Ambiente e origem

- Base arquivada H do corte 166. Os dois clones tinham 12.605.026.304 bytes antes da preparação e SHA-256 `1ef44e4300e29f085ec444a199cd33be375fbd84e5c0cb3a8081e7ec8e57306d`. Sem WAL pendente na origem. Copiar e selar os dois clones levou 238,226 s e 243,601 s, respectivamente.
- Autoridades independentes de bancada reinicializadas diretamente em H, época 1 de cada cópia. Carreira 1, snapshot 166, sequência 165, revisão de conteúdo `0ccd9c4caecd4146a972651252a5ef9a79304132fdc0031c316f4857404f6d74`. Código a partir do baseline `00826bb` na continuidade da PR #23.
- Save arquivado de Southampton 0 × 1 Plymouth, fixture 468309, SHA-256 `58342ae69455f6b2061ec95696b25a8c13ed80c6614a366a8017c971d7420a77`. A extração encontrou os oito tipos de registro, incluindo dez aceites de negociação candidatos. O recorte H/166 antecede o Norwich. Nenhuma prova de importação do Norwich é atribuída a este par.
- Windows 10, Python 3.12.1 e SQLite 3.43.1. Apenas os clones receberam SQL mutável. Os arquivos de origem e as instalações operacionais ficaram fora das autoridades da bancada.

## Observações

| Prova | Resultado observado |
| --- | --- |
| Âncora histórica | Os dois fluxos preservaram a posse já ancorada no snapshot 161, embora a prova atual resolvesse 162. A projeção por fixture foi igual. |
| Inserção controlada em ambos os clones | Após apagar a âncora nas cópias, os dois fluxos restauraram posse de 52–48 no snapshot 162, com uma linha de passes coletivos, passes individuais, comparação e participação. As outras 27 âncoras permaneceram iguais. |
| Feed, tática e mercado | Os dez aceites candidatos extraídos coincidiram com a leitura por chave do parser legado. Os dois fluxos materializaram oito taxas idênticas. Tática mudou com as mesmas 30 linhas; feed conservou as 29 linhas no caso real e teve escrita positiva na fixture sintética. |
| Sports MCP | `career_context`, `data_coverage`, `match_stats`, `recent_form`, `player_progress` e `verify_evidence` coincidiram entre os clones e com a leitura anterior no caso histórico. A referência escolhida foi verificada. |
| Inventário | 98 tabelas lógicas de domínio e controle, mais `sqlite_sequence` com 12 linhas iguais. Os nomes recompõem as 99 relações do inventário histórico. As tabelas físicas internas do Storage V2 e a testemunha privada do importador ficam fora da comparação canônica. |
| Comparação global | 99 de 99 relações equivalentes. A comparação integral das 98 tabelas lógicas levou 694,025 s e foi complementada pela conferência direta de sqlite_sequence. As visualizações H expuseram 3.335.409 linhas de dinâmica decodificada e 3.528.648 estados de jogadores iguais. A igualdade das 297.408 versões e 165 cortes também foi confirmada em uma leitura adicional das estruturas H. |
| Integridade | Ambos os quick_check retornaram `ok`, em 55,780 s no legado e 356,155 s no Unified. Ambos os foreign_key_check retornaram zero violações, em 57,920 s e 46,295 s. As leituras globais e a comparação ocorreram sob carga concorrente; as durações não medem custo de ingestão. O quick_check interrompido da antiga simulação A→H continua inconclusivo em LA-05. |
| Falhas e concorrência sintéticas | Processo interrompido antes da transação, antes do commit, após commit e após recibo. Rollback da troca, recusa do proprietário anterior e espera pelo escritor já admitido. Pacote corrompido e coorte conflitante recusados. Reexecução confirma efeito único e recibo recuperável. A restauração de snapshots descartáveis H com diário e a identidade da autoridade foi exercitada antes do commit, após commit e após recibo em fixtures sintéticas. |
| Independência do produtor | O produtor FC26 é exercitado em processo em que importar `sqlite3` é impossível. Um contrato sintético de outro jogo percorre envelope, admissão, reconciliação controlada e recibo em fixture sem passes. A prova é de conformidade, com identidades mapeadas explicitamente para o teste. |

A validação Python completa executou 964 testes do código candidato, com 940 aprovados e 24 pulados. O teste adicional de restauração foi exercitado depois na suíte da coorte, com oito aprovados. A regressão focada anterior passou em 81 testes, incluindo Storage V2 e Sports MCP. O frontend teve 186 testes aprovados, TypeScript estrito e bundle verificados. Os links locais e diagramas Mermaid passaram nas verificações.

Depois do ensaio inicial, o lançamento por `run.py --scan` exercitou os dois modos em cópias H sintéticas. O padrão legado materializou a mesma âncora do modo `cohort`. O modo coorte publicou o recibo. Os testes verificaram a recusa antes da transferência, a retomada pelo watcher com a origem indisponível e a promoção da prova Hub no mesmo corte. A seleção explícita continua sujeita ao plano de ativação aprovado.

No par real H/166, coincidiram as seis operações do Sports MCP e as projeções de Dashboard, Hub, ficha, MatchStats, Elenco, Competições, Histórico, Mercado, Relatório de temporada, Perfil armazenado e Comissão determinística. As leituras usaram mídia simulada. O recorte de Elenco excluiu finanças e a Comissão usou seu caminho de leitura sem geração externa. Esses testes exercitam os modelos de leitura no SQLite; a visualização e a geração operacional pertencem ao aceite do futuro cutover.

## Medição exploratória

| Cenário | Legado | Extração e pacote | Importação | Total Unified |
| --- | ---: | ---: | ---: | ---: |
| Âncora histórica | 0,5674 s | 0,4670 s com instrumentação de alocações Python | 0,2039 s | 0,6709 s |
| Âncora inserida | 0,2251 s | 0,1238 s | 0,1986 s | 0,3224 s |

Retry do pacote confirmado de 0,0264 s. Pacote real de 60.811 bytes, intenção e recibo de 1.020 bytes no cenário histórico. Pico de alocação Python de 67.118.262 bytes durante a extração instrumentada. Os totais são observações únicas, com cache de SO compartilhado e ordem fixa. O arquivo principal cresceu 36.864 bytes no legado e 45.056 bytes no Unified, com a testemunha e as guardas da bancada. Pico de RSS, volume físico de escrita e cache de produção ainda precisam de medições controladas.

Uma medição aquecida de cinco execuções do mesmo save registrou mediana de 61,494 ms para aquisição e parse do legado e 168,627 ms para o braço que também normaliza, publica e valida o pacote. As medianas por etapa do Unified foram 0,188 ms para estabilidade, 16,930 ms para leitura, 41,105 ms para parsing, 35,033 ms para normalização e 48,234 ms para publicação, incluindo 9,234 ms de JSONL e 28,732 ms de validação em staging. A validação no leitor de pacotes adicionou 14,191 ms. A reconciliação e a gravação do recibo entram no total de importação da tabela acima. As etapas inclusivas se sobrepõem. O tempo de clonagem ficou fora do custo de ingestão.

[Dependências e semântica](domain-migration-matrix.md) · [Testes da bancada](../../tests/test_atlas_save_cohort_lab.py) · [Plano de cutover](operational-cutover-plan.md)

## Coorte de múltiplos saves reais

Em um segundo par H/166 integral, com o mesmo selo de origem, foram processados três saves arquivados de 15.274.941 bytes cada. As duas observações de Plymouth 2 × 0 Middlesbrough vincularam à fixture 468294 e ao snapshot 157. Plymouth 4 × 0 Leicester vinculou à fixture 468319 e ao snapshot 165.

| Save | SHA-256 |
| --- | --- |
| Middlesbrough, primeira observação arquivada | `df9750ed322144831d9c47a43bd667160ebeb9e7bf23b661968e693086014061` |
| Middlesbrough, segunda observação arquivada | `55a908955222bcdc2464e4ec08f704fae8022d3a7c6029846613c09d695f7a9c` |
| Leicester | `759a8047848ba8e144b244af5fa5394d529bc1850d75c9f97ae65b9f39fb5484` |

O primeiro ensaio encontrou oito origens divergentes nas taxas corroboradas por dois saves com o mesmo MXIF. Os valores e identidades das taxas coincidiam. Após ordenar os candidatos pela identidade estável da fonte, o replay em outro par H comparou integralmente as oito tabelas do domínio e confirmou igualdade das 16 taxas, incluindo a proveniência. Horários de gravação são metadados de execução. O legado e o Unified registraram mudanças nas duas fixtures. A ordem inversa dos pacotes repetiu o recibo do mesmo lote.

Nesta execução, o legado levou 15,702 s e o Unified levou 0,630 s para extração e READY e 0,971 s para importação. As fases do Unified incluíram 0,519 s de aplicação e SQL, 0,147 s de commit SQLite e 0,042 s de publicação do recibo. O replay confirmado levou 0,040 s e o scan legado aquecido levou 0,020 s. A ordem fixa e o cache do disco compartilhado limitam a comparação de latência. O pico acumulado de working set no processo foi de 118.231.040 bytes. Os contadores de I/O do processo registraram 205.432 bytes de escrita no legado, 180.872 na extração e 223.753 na importação. Esses valores incluem I/O lógico; a instrumentação não mede gravações físicas no dispositivo.

## Mudança de corte com evidência do Norwich

As duas cópias receberam o snapshot arquivado do Norwich pelo importador H. O snapshot entrou localmente como 167, sequência 166, com hash `0883353507d10e9d2a7dd70234db9c18efe12d9a90d896c74a188b36c7d8b9aa`. O MatchStats arquivado vinculou à fixture 468344 nos dois fluxos. O save binário de Norwich não foi identificado no acervo ensaiado. A prova dessa partida usa snapshot e MatchStats.

Depois de avançar, o recibo confirmado no corte 166 continuou recuperável. A seleção pendente do corte 166 foi recusada ao tentar gravar com sua identidade antiga. A nova seleção no corte avançado preservou todos os recursos já materializados. Uma interrupção após o commit deixou a testemunha do corte 167 gravada e o recibo em disco pendente. Esse ponto foi escolhido para testar restauração coordenada.

A conferência contra a base selada preservou as 28 âncoras de posse exatamente. Foram inseridas duas comparações e 16 taxas, com atualização de uma tática. Passes coletivos, passes individuais, participação e feed conservaram os registros. As seis ferramentas do Sports MCP no recorte avançado retornaram resultados iguais entre os clones. `verify_evidence` validou a referência do Norwich.

O comparador trata como metadados de execução um horário de atualização da carreira, um horário de importação do snapshot, um horário do log incremental, um horário de importação do MatchStats e os 16 horários de gravação das taxas. Em cada uma dessas tabelas, a conferência literal confirmou as mesmas chaves e identificou apenas os campos de horário indicados.

A restauração coordenada copiou 12.634.595.328 bytes de H no corte 167, em 752,007 s sob a carga do ensaio. Foram preservados o registro de autoridade e sua época, a seleção de três pacotes, o diário e a confirmação transacional sem recibo. O SQLite restaurado reconstituiu o recibo a partir da confirmação. A nova tentativa devolveu o mesmo recibo e preservou o estado das oito tabelas de ingresso. A suíte de regressão também cobre admissões concorrentes em uma autoridade e em autoridades independentes. Na mesma autoridade, a segunda tentativa esperou a confirmação e recuperou o mesmo recibo. Em autoridades independentes, cada tentativa confirmou seu próprio lote.

Na comparação integral do corte avançado, as 99 relações foram equivalentes em 2.549,529 s sob carga concorrente. A leitura via contrato lógico H incluiu 3.550.124 estados de jogadores e 3.335.409 estados dinâmicos decodificados. A execução avançada da comparação foi concluída antes da interrupção dos PRAGMAs posteriores. A primeira verificação da cópia restaurada concluiu `foreign_key_check` em 1.099,090 s sem violações. As verificações reiniciadas após a sessão interrompida são registradas separadamente.

A guarda do mercado foi testada com a autoridade de pacotes ativa. Uma conexão H ordinária inseriu, atualizou e removeu um evento de origem distinta. A guarda recusou uma tentativa pela mesma conexão de inserir taxas do save ou mudar a origem de um evento para a fonte reservada. O pacote continua sendo o escritor autorizado para essas taxas.
