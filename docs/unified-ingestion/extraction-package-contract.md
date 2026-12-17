# Contrato proposto de Extraction Package

**Proposta v1 para o piloto.** Um manifesto JSON UTF-8 pequeno descreve domínios, artefatos e cobertura. Cada domínio de registros usa JSONL UTF-8 com framing por linha e versão de schema própria. A pasta preparada e publicada atomicamente é a representação local inicial. O importador lê e valida em streaming, com orçamento de bytes, linhas, profundidade e tamanho de registro. Posse beneficia-se de poucos registros inspecionáveis. Domínios extensos podem ser particionados em artefatos por domínio e intervalo lógico, com ordem explícita. Medir compressão e custo de validação antes de admitir outro codec ou container. [Comparação de formatos](architecture-decisions.md)

## Identidades, versões e hashes

| Identidade | Regra proposta |
| --- | --- |
| Fonte | SHA-256 dos bytes integrais e tamanho identificam o conteúdo adquirido. Tipo de fonte, identificador original de slot quando comprovado, nome relativo/sanitizado e mtime preservam localização e contexto. Caminho absoluto é metadado local opcional fora do pacote transportável. A fonte pode ser encontrada em mais de uma localização |
| Execução | `extractionId` único por tentativa de extração concluída com manifesto. Tempo de leitura e coleta, diagnóstico e contexto declarado pertencem a essa execução |
| Produtor | `game`, `gameVersion` e `platform` quando comprovados, `adapterId`, `adapterVersion`, revisão de layout e de cada leitor, opções efetivas e revisões dos insumos de extração. Informações de versão ausentes têm estado e evidência do detector |
| Chave de reaproveitamento | Hash de uma tupla canônica de fonte, produtor, schemas pedidos, opções, domínios e insumos que influem na extração. Exclui path e horário. Alterar revisão do parser ou opção invalida o reaproveitamento. Se o mesmo produtor efetivo gerar conteúdo diferente com a mesma chave, preservar ambos como diagnóstico e suspender reutilização automática |
| Pacote | `packageId` calculado a partir de SHA-256 do corpo canônico completo do manifesto sem `packageId`, incluindo `extractionId`, versão e digests dos artefatos. Reimportação dos mesmos bytes mantém identidade. Reextração produz outra identidade mesmo para fonte já conhecida |
| Aplicação | Chave de consumo com workspace, identidade de carreira resolvida, epoch de destino, pacote, domínio e revisão do importador. O diário registra também revisão da prova e âncora resolvida. Revisão de prova mudada reabre casos pendentes ou solicita reavaliação explícita de casos concluídos. A identidade canônica do fato continua regida pelo domínio |

**Proposta de interoperabilidade.** Usar JSON canônico com regras RFC 8785 para manifestos e objetos usados em identidade. Rejeitar chaves duplicadas, números não finitos e inteiros não representáveis com segurança como números JSON no contrato. Inteiros além desse intervalo, decimais cuja precisão faça parte da evidência e máscaras maiores entram como strings com tipo declarado. Artefatos têm SHA-256 dos bytes exatos, contagem física de registros e tamanho. Hash semântico, se necessário, recebe algoritmo e revisão separados. SHA-256 verifica correspondência dos bytes e precisa de uma origem confiável para sustentar autenticidade. [Escopos de hashes atuais](../data-architecture/source-lineage.md)

## Campos obrigatórios do manifesto

| Grupo | Forma e restrições |
| --- | --- |
| Identificação | `packageId`, `packageVersion`, `extractionId`, `createdAt`, `producer` com os campos da tabela anterior. Pacote v1 tem versão do contêiner distinta da versão de cada domínio |
| Fonte | `sourceType`, `sourceIdentity`, `sha256`, `sizeBytes`, `readAt`, mtime se obtido e alegações sobre identidade de carreira com método, estado e referência de origem. Plataforma descreve a fonte do jogo quando comprovada. A plataforma do coletor tem campo próprio |
| Contexto | `workspace`, `career`, `epoch`, `relatedSnapshot`, `cut`, `revision` como contexto declarado/evidência, com origem e estado de disponibilidade. Snapshot ID, sequência e revisão da prova são distintos. Podem estar ausentes na extração autônoma. O recibo de consumo registra o escopo efetivo resolvido pelo importador |
| Domínios | Nome semântico, `schemaVersion`, revisão do leitor, estado de cobertura, avisos/limitações e lista de artefatos. Expectativa de completude explícita por domínio e por campo |
| Artefatos | Nome relativo normalizado e único, tipo/codec, ordem, SHA-256, tamanho, quantidade de registros, domínio e partição. Caminhos absolutos, travessia, links e nomes que colidem no destino são recusados |
| Integridade | Estado `complete` da montagem, contagens por artefato e domínio, avisos e erros por domínio/campo. Um pacote completo pode conter domínio parcial ou indisponível. Falha fatal sem evidência íntegra fica fora da fila de importação |

## Registros do domínio

- Identificador original com namespace e tipo de entidade. Locator reproduzível dentro da fonte quando o leitor consegue obtê-lo, como bloco/lado/slot/offset e revisão de layout. Chaves de pacote, IDs de origem, referências cruzadas locais e IDs canônicos do Atlas têm funções próprias. Evidência interna de partida pode registrar data, precisão, clubes e lados originais, placar, hash do bloco e participantes candidatos.
- Valores com tipo, unidade, natureza, referência de fonte, cobertura e granularidade. Tratar posse como percentual por equipe da última partida e reter 0 como valor quando validado. Papel ou posição dependente de regra tem método e inputs. Contador bruto, conversão de unidade, cálculo e inferência têm naturezas e revisões distintas. A [qualidade dos dados](../data-architecture/data-quality-contracts.md) e o [modelo canônico](../data-architecture/canonical-data-model.md) regem projeção e semântica.
- Estados de domínio `extracted`, `partial`, `not_supported`, `not_found`, `unavailable_in_version` e `not_investigated`. A matriz de [adapters](game-adapter-architecture.md) define os significados. Campos indisponíveis trazem razão e caminho. Campo sem valor é omitido ou nulo segundo o schema do domínio. Valores mutuamente incompatíveis exigem reconciliação ou recusa explícita.
- Exemplo de menor conteúdo semântico para o piloto: contexto observado de uma partida com data de jogo, IDs de mandante e visitante, placar e slots de atletas para provar vínculo, seguido de duas observações de posse com percentual inteiro por lado. Versão de layout, hashes e locators sustentam a auditoria. Pacote permite revalidar soma, IDs e vínculo sem os bytes FC26. Reinterpretar offsets ou extrair campo nunca registrado requer fonte original retida.

## Validação e compatibilidade

Validar versão e limites de manifesto antes de abrir os artefatos. Fixar a cópia verificada que será lida pelo importador. Divergência de hash/contagem, arquivo ausente, registros duplicados ou referências incompatíveis impedem aplicação. Campos opcionais novos podem entrar em versão minor desde que a semântica existente e a validação se mantenham. Campo obrigatório novo, remoção, mudança de unidade/tipo/natureza ou quebra de semântica exige major ou outro campo/domínio versionado. Importer valida revisões aceitas explicitamente, preserva a evidência original e pode derivar projeção compatível com versão própria. O hash sempre indica a representação sobre a qual foi calculado.

**Decisão pendente.** Dimensionar partições, limites, retenção, overhead de validação e necessidade de compactação com a distribuição real. Congelar fixtures e vetores canônicos de identidade antes de homologar o contrato. [Gates de migração](migration-strategy.md) · [Decisões propostas](architecture-decisions.md)
