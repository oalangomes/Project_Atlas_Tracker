# Guia para adapters por jogo

| Produtor | Suporte comprovado |
| --- | --- |
| FC26 | Adapter operacional de coortes, homologado nos layouts e domínios registrados na [matriz](domain-migration-matrix.md). |
| Adapter sintético | Teste executável do envelope, admissão e projeção lógica mínima com proveniência. |
| Outros FIFA e EA FC | Extensões futuras, com compatibilidade a verificar por versão e plataforma. |

## Como implementar e qualificar

1. Reúna amostras autorizadas e fixe a matriz de revisão, plataforma, estrutura e cobertura. Identifique o layout com marcadores positivos e invariantes. Emita diagnóstico explícito diante de evidência insuficiente, estrutura truncada ou layouts candidatos incompatíveis.
2. Implemente parsing e extração com interfaces de bytes ou arquivo estável. O pacote precisa ser produzido e validado com SQLite indisponível. Declare capacidades por versão e preencha `available_fields`, `unavailable_fields` e avisos coerentes com o conteúdo. Os estados de cobertura abaixo são conceitos de homologação do contrato v1.
3. Normalize fatos com IDs de origem, unidade, natureza e localizador. Preserve o hash integral da fonte, a revisão do adapter/parser e, quando aplicável, o hash do bloco. Mantenha valores ausentes, nulos ou zero conforme o significado da origem. Publique pelo helper comum com staging e READY. [Contrato de extração](extraction-package-contract.md)
4. Crie um validador de domínio que confira cobertura e recuse versões, invariantes ou unidades desconhecidas. A decisão de fixture, carreira, corte e precedência pertence à ingestão. Teste por meio da conexão lógica e da admissão H, usando o motor para intenção, transação, testemunha e recibo. A integração do adapter atualmente é explícita: o runtime chama o FC26.
5. Teste vetores conhecidos, limites, truncamentos e versões antigas, ausência de campos, pacote adulterado, conflito de identidade, retry pré/pós-commit, regressão de consumidores e integridade do H em cópias descartáveis. Compare valores canônicos e cobertura por versão. Declare suporte ao recorte demonstrado. [Teste sintético e FC26](../../tests/test_atlas_save_cohort_lab.py)
6. Versione separadamente envelope, schema do registro, adapter e produtor. Registros opcionais novos exigem semântica e leitura compatíveis testadas. Quando schema ou semântica forem incompatíveis, publique outra revisão e mantenha um leitor compatível com pacotes pendentes durante a transição. Drene essas seleções antes de remover o suporte.

## Detecção e catálogo futuro

**Proposta.** Um catálogo futuro escolhe adapter por evidência positiva de formato e capacidade. A CLI da Fase 2A seleciona explicitamente o adapter de posse FC26 e recusa os layouts incompatíveis com o parser atual. [Piloto](possession-extraction-pilot.md) Configuração do operador restringe candidatos. Caminho e nome de save ajudam descoberta. Marcador, layout, relações de tamanho, versão ou descritores válidos sustentam a escolha. Choque de detectores, geração desconhecida e layout não homologado produzem diagnóstico explícito. A lista FIFA Legacy, FIFA 23, FC24, FC25 e FC27 ilustra possíveis produtores futuros. Nesta fase só os recortes observados dos leitores FC26 têm evidência. [Leitores existentes](reader-inventory.md) · [Compatibilidade atual](../data-architecture/version-compatibility.md)

## Fronteiras do adapter

