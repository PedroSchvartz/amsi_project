# ponto de entrada, registra as rotas
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import logging

from database import engine, Base
from models import usuario, tipo_conta, cliente_fornecedor, endereco, contato, login, lancamento, token_ativo, log_atividade, senha_token, parametrizacao, mes_status, log_auditoria, acesso_tela
from routes import usuario as usuario_router
from routes import login as login_router
from routes import tipo_conta as tipo_lancamento_router
from routes import cliente_fornecedor as clifor_router
from routes import endereco as endereco_router
from routes import contato as contato_router
from routes import lancamento as lancamento_router
from routes import demo as demo_router
from routes import log_atividade as log_atividade_router
from routes import parametrizacao as parametrizacao_router
from routes import mes_status as mes_status_router
from routes import acessos as acessos_router
from auth.router import router as auth_router

from fastapi.middleware.cors import CORSMiddleware
from utils.request_logger import RequestLoggerMiddleware, router as logs_router
from utils.config import APP_ENV, FRONTEND_URL
from utils.activity_log_middleware import ActivityLogMiddleware
from utils.rate_limit import limiter
from slowapi.errors import RateLimitExceeded
from slowapi import _rate_limit_exceeded_handler

from utils.auditoria import ativar as ativar_auditoria

ativar_auditoria()  # liga so os listeners; nao toca o banco
Base.metadata.create_all(bind=engine)


