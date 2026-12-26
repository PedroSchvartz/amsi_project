import re
from datetime import date, datetime
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth.dependencies import exige_admin, get_current_user
from database import get_db
from models.mes_status import MesStatus
from schemas.mes_status import MesStatusResponse, MesStatusUpdate

router = APIRouter(prefix="/mes-status", tags=["Status do mês"])

STATUS_PADRAO = "em_analise"
_RE_COMPETENCIA = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


def _parse_competencia(valor: str) -> date:
    """'AAAA-MM' -> dia 1 do mês. 400 se o formato for inválido."""
    m = _RE_COMPETENCIA.match(valor)
    if not m:
        raise HTTPException(status_code=400, detail="Competência inválida. Use o formato AAAA-MM.")
    return date(int(m.group(1)), int(m.group(2)), 1)


@router.get("/", response_model=List[MesStatusResponse])
def listar_meses(db: Session = Depends(get_db), _=Depends(exige_admin)):
    """Meses com status cadastrado, do mais recente ao mais antigo (tela de Parâmetros)."""
    return db.query(MesStatus).order_by(MesStatus.competencia.desc()).all()


@router.get("/{competencia}", response_model=MesStatusResponse)
def obter_mes(competencia: str, db: Session = Depends(get_db), _=Depends(get_current_user)):
    """Status de um mês (qualquer perfil logado: o dashboard mostra a tag).
    Mês sem cadastro volta como 'em_analise' com definido=False."""
    dia = _parse_competencia(competencia)
    reg = db.query(MesStatus).filter(MesStatus.competencia == dia).first()
    if not reg:
        return MesStatusResponse(competencia=dia, status=STATUS_PADRAO, definido=False)
    return reg


@router.put("/{competencia}", response_model=MesStatusResponse)
def definir_mes(
    competencia: str,
    dados: MesStatusUpdate,
    db: Session = Depends(get_db),
    admin=Depends(exige_admin),
):
    """Cria ou atualiza o status do mês (upsert). Só Admin."""
    dia = _parse_competencia(competencia)
    reg = db.query(MesStatus).filter(MesStatus.competencia == dia).first()
    if not reg:
        reg = MesStatus(competencia=dia)
        db.add(reg)
    reg.status = dados.status
    reg.atualizado_em = datetime.now()
    reg.id_usuario_fk = admin.id_usuario
    db.commit()
    db.refresh(reg)
    return reg


@router.delete("/{competencia}")
def remover_mes(competencia: str, db: Session = Depends(get_db), _=Depends(exige_admin)):
    """Remove o cadastro do mês (volta ao padrão 'em_analise'). Só Admin."""
    dia = _parse_competencia(competencia)
    reg = db.query(MesStatus).filter(MesStatus.competencia == dia).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Mês sem status cadastrado")
    db.delete(reg)
    db.commit()
    return {"mensagem": "Status do mês removido com sucesso"}
