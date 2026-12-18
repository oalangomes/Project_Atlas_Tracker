# Decisões arquiteturais e alternativas históricas

## Fases 7 e 8 — Escrita de saves por pacotes em H

**Decisão adotada na candidata.** O processo normal usa a admissão H, com gates de escrita exclusivos dos pacotes. O runtime recusa a seleção do escritor antigo. A recuperação de software preserva a autoridade com uma revisão unificada compatível. A recuperação de armazenamento usa checkpoint coordenado e replay com testemunha.

O fallback antigo exigia remover as triggers que protegem os oito recursos. As evidências de coortes recuperadas antes da transação e após o commit em H descartável permitem retirar esse fallback do runtime. Preservar os nomes e o SQL das triggers permite abrir H já admitido e mantém a barreira contra conexões antigas. Preservar a revisão do importador mantém o vínculo com as testemunhas anteriores.

A operação retém pacotes e diário para recuperação e seleciona uma carreira validada quando houver ambiguidade. Layout A continua com a política independente de Storage V2. O reinício real e a recuperação do checkpoint coordenado H/179 foram aceitos no BASE-03. A retenção em ARGILA conserva um único checkpoint validado. [Arquitetura](architecture.md) · [Operação](save-ingestion-operations.md) · [Inventário](legacy-retirement-inventory.md)

## Alternativas avaliadas nas fases anteriores

**Avaliação do desenho.** A opção B foi exercitada na extração de posse da Fase 2A. A comparação de importadores, volume e desempenho segue como hipótese. Avaliação qualitativa baseada na inspeção do fluxo vigente e nas propriedades de cada formato. Performance e volume continuam **decisões pendentes** de medição.

| Critério | A · Persistência direta atual | B · Pacote por arquivos | C · SQLite intermediário | D · Híbrido com codecs por domínio |
| --- | --- | --- | --- | --- |
| Complexidade | Caminho curto, coordenação embutida nos leitores | Manifesto, streaming, fila e recibo | DDL intermediário, conexões, checklist de fechamento e importação | Discriminadores, validação e estratégia de retenção por codec |
| Performance | Uma leitura e acesso direto ao destino, guarda pode cobrir o parse | Escrita/leitura de artefatos e hashes adicionais, streaming fora da guarda | Consulta seletiva/indexação vantajosa em grandes conjuntos, custo de construção de páginas/índices | Pode otimizar por domínio, ao custo de novos caminhos a medir |
| Auditabilidade | Evidência em linhas e logs, escopos de hash heterogêneos | Manifesto, histórico e registros portáveis auditáveis | Bom para consulta ad hoc, exige ferramentas e verificação de semântica de linhas | Evidência uniforme no manifesto, inspeção depende do codec |
| Reprocessamento | Depende da fonte binária e do fluxo do Atlas | Reaplica normalização/vínculo pela evidência retida | Reaplica por consulta das tabelas intermediárias | Reaplica enquanto versões dos codecs são aceitas |
| Compatibilidade | Leitores aderentes a FC26 e SQL Atlas | Versionamento independente por domínio | Mesmo benefício requer schema intermediário próprio e migrações explícitas | Permite formato especializado, amplia matriz de versões |
| Testabilidade | Há parsers isoláveis, taxa e scan dependem de contexto | Fixtures por fronteira, pacote inspecionável e replay por domínio | Teste de schema/SQL, integridade e snapshots estáticos do artefato | Repetir testes de framing, limites e compatibilidade por codec |
| Recuperação | Rollback local, scan por gatilho e caches em memória | Diretório publicado, retry de fase e reconferência de recibo/efeito | Atomicidade do artefato SQLite se finalizado corretamente, mesma janela de commit no destino | Retry comum com verificações específicas de cada artefato |
| Espaço | Sem duplicata de extração, fonte pode precisar ser retida | JSONL pode repetir chaves, particionamento/compressão após medição | Páginas e índices têm overhead, layout tipado pode reduzir repetição | Pode reduzir tamanho de domínios densos, requer transcodificação e retenção |
| Manutenção | Pouca infraestrutura, mudanças cruzam parsing e SQL | Um formato inicial e um contrato, com ownership por camada | Manter SQLite intermediário independente, limitar extensões e garantir cópia sem WAL pendente | Manutenção proporcional ao número de formatos ativos |
| Evolução multiplataforma | Gatilho e raiz atuais orientados a Windows/FC26 | Framing portável e adapter isolado | SQLite é portável, artefato correto depende de features e versão | Portabilidade depende de todos os codecs aceitos |