def _aplicar_migracoes():
    """Aplica migrações incrementais que o create_all não consegue (ALTER TABLE)."""
    from sqlalchemy import text, inspect as sa_inspect
    insp = sa_inspect(engine)

    # Extensão: pg_trgm (necessária para func.similarity usada em sugestão de clifor)
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.commit()

    # Migration: natureza_enum ganha 'Resultado' (tipos de conta neutros — viram lançamentos
    # mas ficam fora do dashboard, que fixa Credito/Debito no /resumo). ADD VALUE IF NOT EXISTS
    # é idempotente e puramente aditivo (perda-zero); PG 12+ aceita em transação, e o valor só
    # é usável após o commit — o que basta, nada o consome no startup.
    with engine.connect() as conn:
        conn.execute(text("ALTER TYPE natureza_enum ADD VALUE IF NOT EXISTS 'Resultado'"))
        conn.commit()

    # Migration: id_login_fk em token_ativo
    if "token_ativo" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("token_ativo")]
        if "id_login_fk" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE token_ativo "
                    "ADD COLUMN id_login_fk BIGINT REFERENCES login(id_login) ON DELETE SET NULL"
                ))
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_token_ativo_login ON token_ativo(id_login_fk)"
                ))
                conn.commit()

    # Migration: login.ultima_interacao + indices do historico de acesso (idempotente, aditiva).
    if "login" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("login")]
        if "ultima_interacao" not in cols:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE login ADD COLUMN ultima_interacao TIMESTAMP DEFAULT NULL"))
                conn.commit()
        with engine.connect() as conn:
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_login_data ON login(data_login)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_login_usuario ON login(id_usuario_fk, data_login)"))
            conn.commit()

    # Migration: indices de log_atividade previstos no DDL mas ausentes onde a tabela nasceu por create_all
    # antigo (o COUNT por sessao de /acessos/ virava varredura completa). Idempotente e aditiva.
    if "log_atividade" in insp.get_table_names():
        with engine.connect() as conn:
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_log_atividade_login ON log_atividade(id_login_fk)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_log_atividade_usuario ON log_atividade(id_usuario_fk)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_log_atividade_ts ON log_atividade(timestamp)"))
            conn.commit()

    # Migration: indices de acesso_tela (a tabela pode ter nascido do create_all antes de o model declara-los).
    if "acesso_tela" in insp.get_table_names():
        with engine.connect() as conn:
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_acesso_tela_tela ON acesso_tela(tela, entrada)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS idx_acesso_tela_usuario ON acesso_tela(id_usuario_fk, entrada)"))
            conn.commit()

    # Migration: colunas 'nome_usual' e 'lote' em clientefornecedor (texto opcional).
    # Igual ao caso 'lote' de lancamento: o model as declara, mas o create_all não
    # altera tabela que já existe — sem este ALTER o SELECT do modelo quebra em
    # produção com UndefinedColumn. As duas entram juntas, então o guard numa basta.
    if "clientefornecedor" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("clientefornecedor")]
        if "nome_usual" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE clientefornecedor "
                    "ADD COLUMN nome_usual VARCHAR(255), "
                    "ADD COLUMN lote VARCHAR(255)"
                ))
                conn.commit()

        # Migration: coluna 'bloqueado' (flag de bloqueio manual do cadastro).
        # Mesmo motivo das anteriores: o model a declara, mas create_all não altera
        # tabela existente → sem este ALTER o SELECT quebra em produção. NOT NULL
        # DEFAULT FALSE preenche as linhas antigas; o índice casa a convenção de
        # ativo/inadimplente (IF NOT EXISTS torna idempotente).
        if "bloqueado" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE clientefornecedor "
                    "ADD COLUMN bloqueado BOOLEAN NOT NULL DEFAULT FALSE"
                ))
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_clifor_bloqueado "
                    "ON clientefornecedor(bloqueado)"
                ))
                conn.commit()

        # Migration: coluna 'observacao' (anotacao interna livre do clifor).
        # Mesmo motivo das anteriores: o model a declara, mas create_all nao altera
        # tabela existente → sem este ALTER o SELECT quebra em producao com
        # UndefinedColumn. TEXT nullable sem default (mesmo padrao de tipo_conta).
        if "observacao" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE clientefornecedor ADD COLUMN observacao TEXT"
                ))
                conn.commit()

    # Migration: índices nas FKs de endereco/contato (id_clifor_fk).
    # Postgres não indexa FK automaticamente; a listagem de clifor faz selectinload
    # dessas duas coleções (WHERE id_clifor_fk IN (...)), então sem índice é seq scan.
    # create_all não adiciona índice em tabela que já existe → precisa deste CREATE.
    # IF NOT EXISTS torna idempotente e casa com o nome declarado nos models.
    with engine.connect() as conn:
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_endereco_clifor ON endereco(id_clifor_fk)"
        ))
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_contato_clifor ON contato(id_clifor_fk)"
        ))
        conn.commit()

    # Migration: coluna 'lote' em lancamento (lançamento em massa).
    # Antes vivia só no bootstrap.py (rodado à mão); precisa rodar no startup de
    # TODO deploy, senão o SELECT do modelo Lancamento (que inclui 'lote') quebra
    # em produção com UndefinedColumn.
    if "lancamento" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("lancamento")]
        if "lote" not in cols:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE lancamento ADD COLUMN lote BIGINT"))
                conn.commit()

    # Migration: id_usuario_fk_fechamento → id_usuario_fk_aprovacao.
    # "Fechamento" era herança do fluxo antigo e mentia: a coluna sempre guardou quem
    # aprovou. Nome que mente em coluna de auditoria custa mais caro que a renomeação.
    #
    # Roda ANTES das migrações abaixo de propósito: a do fluxo de aprovação lê esta
    # coluna no backfill, então o nome novo precisa já estar valendo quando ela chegar.
    #
    # RENAME COLUMN preserva a FK, mas não o nome dela — daí o segundo ALTER. Os dois
    # são guardados pela presença da coluna velha, então reentrar é no-op.
    if "lancamento" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("lancamento")]
        if "id_usuario_fk_fechamento" in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE lancamento "
                    "RENAME COLUMN id_usuario_fk_fechamento TO id_usuario_fk_aprovacao"
                ))
                conn.execute(text(
                    "ALTER TABLE lancamento "
                    "RENAME CONSTRAINT lancamento_id_usuario_fk_fechamento_fkey "
                    "TO lancamento_id_usuario_fk_aprovacao_fkey"
                ))
                conn.commit()

    # Migration: fluxo de aprovação (Aberto → Em análise → Pago).
    # data_efetivacao/id_usuario_fk_efetivacao = quem efetivou (Operador ou Admin);
    # data_aprovacao/id_usuario_fk_aprovacao = quando e quem aprovou (Admin).
    #
    # Backfill: todo lançamento que já tinha data_pagamento estava "Pago" no fluxo
    # antigo, e precisa continuar Pago — sem isso ele voltaria a aparecer como
    # Aberto e sumiria dos totais de dinheiro realizado.
    if "lancamento" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("lancamento")]
        if "data_efetivacao" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE lancamento "
                    "ADD COLUMN data_efetivacao TIMESTAMP, "
                    "ADD COLUMN data_aprovacao TIMESTAMP, "
                    "ADD COLUMN id_usuario_fk_efetivacao BIGINT "
                    "REFERENCES usuario(id_usuario)"
                ))
                conn.execute(text(
                    "UPDATE lancamento "
                    "SET data_efetivacao = data_pagamento, "
                    "    data_aprovacao = data_pagamento, "
                    "    id_usuario_fk_efetivacao = id_usuario_fk_aprovacao "
                    "WHERE data_pagamento IS NOT NULL"
                ))
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_lancamento_em_analise "
                    "ON lancamento(data_efetivacao, data_aprovacao)"
                ))
                conn.commit()

    # Migration: carimbo da última edição (PATCH /lancamento/{id}/editar).
    # Sem backfill de propósito: não há como saber quem editou no passado, e chutar o
    # autor do lançamento inventaria uma prova de auditoria. Fica NULL, e a linha do
    # tempo simplesmente não mostra o evento nos lançamentos antigos.
    if "lancamento" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("lancamento")]
        if "data_edicao" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE lancamento "
                    "ADD COLUMN data_edicao TIMESTAMP, "
                    "ADD COLUMN id_usuario_fk_edicao BIGINT "
                    "REFERENCES usuario(id_usuario)"
                ))
                conn.commit()

    # Migration: abono (POST /lancamento/{id}/abonar). Sem backfill: nenhum lançamento
    # existente é abonado.
    if "lancamento" in insp.get_table_names():
        cols = [c["name"] for c in insp.get_columns("lancamento")]
        if "data_abono" not in cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE lancamento "
                    "ADD COLUMN data_abono TIMESTAMP, "
                    "ADD COLUMN id_usuario_fk_abono BIGINT "
                    "REFERENCES usuario(id_usuario)"
                ))
                conn.commit()

    # Migration: normaliza data_lancamento para UTC.
    # O default era now() — hora LOCAL do Postgres, que roda em America/Sao_Paulo —
    # enquanto data_efetivacao/aprovacao/edicao sempre vieram de datetime.utcnow().
    # Os dois relógios conviviam sem se falar; a linha do tempo da tela ordena os
    # quatro juntos e escancarou a diferença de 3h.
    #
    # O guard é o PRÓPRIO default, não a existência de uma coluna: este UPDATE não é
    # idempotente (rodar duas vezes deslocaria +6h), e trocar o default é justamente
    # o que marca a base como já normalizada.
    #
    # AT TIME ZONE em vez de "+ 3 hours": deixa o tz database resolver, então linhas
    # anteriores a 2019 (quando o Brasil ainda tinha horário de verão) convertem certo.
    if "lancamento" in insp.get_table_names():
        with engine.connect() as conn:
            default_atual = conn.execute(text(
                "SELECT column_default FROM information_schema.columns "
                "WHERE table_name = 'lancamento' AND column_name = 'data_lancamento'"
            )).scalar()
            if default_atual and "utc" not in default_atual.lower():
                conn.execute(text(
                    "UPDATE lancamento SET data_lancamento = "
                    "data_lancamento AT TIME ZONE 'America/Sao_Paulo' AT TIME ZONE 'UTC'"
                ))
                conn.execute(text(
                    "ALTER TABLE lancamento ALTER COLUMN data_lancamento "
                    "SET DEFAULT timezone('utc', now())"
                ))
                conn.commit()

    # Migration (item 16): inverte o vínculo clifor↔usuário para 1‑n.
    # Antes o FK morava no clifor (clientefornecedor.id_usuario_fk) e a rota travava
    # cada clifor a UM usuário. Agora a FK vive no usuário (usuario.id_clifor_fk), então
    # um clifor pode ter vários usuários. A coluna nova é criada + backfillada a partir
    # da antiga ANTES de dropá-la, para não perder os vínculos reais em produção.
    #
    # Backfill determinístico: se (por dados legados) um mesmo usuário aparecer em vários
    # clifors, o menor id_clifor vence — evita depender da ordem das linhas.
    # Guardas pela presença/ausência de coluna: reentrar é no‑op.
    if "usuario" in insp.get_table_names():
        cols_usuario = [c["name"] for c in insp.get_columns("usuario")]
        if "id_clifor_fk" not in cols_usuario:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE usuario ADD COLUMN id_clifor_fk BIGINT "
                    "REFERENCES clientefornecedor(id_clifor)"
                ))
                # Só faz backfill se a coluna antiga ainda existir (base já migrada não tem).
                clifor_cols = [c["name"] for c in insp.get_columns("clientefornecedor")]
                if "id_usuario_fk" in clifor_cols:
                    conn.execute(text(
                        "UPDATE usuario u SET id_clifor_fk = sub.id_clifor "
                        "FROM (SELECT id_usuario_fk, MIN(id_clifor) AS id_clifor "
                        "        FROM clientefornecedor "
                        "       WHERE id_usuario_fk IS NOT NULL "
                        "       GROUP BY id_usuario_fk) sub "
                        "WHERE sub.id_usuario_fk = u.id_usuario"
                    ))
                conn.execute(text(
                    "CREATE INDEX IF NOT EXISTS idx_usuario_clifor ON usuario(id_clifor_fk)"
                ))
                conn.commit()

    # Depois do backfill, derruba a coluna antiga (a FK cai junto).
    if "clientefornecedor" in insp.get_table_names():
        clifor_cols = [c["name"] for c in insp.get_columns("clientefornecedor")]
        if "id_usuario_fk" in clifor_cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE clientefornecedor DROP COLUMN id_usuario_fk"
                ))
                conn.commit()

    # Migration (item 14): booleano 'associado' no clifor (tela + tabela).
    if "clientefornecedor" in insp.get_table_names():
        clifor_cols = [c["name"] for c in insp.get_columns("clientefornecedor")]
        if "associado" not in clifor_cols:
            with engine.connect() as conn:
                conn.execute(text(
                    "ALTER TABLE clientefornecedor "
                    "ADD COLUMN associado BOOLEAN NOT NULL DEFAULT false"
                ))
                conn.commit()

    # Migration (item 15): cargo vira nullable e os ex-'Associado' viram NULL.
    # O conceito "associado" migrou para o bool do item 14; o cargo 'Associado' saiu das
    # telas. O valor SEGUE no tipo cargo_enum (purgar enum é pesado e fora de escopo), só
    # deixa de ser usado. O guard é a PRÓPRIA nullability: rodar só enquanto cargo é NOT
    # NULL torna a reentrada no‑op e evita zerar Associados que a suíte crie em runtime
    # (pós‑startup) — a UI nunca mais cria 'Associado'.
    if "usuario" in insp.get_table_names():
        cargo_col = next((c for c in insp.get_columns("usuario") if c["name"] == "cargo"), None)
        if cargo_col is not None and cargo_col["nullable"] is False:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE usuario ALTER COLUMN cargo DROP NOT NULL"))
                conn.execute(text("UPDATE usuario SET cargo = NULL WHERE cargo = 'Associado'"))
                conn.commit()

    # Migration (item 4): coluna 'login' no usuario — identificador alternativo (CPF).
    # O model a declara, mas create_all não altera tabela existente → sem este ALTER o
    # SELECT do modelo quebra em produção com UndefinedColumn. Índice ÚNICO (NULLs são
    # distintos no Postgres, então a equipe sem login convive). Guard pela ausência da
    # coluna: reentrar é no-op.
    if "usuario" in insp.get_table_names():
        cols_usuario = [c["name"] for c in insp.get_columns("usuario")]
        if "login" not in cols_usuario:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE usuario ADD COLUMN login VARCHAR(255)"))
                conn.execute(text(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_usuario_login ON usuario(login)"
                ))
                conn.commit()

    # Migration (tela de cadastro de e-mail): Email deixa de ser NOT NULL. NULL representa
    # o usuario CPF-only que ainda nao cadastrou e-mail — ele o define depois via
    # POST /auth/cadastrar-email. Guard pela PROPRIA nullability: rodar so enquanto Email
    # e NOT NULL torna a reentrada no-op.
    if "usuario" in insp.get_table_names():
        email_col = next((c for c in insp.get_columns("usuario") if c["name"] == "email"), None)
        if email_col is not None and email_col["nullable"] is False:
            with engine.connect() as conn:
                conn.execute(text("ALTER TABLE usuario ALTER COLUMN email DROP NOT NULL"))
                conn.commit()

    # Migration (reestruturacao login-only): a UNICA credencial que autentica passa a ser
    # usuario.login. Quem tinha login NULL entrava pelo e-mail (coluna email) e login-only
    # trancaria essas contas → backfill login = email para elas. E email/cpf/rg viram UNICOS.
    #
    # Guard run-once: backfill + indice unico de e-mail rodam so enquanto idx_usuario_email
    # ainda NAO e unico (o proprio marco do rollout). Indices unicos sao GUARDADOS por
    # duplicidade: havendo duplicata (dado sujo em prod), NAO cria o indice, loga WARNING e
    # segue — a API ja barra novos duplicados via 409, o Pedro limpa e um restart finaliza.
    if "usuario" in insp.get_table_names():
        with engine.connect() as conn:
            email_idx_unique = conn.execute(text(
                "SELECT i.indisunique FROM pg_class c "
                "JOIN pg_index i ON i.indexrelid = c.oid "
                "WHERE c.relname = 'idx_usuario_email'"
            )).scalar()

            if email_idx_unique is not True:
                # Os indices unicos de usuario sao PARCIAIS (WHERE exclusao IS NULL): so
                # usuarios ATIVOS sao unicos. O soft-delete mantem email/login na linha, entao
                # um indice incondicional daria colisao (500) ao re-cadastrar um e-mail/login
                # de conta excluida — o parcial libera reuso. Casa com o 409 da API (ativos).
                #
                # Backfill so onde login NULL, email presente e SEM colisao entre ATIVOS:
                #  - o e-mail ainda nao e login de nenhum usuario ativo
                #  - o e-mail nao e compartilhado por dois usuarios ativos sem login
                conn.execute(text(
                    "UPDATE usuario u SET login = u.email "
                    "WHERE u.login IS NULL AND u.email IS NOT NULL AND u.exclusao IS NULL "
                    "  AND NOT EXISTS (SELECT 1 FROM usuario o "
                    "                    WHERE o.login = u.email AND o.exclusao IS NULL) "
                    "  AND (SELECT COUNT(*) FROM usuario o2 "
                    "         WHERE o2.email = u.email AND o2.login IS NULL "
                    "           AND o2.exclusao IS NULL) = 1"
                ))
                sobra = conn.execute(text(
                    "SELECT COUNT(*) FROM usuario "
                    "WHERE login IS NULL AND email IS NOT NULL AND exclusao IS NULL"
                )).scalar()
                if sobra:
                    logging.warning(
                        "[migracao login-only] %s usuario(s) ativo(s) com e-mail ficaram SEM "
                        "login (e-mail compartilhado) e nao logam ate receberem login distinto.",
                        sobra,
                    )

                # idx_usuario_login ja existe UNICO incondicional (migracao item 4). Converte
                # para parcial pela mesma razao do e-mail. Duplicatas entre ativos bloqueiam.
                dup_login = conn.execute(text(
                    "SELECT COUNT(*) FROM (SELECT login FROM usuario "
                    "WHERE login IS NOT NULL AND exclusao IS NULL "
                    "GROUP BY login HAVING COUNT(*) > 1) d"
                )).scalar()
                if dup_login:
                    logging.warning(
                        "[migracao login-only] %s login(s) duplicado(s) entre usuarios ativos — "
                        "idx_usuario_login NAO virou parcial. Limpe e reinicie.",
                        dup_login,
                    )
                else:
                    conn.execute(text("DROP INDEX IF EXISTS idx_usuario_login"))
                    conn.execute(text(
                        "CREATE UNIQUE INDEX idx_usuario_login ON usuario(login) "
                        "WHERE exclusao IS NULL"
                    ))

                dup_email = conn.execute(text(
                    "SELECT COUNT(*) FROM (SELECT email FROM usuario "
                    "WHERE email IS NOT NULL AND exclusao IS NULL "
                    "GROUP BY email HAVING COUNT(*) > 1) d"
                )).scalar()
                if dup_email:
                    logging.warning(
                        "[migracao login-only] %s e-mail(s) duplicado(s) entre usuarios ativos — "
                        "idx_usuario_email NAO virou unico. Limpe as duplicatas e reinicie.",
                        dup_email,
                    )
                else:
                    conn.execute(text("DROP INDEX IF EXISTS idx_usuario_email"))
                    conn.execute(text(
                        "CREATE UNIQUE INDEX idx_usuario_email ON usuario(email) "
                        "WHERE exclusao IS NULL"
                    ))
                conn.commit()

    # Migration (login-only): CPF/CNPJ unico + RG unico PARCIAL (so RG preenchido — '' e NULL
    # ficam livres, pois RG e frequentemente vazio). Mesma guarda por duplicidade.
    if "clientefornecedor" in insp.get_table_names():
        with engine.connect() as conn:
            cpf_idx_unique = conn.execute(text(
                "SELECT i.indisunique FROM pg_class c "
                "JOIN pg_index i ON i.indexrelid = c.oid "
                "WHERE c.relname = 'idx_clifor_cpf_cnpj'"
            )).scalar()
            if cpf_idx_unique is not True:
                dup_cpf = conn.execute(text(
                    "SELECT COUNT(*) FROM (SELECT cpf_cnpj FROM clientefornecedor "
                    "GROUP BY cpf_cnpj HAVING COUNT(*) > 1) d"
                )).scalar()
                if dup_cpf:
                    logging.warning(
                        "[migracao login-only] %s CPF/CNPJ duplicado(s) em clientefornecedor — "
                        "idx_clifor_cpf_cnpj NAO virou unico. Limpe e reinicie.",
                        dup_cpf,
                    )
                else:
                    conn.execute(text("DROP INDEX IF EXISTS idx_clifor_cpf_cnpj"))
                    conn.execute(text(
                        "CREATE UNIQUE INDEX idx_clifor_cpf_cnpj ON clientefornecedor(cpf_cnpj)"
                    ))
                conn.commit()

            rg_idx_existe = conn.execute(text(
                "SELECT 1 FROM pg_class WHERE relname = 'idx_clifor_rg'"
            )).scalar()
            if not rg_idx_existe:
                dup_rg = conn.execute(text(
                    "SELECT COUNT(*) FROM (SELECT rg_inscricaoestadual FROM clientefornecedor "
                    "WHERE rg_inscricaoestadual IS NOT NULL AND rg_inscricaoestadual <> '' "
                    "GROUP BY rg_inscricaoestadual HAVING COUNT(*) > 1) d"
                )).scalar()
                if dup_rg:
                    logging.warning(
                        "[migracao login-only] %s RG duplicado(s) em clientefornecedor — "
                        "idx_clifor_rg NAO foi criado. Limpe e reinicie.",
                        dup_rg,
                    )
                else:
                    conn.execute(text(
                        "CREATE UNIQUE INDEX idx_clifor_rg ON clientefornecedor(rg_inscricaoestadual) "
                        "WHERE rg_inscricaoestadual IS NOT NULL AND rg_inscricaoestadual <> ''"
                    ))
                conn.commit()


