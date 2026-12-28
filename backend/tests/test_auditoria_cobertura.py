"""Guarda da auditoria: nada novo entra no banco sem passar (ou sem justificativa) pela captura.

Dois furos que o evento de mapper NÃO vê: model sem regra e escrita em massa fora do ORM.
Este arquivo transforma os dois em falha de teste em vez de buraco silencioso.
"""
import re
from pathlib import Path

import pytest
from sqlalchemy.orm import configure_mappers

import main  # noqa: F401  (importa todos os models e liga a captura)
from database import Base
from utils.auditoria import ISENTOS, REGRAS

RAIZ = Path(__file__).resolve().parent.parent


def test_todo_model_tem_regra_de_auditoria_ou_isencao_justificada():
    configure_mappers()
    nomes_com_regra = {m.__name__ for m in REGRAS}
    sem_cobertura = sorted(
        m.class_.__name__ for m in Base.registry.mappers
        if m.class_.__name__ not in nomes_com_regra and m.class_.__name__ not in ISENTOS
    )
    assert not sem_cobertura, (
        f"Model(s) sem auditoria: {sem_cobertura}. Adicione em REGRAS (utils/auditoria.py) "
        "ou em ISENTOS com o motivo."
    )
    assert all(ISENTOS.values()), "toda isenção precisa de motivo"


def test_colunas_sensiveis_declaradas_existem_no_model():
    for model, regra in REGRAS.items():
        colunas = {a.key for a in model.__mapper__.column_attrs}
        inexistentes = (regra.sensiveis | regra.omitidas) - colunas
        assert not inexistentes, f"{model.__name__}: coluna(s) {inexistentes} não existem (renomeada? o segredo voltaria ao log)"


# Escrita em massa (query.update/delete) escapa dos eventos. Só estas são aceitas, com motivo.
# (arquivo, model)  -> motivo
BULK_ACEITO = {
    ("utils/senha_token.py", "SenhaToken"): "invalida tokens antigos ao emitir novo (autenticação é só registro, sem rollback); a emissão do novo é capturada",
    ("routes/usuario.py", "SenhaToken"): "hard delete de usuário (dev-only, fora do OpenAPI): apaga lixo de token",
    ("routes/usuario.py", "Lancamento"): "hard delete de usuário: reatribui FKs; o hard delete é IRREVERSÍVEL por definição",
    ("routes/usuario.py", "LogAtividade"): "hard delete de usuário: anula FK em log",
    ("routes/usuario.py", "Login"): "hard delete de usuário: a sessão some; logs apontam com SET NULL",
}
NAO_AUDITADOS = {"TokenAtivo"}  # ver ISENTOS
# Ferramentas de dev/demo/seed rodam fora de requisição e apagam/recriam dados de propósito.
FORA_DA_VARREDURA = {"utils/dados_demo.py", "utils/seed.py", "utils/bootstrap.py", "utils/auditoria.py"}

PADRAO = re.compile(r"\bdb\.query\(\s*(\w+)\s*\)(?:\s*\\?\s*\.\w+\((?:[^()]|\([^()]*\))*\))*?\s*\\?\s*\.(delete|update)\(", re.S)


def _varrer():
    achados = set()
    for pasta in ("routes", "auth", "utils"):
        for arq in (RAIZ / pasta).rglob("*.py"):
            rel = arq.relative_to(RAIZ).as_posix()
            if rel in FORA_DA_VARREDURA:
                continue
            for m in PADRAO.finditer(arq.read_text(encoding="utf-8")):
                if m.group(1) not in NAO_AUDITADOS:
                    achados.add((rel, m.group(1)))
    return achados


def test_nenhuma_escrita_em_massa_nova_fora_da_lista_aceita():
    novos = sorted(_varrer() - set(BULK_ACEITO))
    assert not novos, (
        f"Escrita em massa fora do ORM em {novos}: não gera log de auditoria. "
        "Carregue o objeto e use db.delete/atributo, ou aceite explicitamente em BULK_ACEITO com motivo."
    )


def test_a_varredura_enxerga_o_que_a_lista_aceita():
    """Se a regex parar de achar o hard delete, a guarda acima viraria falso verde."""
    assert set(BULK_ACEITO) <= _varrer()
