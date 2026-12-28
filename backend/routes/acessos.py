"""Histórico de acesso (Admin): ranking, lista de sessões e o que cada sessão fez.

Fontes: `login` (sessões), `log_atividade` (ações = POST/PUT/PATCH/DELETE bem-sucedidos) e as
tabelas de auditoria por categoria (diff por campo, só do que foi gravado depois da Fase 2).
Leituras (GET) não são registradas em lugar nenhum — fora de escopo de propósito.
"""
from datetime import date, datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import text
from sqlalchemy.orm import Session

from auth.dependencies import exige_admin, get_current_user
from database import get_db
from models.usuario import Usuario
from schemas.acessos import (
    AcessosPorTela, Acao, AcoesDaSessao, EntradaTela, HistoricoUsuario, ListaAcessos, ResumoAcessos,
)

router = APIRouter(prefix="/acessos", tags=["Histórico de acesso"])

PADRAO_DIAS = 30
# metodo HTTP -> verbo do usuário. PUT é a efetivação (Aberto -> Em análise), então também é "editar".
_ACAO_SQL = "CASE a.metodo WHEN 'POST' THEN 'criar' WHEN 'DELETE' THEN 'apagar' ELSE 'editar' END"
# Fim da sessão = o que vier por último entre logout e última interação (NULL some no GREATEST).
_FIM_SQL = "GREATEST(l.data_logout, l.ultima_interacao)"
# Lista fechada de telas (slug -> rótulo). O Literal de schemas.acessos.EntradaTela espelha as chaves.
TELAS = {
    "dashboard": "Dashboard", "home": "Home", "usuarios": "Usuários", "clientes": "Clientes / Fornecedores",
    "lancamentos": "Lançamentos", "tipo_conta": "Tipos de Conta", "parametrizacoes": "Parametrizações",
    "mes_status": "Status do Mês", "acessos": "Histórico de Acesso", "backlog": "Backlog", "changelog": "Changelog",
}
_TABELAS_AUDITORIA = ("log_lancamento", "log_cadastro", "log_usuario", "log_parametro", "log_autenticacao")


def _periodo(inicio: Optional[date], fim: Optional[date]):
    """(inicio, fim) inclusivos -> [inicio 00:00, fim+1 00:00). Padrão: últimos 30 dias."""
    fim = fim or date.today()
    inicio = inicio or fim - timedelta(days=PADRAO_DIAS - 1)
    if inicio > fim:
        raise HTTPException(status_code=400, detail="Período inválido: a data inicial é maior que a final.")
    return inicio, fim, datetime.combine(inicio, datetime.min.time()), datetime.combine(fim + timedelta(days=1), datetime.min.time())


