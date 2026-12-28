# Auditoria por categoria + rollback por sessão + dash + status do mês

> **Status: plano aprovado em 2026-12-25. Fase 1 (status do mês) commitada (87e10c6, b301711), sem deploy.
> Fase 2 (captura) IMPLEMENTADA local em 2026-12-26 (511 testes verdes, rodada no app real), sem commit/deploy.
> Fases 3–4 ainda não iniciadas.**
> Origem: demanda de 2026-12-25. Absorve o item 2.5 (Auditoria de lançamentos) de
> [`demandas-novas.md`](./demandas-novas.md).

## Histórico de Acesso (2026-12-26) — rollback adiado, entra o histórico de acessos

Pedro adiou o rollback (Fase 3) e pediu priorizar o **histórico de acesso** + uma tela para analisá-lo.
Implementado localmente (não commitado): `login.ultima_interacao`, `routes/acessos.py` (Admin), tela
`/acessos` em Parâmetros → "Histórico de Acesso".

Decisões (o porquê, para rastrear regressão):
- **Duração da sessão = max(data_logout, ultima_interacao) − data_login.** Só ~17% das sessões antigas têm
  logout; sem `ultima_interacao` a duração é `NULL` ("—" na tela) e fica fora do "tempo de uso".
  Sessões anteriores a esta feature seguem sem duração: só vale daqui para frente.
- **`ultima_interacao` é gravada no máximo 1×/60 s por sessão** (`_registrar_interacao` em `auth/dependencies.py`)
  para não virar um UPDATE por requisição. Fica **fora da auditoria** (`omitidas` de Login), senão cada
  heartbeat geraria linha em `log_autenticacao`.
- **Só gravações contam como "ação"** (POST/PUT/PATCH/DELETE de `log_atividade`: criar/editar/apagar).
  Leituras (GET) e logins falhos **não** são registrados — decisão de escopo, reavaliar se virar requisito.
- Ranking por usuário, ações mais frequentes, acessos por dia e "nunca acessaram" (todo o histórico,
  usuários não excluídos); lista de sessões filtra por usuário, perfil, período, ação e entidade; o detalhe
  da sessão mostra as ações e os campos alterados (diff das tabelas de auditoria; segredos sem valor).
- Índices novos em `login`: `idx_login_data`, `idx_login_usuario`.
- Ruído conhecido: no banco local o ranking é dominado pelo admin dos testes (pytest).

### Visitas a telas e consulta por tela / por usuário (2026-12-26)

Reverte, de propósito, a exclusão anterior de "abrir tela não é registrado": o Admin precisa saber
"quem acessou (e quem não acessou) a tela X" e "o que o usuário fez da última vez / em todas as vezes / na vez X".
- Tabela `acesso_tela` (uma linha por sessão de login × tela = a PRIMEIRA entrada), gravada pelo **frontend**
  (`POST /acessos/tela`, qualquer perfil, 204, idempotente) a cada troca de rota, 1×/tela/sessão. Registrar pelo
  backend não serve: o Dashboard sozinho dispara várias requisições. Falha do envio é ignorada (telemetria).
- Lista fechada de telas (`TELAS` em `routes/acessos.py`); o POST não entra em `log_atividade` nem no ranking de ações.
- `GET /acessos/telas` (acessaram × não acessaram, por período) e `GET /acessos/usuario/{id}` (sessões da mais recente
  à mais antiga com telas, ações e campos alterados; sem período = histórico inteiro).
- Só vale daqui para frente: antes do deploy todos aparecem como "não acessaram". Aba bloqueada/link direto pode escapar.
- Fora da auditoria de dados (`ISENTOS`): não tem diff nem rollback.

## Decisões já tomadas (Pedro, 2026-12-25)

- Guardar **só campos alterados (diff)**, não snapshot completo.
- Rollback com conflito: **desfaz só o que não conflita** e devolve a lista do que ficou de fora.
- Status do mês: **só informativo** (tag no dashboard), não trava edição.
- Categorias: "ser inteligente" — proposta abaixo, a confirmar.

## Fase 1 — Status do mês (independente, pequena)

