"""Visitas a telas: POST /acessos/tela, GET /acessos/telas, GET /acessos/usuario/{id} e as telas em
/{id_login}/acoes. Semeia na janela abr/2031 (o banco local tem dados reais em outras datas)."""
import time
from datetime import datetime

import pytest
import sqlalchemy as sa

from database import SessionLocal
from models.acesso_tela import AcessoTela
from models.log_atividade import LogAtividade
from models.log_auditoria import LogParametro
from models.login import Login
from routes.acessos import TELAS
from schemas.acessos import EntradaTela
from tests.test_auditoria_http import _limpar_sessao, _sessao_propria
from utils.config import ADMIN_TESTE_EMAIL

INI, FIM = "2031-04-01", "2031-04-30"


def _dt(d, h, m=0):
    return datetime(2031, 4, d, h, m)


def _apagar_logins(ids):
    db = SessionLocal()
    try:
        db.execute(sa.delete(AcessoTela).where(AcessoTela.id_login_fk.in_(ids)))
        db.execute(sa.delete(LogAtividade).where(LogAtividade.id_login_fk.in_(ids)))
        db.execute(sa.delete(LogParametro).where(LogParametro.id_login_fk.in_(ids)))
        db.execute(sa.delete(Login).where(Login.id_login.in_(ids)))
        db.commit()
    finally:
        db.close()


def _tela_rows(id_login):
    db = SessionLocal()
    try:
        return db.execute(sa.select(AcessoTela.tela).where(AcessoTela.id_login_fk == id_login)).scalars().all()
    finally:
        db.close()


@pytest.fixture
def sessao_http(request):
    """Sessão própria (Login+TokenAtivo) de um usuário de teste; parametrize com o e-mail."""
    token, id_login, jti = _sessao_propria(request.param)
    yield {"h": {"Authorization": f"Bearer {token}"}, "id_login": id_login}
    _limpar_sessao(jti)
    _apagar_logins([id_login])


@pytest.fixture
def sessao_admin():
    token, id_login, jti = _sessao_propria(ADMIN_TESTE_EMAIL)
    yield {"h": {"Authorization": f"Bearer {token}"}, "id_login": id_login}
    _limpar_sessao(jti)
    _apagar_logins([id_login])


@pytest.fixture
def visitas(usuario_base):
    """Usuário base, 3 sessões em abr/2031:
    A 05/04 10:00 (logout 10:30): dashboard 10:01, lancamentos 10:05, 1 POST, 1 alteração.
    B 20/04 09:00: dashboard 09:01, lancamentos 09:02.
    C 25/04 15:00: só dashboard 15:01 (+ uma visita fora do período em maio, sessão D)."""
    uid = usuario_base["id_usuario"]
    db = SessionLocal()
    ids = {}
    try:
        def login(nome, entrada, **kw):
            l = Login(id_usuario_fk=uid, data_login=entrada, dispositivo_logado="pytest-ua", localizacao="10.0.0.8", navegador="pytest-ua", **kw)
            db.add(l)
            db.flush()
            ids[nome] = l.id_login

        def tela(nome, slug, quando):
            db.add(AcessoTela(id_login_fk=ids[nome], id_usuario_fk=uid, tela=slug, entrada=quando))
        login("A", _dt(5, 10), data_logout=_dt(5, 10, 30))
        login("B", _dt(20, 9))
        login("C", _dt(25, 15))
        login("D", datetime(2031, 5, 3, 8))
        tela("A", "dashboard", _dt(5, 10, 1)); tela("A", "lancamentos", _dt(5, 10, 5))
        tela("B", "dashboard", _dt(20, 9, 1)); tela("B", "lancamentos", _dt(20, 9, 2))
        tela("C", "dashboard", _dt(25, 15, 1))
        tela("D", "backlog", datetime(2031, 5, 3, 8, 1))
        db.add(LogAtividade(id_login_fk=ids["A"], id_usuario_fk=uid, timestamp=_dt(5, 10, 6), metodo="POST",
                            endpoint="/lancamento/", entidade="lancamento", descricao="POST /lancamento/", status_code=200))
        db.add(LogParametro(id_login_fk=ids["A"], id_usuario_fk=uid, operacao="U", entidade="tipo_conta",
                            id_entidade="5", mudancas={"x": {"antes": 1, "depois": 2}}))
        db.commit()
        yield {"uid": uid, **ids}
    finally:
        db.rollback()
        db.close()
        _apagar_logins(list(ids.values()))