@router.get("/resumo", response_model=ResumoAcessos)
def resumo(
    inicio: Optional[date] = None,
    fim: Optional[date] = None,
    db: Session = Depends(get_db),
    _=Depends(exige_admin),
):
    """Dashboard: totais, ranking de usuários, ranking de ações, acessos por dia e quem nunca entrou."""
    ini, fim, de, ate = _periodo(inicio, fim)
    p = {"de": de, "ate": ate}

    por_usuario = db.execute(text(f"""
        SELECT u.id_usuario, u.nome, u.perfil_de_acesso::text AS perfil,
               COALESCE(s.acessos, 0) AS acessos, COALESCE(a.acoes, 0) AS acoes,
               COALESCE(s.tempo, 0)::bigint AS tempo_segundos, s.ultimo AS ultimo_acesso
        FROM usuario u
        LEFT JOIN (
            SELECT l.id_usuario_fk, COUNT(*) AS acessos,
                   SUM(GREATEST(0, EXTRACT(EPOCH FROM ({_FIM_SQL} - l.data_login)))) AS tempo,
                   MAX(COALESCE({_FIM_SQL}, l.data_login)) AS ultimo
            FROM login l WHERE l.data_login >= :de AND l.data_login < :ate GROUP BY l.id_usuario_fk
        ) s ON s.id_usuario_fk = u.id_usuario
        LEFT JOIN (
            SELECT a.id_usuario_fk, COUNT(*) AS acoes FROM log_atividade a
            WHERE a.timestamp >= :de AND a.timestamp < :ate GROUP BY a.id_usuario_fk
        ) a ON a.id_usuario_fk = u.id_usuario
        WHERE COALESCE(s.acessos, 0) > 0 OR COALESCE(a.acoes, 0) > 0
        ORDER BY acessos DESC, acoes DESC, u.nome
    """), p).mappings().all()

    acessos = db.execute(text("SELECT COUNT(*) FROM login WHERE data_login >= :de AND data_login < :ate"), p).scalar()

    por_acao = db.execute(text(f"""
        SELECT {_ACAO_SQL} AS acao, a.entidade, COUNT(*) AS total FROM log_atividade a
        WHERE a.timestamp >= :de AND a.timestamp < :ate
        GROUP BY 1, 2 ORDER BY total DESC, acao, a.entidade LIMIT 20
    """), p).mappings().all()

    por_dia = db.execute(text("""
        SELECT date_trunc('day', data_login)::date AS dia, COUNT(*) AS acessos FROM login
        WHERE data_login >= :de AND data_login < :ate GROUP BY 1 ORDER BY 1
    """), p).mappings().all()

    # Todo o histórico, não só o período: "nunca acessou" é um fato do cadastro.
    nunca = db.execute(text("""
        SELECT u.id_usuario, u.nome, u.perfil_de_acesso::text AS perfil FROM usuario u
        WHERE u.exclusao IS NULL AND NOT EXISTS (SELECT 1 FROM login l WHERE l.id_usuario_fk = u.id_usuario)
        ORDER BY u.nome
    """)).mappings().all()

    return {
        "inicio": ini, "fim": fim,
        "totais": {
            "acessos": acessos, "usuarios_ativos": len(por_usuario),
            "acoes": sum(u["acoes"] for u in por_usuario), "nunca_acessaram": len(nunca),
        },
        "por_usuario": [dict(r) for r in por_usuario],
        "por_acao": [dict(r) for r in por_acao],
        "por_dia": [dict(r) for r in por_dia],
        "nunca_acessaram": [dict(r) for r in nunca],
    }


@router.get("/", response_model=ListaAcessos)
def listar(
    inicio: Optional[date] = None,
    fim: Optional[date] = None,
    id_usuario: Optional[int] = None,
    perfil: Optional[str] = Query(None, pattern="^(Administrador|Operador|Consulta)$"),
    acao: Optional[Acao] = None,
    entidade: Optional[str] = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(exige_admin),
):
    """Sessões de login (mais recente primeiro). Os filtros de ação/entidade mantêm só as sessões
    que fizeram ao menos uma ação desse tipo."""
    _, _, de, ate = _periodo(inicio, fim)
    where = ["l.data_login >= :de", "l.data_login < :ate"]
    p = {"de": de, "ate": ate, "limit": limit, "offset": offset}
    if id_usuario is not None:
        where.append("l.id_usuario_fk = :id_usuario")
        p["id_usuario"] = id_usuario
    if perfil:
        where.append("u.perfil_de_acesso::text = :perfil")
        p["perfil"] = perfil
    if acao or entidade:
        sub = ["a.id_login_fk = l.id_login"]
        if acao:
            sub.append(f"{_ACAO_SQL} = :acao")
            p["acao"] = acao
        if entidade:
            sub.append("a.entidade = :entidade")
            p["entidade"] = entidade
        where.append(f"EXISTS (SELECT 1 FROM log_atividade a WHERE {' AND '.join(sub)})")
    cond = " AND ".join(where)

    total = db.execute(text(f"SELECT COUNT(*) FROM login l JOIN usuario u ON u.id_usuario = l.id_usuario_fk WHERE {cond}"), p).scalar()
    linhas = db.execute(text(f"""
        SELECT l.id_login, u.id_usuario, u.nome, u.perfil_de_acesso::text AS perfil, l.data_login,
               COALESCE({_FIM_SQL}, l.data_login) AS ultima_atividade,
               CASE WHEN {_FIM_SQL} IS NULL THEN NULL
                    ELSE GREATEST(0, EXTRACT(EPOCH FROM ({_FIM_SQL} - l.data_login)))::bigint END AS duracao_segundos,
               l.navegador, l.localizacao AS ip,
               (SELECT COUNT(*) FROM log_atividade a WHERE a.id_login_fk = l.id_login) AS qtd_acoes
        FROM login l JOIN usuario u ON u.id_usuario = l.id_usuario_fk
        WHERE {cond} ORDER BY l.data_login DESC, l.id_login DESC LIMIT :limit OFFSET :offset
    """), p).mappings().all()
    return {"total": total, "itens": [dict(r) for r in linhas]}


