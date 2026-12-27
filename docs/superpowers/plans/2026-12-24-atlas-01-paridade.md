# 01 · Paridade global HTTP e Sports MCP · Plano de implementação

> **Para agentes executores** — Na execução autorizada, usar Superpowers `executing-plans` por tarefa, ou `subagent-driven-development` se a delegação tiver sido escolhida. Marcar os passos concluídos com caixas de seleção.

**Objetivo** — Tornar mensurável e obrigatória a equivalência de todas as leituras esportivas, começando pelos relatórios e partidas.

**Arquitetura** — Um gerador nativo por produto. Adaptadores preservam seus contratos. Um verificador independente lê as duas saídas reais e audita a cobertura em ambos os sentidos.

**Tecnologias** — Python do projeto, SQLite H em leitura, unittest, HTTP nativo, Sports MCP Evolution, OpenCode local, TypeScript e node:test quando houver interface.

**Especificação** — [Paridade global e Comissão](../specs/2026-12-24-atlas-paridade-global-design.md). Ler junto com o [inventário bidirecional](2026-12-24-atlas-inventario.md) e a [matriz de verificação](../../atlas-intelligence-matriz-paridade.md).

## Restrições globais

- Plano para execução posterior. Preservar a árvore local e o pacote fixo. Sem commit, push, merge, reinício, nova dependência, promoção de modelo ou Etapa 5 sem instrução específica.
- H operacional em leitura, sem cópia, reconstrução, workspace alternativo ou alteração provocada de revisão. Usar os exemplos sintéticos existentes para provas negativas.
- Preservar autenticação, visibilidade, teto de corte, identidade, proveniência, privacidade, limites e validação factual. MCP com até 50 itens e 60 KiB na resposta completa. Comissão com 8 chamadas, 16.384 bytes de evidência, 32 páginas e 512 KiB de fonte.
- Caminhos a partir da raiz. Usar PowerShell, `.venv/Scripts/python.exe -B -m unittest` e os módulos indicados. Primeiro confirmar a falha pelo motivo esperado, depois testar a menor mudança e registrar os resultados. Fazer revisão local por tarefa. Nomes de arquivos novos e interfaces abaixo são propostas.
- Uma prova sintética não dá aceite operacional. Qualquer variante esportiva pendente impede o aceite global.

---

## Sequência e dependências

| Entrega | Pode começar quando | Evidência para encerrar |
| --- | --- | --- |
| P1 a P3 · Inventário, identidade e comparador | Planejamento aprovado para execução | Controles negativos detectam rota, versão e valor incompatíveis |
| P4 · Primeiro produto completo | P1 a P3 com testes verdes | Relatórios e partidas recompostos com igualdade por perfil |
| [02 · Demais domínios e produtos](2026-12-24-atlas-02-produtos.md) | Contrato de P4 estabilizado | Todas as variantes têm par e prova, incluindo as seis novas capacidades |
| [03 · Comissão](2026-12-24-atlas-03-comissao.md) | Diagnóstico pode iniciar em paralelo. Uso dos novos produtos depende de 02 | Ensaios independentes, 12 perguntas por modelo, conversa e retrospectiva |
| P5 · Aceite global | Todos os produtos do plano 02 disponíveis | Matriz completa sem pendências. O aceite esportivo do plano 03 continua independente |

## P1 · Inventário que detecta novas lacunas

**Criar** `tests/fixtures/sports_read_capabilities.json`, `tests/sports_surface_inventory.py` e `tests/test_sports_surface_inventory.py`. **Consultar** `atlas/server_http.py`, `atlas/remote_web.py`, `scripts/atlas_sports_mcp.py`, `scripts/atlas_sports_knowledge.py`, `scripts/atlas_investigation_mcp.py`. **Atualizar** `docs/sports-mcp/capability-matrix.md`.

**Interface proposta** — `unclassified(discovered: set[str], registered: set[str]) -> tuple[set[str], set[str]]` devolve itens novos e obsoletos. A unidade é uma leitura com variante e perfil. A tabela de 56 padrões é a semente, sem congelar a contagem.

- [x] Criar teste de adição e remoção em cada canal. Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_sports_surface_inventory`. Esperar falha inicial pela ausência da função.

```python
def test_new_and_retired_variants(self):
    old = {"http:squad:full", "mcp:squad:depth"}
    now = {"http:squad:roster", "mcp:squad:depth"}
    self.assertEqual(unclassified(now, old),
                     ({"http:squad:roster"}, {"http:squad:full"}))
