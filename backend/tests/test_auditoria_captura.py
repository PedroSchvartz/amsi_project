"""Fase 2 da auditoria — captura por categoria, com diff por campo.

Testa a captura no nível do ORM (SessionLocal), que é onde os eventos vivem; o caminho
HTTP (id da sessão de login chegando ao log) está em test_auditoria_http.py.
Desvios cobertos aqui estão descritos na skill `auditoria-e-rollback`.
"""
import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa

from database import SessionLocal
from models.cliente_fornecedor import ClienteFornecedor, TipoCliForEnum
from models.lancamento import Lancamento, NaturezaLancamentoEnum
from models.log_auditoria import LogAutenticacao, LogCadastro, LogLancamento, LogParametro, LogUsuario
from models.login import Login
from models.parametrizacao import Parametrizacao
from models.tipo_conta import NaturezaEnum, tipo_conta
from models.usuario import AcessoEnum, Usuario
from utils.config import ADMIN_TESTE_EMAIL

TODAS_AS_TABELAS_DE_LOG = (LogLancamento, LogCadastro, LogUsuario, LogParametro, LogAutenticacao)


def _logs(Log, entidade, id_entidade):
    db = SessionLocal()
    try:
        return list(
            db.execute(
                sa.select(Log).where(Log.entidade == entidade, Log.id_entidade == str(id_entidade)).order_by(Log.id)
            ).scalars()
        )
    finally:
        db.close()


def _tudo_em_texto():
    """Dump textual de todas as tabelas de log (para procurar segredo que não pode estar lá)."""
    db = SessionLocal()
    try:
        partes = []
        for Log in TODAS_AS_TABELAS_DE_LOG:
            partes += [str(m) for m in db.execute(sa.select(Log.mudancas)).scalars()]
        return "\n".join(partes)
    finally:
        db.close()


@pytest.fixture
def limpeza():
    """Lista de (Model, pk) criados pelo teste; apagados no fim (fora de sessão auditada com login)."""
    itens = []
    yield itens
    db = SessionLocal()
    db.info["sistema"] = True
    try:
        for Model, pk in reversed(itens):
            obj = db.get(Model, pk)
            if obj is not None:
                db.delete(obj)
                db.commit()
    finally:
        db.close()


@pytest.fixture
def admin_id():
    db = SessionLocal()
    try:
        u = db.execute(
            sa.select(Usuario).where(sa.or_(Usuario.email == ADMIN_TESTE_EMAIL, Usuario.login == ADMIN_TESTE_EMAIL))
        ).scalars().first()
        assert u is not None, "admin de teste ausente — rode utils/bootstrap.py"
        return u.id_usuario
    finally:
        db.close()


@pytest.fixture
def db(admin_id, limpeza):
    """Session com um Login real (a FK exige) e o id da sessão em session.info — igual ao que
    get_current_user faz numa requisição."""
    s = SessionLocal()
    login = Login(id_usuario_fk=admin_id, dispositivo_logado="pytest", localizacao="127.0.0.1", navegador="pytest")
    s.add(login)
    s.commit()
    limpeza.insert(0, (Login, login.id_login))  # apagado por último
    s.info["id_login"] = login.id_login
    s.info["id_usuario"] = admin_id
    s.info["_id_login"] = login.id_login
    yield s
    s.close()


def _novo_tipo(db, limpeza, descricao=None):
    t = tipo_conta(descricao_conta=descricao or f"Aud {uuid.uuid4().hex[:8]}", natureza_conta=NaturezaEnum.Debito)
    db.add(t)
    db.commit()
    limpeza.append((tipo_conta, t.id_tipo_conta))
    return t


def _novo_clifor(db, limpeza):
    c = ClienteFornecedor(
        pessoafisica_juridica=True, cpf_cnpj=f"9{uuid.uuid4().int % 10**10:010d}", nome="Aud Clifor",
        tipo_clifor=TipoCliForEnum.Ambos,
    )
    db.add(c)
    db.commit()
    limpeza.append((ClienteFornecedor, c.id_clifor))
    return c


def _novo_usuario(db, limpeza):
    u = Usuario(
        nome="Aud Usuario", senha="HASH_ORIGINAL_NAO_PODE_VAZAR", perfil_de_acesso=AcessoEnum.Consulta,
        email=f"aud_{uuid.uuid4().hex[:10]}@teste.local",
    )
    db.add(u)
    db.commit()
    limpeza.append((Usuario, u.id_usuario))
    return u


# ------------------------------------------------------------------ I / U / D