# ---------------------------------------------------------------- POST /acessos/tela

def test_post_grava_e_e_idempotente(client, sessao_admin):
    h, l = sessao_admin["h"], sessao_admin["id_login"]
    assert client.post("/acessos/tela", json={"tela": "lancamentos"}, headers=h).status_code == 204
    assert client.post("/acessos/tela", json={"tela": "lancamentos"}, headers=h).status_code == 204
    assert _tela_rows(l) == ["lancamentos"]
    assert client.post("/acessos/tela", json={"tela": "home"}, headers=h).status_code == 204
    assert sorted(_tela_rows(l)) == ["home", "lancamentos"]


def test_post_slug_invalido_422_e_sem_token_401(client, sessao_admin):
    assert client.post("/acessos/tela", json={"tela": "inexistente"}, headers=sessao_admin["h"]).status_code == 422
    assert client.post("/acessos/tela", json={}, headers=sessao_admin["h"]).status_code == 422
    assert client.post("/acessos/tela", json={"tela": "home"}).status_code in (401, 403)
    assert _tela_rows(sessao_admin["id_login"]) == []


def test_slugs_do_schema_batem_com_telas():
    assert set(EntradaTela.model_fields["tela"].annotation.__args__) == set(TELAS)


def test_consulta_e_operador_podem_postar(client, consulta_session, operador_session):
    if not (consulta_session["disponivel"] and operador_session["disponivel"]):
        pytest.skip("usuários de teste ausentes")
    for sess in (consulta_session, operador_session):
        token, id_login, jti = _sessao_propria(sess["email"])
        try:
            r = client.post("/acessos/tela", json={"tela": "dashboard"}, headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 204
            assert _tela_rows(id_login) == ["dashboard"]
        finally:
            _limpar_sessao(jti)
            _apagar_logins([id_login])


def test_post_nao_vira_acao_no_log_atividade(client, sessao_admin):
    h, l = sessao_admin["h"], sessao_admin["id_login"]
    # controle: um POST comum da mesma sessão É logado (prova que o middleware está atuando)
    r = client.post("/tipo_conta/", json={"descricao_conta": "Tela Log", "natureza_conta": "Debito"}, headers=h)
    assert r.status_code == 200
    pk = r.json()["id_tipo_conta"]
    assert client.post("/acessos/tela", json={"tela": "dashboard"}, headers=h).status_code == 204
    client.delete(f"/tipo_conta/{pk}", headers=h)
    time.sleep(1)  # o log é gravado em background
    db = SessionLocal()
    try:
        endpoints = db.execute(sa.select(LogAtividade.endpoint).where(LogAtividade.id_login_fk == l)).scalars().all()
    finally:
        db.close()
    assert "/tipo_conta/" in endpoints
    assert not any(e.startswith("/acessos") for e in endpoints)
    acoes = client.get(f"/acessos/{l}/acoes", headers=h).json()
    assert all(a["entidade"] != "acessos" for a in acoes["acoes"])
    assert [t["tela"] for t in acoes["telas"]] == ["dashboard"]


# ---------------------------------------------------------------- GET /acessos/telas

def test_telas_so_admin(client, headers_consulta, headers_operador):
    assert client.get("/acessos/telas").status_code in (401, 403)
    assert client.get("/acessos/telas", headers=headers_consulta).status_code == 403
    assert client.get("/acessos/telas", headers=headers_operador).status_code == 403


def test_telas_acessaram_e_nao_acessaram(client, headers_admin, visitas):
    d = client.get("/acessos/telas", params={"inicio": INI, "fim": FIM}, headers=headers_admin).json()
    assert [t["tela"] for t in d["telas"]] == list(TELAS)
    assert [t["rotulo"] for t in d["telas"]] == list(TELAS.values())
    por = {t["tela"]: t for t in d["telas"]}
    uid = visitas["uid"]

    dash = [u for u in por["dashboard"]["acessaram"] if u["id_usuario"] == uid]
    assert len(dash) == 1 and dash[0]["sessoes"] == 3 and dash[0]["ultima_visita"].startswith("2031-04-25T15:01")
    assert {"nome", "perfil"} <= set(dash[0])
    lanc = [u for u in por["lancamentos"]["acessaram"] if u["id_usuario"] == uid]
    assert lanc[0]["sessoes"] == 2 and lanc[0]["ultima_visita"].startswith("2031-04-20T09:02")
    assert uid not in {u["id_usuario"] for u in por["dashboard"]["nao_acessaram"]}

    # tela sem visita: todos são "não acessaram", e o usuário base está entre eles
    assert por["changelog"]["acessaram"] == []
    assert uid in {u["id_usuario"] for u in por["changelog"]["nao_acessaram"]}
    # visita em maio (fora do período) não conta em abril
    assert uid in {u["id_usuario"] for u in por["backlog"]["nao_acessaram"]}
    # (ordem por nome vem do ORDER BY do banco: collation difere do sorted() do Python, então não se compara aqui)


def test_telas_filtro_de_periodo(client, headers_admin, visitas):
    uid = visitas["uid"]

    def ate(tela, **p):
        d = client.get("/acessos/telas", params=p, headers=headers_admin).json()
        t = next(t for t in d["telas"] if t["tela"] == tela)
        return next((u for u in t["acessaram"] if u["id_usuario"] == uid), None)
    assert ate("dashboard", inicio="2031-04-10", fim=FIM)["sessoes"] == 2  # B e C
    assert ate("dashboard", inicio="2031-04-21", fim=FIM)["sessoes"] == 1  # só C
    assert ate("dashboard", inicio="2031-04-26", fim=FIM) is None
    assert ate("backlog", inicio="2031-05-01", fim="2031-05-31")["sessoes"] == 1
    assert client.get("/acessos/telas", params={"inicio": FIM, "fim": INI}, headers=headers_admin).status_code == 400


# ---------------------------------------------------------------- GET /acessos/usuario/{id}

def test_usuario_so_admin_e_404(client, headers_admin, headers_consulta, headers_operador, usuario_base):
    caminho = f"/acessos/usuario/{usuario_base['id_usuario']}"
    assert client.get(caminho).status_code in (401, 403)
    assert client.get(caminho, headers=headers_consulta).status_code == 403
    assert client.get(caminho, headers=headers_operador).status_code == 403
    assert client.get("/acessos/usuario/999999999", headers=headers_admin).status_code == 404


def test_usuario_sessoes_com_telas_acoes_e_alteracoes(client, headers_admin, visitas):
    d = client.get(f"/acessos/usuario/{visitas['uid']}", params={"inicio": INI, "fim": FIM}, headers=headers_admin).json()
    assert d["usuario"]["id_usuario"] == visitas["uid"] and {"nome", "perfil", "ultimo_acesso"} <= set(d["usuario"])
    assert d["usuario"]["ultimo_acesso"].startswith("2031-05-03T08:00")  # sem filtro de período
    assert d["total_sessoes"] == 3
    assert [s["id_login"] for s in d["sessoes"]] == [visitas["C"], visitas["B"], visitas["A"]]
    a = d["sessoes"][2]
    assert a["duracao_segundos"] == 1800 and a["ip"] == "10.0.0.8" and a["navegador"] == "pytest-ua"
    assert [(t["tela"], t["rotulo"]) for t in a["telas"]] == [("dashboard", "Dashboard"), ("lancamentos", "Lançamentos")]
    assert [(x["acao"], x["entidade"]) for x in a["acoes"]] == [("criar", "lancamento")]
    assert [(x["operacao"], x["entidade"], x["id_entidade"]) for x in a["alteracoes"]] == [("U", "tipo_conta", "5")]
    assert [t["tela"] for t in d["sessoes"][0]["telas"]] == ["dashboard"]
    assert d["sessoes"][0]["acoes"] == [] and d["sessoes"][0]["alteracoes"] == []


def test_usuario_paginacao_e_sem_periodo_traz_tudo(client, headers_admin, visitas):
    url = f"/acessos/usuario/{visitas['uid']}"
    tudo = client.get(url, headers=headers_admin, params={"limit": 100}).json()
    ids = [s["id_login"] for s in tudo["sessoes"]]
    assert tudo["total_sessoes"] >= 4 and visitas["D"] in ids  # D é de maio: só entra sem período
    assert ids.index(visitas["D"]) < ids.index(visitas["C"])  # desc
    p1 = client.get(url, headers=headers_admin, params={"limit": 1, "offset": 0}).json()
    p2 = client.get(url, headers=headers_admin, params={"limit": 1, "offset": 1}).json()
    assert len(p1["sessoes"]) == len(p2["sessoes"]) == 1
    assert p1["sessoes"][0]["id_login"] == ids[0] and p2["sessoes"][0]["id_login"] == ids[1]
    assert p1["total_sessoes"] == tudo["total_sessoes"]
    for ruim in ({"limit": 0}, {"limit": 101}, {"offset": -1}):
        assert client.get(url, headers=headers_admin, params=ruim).status_code == 422
    assert client.get(url, headers=headers_admin, params={"inicio": FIM, "fim": INI}).status_code == 400


def test_acoes_da_sessao_traz_telas(client, headers_admin, visitas):
    d = client.get(f"/acessos/{visitas['A']}/acoes", headers=headers_admin).json()
    assert [t["tela"] for t in d["telas"]] == ["dashboard", "lancamentos"]
    assert d["telas"][0]["rotulo"] == "Dashboard" and d["telas"][0]["entrada"].startswith("2031-04-05T10:01")
    assert [a["entidade"] for a in d["acoes"]] == ["lancamento"] and len(d["alteracoes"]) == 1
    assert client.get(f"/acessos/{visitas['C']}/acoes", headers=headers_admin).json()["acoes"] == []


# ---------------------------------------------------------------- volume

def test_volume_300_sessoes_3000_visitas(client, headers_admin, usuario_base, capsys):
    uid = usuario_base["id_usuario"]
    db = SessionLocal()
    ids = []
    try:
        for i in range(300):
            l = Login(id_usuario_fk=uid, data_login=datetime(2032, 1, 1 + i % 28, i % 24, i % 60), dispositivo_logado="v",
                      localizacao="10.0.0.7", navegador="v")
            db.add(l)
            db.flush()
            ids.append(l.id_login)
            for j, slug in enumerate(list(TELAS)[:10]):
                db.add(AcessoTela(id_login_fk=l.id_login, id_usuario_fk=uid, tela=slug, entrada=datetime(2032, 1, 1 + i % 28, i % 24, i % 60, j)))
        db.commit()
        t0 = time.perf_counter()
        r1 = client.get("/acessos/telas", params={"inicio": "2032-01-01", "fim": "2032-01-31"}, headers=headers_admin)
        t1 = time.perf_counter()
        r2 = client.get(f"/acessos/usuario/{uid}", params={"inicio": "2032-01-01", "fim": "2032-01-31", "limit": 100}, headers=headers_admin)
        t2 = time.perf_counter()
        assert r1.status_code == r2.status_code == 200
        assert r2.json()["total_sessoes"] == 300 and len(r2.json()["sessoes"]) == 100
        assert sum(len(s["telas"]) for s in r2.json()["sessoes"]) == 1000
        with capsys.disabled():
            print(f"\n[volume] /acessos/telas={t1 - t0:.3f}s  /acessos/usuario(limit=100)={t2 - t1:.3f}s")
        assert t1 - t0 < 3 and t2 - t1 < 3
    finally:
        db.rollback()
        db.close()
        _apagar_logins(ids)