- **Parsing binário** delimita blocos, tipos, unidades do produtor, sentinelas, IDs, slots e offsets. Considera versões reconhecidas e verifica invariantes estruturais. Mantém IDs no namespace da origem e expõe lacunas ou erros.
- **Extração estruturada** dá nome semântico às observações que a evidência sustenta, retém locators, valores originais e limitações. Pode provar consistência dentro do mesmo save, por exemplo a data duplicada no MXIF, o placar MHAM e a presença de IDs de atletas num lado. Preserva revisões de layout e de mapeamento. [Exemplo atual](../../atlas/fc26_save_match.py#L103)
- **Normalização canônica** interpreta campos e unidades pelo contrato do domínio. Projeção registra transformação e versão quando há conversão. **Reconciliação** resolve carreira, fixture, identidades, fonte prevalente e visibilidade no Atlas. **Persistência** aplica a decisão à geração vigente sob guarda. [Importação](canonical-import-architecture.md)

No leitor legado, a consulta de movimentos ainda fornece as chaves para a busca no bloco binário. Na coorte, o adapter encontra trincas candidatas no save, reutiliza a validação de cada registro e normaliza os aceites com localizador e hash do mfrt. O importador cruza esses aceites com movimentos elegíveis no corte. A evidência de negociação conserva seu significado até a confirmação pela regra de mercado. [Parser e reconciliação](../../atlas/fc26_save_transfer_fees.py) · [Contrato da coorte](extraction-package-contract.md)

## Cobertura e significado compartilhado

| Estado | Condição |
| --- | --- |
| `not_supported` | O adapter identificado declara que não oferece o domínio ou o layout detectado |
| `not_found` | O adapter procurou no layout aceito e não encontrou a evidência esperada |
| `unavailable_in_version` | A capacidade foi investigada e a versão reconhecida carece do campo ou domínio |
| `not_investigated` | A existência ou equivalência semântica ainda não foi investigada |
| `extracted` | Observação produzida e validada para o recorte declarado |
| `partial` | Subconjunto utilizável com ausências e motivos explícitos, por campo, lado, entidade ou período |

| Mudança observada entre layouts | Regra de compatibilidade proposta |
| --- | --- |
| Nome e estrutura | Adapter mapeia rótulo físico e conserva locator. Refatorar layout pode manter o domínio se os vetores de compatibilidade confirmarem a mesma interpretação |
| Tipo e unidade | Preservar valor e unidade originais. Conversão determinística validada separa, por exemplo, fração e percentual. Redução de precisão com perda é explícita |
| Identificadores | Namespace por produtor e entidade. Cruzamento entre saves/cortes usa prova de identidade e tratamento de reutilização de ID, nunca igualdade numérica isolada |
| Campos novos, removidos e cobertura | Opcionais compatíveis em minor. Remoção de contrato ou mudança incompatível em major. Declarar capacidade por layout, ausência e recorte |
| Significado | Domínio comum exige equivalência de definição, população, recorte e unidade. Minutos internos e relógio MatchStats, xG geral e NPK-xG, negociação aceita e transferência concluída permanecem distintos. [Evidência atual](../../atlas/fc26_save_participation.py#L107) · [xG](../../atlas/save_xg_reconciliation.py) · [Taxas](../../atlas/fc26_save_transfer_fees.py#L145) |

**Homologação proposta.** Versionar adapter, layout e mapeamento de domínio separadamente do schema de pacote e do importador. Matriz declarativa por jogo/build/plataforma e domínio inclui fixtures representativas com hash/locators, casos inválidos, truncamento, valores-limite, não disponibilidade, revisões conhecidas e regra de equivalência. Testar parser isolado, pacote reproduzível em conteúdo semântico, normalização, vínculos, precedência e publicação em cópias descartáveis de H. Confirmar regressão contra versão anterior do leitor e compatibilidade com pacotes retidos. Somente declarar suporte no recorte comprovado. [Contrato](extraction-package-contract.md) · [Piloto](migration-strategy.md)

O teste de conformidade registra um produtor sintético com geração, versão e schema próprios. Ele usa a validação comum de pacote e o motor de confirmação para persistir uma projeção com IDs mapeados no teste. A amostra exercita campos indisponíveis e proveniência, incluindo a recusa do pacote pelo contrato FC26. Os vestígios A/H do piloto de posse pertencem ao histórico da substituição física. [Teste de conformidade](../../tests/test_atlas_save_cohort_lab.py)
