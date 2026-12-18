# Extraction Package v1

**Implementado na Fase 2A.** A pasta de um pacote contém um manifesto JSON, um artefato JSONL do domínio e o marcador READY. O contrato estrutural admite um domínio por pacote. O validador de domínio homologado nesta etapa é o de posse do FC26. O manifesto e o envelope de artefato independem de layouts binários, tabelas SQLite e gerações A/H. [Contrato executável](../../atlas/extraction_package.py) · [Domínio de posse](possession-extraction-pilot.md)

## Campos do manifesto

| Grupo | Campos e significado |
| --- | --- |
| Identidade | `package_id`, `extraction_id`, `package_version=1`, `package_schema_version=1`, `domain`, `record_schema_version` e `status=complete` |
| Produtor | `game`, `game_version`, `adapter_id`, `adapter_version` e `producer_version`. No piloto, `producer_version` é a revisão do parser MXIF/MHAM e `game_version` é nulo, pois o layout aceito não comprova o build |
| Origem | `source_type`, `source_file_name`, `source_sha256`, `source_size_bytes`, `source_modified_at` e `extracted_at`. O nome tem apenas o basename e os timestamps usam UTC ISO 8601 com `Z`. `source_modified_at` pode ser nulo |
| Contexto | `workspace_id`, `career_id`, `epoch_id`, `snapshot_id`, `cut` e `revision`. Campos previstos no envelope e nulos no piloto. Identidade esportiva lida do save permanece nos registros. A futura reconciliação tem sua própria evidência e escopo |
| Conteúdo | `record_count` e `artifact_files`. Um descritor de `<domain>.jsonl` com `name`, `format=jsonl`, `format_version=1`, `sha256`, `size_bytes` e `record_count`. `available_fields`, `unavailable_fields` e `warnings` declaram cobertura e avisos |

Os campos do envelope são obrigatórios, inclusive os nulos. Versões incompatíveis, nomes ou paths fora do formato, metadados malformados, campos adicionais e listas contraditórias são recusados. O domínio define os campos e invariantes de cada objeto JSONL. Uma linha termina em LF e representa um registro completo.

## Serialização e integridade

1. Serializar cada objeto com o perfil v1 do Atlas, UTF-8 sem BOM, chaves ordenadas pela comparação de strings do Python, separadores compactos, caracteres Unicode sem escape ASCII forçado e um LF final. O validador compara a reserialização com os bytes lidos. Essa regra recusa chaves duplicadas, framing alternativo e números não finitos. O perfil é do Atlas, com o encoder padrão do Python, e fica explicitamente versionado. Interoperabilidade RFC 8785 permanece uma decisão futura.
2. O SHA-256 da fonte abrange todos os bytes lidos. O SHA-256 do artefato abrange as linhas JSONL exatas em ordem, com LF. Contagem de linhas e tamanho são conferidos durante a validação. O SHA-256 do MXIF é prova adicional do recorte binário do parser, mantida no locator da posse, com escopo distinto do hash integral. [Linhagem](../data-architecture/source-lineage.md)
3. `package_id` é SHA-256 da serialização v1 do manifesto sem o próprio campo. Inclui timestamps, `extraction_id`, versões, metadados e digest dos artefatos. READY contém, em ASCII e seguido de LF, o SHA-256 dos bytes do manifesto completo. O manifesto independe de READY, eliminando autorreferência. Ao verificar, o nome da pasta deve coincidir com `package_id`.
4. Cada execução explícita tem `extraction_id` novo. Para a mesma fonte e versão do produtor, os bytes do domínio são estáveis quando a interpretação é igual. Repetir a mesma tentativa com os mesmos metadados e conteúdo produz o mesmo ID. O publicador verifica a pasta já existente antes de aceitá-la. Chaves de cache interexecução e de aplicação em Storage V2 são decisões futuras.

O verificador aceita manifesto de até 64 KiB, linha de até 1 MiB e artefato de até 16 MiB. Lê e confere linhas sob esses limites e devolve os registros validados em memória. Os hashes verificam integridade interna e permitirão confrontar evidência com uma cópia confiável da fonte. A CLI de verificação funciona sem acesso à fonte original e sem banco. A correspondência dos locators com os bytes originais foi testada à parte no ensaio de paridade.

## Publicação

A árvore `.staging-*/package` fica sob o diretório de saída. O produtor fecha e sincroniza os arquivos, verifica manifesto, contagem, integridade e semântica no staging, grava e sincroniza READY por último e renomeia a pasta completa para `ready/<package_id>`. O rename deve acontecer no mesmo sistema de arquivos. Falha de publicação propaga erro e a pasta permanece fora do protocolo de consumo. O código remove seu diretório temporário numa saída normal, inclusive por exceção recuperável. Uma interrupção abrupta pode deixar staging órfão. Não há fila durável nem garantia adicional de persistência da entrada de diretório após queda de energia.