def test_insert_gera_um_log_na_categoria_certa(db, limpeza):
    t = _novo_tipo(db, limpeza, "Aud Insert")
    logs = _logs(LogParametro, "tipo_conta", t.id_tipo_conta)
    assert [l.operacao for l in logs] == ["I"]
    depois = logs[0].mudancas["depois"]
    assert depois["descricao_conta"] == "Aud Insert"
    assert depois["natureza_conta"] == "Debito"  # Enum -> .value, sem acento
    assert logs[0].id_login_fk == db.info["id_login"]
    assert logs[0].id_usuario_fk == db.info["id_usuario"]
    assert logs[0].revertido_em is None


def test_update_guarda_so_o_campo_alterado_com_antes_e_depois(db, limpeza):
    t = _novo_tipo(db, limpeza, "Aud Antes")
    t.descricao_conta = "Aud Depois"
    db.commit()
    u = _logs(LogParametro, "tipo_conta", t.id_tipo_conta)[-1]
    assert u.operacao == "U"
    assert u.mudancas == {"descricao_conta": {"antes": "Aud Antes", "depois": "Aud Depois"}}


def test_atribuir_o_mesmo_valor_nao_gera_log(db, limpeza):
    t = _novo_tipo(db, limpeza, "Aud Igual")
    t.descricao_conta = "Aud Igual"
    db.commit()
    assert [l.operacao for l in _logs(LogParametro, "tipo_conta", t.id_tipo_conta)] == ["I"]


def test_enum_reatribuido_como_texto_com_o_mesmo_valor_nao_vira_mudanca(db, limpeza):
    """Caso real achado rodando o app: a rota reatribui natureza_conta como str; Enum != str para o ORM."""
    t = _novo_tipo(db, limpeza)
    t.natureza_conta = "Debito"
    t.descricao_conta = "Aud Enum Texto"
    db.commit()
    u = _logs(LogParametro, "tipo_conta", t.id_tipo_conta)[-1]
    assert list(u.mudancas) == ["descricao_conta"]


def test_delete_guarda_a_linha_inteira_em_antes(db, limpeza):
    t = _novo_tipo(db, limpeza, "Aud Delete")
    pk = t.id_tipo_conta
    db.delete(t)
    db.commit()
    d = _logs(LogParametro, "tipo_conta", pk)[-1]
    assert d.operacao == "D"
    assert d.mudancas["antes"]["descricao_conta"] == "Aud Delete"
    assert d.mudancas["antes"]["id_tipo_conta"] == pk


def test_objeto_expirado_pelo_commit_ainda_guarda_o_antes(db, limpeza):
    """expire_on_commit expira tudo a cada commit; sem active_history o 'antes' sumia."""
    t = _novo_tipo(db, limpeza, "Aud Expirado")
    db.expire(t)  # como depois de um commit
    t.descricao_conta = "Aud Expirado 2"
    db.commit()
    u = _logs(LogParametro, "tipo_conta", t.id_tipo_conta)[-1]
    assert u.mudancas["descricao_conta"] == {"antes": "Aud Expirado", "depois": "Aud Expirado 2"}


# ------------------------------------------------------------------ categorias

def test_cada_entidade_cai_na_sua_categoria(db, limpeza):
    c = _novo_clifor(db, limpeza)
    u = _novo_usuario(db, limpeza)
    assert _logs(LogCadastro, "clientefornecedor", c.id_clifor)
    assert _logs(LogUsuario, "usuario", u.id_usuario)
    assert not _logs(LogParametro, "clientefornecedor", c.id_clifor)


def test_login_vai_para_autenticacao_com_o_proprio_id_e_sem_dado_de_dispositivo(db):
    logs = _logs(LogAutenticacao, "login", db.info["id_login"])
    assert [l.operacao for l in logs] == ["I"]
    assert logs[0].id_login_fk == db.info["id_login"]  # o login é a sessão
    texto = str(logs[0].mudancas)
    assert "127.0.0.1" not in texto and "pytest" not in texto  # localização/dispositivo/navegador ficam fora


def test_logout_vira_update_em_autenticacao(db):
    from datetime import datetime
    login = db.get(Login, db.info["id_login"])
    login.data_logout = datetime.utcnow()
    db.commit()
    u = _logs(LogAutenticacao, "login", db.info["id_login"])[-1]
    assert u.operacao == "U" and "data_logout" in u.mudancas


def test_ordem_entre_categorias_segue_a_sequence_compartilhada(db, limpeza):
    t = _novo_tipo(db, limpeza)
    c = _novo_clifor(db, limpeza)
    p = _logs(LogParametro, "tipo_conta", t.id_tipo_conta)[0]
    q = _logs(LogCadastro, "clientefornecedor", c.id_clifor)[0]
    assert p.id < q.id
    assert p.timestamp <= q.timestamp


