# Dívidas Técnicas — evolução do que já roda

Backlog de melhorias sobre o que **já existe em produção**: performance,
arquitetura, testes, deploy/DX e hardening de segurança. Nada aqui entrega
capacidade nova ao usuário final — para features novas, veja
[`demandas-novas.md`](./demandas-novas.md).

A numeração (1.1, 3.x, 4.x, 10) é preservada do antigo `escopo_futuro.md` porque
outros documentos ainda referenciam esses códigos.

---

## 1. Infraestrutura de Testes

### 1.1 Aceleração do pytest com `ThreadManager`

**Contexto**

A suite de testes atual roda sequencialmente. Quando executada via `railway run` (banco remoto), cada query tem ~100–150ms de latência de rede, resultando em 8–12 minutos para as 244+ asserções. Localmente, com banco na memória, leva menos de 30 segundos.

O gargalo é I/O-bound (espera de resposta do banco) — exatamente o perfil onde `ThreadManager(tipo='io')` traz ganho real: enquanto uma thread aguarda resposta SQL, outras avançam suas próprias queries.

**Abordagem proposta**

1. **Agrupar os módulos de teste por independência de estado:** módulos que não compartilham fixtures com escrita (`test_tipo_conta`, `test_contato`, `test_endereco`, `test_lancamento`, etc.) podem rodar em paralelo sem conflito.

2. **Criar um runner customizado** (`tests/runner_paralelo.py`) que:
   - Descobre os módulos de teste com `pytest.collect`
   - Classifica cada módulo como `paralelo` (sem dependência de estado compartilhado) ou `sequencial` (fixtures que escrevem dados base usados por outros módulos)
   - Usa `ThreadManager(tipo='io', max_cap=8)` para submeter os grupos paralelos
   - Aguarda com `manager.join_all()` e então roda os sequenciais em ordem

3. **Isolamento de sessão por thread:** cada thread instancia seu próprio `TestClient(app)` e `SessionLocal()` — não compartilhar client nem db entre threads.

4. **Snapshot de banco por thread:** o `db_snapshot` atual é `scope="session"` global. Na versão paralela, cada thread registra seu snapshot antes/depois e reporta divergências individuais ao finalizar.

**Ganho esperado**

Com 8 threads paralelas e latência de 100ms por query:
- Sequencial: ~10 min
- Paralelo (grupos independentes): ~2–3 min

**Limitações conhecidas**

- Testes que dependem de `usuario_base`, `clifor_base` e `tipo_lancamento_base` precisam continuar sequenciais entre si (esses fixtures têm dependência em cadeia).
- `test_auth.py` e `test_permissoes.py` modificam estado do usuário admin — devem rodar em grupo isolado, após os demais.
- O `db_snapshot` global precisa ser desativado no modo paralelo e substituído pelo snapshot por thread.

---

## 3. Melhorias Técnicas

### 3.2 Separação de banco de teste
- Criar um banco `railway_test` separado no Railway (ou SQLite em memória para CI local).
- Evitar que a suite de testes polua o banco de produção com dados temporários.

### 3.3 CI/CD automatizado
- GitHub Actions acionado em push para `main`:
  - Roda pytest localmente (banco SQLite em memória)
  - Se passar, aciona `railway up` automaticamente
  - Notifica resultado via email ou Slack

### 3.9 Paginação em `GET /lancamento/`

> Mesma origem do 3.8 — vídeo sobre erros comuns de performance, conferido contra o código.

**Problema:** mesmo com todos os filtros de data/valor/status disponíveis, o endpoint sempre termina em `query.all()` — sem `limit`/`offset`, sem teto. Conforme a tabela de lançamentos cresce, cada carregamento da tela busca a tabela inteira.

**Relação com o plano 5.1:** a proposta de paginação (skip/limit + header `X-Total-Count`, teto de 1000) já está desenhada em [`multi-associacao-jwt-fundacao.md`](./multi-associacao-jwt-fundacao.md) como parte da plataforma multi-associação. Este item é a versão restrita — só `/lancamento/`, sem esperar aquele projeto maior — mas convém adotar o mesmo padrão de contrato para não ter que migrar duas vezes.

