"""Histórico de acesso (Admin): resumo/ranking, lista de sessões com filtros, ações da sessão e
gravação de login.ultima_interacao. Semeia sessões numa janela fixa (mar/2031) para os totais
serem determinísticos; o banco local tem sessões reais em outras datas."""
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa

from database import SessionLocal
from models.log_atividade import LogAtividade
from models.log_auditoria import LogAutenticacao
from models.login import Login

INI, FIM = "2031-03-01", "2031-03-31"


def _dt(d, h, m=0):
    return datetime(2031, 3, d, h, m)


@pytest.fixture
def sessoes(usuario_base):
    """A: 10/03 10:00, logout 10:30 (30 min), 1 POST lancamento + 1 DELETE tipo_conta.
    B: 12/03 09:00, ultima_interacao 09:10 (10 min), 1 PUT lancamento.
    C: 12/03 15:00, sem fim (duração desconhecida), sem ações."""
    uid = usuario_base["id_usuario"]
    db = SessionLocal()
    ids = {}
    try:
        def login(nome, entrada, **kw):
            l = Login(id_usuario_fk=uid, data_login=entrada, dispositivo_logado="pytest-ua", localizacao="10.0.0.9", navegador="pytest-ua", **kw)
            db.add(l)
            db.flush()
            ids[nome] = l.id_login
        login("A", _dt(10, 10), data_logout=_dt(10, 10, 30))
        login("B", _dt(12, 9), ultima_interacao=_dt(12, 9, 10))
        login("C", _dt(12, 15))

        def acao(nome, quando, metodo, endpoint, entidade):
            db.add(LogAtividade(id_login_fk=ids[nome], id_usuario_fk=uid, timestamp=quando, metodo=metodo,
                                endpoint=endpoint, entidade=entidade, descricao=f"{metodo} {endpoint}", status_code=200))
        acao("A", _dt(10, 10, 5), "POST", "/lancamento/", "lancamento")
        acao("A", _dt(10, 10, 20), "DELETE", "/tipo_conta/5", "tipo_conta")
        acao("B", _dt(12, 9, 5), "PUT", "/lancamento/7", "lancamento")
        db.commit()
        yield {"uid": uid, **ids}
    finally:
        db.rollback()
        db.query(LogAtividade).filter(LogAtividade.id_login_fk.in_(list(ids.values()))).delete(synchronize_session=False)
        db.query(Login).filter(Login.id_login.in_(list(ids.values()))).delete(synchronize_session=False)
        db.commit()
        db.close()


def _get(client, headers, caminho, **params):
    return client.get(caminho, params=params, headers=headers)


# ---------------------------------------------------------------- permissão

@pytest.mark.parametrize("caminho", ["/acessos/resumo", "/acessos/", "/acessos/1/acoes"])
def test_so_admin_acessa(client, headers_consulta, headers_operador, caminho):
    assert client.get(caminho).status_code in (401, 403)
    assert client.get(caminho, headers=headers_consulta).status_code == 403
    assert client.get(caminho, headers=headers_operador).status_code == 403


# ---------------------------------------------------------------- resumo

def test_resumo_totais_e_ranking(client, headers_admin, sessoes):
    r = _get(client, headers_admin, "/acessos/resumo", inicio=INI, fim=FIM)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["totais"]["acessos"] == 3 and d["totais"]["usuarios_ativos"] == 1 and d["totais"]["acoes"] == 3
    u = d["por_usuario"][0]
    assert u["id_usuario"] == sessoes["uid"] and u["acessos"] == 3 and u["acoes"] == 3
    assert u["tempo_segundos"] == 30 * 60 + 10 * 60  # C não tem fim: não entra na soma
    assert u["ultimo_acesso"].startswith("2031-03-12T15:00")
    assert {"nome", "perfil"} <= set(u)
    acoes = {(a["acao"], a["entidade"]): a["total"] for a in d["por_acao"]}
    assert acoes == {("criar", "lancamento"): 1, ("editar", "lancamento"): 1, ("apagar", "tipo_conta"): 1}
    assert {(x["dia"], x["acessos"]) for x in d["por_dia"]} == {("2031-03-10", 1), ("2031-03-12", 2)}


def test_resumo_periodo_sem_dados_vem_zerado(client, headers_admin):
    d = _get(client, headers_admin, "/acessos/resumo", inicio="2031-06-01", fim="2031-06-30").json()
    assert d["totais"]["acessos"] == 0 and d["por_usuario"] == [] and d["por_acao"] == [] and d["por_dia"] == []


def test_resumo_lista_quem_nunca_acessou(client, headers_admin, sessoes):
    d = _get(client, headers_admin, "/acessos/resumo", inicio=INI, fim=FIM).json()
    ids = {u["id_usuario"] for u in d["nunca_acessaram"]}
    assert sessoes["uid"] not in ids  # tem sessão
    assert d["totais"]["nunca_acessaram"] == len(d["nunca_acessaram"])


def test_periodo_invalido_400(client, headers_admin):
    assert _get(client, headers_admin, "/acessos/resumo", inicio="2031-03-31", fim="2031-03-01").status_code == 400
    assert _get(client, headers_admin, "/acessos/", inicio="2031-03-31", fim="2031-03-01").status_code == 400


# ---------------------------------------------------------------- lista