# ------------------------------------------------------------------ segredos e binários

def test_senha_nunca_aparece_no_log_e_a_troca_fica_marcada(db, limpeza):
    u = _novo_usuario(db, limpeza)
    ins = _logs(LogUsuario, "usuario", u.id_usuario)[0]
    assert "senha" not in ins.mudancas["depois"]
    assert ins.mudancas["depois"]["_omitidos"] == ["senha"]

    u.senha = "NOVO_HASH_SECRETO_XYZ"
    db.commit()
    troca = _logs(LogUsuario, "usuario", u.id_usuario)[-1]
    assert troca.mudancas == {"senha": {"alterado": True}}

    texto = _tudo_em_texto()
    assert "HASH_ORIGINAL_NAO_PODE_VAZAR" not in texto
    assert "NOVO_HASH_SECRETO_XYZ" not in texto


def test_comprovante_binario_fica_so_como_alterado(db, limpeza):
    t = _novo_tipo(db, limpeza)
    c = _novo_clifor(db, limpeza)
    from datetime import date
    l = Lancamento(
        id_usuario_fk_lancamento=db.info["id_usuario"], id_clifor_relacionado_fk=c.id_clifor,
        id_tipo_conta_fk=t.id_tipo_conta, valor=Decimal("10.10"), data_vencimento=date(2030, 1, 1),
        natureza_lancamento=NaturezaLancamentoEnum.Debito, comprovante=b"%PDF-conteudo-binario",
    )
    db.add(l)
    db.commit()
    limpeza.append((Lancamento, l.id_lancamento))
    ins = _logs(LogLancamento, "lancamento", l.id_lancamento)[0]
    assert ins.mudancas["depois"]["valor"] == "10.10"  # Decimal -> str, sem float
    assert ins.mudancas["depois"]["natureza_lancamento"] == "Debito"
    assert "comprovante" not in ins.mudancas["depois"]
    assert "comprovante" in ins.mudancas["depois"]["_omitidos"]

    l.comprovante = b"outro"
    db.commit()
    assert _logs(LogLancamento, "lancamento", l.id_lancamento)[-1].mudancas == {"comprovante": {"alterado": True}}
    assert "conteudo-binario" not in _tudo_em_texto()


# ------------------------------------------------------------------ colecao N:N

def test_mudanca_na_lista_de_clifors_da_parametrizacao_e_capturada(db, limpeza):
    t = _novo_tipo(db, limpeza)
    c1, c2 = _novo_clifor(db, limpeza), _novo_clifor(db, limpeza)
    p = Parametrizacao(nome="Aud Param", id_tipo_conta_fk=t.id_tipo_conta, valor=Decimal("5.00"))
    p.clifors = [c1]
    db.add(p)
    db.commit()
    limpeza.append((Parametrizacao, p.id_parametrizacao))
    ins = _logs(LogParametro, "parametrizacao", p.id_parametrizacao)[0]
    assert ins.mudancas["depois"]["clifors"] == [c1.id_clifor]

    p.clifors.append(c2)
    db.commit()
    u = _logs(LogParametro, "parametrizacao", p.id_parametrizacao)[-1]
    assert u.operacao == "U"
    assert u.mudancas == {"clifors": {"antes": [c1.id_clifor], "depois": sorted([c1.id_clifor, c2.id_clifor])}}


# ------------------------------------------------------------------ transação e sessão

def test_rollback_da_transacao_leva_o_log_junto(db):
    antes = _contagem()
    db.add(tipo_conta(descricao_conta="Aud Fantasma", natureza_conta=NaturezaEnum.Debito))
    db.flush()
    db.rollback()
    assert _contagem() == antes


def test_sem_login_na_sessao_grava_com_login_nulo_e_nao_levanta(limpeza):
    s = SessionLocal()
    try:
        t = tipo_conta(descricao_conta="Aud Sem Login", natureza_conta=NaturezaEnum.Debito)
        s.add(t)
        s.commit()
        limpeza.append((tipo_conta, t.id_tipo_conta))
        log = _logs(LogParametro, "tipo_conta", t.id_tipo_conta)[0]
        assert log.id_login_fk is None
    finally:
        s.close()


def test_leitura_nao_gera_log(db, limpeza):
    t = _novo_tipo(db, limpeza)
    antes = _contagem()
    db.get(tipo_conta, t.id_tipo_conta)
    db.execute(sa.select(tipo_conta)).all()
    assert _contagem() == antes


def _contagem():
    s = SessionLocal()
    try:
        return sum(s.execute(sa.select(sa.func.count()).select_from(L)).scalar() for L in TODAS_AS_TABELAS_DE_LOG)
    finally:
        s.close()
