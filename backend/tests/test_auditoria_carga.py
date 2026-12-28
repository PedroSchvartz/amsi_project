"""Concorrência e lote da captura de auditoria (lacunas medidas à parte: ver plano, Fase 2)."""
import uuid
from concurrent.futures import ThreadPoolExecutor

import sqlalchemy as sa

from database import SessionLocal
from models.log_auditoria import LogParametro
from models.tipo_conta import NaturezaEnum, tipo_conta


def _um_ciclo(i):
    """Sessão própria por thread: cria, edita e apaga; devolve (pk, login_marcado)."""
    db = SessionLocal()
    try:
        db.info["id_login"] = None
        t = tipo_conta(descricao_conta=f"Conc {uuid.uuid4().hex[:8]}", natureza_conta=NaturezaEnum.Debito)
        db.add(t)
        db.commit()
        pk = t.id_tipo_conta
        t.descricao_conta = f"Conc2 {pk}"
        db.commit()
        db.delete(t)
        db.commit()
        return pk
    finally:
        db.close()


def test_escritas_concorrentes_nao_perdem_nem_duplicam_log_e_ids_sao_unicos():
    with ThreadPoolExecutor(max_workers=8) as ex:
        pks = list(ex.map(_um_ciclo, range(40)))
    db = SessionLocal()
    try:
        linhas = db.execute(
            sa.select(LogParametro.id, LogParametro.id_entidade, LogParametro.operacao)
            .where(LogParametro.entidade == "tipo_conta", LogParametro.id_entidade.in_([str(p) for p in pks]))
        ).all()
    finally:
        db.close()
    assert len(linhas) == 40 * 3  # I, U, D de cada ciclo — nenhum perdido, nenhum duplicado
    assert len({l.id for l in linhas}) == len(linhas)  # ids da sequence compartilhada sem colisão
    for pk in pks:
        assert sorted(l.operacao for l in linhas if l.id_entidade == str(pk)) == ["D", "I", "U"]


def test_apagar_muitos_objetos_de_uma_vez_registra_todos_com_linha_completa():
    db = SessionLocal()
    try:
        objs = [tipo_conta(descricao_conta=f"Lote {uuid.uuid4().hex[:8]}", natureza_conta=NaturezaEnum.Debito) for _ in range(200)]
        db.add_all(objs)
        db.commit()
        pks = [o.id_tipo_conta for o in objs]
        # commit expirou tudo: o before_flush precisa recarregar antes do D (senão 'antes' sairia vazio)
        for o in objs:
            db.delete(o)
        db.commit()
        logs = db.execute(
            sa.select(LogParametro).where(LogParametro.entidade == "tipo_conta", LogParametro.operacao == "D",
                                          LogParametro.id_entidade.in_([str(p) for p in pks]))
        ).scalars().all()
        assert len(logs) == 200
        assert all(l.mudancas["antes"].get("descricao_conta", "").startswith("Lote ") for l in logs)
    finally:
        db.close()