**Decisões ainda em aberto (backlog, não fechadas):**
- Tamanho de página default e máximo.
- Se o total vem num header (`X-Total-Count`) ou custa uma segunda query — impacto de custo a avaliar.
- Se o frontend usa paginação numerada ou scroll infinito na tabela de lançamentos.
- Se estende para `usuario`/`cliente_fornecedor` também ou fica só em lançamentos (a listagem que mais cresce).
- Depende do 3.8 estar corrigido primeiro — paginar por cima do N+1 só limita o dano, não resolve a causa.

### 3.10 Skeleton loaders no frontend

> Mesma origem do 3.8/3.9 — vídeo sobre erros comuns de performance.

**Problema:** hoje o frontend só tem um loading global (`services/loadingContext.jsx`) — um spinner/indicador único para qualquer requisição em andamento. Não há skeleton (placeholder de conteúdo) em nenhuma tela; durante o carregamento de listas o usuário vê tela vazia ou spinner central até a resposta completa chegar.

**Decisões ainda em aberto (backlog, não fechadas):**
- Prioridade de tela: lista de lançamentos primeiro (a mais pesada e a que ganha mais com 3.8+3.9), depois usuários/clifor.
- Componente genérico reutilizável (`<Skeleton />` parametrizado por linhas/colunas) vs. um skeleton específico por tela.
- Manter o spinner global só para transição entre rotas, reservando skeleton para dentro do conteúdo já montado (mistura os dois padrões, não substitui um pelo outro).
- Menor prioridade que 3.8/3.9 — é polimento de UX percebida, não corrige uma query real rodando a mais.

### 3.12 N+1 (pior que o 3.8) e falta de paginação em `GET /cliente_fornecedor/`

> Reportado pelo Pedro (2026-07-09): "tela de Clientes/Fornecedores demorando tanto para carregar". Diagnóstico feito na hora — causa raiz já identificada, fix ainda não aplicado (fica para quando este item for puxado).
>
> ✅ **Parcialmente feito (2026-08-18):** o eager-load já estava resolvido — `listar_clifors`
> usa `selectinload(enderecos)` + `selectinload(contatos)` (não é mais 2N+1). Os **índices nas
> FKs** `endereco.id_clifor_fk` e `contato.id_clifor_fk` foram adicionados (ponto 2 abaixo):
> `Index` nos models + migração `CREATE INDEX IF NOT EXISTS` em `main._aplicar_migracoes()` +
> `tabelas_do_banco.txt`. **Resta só a paginação** (ponto 3 — decisões abertas, ver 3.9).