```

- [ ] Registrar por capacidade as chaves estáveis, perfis, origem, política de corte, dimensões, estados, ordem, exceções de transporte e testes. Exemplo de registro mínimo a expandir por perfil e variante.

```json
{
  "id": "performance.player.month.rates",
  "profile": "managed.read",
  "http": {"method":"GET","path":"/api/careers/{career}/sporting-reports","variant":"month"},
  "mcp": {"tool":"get_sporting_report","report":"performance","section":"rates","period":"month"},
  "key": ["career","snapshot","team","playerIdentity","period","source","metric"],
  "order": "by_key",
  "proof": "tests.test_sports_report_parity.ReportParityTests.test_month_rates",
  "state": "pending"
}
```

- [ ] Extrair padrões literais e expressões regulares do GET e dos auxiliares com `ast`. Expandir casos de `view`, `section`, `format` e filtros mutuamente exclusivos. Conferir as combinações válidas com o despachante real. Falhar quando uma construção dinâmica não puder ser classificada automaticamente nem tiver entrada explícita revisada.
- [x] Descobrir schemas por perfil com `tools/list` e `describe`, incluindo `DEFAULT_TOOLS`, jogador vinculado, `BOUND`, `PRIVATE`, recibos e `OPTIONS`. Comparar com o manifesto em ambos os sentidos. O resultado esperado após o cadastro é ausência de rotas desconhecidas. Itens sem equivalente devem continuar como pendências visíveis.

```python
def unclassified(discovered, registered):
    return discovered - registered, registered - discovered
```

- [x] Repetir a suíte de P1 e `tests.test_remote_web tests.test_atlas_sports_mcp tests.test_atlas_sports_knowledge`. Um perfil não autorizado não pode listar uma ferramenta privada nem acessá-la diretamente. Separar testes de classificação do inventário dos testes de cobertura funcional.

## P2 · Fixar versão de execução, dados e acesso

**Criar** `atlas/sports_read_identity.py` e `tests/test_sports_read_identity.py`. **Modificar** `atlas/server_state.py` em `status`, `atlas/server_http.py` em `_json`, `scripts/atlas_sports_knowledge.py` em `_query` e no schema do envelope, `tests/qualify_intelligence_live.py` em `identity` e `native`. **Revisar** `atlas/remote_web.py` e `atlas/intelligence_products.py` para não remover nem vazar metadados.

**Interface proposta** — `compare_identity(left: dict, right: dict) -> str` classifica duas identidades públicas normalizadas. Os tokens privados de revisão não viajam entre processos. Definir a mesma versão de contrato nas duas implementações antes de expor campos novos.

- [x] Criar testes de manifesto ausente, código local diferente no mesmo HEAD, política diferente, mesmo snapshot com fonte alterada e leitura após troca de geração. Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_sports_read_identity`. A versão sem prova deve permanecer inconclusiva.

```python
def test_identical_git_head_does_not_prove_loaded_code(self):
    a = dict(build="A", contract=1, policy="public", scope="career1/187", data="r1")
    self.assertEqual(compare_identity(a, {**a, "build":"B"}), "build_mismatch")
    self.assertEqual(compare_identity(a, {**a, "build":None}), "unverified")
    self.assertEqual(compare_identity(a, {**a, "data":"r2"}), "data_mismatch")
    self.assertEqual(compare_identity(a, a.copy()), "comparable")
```

- [x] Identificar um manifesto comum da distribuição, incluindo módulos esportivos, adaptadores, catálogo e opções semânticas. Usar artefato imutável identificado na inicialização ou validar os módulos locais carregados contra o manifesto de partida. Para importação tardia após edição no disco, invalidar a identificação se não houver prova do código carregado. O Git HEAD é informação auxiliar. Não divulgar caminhos, configurações secretas ou texto de fontes.
- [x] Registrar o identificador no processo que efetivamente atende cada requisição. Preservar os corpos HTTP existentes com metadados em cabeçalhos e resumo local em status. Acrescentar metadados compatíveis no contexto MCP, com teste explícito de schema e de consumidores legados. Conferir o despacho remoto que possui serialização própria.
- [ ] Resolver escopo do corte dentro da leitura, incluindo autoridade, época, workspace, carreira, clube, temporada, snapshot, sequência e data. Compor `data` a partir de hash de origem, revisão MatchStats e revisões das fontes usadas, incluindo save, manuais ou configurações quando aplicável. Não comparar `PRAGMA data_version` entre conexões. Se faltar testemunho confiável da fonte, registrar inconclusão. Identificar o perfil efetivo por dados não sensíveis e verificar acesso **antes** de comparar versões.