**Decisão da Fase 2A.** Usar B para a extração piloto com manifesto JSON e um JSONL de posse por pacote. Particionamento por volume permanece em desenho. Um JSON único é conveniente para a posse mas torna validação, memória e recuperação mais difíceis quando cresce. JSONL separa framing da validação, admite limites por registro e inspeciona um domínio sem carregar o restante. JSONL puro sem manifesto teria pouca capacidade de verificar completude, proveniência e versão por domínio. SQLite intermediário pode valer para leitura seletiva ou volumes em que índices compensem. Exige schema intermediário estável, fechamento/checkpoint e validação da origem. Manter um campo de tipo de artefato no manifesto permite avaliar D depois, com um único codec de registros admitido na v1. [Contrato](extraction-package-contract.md)

A continua como controle operacional durante a migração. Seu acoplamento à transação e ao contexto vivo limita a reaplicação do mesmo resultado de parsing. C e D ficam fora do piloto pelo custo adicional de compatibilidade e validação antes de haver evidência de necessidade. Compressão, container único para transporte e SQLite intermediário são hipóteses para comparar com B ao medir carga representativa. [Piloto](migration-strategy.md)

## Separação entre parsing, extração e normalização

| Opção | Efeito |
| --- | --- |
| Extrair bytes de bloco com metadados | Máxima fidelidade de bytes, exige decoder na reaplicação e mantém dependência de layout. Útil como anexo de investigação com retenção própria |
| Empacotar fatos já reconciliados e formatados como destino | Importador curto. A decisão de fixture, precedência e corte envelhece e reprocessamento depende do contexto capturado |
| Empacotar evidência interpretada com locators e cobertura | Recomendação. Preserva significado observado e permite reavaliar vínculo. Exige registrar métodos, IDs de origem e dados que a próxima etapa usa como prova |

## ADRs candidatas

Rascunhos conceituais nesta página, com status **proposto**. As decisões gerais de adoção dependem da evidência da fase de importação. O formato v1 e sua publicação foram verificados no recorte de extração.

| Decisão | Razão e consequência | Evidência pendente para fechar |
| --- | --- | --- |
| Fronteira de autoridade do importador | Separar leitura de bytes das projeções A/H. Preservar `Authority.writer`, guarda, transação e seleção de prova | Paridade A/H, escritor único, casos de epoch, rollback e conflito |
| Contrato, identidade e versionamento | Chaves distintas de fonte, execução, produtor, pacote e consumo permitem replay e auditoria | Vetores canônicos de hash, replay de pacote antigo, compatibilidade de schemas e locators |
| Artefato e publicação | JSON/JSONL com manifesto, staging, hash e fechamento auditável, permitindo evoluir o volume por partição | Custos medidos, comportamento de recuperação local e política de retenção |
| Infraestrutura compartilhada e registro de consumo | Reutilizar inscrição, estabilidade, guardas e chaves. Separar canal de retry técnico da espera por prova | Modelo de diário, consistência após crash e decisão de recibo de produção |

Migração, flags e sequência pertencem ao [plano de transição](migration-strategy.md). Uma ADR adicional só se justifica se a propriedade de escrita escolhida precisar reger permanentemente mais de um produtor.

## Decisões de continuidade para as fases 4 e 5

- **Destino operacional H.** A geração H é o destino oficial. A queda de um modo de ingestão implica troca de escritor sobre a mesma geração H. Ferramentas e mecanismos de compatibilidade física de A são avaliados em uma frente própria. As evidências A/H históricas continuam válidas. [Storage V2](../storage-v2.md) · [Backlog](../backlog-consolidado.md#aposentadoria-do-layout-a)
- **Coorte e transação de bancada.** Posse, extensões, feed, tática e taxa compartilham o vínculo. O contrato da coorte mantém o envelope v1 e registra valores versionados antes da reconciliação. Um lote completo usa a guarda de Storage V2 e a lógica canônica do leitor legado. A testemunha SQLite da bancada comprova commits de múltiplos recursos mesmo quando o processo morre antes do recibo. A alternativa de deduzir o commit por estado atual pode confundir efeitos de lotes diferentes e reexecuções após alteração do corte. [Matriz](domain-migration-matrix.md) · [Contrato](extraction-package-contract.md)
- **Identidade e retenção.** A bancada guarda hashes, extração, pacote e escopo da importação. O plano propõe manter os checkpoints coordenados e evidência binária suficiente para investigações futuras. A política operacional, incluindo prazos, aprovação, recuperação de backups e espaço, permanece proposta. [Plano](operational-cutover-plan.md)
- **Fronteira por jogo.** O envelope comum permanece independente de geração e armazenamento. O contrato e os validadores do adapter FC26 identificam explicitamente o jogo e a revisão. Adapters adicionais precisam de regras de identidade e compatibilidade próprias antes de acessar a projeção canônica. [Adapters](game-adapter-architecture.md)