def _detalhe_sessoes(db: Session, ids: list) -> dict:
    """Telas, ações e alterações de várias sessões em 3 queries. {id_login: {telas, acoes, alteracoes}}."""
    det = {i: {"telas": [], "acoes": [], "alteracoes": []} for i in ids}
    if not ids:
        return det
    p = {"ids": ids}
    for r in db.execute(text(
        "SELECT id_login_fk AS id_login, tela, entrada FROM acesso_tela WHERE id_login_fk = ANY(:ids) ORDER BY entrada, id_acesso_tela"
    ), p).mappings():
        det[r["id_login"]]["telas"].append({"tela": r["tela"], "rotulo": TELAS.get(r["tela"], r["tela"]), "entrada": r["entrada"]})
    for r in db.execute(text(f"""
        SELECT a.id_login_fk AS id_login, a.timestamp, {_ACAO_SQL} AS acao, a.entidade, a.id_entidade, a.descricao
        FROM log_atividade a WHERE a.id_login_fk = ANY(:ids) ORDER BY a.timestamp, a.id_log
    """), p).mappings():
        det[r["id_login"]]["acoes"].append({k: v for k, v in r.items() if k != "id_login"})
    # entidade 'login' é a própria sessão nascendo/saindo: ruído nesta tela.
    uniao = " UNION ALL ".join(
        f"SELECT id, id_login_fk AS id_login, timestamp, operacao, entidade, id_entidade, mudancas FROM {t} "
        "WHERE id_login_fk = ANY(:ids) AND entidade <> 'login'" for t in _TABELAS_AUDITORIA
    )
    for r in db.execute(text(f"SELECT * FROM ({uniao}) x ORDER BY id"), p).mappings():
        det[r["id_login"]]["alteracoes"].append({k: v for k, v in r.items() if k not in ("id", "id_login")})
    return det


@router.post("/tela", status_code=204)
def registrar_tela(corpo: EntradaTela, db: Session = Depends(get_db), usuario: Usuario = Depends(get_current_user)):
    """Qualquer usuário autenticado: marca a 1ª entrada da sessão na tela (idempotente por sessão+tela).
    Fora do log_atividade de propósito (utils/activity_log_middleware.py)."""
    id_login = db.info.get("id_login")
    if id_login is not None:
        db.execute(text(
            "INSERT INTO acesso_tela (id_login_fk, id_usuario_fk, tela) VALUES (:l, :u, :t) "
            "ON CONFLICT (id_login_fk, tela) DO NOTHING"
        ), {"l": id_login, "u": usuario.id_usuario, "t": corpo.tela})
        db.commit()
    return Response(status_code=204)