## Evolução

`package_version` versiona empacotamento e publicação. `package_schema_version` versiona o envelope. `record_schema_version` versiona a estrutura e a semântica do domínio. `adapter_version` e `producer_version` registram a interpretação de origem. `game_version` identifica um build apenas quando existe evidência suficiente. O v1 usa listas fechadas de campos e versões aceitas explicitamente. Qualquer nova versão estrutural exige suporte expresso de leitura. Novos codecs, partições, envelopes multidomínio e migração de schemas permanecem em desenho. [Alternativas](architecture-decisions.md) · [Ciclo futuro](ingestion-lifecycle.md)

## Coorte FC26 no envelope v1

O adapter `fc26-match-cohort` 1.0.0 usa o domínio de manifesto `fc26_match_cohort`, schema 1 e um único JSONL. Cada registro identifica domínio, schema 1, valor, natureza, unidade e localizador. O manifesto guarda o hash integral, nome, tamanho, mtime arredondado a microssegundos para exibição, versão, identidade da extração e cobertura dos domínios. O registro `match` guarda o mtime exato em nanossegundos como string decimal para usar a mesma ordenação do legado. O arquivo continua limitado a 64 MiB e os limites do envelope se aplicam ao JSONL. O pacote de posse v1 permanece compatível.

| Registro | Campos e tipo | Unidade, natureza e localizador |
| --- | --- | --- |
| `match` obrigatório | Data ISO, dois IDs positivos de clubes, dois placares inteiros, percentuais inteiros com soma 100, listas ordenadas de IDs originais e duas flags booleanas | Placar em gols, posse em %, slots candidatos. Observado. Hash MXIF |
| `team_passing` | Duas listas por lado de pares métrica e contador inteiro, preservando a ordem do parser | Contagem extraída mediante gates de validade. Hash MXIF |
| `player_passing` | IDs inteiros originais de atleta e clube, pares métrica e contagem inteira | Contagem extraída, sujeita a unicidade, soma e evidência de elenco. Hash MXIF |
| `comparison` | Objeto JSON legado codificado como string, se selecionado pelas flags | Natureza extraída. A taxa comparável é derivada de numerador e denominador elegíveis. Hash MXIF |
| `participation` | ID de clube e lista de IDs, status, minutos internos, entrada e código de posição inteiros | Minutos e códigos do save, observados. Hash MFLP |
| `career_feed` | Lista JSON de categoria, chave e contagem inteira, mais hash do payload | Contagem derivada. Hash da projeção das chaves dos blocos mcos/mvlp |
| `career_setup` | Clube original, JSON tático v2 e projeção legada do mesmo conjunto | Campos extraídos. Códigos desconhecidos permanecem ausentes ou nulos. Hash da projeção de mPrV/zdMM/emmj |
| `negotiation` | Trinca de inteiros atleta/vendedor/comprador, data ISO, dinheiro inteiro e eventual ID de troca. Um registro por aceite candidato | EUR conforme mapeamento vigente. Hash mfrt e posição relativa dentro do bloco. A taxa só se confirma com movimento elegível |

A extração conserva zeros observados. Um aceite com dinheiro zero continua insuficiente para provar transferência sem custo. Domínio sem registro aparece como indisponível; isso inclui opção desabilitada e ausência de bloco válido pelos gates atuais. O produtor retém as flags de comparação e o estado de extração completa do envelope. Falhas de leitura ou serialização deixam o pacote fora de READY. Registro ausente, valor nulo e zero observado têm representações distintas. A granularidade da causa de indisponibilidade de cada campo opcional ainda depende de diagnósticos dos parsers.

A chave de pacote combina um manifesto canônico com contagem e SHA-256 do JSONL. Uma nova extração recebe novo ID mesmo com o mesmo hash de origem. Nova versão do contrato exige leitor compatível explícito. O importador da bancada aceita o adapter 1.0.0 e a revisão do parser registrada no código, além de validar a derivação de cobertura do manifesto. Canonicalização e hashes detectam corrupção; autenticidade do produtor depende da origem confiável do diretório de pacotes.

[Produtor](../../atlas/fc26_save_extraction.py) · [Validação FC26](../../atlas/fc26_save_package.py) · [Framing comum](../../atlas/extraction_package.py)

A seleção persistida vincula a versão do adapter e do parser ao conjunto de fontes. Uma versão nova reextrai as fontes estáveis de uma seleção confirmada quando o binário estiver disponível. Os recibos e efeitos históricos conservam as versões originais. A instalação de uma versão incompatível exige drenar seleções pendentes com um leitor compatível antes da troca. Pacote de revisão desconhecida é recusado antes de qualquer escrita de domínio.
