from sqlalchemy import Column, BigInteger, Date, DateTime, String, ForeignKey, CheckConstraint, func
from database import Base


class MesStatus(Base):
    """Situacao informativa de um mes (fechado / em analise). Uma linha por mes,
    chaveada pelo dia 1. Mes sem linha = 'em_analise' (decidido na rota)."""
    __tablename__ = "mes_status"
    __table_args__ = (CheckConstraint("status IN ('fechado', 'em_analise')", name="ck_mes_status_status"),)

    competencia = Column(Date, primary_key=True)
    status = Column(String(20), nullable=False)
    atualizado_em = Column(DateTime, nullable=False, server_default=func.now())
    id_usuario_fk = Column(BigInteger, ForeignKey("usuario.id_usuario", ondelete="SET NULL"), nullable=True)
