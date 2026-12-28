"""Captura de auditoria por categoria, com diff por campo (Fase 2).

Como funciona (decisões e porquês: skill `auditoria-e-rollback` e docs/planos/auditoria-rollback-por-sessao.md):
- Eventos de mapper (after_insert/update/delete) escrevem o log com `connection.execute(insert(...))`,
  dentro do flush => MESMA transação da mudança (falhou uma, some a outra) e sem recursão de eventos.
- O id da sessão de login chega por `session.info["id_login"]`, preenchido em get_current_user.
  Sem login (cadastro público, scripts): grava com login NULL — nunca levanta erro.
- Formato de `mudancas`:  U {"campo": {"antes": x, "depois": y}}  |  I {"depois": {linha}}  |  D {"antes": {linha}}
  Campo sensível/binário NUNCA tem valor: U => {"campo": {"alterado": true}}; I/D => omitido + "_omitidos".
- NÃO capturado (limite conhecido): escrita fora do ORM (query.update/delete, SQL cru), cascata/trigger do
  banco. A lista de exceções é guardada por tests/test_auditoria_cobertura.py.
"""
import enum
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session, configure_mappers, object_session

from models.cliente_fornecedor import ClienteFornecedor
from models.contato import Contato
from models.endereco import Endereco
from models.lancamento import Lancamento
from models.log_auditoria import LogAutenticacao, LogCadastro, LogLancamento, LogParametro, LogUsuario
from models.login import Login
from models.mes_status import MesStatus
from models.parametrizacao import Parametrizacao
from models.senha_token import SenhaToken
from models.tipo_conta import tipo_conta
from models.usuario import Usuario


@dataclass(frozen=True)
class Regra:
    log: type
    sensiveis: frozenset = frozenset()  # valor nunca vai ao log; mudança vira {"alterado": true}
    omitidas: frozenset = frozenset()  # fora do log, sem marca (dado pessoal que a própria tabela já guarda)
    colecoes: tuple = field(default_factory=tuple)  # relações N:N registradas como lista de ids


def _f(*nomes):
    return frozenset(nomes)


REGRAS: dict[type, Regra] = {
    Lancamento: Regra(LogLancamento, sensiveis=_f("comprovante")),
    ClienteFornecedor: Regra(LogCadastro),
    Endereco: Regra(LogCadastro),
    Contato: Regra(LogCadastro),
    Usuario: Regra(LogUsuario, sensiveis=_f("senha")),
    tipo_conta: Regra(LogParametro),
    Parametrizacao: Regra(LogParametro, colecoes=("clifors",)),
    MesStatus: Regra(LogParametro),
    Login: Regra(LogAutenticacao, omitidas=_f("dispositivo_logado", "localizacao", "navegador", "ultima_interacao")),
    SenhaToken: Regra(LogAutenticacao, sensiveis=_f("token_hash")),
}

# Mapeados de propósito FORA da auditoria (o meta-teste exige motivo para cada um).
ISENTOS = {
    "AcessoTela": "visita a tela (telemetria de acesso), não é dado de negócio: sem diff nem rollback",
    "TokenAtivo": "sessão efêmera, renovada a cada requisição (ruído); o vínculo com o login já está em Login",
    "LogAtividade": "é um log (o de rota, mantido como está)",
    "LogLancamento": "é um log", "LogCadastro": "é um log", "LogUsuario": "é um log",
    "LogParametro": "é um log", "LogAutenticacao": "é um log",
}

_ativo = False


def _val(v):
    if isinstance(v, (datetime, date, time)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return str(v)  # nunca float: perderia precisão
    if isinstance(v, enum.Enum):
        return v.value
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (bytes, bytearray, memoryview)):
        return None
    return v


def _colunas(st, regra):
    return [a for a in st.mapper.column_attrs if a.key not in regra.omitidas]


def _ids(colecao):
    return sorted(getattr(o, inspect(o).mapper.primary_key[0].key) for o in colecao)


