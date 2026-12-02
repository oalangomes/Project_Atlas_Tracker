# Regressão contínua do Atlas — OPS-01

Os dois workflows existentes foram ampliados em 02/12/2026, sobre `aea2e30`,
para cobrir o backend completo e a seleção/navegação do frontend. Não há novo
framework de testes, serviço ou dependência de execução do Atlas.

## Gatilhos e verificações

Ambos executam em qualquer `pull_request`, em `push` para `master` e por
`workflow_dispatch`. Não usam filtros de caminhos: módulos, testes, configuração
e ferramentas novos não ficam fora da regressão por uma lista desatualizada.
Isso inclui PRs documentais. O token só recebe `contents: read`; uma execução
mais recente do mesmo workflow/ref cancela a anterior.

| Workflow existente | Job | Verificações |
| --- | --- | --- |
| [p0-frontend.yml](../.github/workflows/p0-frontend.yml) · Atlas frontend regression checks | `contract-ui-build`, Ubuntu, Node 22 | Instalação pelo lockfile; `selection.test.cjs`; compilação TypeScript estrita; equivalência entre fontes e bundle; sintaxe do bundle; whitespace do commit. |
| [commission-prompt-contract.yml](../.github/workflows/commission-prompt-contract.yml) · Atlas backend regression checks | `commission-policy`, matriz Ubuntu/Windows, Python 3.12 | Compilação de `atlas`, `scripts`, `tests` e `run.py`; descoberta de todos os testes Python, incluindo Comissão, dados, extração e relatórios; whitespace do commit. |

Os nomes dos arquivos e IDs dos jobs foram preservados. O job de backend agora
tem variantes de matriz; regras de branch que exigirem checks pelo nome devem
ser conferidas contra os nomes efetivamente publicados pelo GitHub. Esta mudança
não configura proteção de branch. Os checkouts buscam dois commits para
`git diff --check HEAD^ HEAD` conferir o patch, e não apenas uma árvore limpa.

O frontend instala a versão **5.9.3** de TypeScript já fixada em
`frontend/package-lock.json`, sem scripts de instalação. Não depende mais de um
compilador temporário de outra versão obtido com `npx`.

## Build e execução local

Na raiz do checkout:

```powershell
python -m compileall -q atlas scripts tests run.py
python -B -m unittest discover -s tests -v
npm ci --prefix frontend --ignore-scripts --no-audit --no-fund
npm --prefix frontend test
npm --prefix frontend run check
node --check atlas/static/app.js
git diff --check
```

`npm ci` prepara as dependências do diretório escolhido. Para validar instalação
limpa preservando um `node_modules` de trabalho, executar em uma cópia isolada.
Não é necessário iniciar o Atlas, importar pacotes ou acessar a carreira real.

O gerador existente [tools/build_frontend.mjs](../tools/build_frontend.mjs) usa
o compilador instalado no frontend e a lista de arquivos e regras do
`frontend/tsconfig.json`. Sua antiga lista fixa omitia relatórios e comparação;
ela deixou de ser uma segunda definição do build.

- `npm --prefix frontend run check` compila em diretório temporário e compara
  o resultado com `atlas/static/app.js`, sem escrever no bundle distribuído.
  Ignora apenas a diferença de finais de linha CRLF/LF. Erro de tipos ou bundle
  desatualizado encerra com falha.
- `npm --prefix frontend run build` gera o bundle distribuído pelo mesmo
  contrato. Incluir o bundle atualizado junto com a mudança das fontes.
- `npm --prefix frontend test` executa os testes existentes de seleção e
  navegação com o compilador local, inclusive descarte de respostas tardias,
  histórico, comparação e relatório de atributos.

## Evidência local de 02/12/2026

| Verificação executada | Resultado observado |
| --- | --- |
| Compilação Python e suíte completa no Windows, Python 3.12.1 | **299 testes**, todos aprovados, sem skips; suíte em **11,033 s**. |
| Suíte completa no Ubuntu-A2/WSL | **299 testes**, **293 aprovados e seis skips**, em **3,369 s**. Os skips são proteção DPAPI e credenciais específicas do Windows; não representam falha nem homologação Windows pelo Linux. |
| `actionlint` instalado no WSL, nos dois workflows finais | Aprovado; YAML e gatilhos sem filtros de paths também conferidos. |
| Instalação limpa com `npm ci` em cópia de fontes, testes, configuração e bundle | Instalou o TypeScript fixado sem alterar o lockfile nem as dependências do checkout de trabalho. |
| Testes frontend na cópia limpa, Node 20.10.0 | **28 aprovados**. Compilação estrita, paridade do bundle e sintaxe aprovadas. |
| Frontend na mesma cópia pelo Ubuntu-A2/WSL, Node 24.13.0 já instalado | **28 aprovados**, compilação estrita, paridade e sintaxe aprovadas. Não substitui a execução hospedada com Node 22. |
| Bundle propositalmente alterado na cópia | `check` rejeitou com saída 1 e preservou o arquivo alterado para diagnóstico. |
| Erro de tipos proposital na cópia | `check` rejeitou com `TS2322`, saída 1, e preservou o bundle. |
| Apenas finais de linha CRLF/LF diferentes | `check` aprovou sem reescrever o arquivo. |
| Comando canônico de build na cópia | Gerou o mesmo bundle; o bundle do checkout de trabalho permaneceu intacto. |

Os cenários negativos só modificaram a cópia isolada e foram restaurados ao
final. Evidência local ignorada pelo Git:
`artifacts/ci-ops01/validation.json` e `artifacts/ci-ops01/fixture.json`.
Em comandos Node dentro do sandbox Windows deste chat, foi necessário
`NODE_OPTIONS=--preserve-symlinks --preserve-symlinks-main` devido à restrição de
`realpath` do diretório do usuário. Essa opção não foi adicionada aos workflows.

## Gate remoto restante

**Não executado no GitHub nesta rodada.** A alteração está local, sem commit ou
push. A evidência acima não comprova runners hospedados nem Node 22. OPS-01
permanece em **Homologar**, com o delta limitado a publicar por ação autorizada
e registrar URL da execução, SHA testado e conclusão dos três jobs esperados
(um frontend e dois backend). Em PR, registrar também o SHA de merge testado
quando diferir da cabeça da branch. Não marcar esse gate por uma execução antiga
dos workflows parciais.

Os testes usam fixtures e serviços simulados quando aplicável. CI verde não
comprova captura no FC26, instalação real, qualidade esportiva de IA ou contrato
de provedor externo; esses gates continuam nos itens próprios do backlog.
