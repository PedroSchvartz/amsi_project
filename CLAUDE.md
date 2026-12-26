# AMSI Project — orientação para o Claude

Sistema de **gestão financeira** para a Associação de Moradores de Santa Isabel.
TCC do Pedro com **aplicação real** — não é exercício acadêmico. MVP finalizado:
backend e frontend em produção.

## Stack

- **Backend**: FastAPI (Python) + PostgreSQL 17.4 — `backend/`
- **Frontend**: React + Vite (JSX) — `AMSI_Frontend/src/`, deploy na Vercel
- **Auth**: JWT próprio (HS256) + bcrypt

## Leia ANTES de codar (fontes da verdade)

Estes arquivos mandam mais que este resumo:

- `backend/comentarios/tabelas_do_banco.txt` — **SQL fonte da verdade** do banco.
  Confira nomes de coluna aqui antes de escrever qualquer model ou query.
- `backend/contexto_macro.txt` — estrutura e padrões de desenvolvimento do backend.
- `AMSI_Frontend/contexto_macro_front.txt` — estrutura, temas e contrato com a API.
- `openapi_ai.yaml` (raiz) — contrato da API.
- `docs/planos/demandas-novas.md` — backlog de features novas (ainda não existem no site).
- `docs/planos/dividas-tecnicas.md` — evolução do que já roda (perf, testes, deploy, hardening).

> ⚠️ Seções de **"estado atual" / "pendências"** dentro dos `contexto_macro*` desatualizam
> rápido e às vezes **se contradizem** (ID do admin, existência da trigger de inadimplência,
> contagem de testes). Não trate esses números/estados como verdade — leia o **código** e o
> **`tabelas_do_banco.txt`** para o estado real.

## Convenções inegociáveis

### Backend

- **Sempre `model → schema → route`** — nunca pular etapas. Registrar a route nova no `main.py`.
- Mudou o banco? Atualize `tabelas_do_banco.txt` **antes** → depois model → schema → route.
- **ENUMs sem acento**: `Debito`/`Credito` (natureza); `C`/`F`/`A` (tipo_clifor).
  Models usam `values_callable`.
- Identificador do usuário é o **EMAIL** (campo `login` foi removido).
- `LancamentoCreate` **não** aceita estorno — setar via `PATCH /lancamento/{id}/editar`
  (só Admin) depois de criar. O `PUT` é a transição de efetivação (Aberto → Em análise),
  exige `data_pagamento` e 409 em quem já foi efetivado — não serve para editar estorno.
- Reaproveite os helpers de `utils/frequentes.py` (boolput, configure_logging, etc.).
- Códigos de erro: 404 não-encontrado · 400 dado inválido · 401 não-autenticado ·
  403 sem permissão · 409 conflito · 500 deixe o FastAPI tratar. Nunca 200 com erro no body.
  Nunca retornar o campo `senha`.

### Frontend

- **Nunca cor hardcoded — sempre `var(--nome)`** (dois temas: verde padrão + corporativo).
- Componentes/Pages em PascalCase (Pages com sufixo `Page`); services camelCase agrupados
  em `services/api.js`; variáveis de domínio em português.
- Notificações: `ToastStack` + `useToast`. Confirmações: `ModalConfirm`.
- **Controles de formulário não se estilizam na mão.** `input`/`select`/`textarea` já vêm
  estilizados pela base global em `src/index.css` (via `var()`); a tela só define largura e
  layout. Não copie `style={{ border, background… }}` de outra tela nem crie CSS global de
  `input` em arquivo de página (hoje `clientRegister.css` tem um, com cor fixa — dívida).
- **Tela com formulário só está "pronta" após comparar no navegador com uma tela vizinha**
  (ex.: Parametrizar Lançamentos): rótulos, campos e botões têm que parecer da mesma família.

## Como escrever código aqui

YAGNI: o mínimo que funciona. Prefira editar/remover a adicionar; não crie abstração
"para o futuro". Mas validação, segurança e tratamento de erro **nunca** entram no corte.

## Não commitar

- `config.env` — contém segredos. Use `config.env.example` como referência.
