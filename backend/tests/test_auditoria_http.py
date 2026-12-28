"""Caminho real: a sessão de login do JWT chega ao log de auditoria."""
import sqlalchemy as sa

from database import SessionLocal
from models.log_auditoria import LogParametro


def _log_do(entidade, id_entidade):
    db = SessionLocal()
    try:
        return db.execute(
            sa.select(LogParametro).where(LogParametro.entidade == entidade, LogParametro.id_entidade == str(id_entidade)).order_by(LogParametro.id)
        ).scalars().all()
    finally:
        db.close()


def _sessao_propria(admin_email):
    """Cria Login+TokenAtivo+JWT direto no banco. NÃO usa /auth/token: ele derruba as outras
    sessões do mesmo usuário (sessão única) e quebraria o token de sessão dos demais testes."""
    from datetime import datetime, timedelta
    from jose import jwt
    from utils.auth_utils import criar_token_acesso
    from models.login import Login
    from models.token_ativo import TokenAtivo
    from models.usuario import Usuario
    from utils.config import JWT_ALGORITHM, JWT_SECRET_KEY
    db = SessionLocal()
    try:
        u = db.query(Usuario).filter((Usuario.email == admin_email) | (Usuario.login == admin_email)).first()
        login = Login(id_usuario_fk=u.id_usuario, dispositivo_logado="pytest", localizacao="127.0.0.1", navegador="pytest")
        db.add(login)
        db.flush()
        token = criar_token_acesso({"sub": str(u.id_usuario), "perfil": u.perfil_de_acesso.value})
        p = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        db.add(TokenAtivo(jti=p["jti"], id_usuario_fk=u.id_usuario, exp=datetime.utcnow() + timedelta(minutes=10), id_login_fk=login.id_login))
        db.commit()
        return token, login.id_login, p["jti"]
    finally:
        db.close()


def _limpar_sessao(jti):
    from models.token_ativo import TokenAtivo
    db = SessionLocal()
    try:
        db.query(TokenAtivo).filter(TokenAtivo.jti == jti).delete()
        db.commit()
    finally:
        db.close()


def test_acao_via_api_grava_log_com_o_login_da_sessao(client):
    from utils.config import ADMIN_TESTE_EMAIL
    token, id_login, jti = _sessao_propria(ADMIN_TESTE_EMAIL)
    headers_admin = {"Authorization": f"Bearer {token}"}
    r = client.post("/tipo_conta/", json={"descricao_conta": "Aud HTTP", "natureza_conta": "Debito"}, headers=headers_admin)
    assert r.status_code == 200
    pk = r.json()["id_tipo_conta"]
    try:
        logs = _log_do("tipo_conta", pk)
        assert [l.operacao for l in logs] == ["I"]
        assert logs[0].id_login_fk == id_login

        r = client.put(f"/tipo_conta/{pk}", json={"descricao_conta": "Aud HTTP 2", "natureza_conta": "Debito"}, headers=headers_admin)
        assert r.status_code == 200, r.text
        u = _log_do("tipo_conta", pk)[-1]
        assert u.operacao == "U" and u.id_login_fk == id_login
        assert u.mudancas["descricao_conta"] == {"antes": "Aud HTTP", "depois": "Aud HTTP 2"}  # 'antes' sobrevive ao commit do get_current_user
    finally:
        client.delete(f"/tipo_conta/{pk}", headers=headers_admin)
        _limpar_sessao(jti)


def test_get_nao_gera_log(client, headers_admin):
    db = SessionLocal()
    antes = db.execute(sa.select(sa.func.count()).select_from(LogParametro)).scalar()
    db.close()
    assert client.get("/tipo_conta/", headers=headers_admin).status_code == 200
    db = SessionLocal()
    depois = db.execute(sa.select(sa.func.count()).select_from(LogParametro)).scalar()
    db.close()
    assert antes == depois