Tabela nova (atualizar `tabelas_do_banco.txt` primeiro):

```sql
CREATE TABLE mes_status (
    competencia   DATE PRIMARY KEY,            -- sempre dia 1 do mês
    status        VARCHAR(20) NOT NULL,        -- 'fechado' | 'em_analise'
    atualizado_em TIMESTAMP NOT NULL DEFAULT NOW(),
    id_usuario_fk BIGINT REFERENCES usuario(id_usuario) ON DELETE SET NULL,
    CHECK (status IN ('fechado','em_analise'))
);
```

- Backend: `model → schema → route` (`/mes-status`): GET (todos os perfis, por mês), PUT upsert (só Admin).
- Frontend: cadastro no menu **Parâmetros** (Admin) e tag na linha acima das caixas do dashboard, para o mês selecionado.
- **Premissa:** mês sem registro aparece como **"Em análise"**. Se preferir "sem status" (tag oculta), muda.

## Fase 2 — Captura de atividades em tabelas por categoria

Hoje: `log_atividade` guarda só "POST /lancamento/42" (rota, sem o que mudou). **Fica como está** (sem regressão);
as tabelas abaixo são adicionais.

| Categoria | Tabela | Entidades | Rollback? |
|---|---|---|---|
| Lançamentos | `log_lancamento` | lancamento | sim |
| Cadastros | `log_cadastro` | clifor, endereço, contato | sim |
| Usuários e acessos | `log_usuario` | usuario (cargo, perfil, ativo/excluído…) | sim, exceto senha |
| Parâmetros | `log_parametro` | tipo_conta, parametrização, mes_status | sim |
| Autenticação | `log_autenticacao` | login, logout, troca/reset de senha | **não** (só registro) |

Colunas comuns (mesmo desenho nas cinco):

```
id BIGINT identity PK, id_login_fk (SET NULL), id_usuario_fk (SET NULL), timestamp,
operacao  CHAR(1)  -- I | U | D
entidade, id_entidade,
mudancas  JSONB    -- ver abaixo
revertido_em TIMESTAMP NULL, id_login_reversao_fk BIGINT NULL
INDEX (id_login_fk), (entidade, id_entidade), (timestamp)
```

**Formato de `mudancas` (o mínimo que ainda permite desfazer):**
- `U`: `{"campo": {"antes": x, "depois": y}}` — só campos que mudaram. (Diff puro sem o "antes" não desfaz nada.)
- `I`: `{"depois": {linha completa}}` — desfazer = apagar.
- `D`: `{"antes": {linha completa}}` — desfazer = recriar. (Único caso em que a linha inteira é guardada; sem isso exclusão é irreversível.)

**Como capturar:** eventos do SQLAlchemy (`before_flush`/`after_flush`) na `Session`, não triggers do Postgres e não o
middleware. Motivo: o evento enxerga o diff exato por campo e o projeto escreve só via ORM; trigger precisaria de
`SET LOCAL` por request e o middleware só vê a URL. O `id_login` vem do `get_current_user`, que já decodifica o token:
grava em `db.info["id_login"]` na mesma sessão do request (contextvar não atravessa a threadpool do FastAPI).
Escrita do log na **mesma transação** da mudança (se a mudança falha, o log some junto — sem log fantasma).
Colunas sensíveis (`senha`, hashes, tokens) entram numa lista de ignoradas: nunca vão para o JSON.

### Fase 2 — como ficou e o que mudou em relação ao plano (2026-12-26)

Código: `models/log_auditoria.py`, `utils/auditoria.py` (REGRAS por model, `ativar()`), gancho em `auth/dependencies.py`
(`db.info["id_login"]`/`["id_usuario"]`), `main.py`. Testes: `test_auditoria_captura.py`, `_cobertura.py`, `_http.py`.
Skill de apoio: `auditoria-e-rollback` (`~/.claude/skills`).

Decisões (o porquê, para a Fase 3 não redescobrir):

- **Rollback por ENTRADA de log, tudo-ou-nada** (o plano dizia "por campo"). Entrada com conflito inteira é pulada e listada;
  entre entradas continua valendo "desfazer só o que não conflita". Formato dos dados é o mesmo; só a Fase 3 muda de granularidade.