def _linha(obj, regra):
    """Linha completa (I: 'depois'; D: 'antes'). Só o que já está carregado: ler atributo expirado
    dentro do flush dispararia SELECT (o before_flush recarrega o que falta nos objetos a apagar)."""
    st = inspect(obj)
    out, omitidos = {}, []
    for a in _colunas(st, regra):
        if a.key in regra.sensiveis:
            omitidos.append(a.key)
        elif a.key in st.dict:
            out[a.key] = _val(st.dict[a.key])
    for nome in regra.colecoes:
        if nome in st.dict:
            out[nome] = _ids(st.dict[nome])
    if omitidos:
        out["_omitidos"] = omitidos
    return out


def _diff(obj, regra):
    st = inspect(obj)
    out = {}
    for a in _colunas(st, regra):
        h = st.attrs[a.key].history
        if not h.has_changes():
            continue
        if a.key in regra.sensiveis:
            out[a.key] = {"alterado": True}
            continue
        d = {"depois": _val(h.added[0]) if h.added else None}
        if h.deleted:  # sem 'antes' => irreversível (a skill explica quando acontece)
            d["antes"] = _val(h.deleted[0])
            if d["antes"] == d["depois"]:  # ex.: enum reatribuído como str ("Debito") — mesmo valor, não é mudança
                continue
        out[a.key] = d
    for nome in regra.colecoes:
        h = st.attrs[nome].history
        if h.has_changes():
            out[nome] = {"antes": _ids([*h.unchanged, *h.deleted]), "depois": _ids([*h.unchanged, *h.added])}
    return out


def _grava(connection, obj, operacao, mudancas):
    regra = REGRAS[type(obj)]
    st = inspect(obj)
    pk = st.mapper.primary_key_from_instance(obj)[0]
    sess = object_session(obj)
    info = sess.info if sess is not None else {}
    id_login = info.get("id_login")
    id_usuario = info.get("id_usuario")
    if isinstance(obj, Login):  # o login É a sessão (e, apagado, não pode ser referenciado)
        id_login = None if operacao == "D" else obj.id_login
        id_usuario = obj.id_usuario_fk if id_usuario is None else id_usuario
    connection.execute(
        sa.insert(regra.log.__table__).values(
            id_login_fk=id_login,
            id_usuario_fk=id_usuario,
            operacao=operacao,
            entidade=st.mapper.local_table.name,
            id_entidade=str(pk),
            mudancas=mudancas,
        )
    )


def _ao_inserir(mapper, connection, obj):
    _grava(connection, obj, "I", {"depois": _linha(obj, REGRAS[type(obj)])})


def _ao_atualizar(mapper, connection, obj):
    mudancas = _diff(obj, REGRAS[type(obj)])
    if mudancas:  # reatribuir o mesmo valor dispara o evento com diff vazio
        _grava(connection, obj, "U", mudancas)


def _ao_apagar(mapper, connection, obj):
    _grava(connection, obj, "D", {"antes": _linha(obj, REGRAS[type(obj)])})


def _antes_do_flush(session, flush_context, instances):
    # D precisa da linha inteira: recarrega o que estiver expirado ANTES de apagar.
    for obj in session.deleted:
        if type(obj) in REGRAS and (faltam := inspect(obj).unloaded):
            session.refresh(obj, attribute_names=[k for k in faltam if k in inspect(obj).mapper.column_attrs.keys()])


def ativar():
    """Liga a captura. Idempotente; chamar depois de importar todos os models (main.py)."""
    global _ativo
    if _ativo:
        return
    configure_mappers()
    for model in REGRAS:
        event.listen(model, "after_insert", _ao_inserir)
        event.listen(model, "after_update", _ao_atualizar)
        event.listen(model, "after_delete", _ao_apagar)
        # Sem isso o 'antes' some quando o atributo está expirado (expire_on_commit a cada commit).
        for a in model.__mapper__.column_attrs:
            if not a.columns[0].primary_key:
                getattr(model, a.key).impl.active_history = True
    event.listen(Session, "before_flush", _antes_do_flush)
    _ativo = True