_aplicar_migracoes()

from fastapi.security import HTTPBearer
from fastapi.openapi.utils import get_openapi

app = FastAPI(
    title="AMSI Project",
    description="Sistema de gestão e registro de contas da associação de moradores",
    version="0.1.0"
)

http_bearer = HTTPBearer(auto_error=False)

# Rate limiting (slowapi) — limiter ativo só em produção; ver utils/rate_limit.py
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS — origens explícitas (corrige o allow_origins=["*"] da auditoria #5; o par
# "*" + allow_credentials=True é inválido pela spec e abre a API a qualquer site).
# Produção: só o domínio do frontend (Vercel). Fora de produção: libera também o
# dev server do Vite, para o fluxo local e a suíte E2E.
_origens_cors = [FRONTEND_URL.rstrip("/")]
if APP_ENV != "production":
    _origens_cors += ["http://localhost:5173", "http://127.0.0.1:5173"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origens_cors,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Session-Expires", "X-Total-Count"],
)
app.add_middleware(ActivityLogMiddleware)
app.add_middleware(RequestLoggerMiddleware)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Garante que exceções não tratadas retornem JSON com headers CORS."""
    logging.exception(f"Exceção não tratada em {request.method} {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor. Contate o administrador."},
    )

app.include_router(auth_router)
app.include_router(usuario_router.router)
app.include_router(login_router.router)
app.include_router(tipo_lancamento_router.router)
app.include_router(clifor_router.router)
app.include_router(endereco_router.router)
app.include_router(contato_router.router)
app.include_router(lancamento_router.router)
app.include_router(demo_router.router)
app.include_router(log_atividade_router.router)
app.include_router(parametrizacao_router.router)
app.include_router(mes_status_router.router)
app.include_router(acessos_router.router)
if APP_ENV != "production":
    app.include_router(logs_router)


@app.get("/")
def root():
    # "ambiente" é usado pelo health-check de deploy e pelo gate da suíte E2E
    # do frontend (que se recusa a rodar contra APP_ENV=production).
    return {"status": "online", "ambiente": APP_ENV}


def gerar_doc_ia(app, output_file="openapi_ai.yaml"):
    import yaml

    schema = app.openapi()
    components = schema.get("components", {}).get("schemas", {})
    resultado = []

    def resolve_ref(ref):
        nome = ref.split("/")[-1]
        return components.get(nome, {})

    def extrair_campos(schema_obj):
        if not schema_obj:
            return None
        if "$ref" in schema_obj:
            schema_obj = resolve_ref(schema_obj["$ref"])
        # array — extrai campos do item
        if schema_obj.get("type") == "array":
            items = schema_obj.get("items", {})
            if "$ref" in items:
                items = resolve_ref(items["$ref"])
            schema_obj = items
        campos = {}
        for nome, info in schema_obj.get("properties", {}).items():
            tipo = info.get("type", "desconhecido")
            if "$ref" in info:
                tipo = info["$ref"].split("/")[-1]
            campos[nome] = {
                "tipo": tipo,
                "obrigatorio": nome in schema_obj.get("required", [])
            }
            if "enum" in info:
                campos[nome]["enum"] = info["enum"]
            if "default" in info:
                campos[nome]["default"] = info["default"]
        return campos if campos else None

    for path, methods in schema.get("paths", {}).items():
        for method, data in methods.items():
            endpoint = {
                "endpoint": f"{method.upper()} {path}",
                "descricao": data.get("summary") or data.get("description") or "",
                "parametros": [],
                "request_body": None,
                "response_200": None,
                "respostas": list(data.get("responses", {}).keys())
            }

            for param in data.get("parameters", []):
                endpoint["parametros"].append({
                    "nome": param.get("name"),
                    "local": param.get("in"),
                    "obrigatorio": param.get("required", False),
                    "tipo": param.get("schema", {}).get("type", "desconhecido")
                })

            body = data.get("requestBody", {})
            if body:
                content = body.get("content", {}).get("application/json", {})
                body_schema = content.get("schema", {})
                endpoint["request_body"] = extrair_campos(body_schema)

            resp_200 = data.get("responses", {}).get("200", {})
            if resp_200:
                content = resp_200.get("content", {}).get("application/json", {})
                resp_schema = content.get("schema", {})
                if resp_schema:
                    endpoint["response_200"] = extrair_campos(resp_schema)

            resultado.append(endpoint)

    with open(output_file, "w", encoding="utf-8") as f:
        yaml.dump(resultado, f, allow_unicode=True, sort_keys=False)

    print(f"\n📄 Documento para IA gerado em: {output_file}\n")
    return

from utils.config import NGROK_TOKEN, NGROK_DOMAIN, APP_HOST, APP_PORT

if __name__ == "__main__":
    import uvicorn
    import time
    from utils.frequentes import configure_logging, boolput, colorir
    configure_logging()

    online = boolput("Deseja rodar online?: ")

    if online:
        from pyngrok import ngrok
        host = "0.0.0.0"
        ngrok.set_auth_token(NGROK_TOKEN)
        time.sleep(2)
        tunnel = ngrok.connect(APP_PORT, domain=NGROK_DOMAIN)
        print(colorir(cor="azul", texto="\n========================================"))
        print(f"\nAcesse: https://{NGROK_DOMAIN}\n")
        print(colorir(cor="azul", texto="========================================"))
        logging.info(f"URL pública: https://{NGROK_DOMAIN}")

        logs_publico = boolput("Deseja que /logs/ui fique acessível publicamente?: ")
        if logs_publico:
            print(colorir(cor="amarelo", texto="⚠  /logs/ui acessível via ngrok — qualquer um pode ver."))
        else:
            print(colorir(cor="verde", texto="✔  /logs/ui disponível apenas em http://localhost:8000/logs/ui"))
    else:
        host = "localhost"
        print(f"\n========================================\nAcesse: http://localhost:8000\n========================================\n")

    logging.info("Começou a execussão")
    gerar_doc_ia(app, output_file="openapi_ai.yaml")
    uvicorn.run("main:app", host=host, port=8000, reload=True)
    logging.info("Finalizou a execussão")