```python
def compare_identity(left, right):
    for field in ("scope", "policy", "contract", "build", "data"):
        if any(item.get(field) in (None, "") for item in (left, right)):
            return "unverified"
        if left[field] != right[field]:
            return field + "_mismatch"
    return "comparable"
```

- [ ] Vincular ao contexto da leitura os recibos e caches afetados por versão, fontes e política. Não mudar o formato de recibos legados sem versionar e testar a transição. Repetir a suíte de P2 mais `tests.test_intelligence_live tests.test_atlas_sports_knowledge tests.test_remote_web`. O cenário de processo antigo e arquivos novos precisa falhar de forma fechada.

## P3 · Comparador simétrico e recomposição

**Criar** `tests/sports_parity.py` e `tests/test_sports_parity.py`. **Modificar** `tests/qualify_intelligence_live.py` em `compare_reports` e `tests/test_intelligence_live.py`.

**Interface proposta** — `diff(left: object, right: object, path: str = "$") -> list[str]` compara o domínio normalizado com chaves JSON textuais. `index_unique(rows, key) -> dict` rejeita duplicação antes de montar mapas. Adaptadores de teste recompõem separadamente os produtos HTTP e MCP, sem chamar o projetor de produção como oráculo.

- [x] Provar primeiro as falhas silenciosas atuais com `.venv/Scripts/python.exe -B -m unittest tests.test_sports_parity`. Trocar os lados em todas as mutações.

```python
def test_asymmetric_keys_and_types(self):
    for a, b in [({}, {"m":None}), ({"m":0}, {"m":False}),
                 ({"m":0}, {"m":None}), ({"m":[]}, {"m":{}})]:
        self.assertEqual(diff(a, b), ["$.m"])
        self.assertEqual(diff(b, a), ["$.m"])
    with self.assertRaises(ValueError):
        index_unique([{"id":7}, {"id":7}], lambda r: r["id"])
```

- [ ] Usar esta comparação estrutural após normalizar apenas caminhos autorizados. Campos decimais de mesma semântica exigem tipo contratual explícito antes da comparação. Rejeitar valores não finitos no parser. Preservar ordem de classificação, eventos e texto.

```python
def index_unique(rows, key):
    result = {}
    for row in rows:
        identity = key(row)
        if identity in result:
            raise ValueError("duplicate_key")
        result[identity] = row
    return result

def diff(left, right, path="$"):
    if type(left) is not type(right):
        return [path]
    if isinstance(left, dict):
        paths = []
        for k in sorted(left.keys() | right.keys()):
            child = f"{path}.{k}"
            paths.extend([child] if k not in left or k not in right
                         else diff(left[k], right[k], child))
        return paths
    if isinstance(left, list):
        if len(left) != len(right):
            return [path]
        return [p for i, (a, b) in enumerate(zip(left, right))
                for p in diff(a, b, f"{path}[{i}]")]
    return [] if left == right else [path]
```

- [x] Conferir a identidade em cada página. Validar cursor repetido, página vazia com continuação, limite do envelope duplo, recibos e associação de `fixtureParts` ao pai, mês e atleta. Rejeitar parte faltante, duplicada ou órfã. Reconstituir Markdown por índices contíguos desde zero. Proibir recorte de texto por título e descarte genérico de chaves extras.
- [ ] Comparar entidades por chave composta no universo inteiro. Não converter uma lista em conjunto antes de provar unicidade. Preservar todos os desvios independentes por caminho, lado e tipo. Omitir valores privados do log. Interromper composição na mudança de revisão.
- [x] Rodar novamente `tests.test_sports_parity tests.test_intelligence_live tests.test_atlas_sports_knowledge`. Exigir falha para documento sem uma seção, ordem de ranking invertida e mudança de denominador mesmo com valor arredondado idêntico.

## P4 · Primeira migração, grupo B do inventário

**Criar** `atlas/sporting_report_queries.py` e `tests/test_sports_report_parity.py`. **Modificar** `atlas/server_http.py`, `scripts/atlas_sports_reports.py` e `scripts/atlas_sports_knowledge.py`. **Reutilizar** `atlas/monthly_report_api.py`, `atlas/report_player_statistics.py`, `atlas/semester_report.py`, `atlas/player_attribute_reports.py`, `atlas/save_playstyles_report.py`, `atlas/server_query_matches.py` e `scripts/atlas_sports_readers.py`.