def test_lista_ordenada_do_mais_recente_com_duracao(client, headers_admin, sessoes):
    d = _get(client, headers_admin, "/acessos/", inicio=INI, fim=FIM).json()
    assert d["total"] == 3
    assert [i["id_login"] for i in d["itens"]] == [sessoes["C"], sessoes["B"], sessoes["A"]]
    por = {i["id_login"]: i for i in d["itens"]}
    assert por[sessoes["A"]]["duracao_segundos"] == 1800 and por[sessoes["A"]]["qtd_acoes"] == 2
    assert por[sessoes["B"]]["duracao_segundos"] == 600 and por[sessoes["B"]]["qtd_acoes"] == 1
    assert por[sessoes["C"]]["duracao_segundos"] is None and por[sessoes["C"]]["qtd_acoes"] == 0
    assert por[sessoes["A"]]["ip"] == "10.0.0.9" and por[sessoes["A"]]["nome"]


def test_lista_filtra_por_usuario_periodo_e_acao(client, headers_admin, sessoes):
    base = {"inicio": INI, "fim": FIM}
    assert _get(client, headers_admin, "/acessos/", id_usuario=sessoes["uid"], **base).json()["total"] == 3
    assert _get(client, headers_admin, "/acessos/", id_usuario=sessoes["uid"] + 999999, **base).json()["total"] == 0
    assert _get(client, headers_admin, "/acessos/", inicio="2031-03-11", fim=FIM).json()["total"] == 2
    ap = _get(client, headers_admin, "/acessos/", acao="apagar", **base).json()
    assert [i["id_login"] for i in ap["itens"]] == [sessoes["A"]]
    ed = _get(client, headers_admin, "/acessos/", acao="editar", **base).json()
    assert [i["id_login"] for i in ed["itens"]] == [sessoes["B"]]
    en = _get(client, headers_admin, "/acessos/", acao="criar", entidade="lancamento", **base).json()
    assert [i["id_login"] for i in en["itens"]] == [sessoes["A"]]
    assert _get(client, headers_admin, "/acessos/", acao="criar", entidade="tipo_conta", **base).json()["total"] == 0
    assert _get(client, headers_admin, "/acessos/", acao="inexistente", **base).status_code == 422


def test_lista_pagina(client, headers_admin, sessoes):
    p1 = _get(client, headers_admin, "/acessos/", inicio=INI, fim=FIM, limit=2, offset=0).json()
    p2 = _get(client, headers_admin, "/acessos/", inicio=INI, fim=FIM, limit=2, offset=2).json()
    assert p1["total"] == p2["total"] == 3 and len(p1["itens"]) == 2 and len(p2["itens"]) == 1


# ---------------------------------------------------------------- ações da sessão

def test_acoes_da_sessao(client, headers_admin, sessoes):
    d = _get(client, headers_admin, f"/acessos/{sessoes['A']}/acoes").json()
    assert [(a["acao"], a["entidade"]) for a in d["acoes"]] == [("criar", "lancamento"), ("apagar", "tipo_conta")]
    assert d["acoes"][0]["descricao"] == "POST /lancamento/"
    assert d["alteracoes"] == []  # sessão semeada não passou pela auditoria por campo


def test_acoes_da_sessao_trazem_o_diff_da_auditoria(client, headers_admin, sessoes):
    from models.log_auditoria import LogParametro
    db = SessionLocal()
    try:
        db.execute(sa.insert(LogParametro.__table__).values(
            id_login_fk=sessoes["A"], id_usuario_fk=sessoes["uid"], operacao="U", entidade="tipo_conta",
            id_entidade="5", mudancas={"descricao_conta": {"antes": "X", "depois": "Y"}}))
        db.commit()
        d = _get(client, headers_admin, f"/acessos/{sessoes['A']}/acoes").json()
        assert len(d["alteracoes"]) == 1
        a = d["alteracoes"][0]
        assert (a["operacao"], a["entidade"], a["id_entidade"]) == ("U", "tipo_conta", "5")
        assert a["mudancas"] == {"descricao_conta": {"antes": "X", "depois": "Y"}}
    finally:
        db.execute(sa.delete(LogParametro.__table__).where(LogParametro.id_login_fk == sessoes["A"]))
        db.commit()
        db.close()


def test_sessao_inexistente_404(client, headers_admin):
    assert _get(client, headers_admin, "/acessos/999999999/acoes").status_code == 404


# ---------------------------------------------------------------- ultima_interacao

def _ultima(id_login):
    db = SessionLocal()
    try:
        return db.get(Login, id_login).ultima_interacao
    finally:
        db.close()


def test_requisicao_autenticada_grava_ultima_interacao_com_throttle(client):
    from tests.test_auditoria_http import _sessao_propria, _limpar_sessao
    from utils.config import ADMIN_TESTE_EMAIL
    token, id_login, jti = _sessao_propria(ADMIN_TESTE_EMAIL)
    h = {"Authorization": f"Bearer {token}"}
    db = SessionLocal()
    try:
        assert _ultima(id_login) is None
        assert client.get("/tipo_conta/", headers=h).status_code == 200
        primeira = _ultima(id_login)
        assert primeira is not None and abs((datetime.now() - primeira).total_seconds()) < 30

        assert client.get("/tipo_conta/", headers=h).status_code == 200
        assert _ultima(id_login) == primeira  # dentro de 1 min: não regrava

        antiga = datetime.now() - timedelta(minutes=5)
        db.query(Login).filter(Login.id_login == id_login).update({"ultima_interacao": antiga})
        db.commit()
        assert client.get("/tipo_conta/", headers=h).status_code == 200
        assert _ultima(id_login) > antiga + timedelta(minutes=4)  # passou do throttle: atualiza

        n = db.execute(sa.select(sa.func.count()).select_from(LogAutenticacao).where(
            LogAutenticacao.entidade == "login", LogAutenticacao.id_entidade == str(id_login),
            LogAutenticacao.operacao == "U")).scalar()
        assert n == 0  # ultima_interacao não vira linha de auditoria
    finally:
        _limpar_sessao(jti)
        db.query(Login).filter(Login.id_login == id_login).delete()
        db.commit()
        db.close()
