from datetime import date, datetime
from typing import Any, List, Literal, Optional

from pydantic import BaseModel

Acao = Literal["criar", "editar", "apagar"]


class TotaisAcesso(BaseModel):
    acessos: int
    usuarios_ativos: int
    acoes: int
    nunca_acessaram: int


class RankingUsuario(BaseModel):
    id_usuario: int
    nome: str
    perfil: str
    acessos: int
    acoes: int
    tempo_segundos: int
    ultimo_acesso: Optional[datetime] = None


class RankingAcao(BaseModel):
    acao: Acao
    entidade: Optional[str] = None
    total: int


class AcessosPorDia(BaseModel):
    dia: date
    acessos: int


class UsuarioSemAcesso(BaseModel):
    id_usuario: int
    nome: str
    perfil: str


class ResumoAcessos(BaseModel):
    inicio: date
    fim: date
    totais: TotaisAcesso
    por_usuario: List[RankingUsuario]
    por_acao: List[RankingAcao]
    por_dia: List[AcessosPorDia]
    nunca_acessaram: List[UsuarioSemAcesso]


class SessaoAcesso(BaseModel):
    id_login: int
    id_usuario: int
    nome: str
    perfil: str
    data_login: datetime
    ultima_atividade: Optional[datetime] = None
    duracao_segundos: Optional[int] = None
    navegador: str
    ip: str
    qtd_acoes: int


class ListaAcessos(BaseModel):
    total: int
    itens: List[SessaoAcesso]


class AcaoSessao(BaseModel):
    timestamp: datetime
    acao: Acao
    entidade: Optional[str] = None
    id_entidade: Optional[int] = None
    descricao: Optional[str] = None


class AlteracaoSessao(BaseModel):
    timestamp: datetime
    operacao: Literal["I", "U", "D"]
    entidade: str
    id_entidade: str
    mudancas: Any


class TelaVisitada(BaseModel):
    tela: str
    rotulo: str
    entrada: datetime


class AcoesDaSessao(BaseModel):
    telas: List[TelaVisitada]
    acoes: List[AcaoSessao]
    alteracoes: List[AlteracaoSessao]


class EntradaTela(BaseModel):
    tela: Literal[
        "dashboard", "home", "usuarios", "clientes", "lancamentos", "tipo_conta",
        "parametrizacoes", "mes_status", "acessos", "backlog", "changelog",
    ]


class UsuarioAcessou(BaseModel):
    id_usuario: int
    nome: str
    perfil: str
    sessoes: int
    ultima_visita: datetime


class TelaAcessos(BaseModel):
    tela: str
    rotulo: str
    acessaram: List[UsuarioAcessou]
    nao_acessaram: List[UsuarioSemAcesso]


class AcessosPorTela(BaseModel):
    inicio: date
    fim: date
    telas: List[TelaAcessos]


class UsuarioResumo(BaseModel):
    id_usuario: int
    nome: str
    perfil: str
    ultimo_acesso: Optional[datetime] = None


class SessaoDoUsuario(AcoesDaSessao):
    id_login: int
    data_login: datetime
    ultima_atividade: Optional[datetime] = None
    duracao_segundos: Optional[int] = None
    navegador: str
    ip: str


class HistoricoUsuario(BaseModel):
    usuario: UsuarioResumo
    total_sessoes: int
    sessoes: List[SessaoDoUsuario]
