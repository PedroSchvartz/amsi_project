from sqlalchemy import Column, BigInteger, String, TIMESTAMP, ForeignKey, UniqueConstraint, Index, text
from database import Base


class AcessoTela(Base):
    """Primeira entrada de uma sessão de login numa tela (ver tabelas_do_banco.txt)."""
    __tablename__ = "acesso_tela"
    __table_args__ = (
        UniqueConstraint("id_login_fk", "tela"),
        Index("idx_acesso_tela_tela", "tela", "entrada"),
        Index("idx_acesso_tela_usuario", "id_usuario_fk", "entrada"),
    )

    id_acesso_tela = Column(BigInteger, primary_key=True, autoincrement=True)
    id_login_fk    = Column(BigInteger, ForeignKey("login.id_login", ondelete="SET NULL"), nullable=True)
    id_usuario_fk  = Column(BigInteger, ForeignKey("usuario.id_usuario", ondelete="SET NULL"), nullable=True)
    tela           = Column(String(40), nullable=False)
    entrada        = Column(TIMESTAMP, nullable=False, server_default=text("clock_timestamp()"))
