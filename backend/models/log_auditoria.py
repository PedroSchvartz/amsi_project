from sqlalchemy import BigInteger, CHAR, CheckConstraint, Column, ForeignKey, Index, Sequence, String, TIMESTAMP, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import declared_attr

from database import Base

# UMA sequence para as cinco tabelas: dá ordem total entre categorias (o rollback inverte por ela).
log_auditoria_seq = Sequence("log_auditoria_id_seq", metadata=Base.metadata)


class _LogAuditoria:
    """Desenho comum das tabelas de auditoria por categoria (ver tabelas_do_banco.txt)."""

    id = Column(BigInteger, log_auditoria_seq, primary_key=True)
    id_login_fk = Column(BigInteger, ForeignKey("login.id_login", ondelete="SET NULL"), nullable=True)
    id_usuario_fk = Column(BigInteger, ForeignKey("usuario.id_usuario", ondelete="SET NULL"), nullable=True)
    # clock_timestamp(): now() seria o início da transação (igual para tudo que ela grava).
    timestamp = Column(TIMESTAMP, nullable=False, server_default=func.clock_timestamp())
    operacao = Column(CHAR(1), nullable=False)  # I | U | D
    entidade = Column(String(50), nullable=False)  # nome da tabela
    id_entidade = Column(String(64), nullable=False)  # PK em texto (mes_status usa data)
    mudancas = Column(JSONB, nullable=False)
    revertido_em = Column(TIMESTAMP, nullable=True)  # preenchido pelo rollback (Fase 3)
    id_login_reversao_fk = Column(BigInteger, ForeignKey("login.id_login", ondelete="SET NULL"), nullable=True)
    id_log_revertido = Column(BigInteger, nullable=True)  # se nasceu de um rollback: a entrada que reverteu

    @declared_attr
    def __table_args__(cls):
        t = cls.__tablename__
        return (
            CheckConstraint("operacao IN ('I', 'U', 'D')", name=f"ck_{t}_operacao"),
            Index(f"idx_{t}_login", "id_login_fk", "id"),
            Index(f"idx_{t}_entidade", "entidade", "id_entidade", "id"),
            Index(f"idx_{t}_ts", "timestamp"),
        )


class LogLancamento(_LogAuditoria, Base):
    __tablename__ = "log_lancamento"


class LogCadastro(_LogAuditoria, Base):
    __tablename__ = "log_cadastro"


class LogUsuario(_LogAuditoria, Base):
    __tablename__ = "log_usuario"


class LogParametro(_LogAuditoria, Base):
    __tablename__ = "log_parametro"


class LogAutenticacao(_LogAuditoria, Base):
    """Só registro: login/logout/emissão de token de senha. Sem rollback."""

    __tablename__ = "log_autenticacao"


CATEGORIAS = {
    "lancamento": LogLancamento,
    "cadastro": LogCadastro,
    "usuario": LogUsuario,
    "parametro": LogParametro,
    "autenticacao": LogAutenticacao,
}
