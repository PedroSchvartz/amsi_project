"""Status do mês (fechado / em análise) — informativo, cadastrado pelo Admin."""
import pytest

# Mês distante: não colide com dados reais e é removido ao final de cada teste.
MES = "2099-01"


@pytest.fixture
def mes_limpo(client, headers_admin):
    client.delete(f"/mes-status/{MES}", headers=headers_admin)
    yield MES
    client.delete(f"/mes-status/{MES}", headers=headers_admin)


def test_mes_sem_cadastro_volta_em_analise_nao_definido(client, headers_admin, mes_limpo):
    r = client.get(f"/mes-status/{mes_limpo}", headers=headers_admin)
    assert r.status_code == 200
    d = r.json()
    assert d["status"] == "em_analise"
    assert d["definido"] is False
    assert d["competencia"] == "2099-01-01"


def test_admin_define_e_atualiza(client, headers_admin, mes_limpo):
    r = client.put(f"/mes-status/{mes_limpo}", json={"status": "fechado"}, headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["status"] == "fechado" and r.json()["definido"] is True

    r = client.get(f"/mes-status/{mes_limpo}", headers=headers_admin)
    assert r.json()["status"] == "fechado" and r.json()["definido"] is True

    # upsert: segunda chamada atualiza a mesma linha
    r = client.put(f"/mes-status/{mes_limpo}", json={"status": "em_analise"}, headers=headers_admin)
    assert r.status_code == 200 and r.json()["status"] == "em_analise"
    assert sum(1 for m in client.get("/mes-status/", headers=headers_admin).json()
               if m["competencia"] == "2099-01-01") == 1


def test_status_invalido_422(client, headers_admin, mes_limpo):
    r = client.put(f"/mes-status/{mes_limpo}", json={"status": "aberto"}, headers=headers_admin)
    assert r.status_code == 422


@pytest.mark.parametrize("comp", ["2099-13", "2099-00", "99-01", "2099-1", "abc", "2099-01-01"])
def test_competencia_invalida_400(client, headers_admin, comp):
    assert client.get(f"/mes-status/{comp}", headers=headers_admin).status_code == 400
    assert client.put(f"/mes-status/{comp}", json={"status": "fechado"}, headers=headers_admin).status_code == 400


def test_remover_volta_ao_padrao(client, headers_admin, mes_limpo):
    client.put(f"/mes-status/{mes_limpo}", json={"status": "fechado"}, headers=headers_admin)
    assert client.delete(f"/mes-status/{mes_limpo}", headers=headers_admin).status_code == 200
    assert client.get(f"/mes-status/{mes_limpo}", headers=headers_admin).json()["definido"] is False
    assert client.delete(f"/mes-status/{mes_limpo}", headers=headers_admin).status_code == 404


def test_listar_ordem_decrescente(client, headers_admin, mes_limpo):
    client.put(f"/mes-status/{mes_limpo}", json={"status": "fechado"}, headers=headers_admin)
    comps = [m["competencia"] for m in client.get("/mes-status/", headers=headers_admin).json()]
    assert "2099-01-01" in comps
    assert comps == sorted(comps, reverse=True)


def test_operador_e_consulta_leem_mas_nao_escrevem(client, headers_admin, headers_operador, headers_consulta, mes_limpo):
    client.put(f"/mes-status/{mes_limpo}", json={"status": "fechado"}, headers=headers_admin)
    for h in (headers_operador, headers_consulta):
        assert client.get(f"/mes-status/{mes_limpo}", headers=h).json()["status"] == "fechado"
        assert client.get("/mes-status/", headers=h).status_code == 403
        assert client.put(f"/mes-status/{mes_limpo}", json={"status": "em_analise"}, headers=h).status_code == 403
        assert client.delete(f"/mes-status/{mes_limpo}", headers=h).status_code == 403


def test_sem_token_401(client):
    assert client.get(f"/mes-status/{MES}").status_code == 401
