# Arquitetura de adapters por jogo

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
