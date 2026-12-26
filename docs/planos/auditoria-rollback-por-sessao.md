# Auditoria por categoria + rollback por sessão + dash + status do mês

> **Status: plano aprovado em 2026-12-25. Fase 1 (status do mês) IMPLEMENTADA local, verificada, sem commit/deploy.
> Fases 2–4 ainda não iniciadas.**
> Origem: demanda de 2026-12-25. Absorve o item 2.5 (Auditoria de lançamentos) de
> [`demandas-novas.md`](./demandas-novas.md).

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