@router.get("/telas", response_model=AcessosPorTela)
def por_tela(
    inicio: Optional[date] = None,
    fim: Optional[date] = None,
    db: Session = Depends(get_db),
    _=Depends(exige_admin),
):
    """Por tela: quem entrou no período (nº de sessões, última visita) e quem — entre os usuários
    ativos — não entrou. Só conta visitas gravadas pelo POST /acessos/tela (daqui para frente)."""
    ini, fim, de, ate = _periodo(inicio, fim)
    visitas = db.execute(text("""
        SELECT t.tela, u.id_usuario, u.nome, u.perfil_de_acesso::text AS perfil,
               COUNT(DISTINCT t.id_login_fk) AS sessoes, MAX(t.entrada) AS ultima_visita
        FROM acesso_tela t JOIN usuario u ON u.id_usuario = t.id_usuario_fk
        WHERE t.entrada >= :de AND t.entrada < :ate
        GROUP BY t.tela, u.id_usuario, u.nome, u.perfil_de_acesso ORDER BY ultima_visita DESC, u.nome
    """), {"de": de, "ate": ate}).mappings().all()
    ativos = db.execute(text(
        "SELECT id_usuario, nome, perfil_de_acesso::text AS perfil FROM usuario WHERE exclusao IS NULL ORDER BY nome"
    )).mappings().all()

    por = {}
    for v in visitas:
        por.setdefault(v["tela"], []).append(v)
    telas = []
    for slug, rotulo in TELAS.items():
        acessaram = por.get(slug, [])
        quem = {v["id_usuario"] for v in acessaram}
        telas.append({
            "tela": slug, "rotulo": rotulo,
            "acessaram": [{k: v[k] for k in ("id_usuario", "nome", "perfil", "sessoes", "ultima_visita")} for v in acessaram],
            "nao_acessaram": [dict(u) for u in ativos if u["id_usuario"] not in quem],
        })
    return {"inicio": ini, "fim": fim, "telas": telas}


@router.get("/usuario/{id_usuario}", response_model=HistoricoUsuario)
def historico_do_usuario(
    id_usuario: int,
    inicio: Optional[date] = None,
    fim: Optional[date] = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    _=Depends(exige_admin),
):
    """Sessões do usuário (mais recente primeiro), cada uma com telas, ações e alterações.
    Diferente do /resumo, sem inicio/fim = histórico inteiro (não os últimos 30 dias)."""
    if inicio and fim and inicio > fim:
        raise HTTPException(status_code=400, detail="Período inválido: a data inicial é maior que a final.")
    u = db.execute(text("""
        SELECT u.id_usuario, u.nome, u.perfil_de_acesso::text AS perfil,
               (SELECT MAX(data_login) FROM login WHERE id_usuario_fk = u.id_usuario) AS ultimo_acesso
        FROM usuario u WHERE u.id_usuario = :u
    """), {"u": id_usuario}).mappings().first()
    if not u:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")

    where, p = ["l.id_usuario_fk = :u"], {"u": id_usuario, "limit": limit, "offset": offset}
    if inicio:
        where.append("l.data_login >= :de")
        p["de"] = datetime.combine(inicio, datetime.min.time())
    if fim:
        where.append("l.data_login < :ate")
        p["ate"] = datetime.combine(fim + timedelta(days=1), datetime.min.time())
    cond = " AND ".join(where)
    total = db.execute(text(f"SELECT COUNT(*) FROM login l WHERE {cond}"), p).scalar()
    sessoes = db.execute(text(f"""
        SELECT l.id_login, l.data_login, COALESCE({_FIM_SQL}, l.data_login) AS ultima_atividade,
               CASE WHEN {_FIM_SQL} IS NULL THEN NULL
                    ELSE GREATEST(0, EXTRACT(EPOCH FROM ({_FIM_SQL} - l.data_login)))::bigint END AS duracao_segundos,
               l.navegador, l.localizacao AS ip
        FROM login l WHERE {cond} ORDER BY l.data_login DESC, l.id_login DESC LIMIT :limit OFFSET :offset
    """), p).mappings().all()
    det = _detalhe_sessoes(db, [s["id_login"] for s in sessoes])
    return {
        "usuario": dict(u), "total_sessoes": total,
        "sessoes": [{**s, **det[s["id_login"]]} for s in sessoes],
    }


@router.get("/{id_login}/acoes", response_model=AcoesDaSessao)
def acoes_da_sessao(id_login: int, db: Session = Depends(get_db), _=Depends(exige_admin)):
    """O que a sessão fez: as telas que abriu, as ações (rota) e, quando existir, o diff por campo da auditoria."""
    if not db.execute(text("SELECT 1 FROM login WHERE id_login = :i"), {"i": id_login}).first():
        raise HTTPException(status_code=404, detail="Sessão não encontrada")
    return _detalhe_sessoes(db, [id_login])[id_login]
