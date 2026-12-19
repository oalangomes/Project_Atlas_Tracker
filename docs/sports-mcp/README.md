# Atlas Sports MCP

O Sports MCP oferece o catálogo padrão v1 e o catálogo `evolution` por opção do processo hospedeiro. Evolution foi qualificado em bancada no Layout H. Os contratos e as permissões seguem o catálogo anunciado em `tools/list`.

O [Player Analyst do marco 1](../atlas-intelligence-m1.md) usa o modo vinculado a um jogador e snapshot. Nesse modo, o dossiê acrescenta perfil, atributos, evolução e desempenho individual com referências verificáveis. O catálogo padrão mantém as seis ferramentas da v1.

Comece pelo [contrato implementado](response-contract.md#contrato-evolution-20), pela [matriz final](capability-matrix.md#matriz-final-evolution) ou pela [homologação em H/179](evolution-qualification.md). O [inventário Evolution](tool-inventory.md#catálogo-evolution) descreve as operações, filtros e seções disponíveis. O [parecer de integração](evolution-integration-review.md) reúne a requalificação autônoma e a sequência dos PRs.

| Documento | Conteúdo |
| --- | --- |
| [Parecer executivo](architecture-discovery-report.md) | Conclusões, prioridades, escopo e evidência da auditoria |
| [Arquitetura atual](current-state.md) | Inicialização, Storage V2, identidade, revisão e fronteiras |
| [Inventário das ferramentas](tool-inventory.md) | Schemas, consultas, limites, erros, consumidores e testes das seis ferramentas |
| [Matriz de fontes](data-source-matrix.md) | Mapeamento físico e lógico, chaves, temporalidade e natureza dos campos |
| [Capability Matrix](capability-matrix.md) | Classificação das 38 capacidades e oportunidades de consolidação |
| [Ferramentas agregadas](aggregated-tools-design.md) | Consultas internas, custo esperado, limites, filtros e consistência |
| [Contrato de resposta](response-contract.md) | Envelope, revisão, evidência e migração compatível |
| [Integração com consumidores](consumer-integration.md) | OpenCode, ai-memory, Sheffield Hub e Atlas Intelligence Website |
| [Segurança e governança](security-and-governance.md) | Permissões, isolamento, escopo e publicação |
| [Testes e homologação](testing-strategy.md) | Regressões existentes, cenários propostos e verificação |
| [Roadmap](implementation-roadmap.md) | Fases, arquivos candidatos, riscos e critérios de aceite |

O índice geral liga esta auditoria às referências de arquitetura, linhagem e operação. [Documentação do Atlas Tracker](../README.md).