- **Sem login na sessão grava `id_login_fk` NULL** (não levanta erro): cadastro público, esqueci-senha e scripts também escrevem.
- **Uma sequence compartilhada** (`log_auditoria_id_seq`) dá a ordem total entre as 5 tabelas; `timestamp` usa `clock_timestamp()`.
- **`active_history`** nas colunas auditadas: sem isso o "antes" some quando o objeto está expirado (todo commit expira).
- **Segredo nunca no log**: `senha`, `token_hash` e `comprovante` (bytes) viram `{"alterado": true}` (U) ou ficam fora + `_omitidos` (I/D) — e
  por isso são **irreversíveis** na Fase 3. `login` não guarda IP/dispositivo/navegador (dado pessoal que a tabela já tem).
- **`parametrizacao.clifors` (N:N)** é capturado como lista de ids antes/depois (a tabela de junção não gera evento sozinha).
- **Não capturado, de propósito**: `token_ativo` (ruído) e escrita em massa fora do ORM — o hard delete de usuário (dev-only) e a invalidação
  de `senha_token`. Teste de varredura (`test_auditoria_cobertura.py`) falha se surgir bulk novo ou model novo sem regra.
- Sem backfill: o histórico começa na data da publicação. Retenção: ainda sem purga (ponto em aberto abaixo).

## Fase 3 — Rollback por sessão de login

`POST /auditoria/sessao/{id_login}/rollback` (Admin). Duas etapas: `?simular=true` devolve o plano sem gravar;
sem o parâmetro executa.

1. Seleciona os registros da sessão em todas as tabelas de categoria (menos `log_autenticacao`), `revertido_em IS NULL`.
2. Ordena por `timestamp` **decrescente**.
3. Para cada registro, **por campo**: se o valor atual == `depois` registrado → restaura `antes`; senão → **conflito**
   (outra sessão mexeu depois), campo pulado e listado.
4. `I` só é desfeito se a linha existir e nenhum campo foi alterado depois; `D` só se o id não foi reocupado.
5. Marca `revertido_em`/`id_login_reversao_fk`. O próprio rollback gera log (categoria da entidade) — reversão é auditável.
6. Tudo numa transação; resposta: `{desfeitos: n, conflitos: [...], irreversiveis: [...]}`.

**Irreversível por natureza (avisar na simulação, não tentar):** senha trocada/resetada, e-mails já enviados,
arquivos de comprovante apagados do disco, tokens. Rollback não "des-envia" e-mail.

## Fase 4 — Dash de auditoria (Admin)

Página **Auditoria**: lista de sessões (usuário, entrada, última interação, nº de ações por categoria), clique abre a
linha do tempo da sessão (o que mudou, antes → depois), filtros por usuário/categoria/período, e botão
"Desfazer sessão" que abre a simulação antes de confirmar (`ModalConfirm`). Cores só com `var(--nome)`.
"Quase tudo" fica fechado nesse escopo; outros painéis entram depois, sob demanda.

## Testes (obrigatórios antes de fechar cada fase)

- Fase 1: CRUD do status, 403 para não-Admin, default do mês sem registro.
- Fase 2: I/U/D geram o diff certo; campo sensível nunca aparece; falha na transação não deixa log; GET não loga.
- Fase 3: reverte U/I/D; conflito por campo é pulado e listado; simulação não grava; rollback duplo é idempotente;
  ordem inversa respeita dependências (lançamento criado depois do clifor).
- Execução real no sandbox local antes de qualquer deploy. **Deploy só quando o Pedro pedir.**

## Pontos em aberto

- Retenção: apagar/arquivar logs com mais de N meses? (sem decisão; começa sem expurgo)
- Backfill: sessões antigas não têm diff e **não poderão ser desfeitas**; só valem daqui para frente.
- Migração em produção: tabelas novas via `create_all` no startup (padrão do projeto) + `tabelas_do_banco.txt`.

## Ordem sugerida

Fase 1 (entrega rápida, independente) → 2 → 3 → 4. A 3 e a 4 dependem da 2.