**Causa raiz:** `listar_clifors` ([`routes/cliente_fornecedor.py:29-60`](../../backend/routes/cliente_fornecedor.py)) roda `db.query(ClienteFornecedor)...all()` sem eager load nenhum. `ClienteFornecedorResponse` ([`schemas/cliente_fornecedor.py:90-91`](../../backend/schemas/cliente_fornecedor.py)) inclui `enderecos` e `contatos` — duas relações lazy-loaded (`models/cliente_fornecedor.py:30-31`). Sem `joinedload`/`selectinload`, cada clifor da lista dispara **2 queries extras** (uma para endereços, uma para contatos) na hora de serializar. É o mesmo padrão de bug do 3.8 (já entregue — ver [Entregues](#2026-10-21--reconciliação-do-backlog-entregues)), só que aqui são 2 relações em vez de 1 — até **2N+1 queries** numa única resposta.

**Agravante:** `endereco.id_clifor_fk` e `contato.id_clifor_fk` ([`models/endereco.py:10`](../../backend/models/endereco.py), [`models/contato.py:9`](../../backend/models/contato.py)) não têm `index=True`. Postgres não indexa FK automaticamente — cada uma dessas N queries extras por lazy-load pode estar rodando sequential scan em vez de usar índice, o que piora conforme as tabelas crescem.

**Também sem paginação:** mesmo padrão do [3.9](#39-paginação-em-get-lancamento) — `.all()` sem `limit`/`offset`.

**Sugestão de correção (quando for puxado):**
1. Adicionar `joinedload(ClienteFornecedor.enderecos)` e `joinedload(ClienteFornecedor.contatos)` (ou `selectinload` — com duas coleções 1:N por linha, `selectinload` costuma escalar melhor que `joinedload`, que faz produto cartesiano no SQL; vale medir os dois antes de decidir).
2. Adicionar `index=True` nas duas colunas de FK (migração simples, sem quebra de compatibilidade).
3. Paginação segue o mesmo racional do 3.9 — pode ser resolvido junto, no mesmo padrão de contrato (skip/limit + `X-Total-Count`), para não implementar dois formatos de paginação diferentes no backend.
4. Medir antes/depois com `EXPLAIN ANALYZE` ou contagem de queries emitidas (mesma sugestão de teste do 3.8) para confirmar o ganho.

---

## 2026-10-15 — Consulta no mobile: tabela densa (entregue)

> ✅ Continuação do redesign mobile-first (commit `a81f637`, já no ar). Entregue e
> verificado em 2026-10-15 (Consulta real a 375px, 153/153, build limpo); **não commitado
> ao ar ainda — deploy é sob demanda**. Só visualização: desktop e Admin/Operador intactos.

- **Consulta — lista enxuta** — ao abrir, pesquisa sozinho e some o card de filtros; a
  tabela cai para 5 colunas (sem "Nome / Razão Social", "Natureza" e "Vl. Pagamento"), com
  o alinhamento corrigido para essa nova ordem via classe `.ll-table--consulta` (commit
  `3cf5da8`).
- **Consulta no celular — sem scroll horizontal** — a tabela de 5 colunas passa a caber nos
  ~327px úteis (mesmo idioma de encolhimento do dashboard: `font-size`/`padding` menores +
  cabeçalho que quebra); `scrollWidth == clientWidth` (commit `3cf5da8`). Admin/Operador
  (9 colunas) **seguem rolando** no celular — demanda à parte (ver seção de pendências).
- **Status em bolinha + legenda** — no mobile a coluna Status vira uma bolinha na cor do
  status, cabeçalho "S", e uma legenda cor→nome fica na mesma linha do título "TRANSAÇÕES
  (N)", alinhada à direita (só dos status presentes no resultado). `SituacaoBadge` passa a
  exportar `CLASSE_SITUACAO` (fonte única do mapa) e ganha `title={situacao}` para a bolinha
  não ser "só cor" (commit `3cf5da8`).
- **Datas e Tipo de Conta compactos** — no mobile, Vencimento/Pagamento viram `dd/mm/aa` e
  o Tipo de Conta perde o prefixo `"<id> - "`; ambas as formas (longa/curta) ficam no DOM e
  o `@media` escolhe — reversível ao crescer a tela, sem JS de resize (commit `3cf5da8`).
- **Dashboard — rótulos** — KPIs renomeados ("Receitas/Despesas/Saldo do Período" →
  "Receitas/Despesas/Saldo") em cards, popup e tooltips; removido o título "No período" e
  encurtado o subtítulo (commit `3cf5da8`).
- **Teste** — `ListaLancamentosPage.consulta.test.jsx` cobre o perfil Consulta (busca
  automática, colunas escondidas, variantes curtas de data/tipo, "S" e legenda); como o jsdom
  não aplica `@media`, as asserções olham o **conteúdo** das variantes, não a visibilidade
  (commit `3cf5da8`).

---

## Reunião 2026-09-09 — refinamentos de UI/RBAC (entregues)

> ✅ Evoluções pequenas do que já roda, entregues em 2026-09-09 (não commitadas ao
> ar ainda — deploy é sob demanda). As **features novas** da mesma reunião estão na
> seção [Reunião 2026-09-09](./demandas-novas.md) de `demandas-novas.md`; o gap de
> **escopo de dados do perfil Consulta** ficou aberto e está na seção 10 abaixo.

- **Scroll da lista de clientes** — coluna "Nome" ganha teto de largura com quebra,
  para nomes longos não empurrarem a coluna "Ações" para fora da tela (commit
  `654198f`). Complementa o scroll interno das tabelas do commit `e639982`.
- **Remoção da coluna CPF/CNPJ na tela de lançamentos** — coluna e máscara removidas
  (commit `1074d0a`).
- **Dashboard — listas completas** — "Top Despesas"/"Top Receitas" deixam de cortar em
  5, viram "Despesas"/"Receitas" com scroll interno e cabeçalho fixo (commit `9c87041`).
- **Clifor — botão editar só ícone** — o botão da linha perde o texto "Editar" e fica
  só ícone + tooltip; clique na linha abre a edição (Operador+) ou o resumo (Consulta)
  (commit `654198f`).
- **Clifor — filtro por tipo** — novo select Cliente/Fornecedor/Ambos na linha de
  filtros da lista (commit `654198f`).
- **Restrições de UI do perfil Consulta** — ver [2.4 Perfil de acesso granular](./demandas-novas.md#24-perfil-de-acesso-granular)
  (entregue como UI apenas; escopo de dados segue aberto — seção 10 abaixo).
- **Testes e2e alinhados** — specs de clifor/lançamentos/massa passam a clicar
  "Pesquisar" antes de ler a lista (telas não auto-carregam, ticket 3.13) e o chip
  "Ver lançamentos deste lote" é aberto pelo modal de detalhe (commit `9d72da4`).

---

## 2026-10-21 — reconciliação do backlog (entregues)

> ✅ Itens movidos do backlog ativo nesta data, **conferidos contra o código** (as seções de
> "estado/pendências" dos `contexto_macro*` desatualizam). Registro, não backlog.

- **3.8 N+1 de clifor na listagem de lançamentos** — `joinedload(Lancamento.cliente_fornecedor)`
  agora nos **dois** endpoints que faltavam: `listar_lancamentos` (lista principal) e
  `listar_lancamentos_por_usuario` (`backend/routes/lancamento.py`); `por-clifor` já tinha. O
  último faltava e foi fechado em 2026-10-21 com um teste anti-regressão comparativo que conta
  SELECTs avulsos de clifor (`test_por_usuario_nao_faz_n1_de_clifor` em
  `backend/tests/test_lancamento.py`) — falha antes do fix (1→2), passa depois. Paginação (3.9) e
  o N+1 de `cliente_fornecedor` (3.12) seguem abertos.
- **3.11 Cache de sessão no frontend** + **3.13 Persistência dos resultados de busca na sessão** —
  entregues juntos em `AMSI_Frontend/src/services/cache.js` (um `Map` em memória, zerado no
  `auth.logout`), usado em `ListaLancamentosPage.jsx`, `dashboard.jsx` e `ClientList.jsx`. Vale o
  contrato do 3.13 (sem auto-load; persiste a última busca até nova busca ou logout), que
  substituiu o texto original do 3.11 ("carregar uma vez / botão Recarregar").
- **Escopo de dados do perfil `Consulta` em `GET /lancamento/` (reunião 2026-09-09, item 7)** —
  `listar_lancamentos` força o escopo ao `id_clifor_fk` do usuário Consulta
  (`backend/routes/lancamento.py`). Deixou de devolver a base inteira via API.
- **Escopo de dados do perfil `Consulta` em `endereco`/`contato` (gap que sobrou da Seção 10)** —
  fechado em 2026-10-21 espelhando o item 7. Os 3 GETs de `backend/routes/endereco.py` e
  `backend/routes/contato.py` agora escopam o Consulta ao `id_clifor_fk` vinculado: `GET /`
  filtra à própria linha (lista vazia sem clifor), `GET /{id}` devolve **403** em linha de outro
  clifor e `GET /por-clifor/{id}` devolve **403** para clifor que não o próprio. Admin/Operador
  seguem vendo tudo; POST/PUT/DELETE já exigiam Operador+. Teste anti-regressão
  `backend/tests/test_escopo_consulta.py` (6 casos) — falhava antes do fix (API devolvia 200 em
  dado alheio), passa depois. **Era o último gap de dados do perfil Consulta.**

---

## 2026-12-26 — Otimização medida da aplicação toda (entregue)

Método: `otimizacao-medida` (medir por estágio, ranquear, mexer em um por vez, provar antes/depois e equivalência).
Máquina de dev, banco local PG 17.4 (901 lançamentos, 34 mil linhas em `log_atividade`), 5 repetições, mínimo.

| Mudança | Antes | Depois | Saída |
|---|---|---|---|
| Índices de `log_atividade` (`id_login_fk`, `id_usuario_fk`, `timestamp`) via model + migração de startup; o `COUNT` por sessão de `GET /acessos/` varria a tabela inteira por item | 123,5 ms (banco 118) | ~7 ms (banco 1,8) | 5 respostas de `/acessos/*` idênticas (hash, período fixo) |
| Telas em `React.lazy` + `Suspense` (Layout e App); Login/Home/404 seguem no bundle inicial | JS de entrada 991 kB (282 kB gzip), CSS 386 kB | JS 361 kB (109 kB gzip), CSS 324 kB; Backlog (markdown+highlight, 376 kB) só carrega ao abrir | rotas conferidas ao vivo, 225 testes |
| Logo 700 px PNG (189 kB) → 512 px WebP (25 kB); o maior uso na tela é 250 px | 189 kB | 25 kB | visual igual (Home conferida) |

Guardas: `test_todo_indice_declarado_no_modelo_existe_no_banco` (`tests/test_migracoes.py`) falha se um índice do model faltar no banco;
ele já pegou os índices de `acesso_tela`, que também ganharam migração.

**Medido e deixado como está:** `GET /lancamento/` (90 ms, 969 KB para 901 linhas; 27 ms de banco, o resto é serialização e payload)
só cai com paginação, que muda o contrato e depende das decisões abertas do 3.9. `GET /lancamento/resumo` faz 18 queries
mas custa ~16 ms; `GET /acessos/resumo` ~20 ms. Demais GETs ficaram entre 5 e 12 ms, com piso de ~4 queries por request (auth).

**Não medido:** produção (Railway, PG 18, latência de rede), celular em rede lenta, tempo de renderização no navegador (só tamanho de bundle).

### Segunda passada (2026-12-26): gravações, login, exportação e concorrência

Mesmo método e máquina; gravações medidas em `TestClient` (mínimo de 5) com limpeza em `finally` e contagem de linhas conferida no fim.

| Caminho | Tempo | Queries | Leitura |
|---|---|---|---|
| `POST /auth/token` | 250 ms (bcrypt isolado: 232 ms) | 6 | 93% é o `bcrypt`, caro de propósito. **Não mexer** (segurança). |
| `POST /lancamento/` | 18 ms (banco 4,9) | 14–16 | 6 queries são recarga lazy de clifor/tipo/usuário para montar a resposta; ganho possível < 3 ms. Descartado. |
| `PUT` efetivar / `PATCH` editar / `DELETE` | 16 / 15,6 / 15,8 ms | 16 / 14 / 9 | idem. |
| `POST /lancamento/massa` (20 clifors) | 78 ms (banco 33) | 134 | ~4 ms por item; uso raro. Descartado. |
| `POST /lancamento/exportar` (xlsx, 901 linhas) | ~0,5 s ponta a ponta | n/d | roda em thread de fundo; não bloqueia a tela. |
| `GET /lancamento/?limit=5000`, 1 → 20 clientes simultâneos | p50 115 ms → 1,85 s | n/d | satura em ~10 req/s (CPU, serialização de ~1 MB). **É o gargalo real sob carga.** |
| Leituras leves (`GET /acessos/`), 1 → 20 clientes | p50 31 → 125 ms | n/d | satura em ~130 req/s. |
| Criar + apagar, 1 → 10 clientes | p50 49 → 286 ms | n/d | ~33 req/s; sem erros em nenhum nível. |

**Mudança entregue:** a listagem `GET /lancamento/` não traz mais o binário de `comprovante` (`defer` + uma query leve com os ids que têm comprovante,
`_listar_sem_binario_do_comprovante` em `routes/lancamento.py`). Antes, cada listagem carregava os bytes de todos os comprovantes do banco só para calcular `tem_comprovante`,
e o custo crescia a cada anexo.

| | Antes | Depois |
|---|---|---|
| Dados reais do sandbox (1 comprovante, 86 KB), `GET /lancamento/?limit=5000` | 90,7 ms | 79,2 ms |
| **Simulado** (150 comprovantes de 100 KB, transação desfeita): estágio da query | 97,8 ms | 40,2 ms |

Equivalência: hash das respostas idêntico em 3 consultas (`?limit=5000`, `apenas_com_comprovante`, `apenas_sem_comprovante`); a simulação devolve os mesmos 1.048.020 bytes.
Guarda: `test_listagem_nao_carrega_o_binario_do_comprovante` (o SELECT da lista não pode trazer a coluna, e `tem_comprovante` segue correto).

**O que deu errado no caminho (não repetir):**
- A 1ª versão usava `query_expression()` no modelo. A coluna expira no `commit` e o `refresh` falha com `no columns were included in _only_load_props`, derrubando toda gravação de lançamento
  (81 testes falharam). Não adicionar atributo mapeado só para a listagem; o marcador vai no `__dict__` da linha. Um `defer` sozinho também é pior: o validador lê a coluna linha a linha (N+1; 20 → 680 ms).
- Rodar um subconjunto da suíte (`pytest -k ...`) deixa lixo no banco: o teardown (`DELETE /usuarios/{id}/hard`) reatribui lançamentos ao usuário `id=1`, que **não existe neste sandbox**, e o FK falha.
  Rode a suíte inteira, que apaga os lançamentos antes. O lixo que sobrou foi removido por script que segue os FKs reais, só acima do baseline (901 lançamentos / 54 clifors / 55 usuários).
- `http://localhost:8000` custa +2 s por requisição neste Windows (o cliente tenta IPv6 e o servidor só escuta IPv4); `127.0.0.1` leva ~7 ms. Só afeta o dev local.

**Não medido nesta passada:** quantos comprovantes e de que tamanho existem em produção (o ganho acima depende disso e foi simulado); número de workers do Railway (a saturação medida é de 1 processo);
custo do `bcrypt` em produção; envio da exportação por e-mail (Brevo); rotas `/lancamento/{id}/comprovante` (upload/download).

## 4. Deploy e Operação

### 4.1 Variável `APP_ENV` obrigatória no checklist de deploy
- Garantir que a skill `/deploy` bloqueie se `APP_ENV != production` no Railway.
- Atualmente verificada mas não bloqueante se esquecida.

### 4.2 Bootstrap como comando Railway
- Adicionar `railway run python utils/bootstrap.py` como etapa explícita do fluxo de deploy na skill `/deploy` (Fase 3, pós-healthcheck).
- Tornar idempotente: já é, mas documentar que pode ser rodado a qualquer momento sem risco.

### 4.3 URL canônica do frontend
- Configurar domínio customizado no Vercel (ex: `amsi.com.br`) em vez de `amsi-frontend.vercel.app`.
- Atualizar `FRONTEND_URL` no Railway após configurar o domínio.

---

## 10. Segurança — endurecimento pendente

> A auditoria de **2026-06-11** teve seus itens **críticos e altos corrigidos e
> deployados** (escalonamento de privilégio, segredo JWT em produção, senha em
> plaintext no e-mail). Os itens médios de hardening já resolvidos também saíram:
> CORS restrito à origem e escape de HTML no `/logs/ui` (commit `433d0ff`) e rate
> limiting no login.
>
> O laudo completo — com localização no código, PoC e correção de cada item — está
> em [`../12_auditoria_seguranca.md`](../12_auditoria_seguranca.md), **local
> (gitignored)** por descrever falhas exploráveis de um sistema em produção. Não
> detalhar vetores aqui (arquivo versionado).

**Status (2026-10-21):** sem pendência de escopo de dados. O último gap — escopo de perfil
`Consulta` nos GETs de `endereco.py`/`contato.py` — foi fechado nesta data (ver
[Entregues](#2026-10-21--reconciliação-do-backlog-entregues)). Os demais itens médios de
hardening (ver doc 12, gitignored) seguem no laudo.