**Interface proposta** — `select_performance(season: dict, start: str | None, end: str | None, *, standalone_month: bool) -> dict` recebe intervalo validado. Mês isolado mantém a comparação anterior. Semestre civil usa o gerador próprio. O adaptador HTTP mantém contratos legados e o MCP continua paginando.

- [x] Em `ReportParityTests.test_month_rates`, consumir o mesmo cenário de `tests/test_monthly_report_api.py` e `tests/test_atlas_sports_knowledge.py` pelos dois adaptadores. Acrescentar uma amostra sintética de tempo desigual. Rodar `.venv/Scripts/python.exe -B -m unittest tests.test_sports_report_parity`. Forçar também um erro de denominador nos dois lados para provar o oráculo independente.

```python
def check_pass_sample(self, rates):
    self.assertEqual(rates["games"], 3)
    self.assertEqual(rates["minutes"], 277)
    self.assertEqual(rates["total"], 34)
    self.assertAlmostEqual(rates["perMinute"], 34 / 277)
    self.assertAlmostEqual(rates["per90"], 3060 / 277)
    self.assertAlmostEqual(rates["perGame"], 34 / 3)
    self.assertEqual(rates["coveragePct"], 75)
```

- [x] Extrair a composição comum. Manter a distinção entre mês isolado e intervalo de um mês. Validar a união inclusiva na entrada. Não normalizar janelas disjuntas como um intervalo maior.

```python
from atlas.monthly_report_api import report_period, validate_report_period

def select_performance(season, start, end, *, standalone_month):
    if start is None and end is None and not standalone_month:
        return season
    if start is None or end is None or (standalone_month and start != end):
        raise ValueError("invalid_period")
    validate_report_period(start, end)
    return report_period(season, start, end, compare_previous_month=standalone_month)
```

- [x] Unificar atributos com as mesmas dependências de PlayStyles e de visibilidade, filtrar finanças antes de JSON, Markdown, contagens, cache ou recibos. Manter indisponível o enriquecimento sem origem temporal válida. Comparar os quatro escopos de atributos e os idiomas suportados. Cobrir poderes diferentes por teste de recusa, sem remover títulos de contrato do texto no comparador.
- [x] Extrair variantes de partida e calendário preservando identificação, pré-jogo sem antecipação, export completo, parcial, substituído e ausência. Conferir calendário filtrado, detalhe, agregados táticos e comparação de partidas M04–M06, M16 e M25 pelos nomes do inventário. Verificar que um jogo sem export não desaparece.
- [x] Executar `tests.test_sports_report_parity tests.test_monthly_report_api tests.test_semester_report_api tests.test_player_attribute_reports tests.test_match_position_provenance tests.test_atlas_sports_knowledge`. Confrontar os oito fundamentos, todas as fontes, taxas, regularidade, GER e fragmentos em páginas de 1 e 50 itens.

## P5 · Fechamento transversal

- [ ] Validar o manifesto atualizado após cada entrega do [plano 02](2026-12-24-atlas-02-produtos.md). Cada variante precisa de um par autorizado, de contraprova e de testes de negação pertinentes. Estados permitidos por caso são `passed`, `failed`, `blocked`, `missing_peer` e `unexecuted`. Manter fora do denominador somente exclusões operacionais com justificativa revisada.
- [ ] Publicar totais por domínio, canal, variante e perfil, com identificadores da implementação e do corte. Zero falhas com pendências mantém a paridade global inconclusiva. Um caso de vazamento reprova a rodada. Diferenciar prova sintética, leitura operacional e tela.
- [x] Atualizar `docs/sports-mcp/response-contract.md` e `docs/atlas-intelligence-matriz-paridade.md` com o que foi comprovado. Preservar a linha de base. Se houver regressão, retirar apenas a nova variante do catálogo ou reverter o adaptador afetado no código da entrega, mantendo o produto antigo e marcando a lacuna. Não restaurar banco nem reescrever dossiês.

## Evidência desta execução

- A revisão independente aprovou o inventário como detector de drift e registro de pendências. A cobertura de despacho real é amostral. O manifesto bloqueia a promoção de casos sem um contrato de prova funcional.
- A revisão independente conferiu o manifesto carregado nas entradas desktop, MCP e qualificação via subprocesso. A vista H33 `snapshot` local tem testemunho de fontes comparável ao MCP em fixture H. Atributos, semestre, outras políticas e o processo ativo permanecem pendentes de homologação.
- A matriz registra os resultados por camada e os bloqueios de homologação. [Matriz de paridade](../../atlas-intelligence-matriz-paridade.md)
