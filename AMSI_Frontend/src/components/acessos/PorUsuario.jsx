import { useState, useEffect } from 'react';
import { getAcessosDoUsuario } from '../../services/api';
import DetalheSessao from './DetalheSessao';
import { fmtDataHora, fmtDuracao, resumirNavegador } from './util';

const POR_CARGA = 10;

// Eixo "Por usuário": linha do tempo de todas as sessões (da mais recente à mais antiga), cada uma recolhível.
function PorUsuario({ usuarios, id, onMudarId, inicio, fim, periodoValido }) {
	const [usarPeriodo, setUsarPeriodo] = useState(false);
	const [modo, setModo] = useState('todas'); // 'ultima' | 'todas'
	const [dados, setDados] = useState(null);
	const [sessoes, setSessoes] = useState([]);
	const [abertas, setAbertas] = useState(new Set());
	const [carregando, setCarregando] = useState(false);
	const [carregandoMais, setCarregandoMais] = useState(false);
	const [erro, setErro] = useState(false);
	const [tentativa, setTentativa] = useState(0);

	const limitar = usarPeriodo && periodoValido;
	const filtroPeriodo = limitar ? { inicio, fim } : {};

	useEffect(() => {
		if (!id) return;
		let cancelado = false;
		setCarregando(true);
		setErro(false);
		setDados(null);
		getAcessosDoUsuario(id, { ...(limitar ? { inicio, fim } : {}), limit: POR_CARGA, offset: 0 })
			.then((r) => {
				if (cancelado) return;
				setDados(r);
				setSessoes(r.sessoes);
				setAbertas(new Set(r.sessoes.slice(0, 1).map((s) => s.id_login)));
			})
			.catch(() => !cancelado && setErro(true))
			.finally(() => !cancelado && setCarregando(false));
		return () => {
			cancelado = true;
		};
	}, [id, limitar, inicio, fim, tentativa]);

	const carregarMais = async () => {
		setCarregandoMais(true);
		try {
			const r = await getAcessosDoUsuario(id, { ...filtroPeriodo, limit: POR_CARGA, offset: sessoes.length });
			setSessoes((s) => [...s, ...r.sessoes]);
		} catch {
			setErro(true);
		} finally {
			setCarregandoMais(false);
		}
	};

	const alternar = (idLogin) =>
		setAbertas((a) => {
			const n = new Set(a);
			if (n.has(idLogin)) n.delete(idLogin);
			else n.add(idLogin);
			return n;
		});

	const mostrarUltima = () => {
		setModo('ultima');
		if (sessoes[0]) setAbertas((a) => new Set(a).add(sessoes[0].id_login));
	};

	const visiveis = modo === 'ultima' ? sessoes.slice(0, 1) : sessoes;
	const usuario = dados?.usuario;

	return (
		<div aria-busy={carregando}>
			<div className="ac-filtros ac-filtros--usuario">
				<div className="ac-campo ac-campo--seletor">
					<label htmlFor="ac-sel-usuario">Ver usuário</label>
					<select id="ac-sel-usuario" value={id} onChange={(e) => onMudarId(e.target.value)}>
						<option value="">Escolha um usuário…</option>
						{usuarios.map((u) => (
							<option key={u.id_usuario} value={u.id_usuario}>
								{u.nome}
							</option>
						))}
					</select>
				</div>
				<label className="ac-check">
					<input type="checkbox" checked={usarPeriodo} onChange={(e) => setUsarPeriodo(e.target.checked)} />
					Só o período selecionado acima
				</label>
			</div>

			{!id ? (
				<p className="ac-vazio">Escolha um usuário para ver quando ele entrou, que telas abriu e o que alterou.</p>
			) : erro ? (
				<p className="ac-erro" role="alert">
					Não foi possível carregar o histórico deste usuário.{' '}
					<button type="button" className="ac-botao-texto" onClick={() => setTentativa((t) => t + 1)}>
						Tentar de novo
					</button>
				</p>
			) : !dados ? (
				<p className="ac-muted">{carregando ? 'Carregando…' : ''}</p>
			) : (
				<>
					<div className="ac-usuario-cab">
						<div>
							<strong className="ac-usuario-cab__nome">{usuario.nome}</strong> <span className="ac-muted">· {usuario.perfil}</span>
							<p className="ac-muted">
								Último acesso: {fmtDataHora(usuario.ultimo_acesso)} · {dados.total_sessoes} {dados.total_sessoes === 1 ? 'sessão' : 'sessões'}
								{limitar ? ' no período' : ' no total'}
							</p>
						</div>
						<div className="ac-chips" role="group" aria-label="O que mostrar">
							<button type="button" className={`ac-chip${modo === 'ultima' ? ' ac-chip--ativo' : ''}`} aria-pressed={modo === 'ultima'} onClick={mostrarUltima}>
								Última vez
							</button>
							<button type="button" className={`ac-chip${modo === 'todas' ? ' ac-chip--ativo' : ''}`} aria-pressed={modo === 'todas'} onClick={() => setModo('todas')}>
								Todas as vezes
							</button>
						</div>
					</div>

					{sessoes.length === 0 ? (
						<p className="ac-vazio">
							{usuario.nome} não tem sessões {limitar ? 'neste período. Desmarque “Só o período selecionado” para ver o histórico inteiro.' : 'registradas: ainda não entrou no sistema.'}
						</p>
					) : (
						<ol className="ac-sessoes">
							{visiveis.map((s) => {
								const aberta = abertas.has(s.id_login);
								return (
									<li key={s.id_login} className="ac-sessao">
										<button type="button" className="ac-sessao__cab" aria-expanded={aberta} onClick={() => alternar(s.id_login)}>
											<i className={`bi ${aberta ? 'bi-chevron-up' : 'bi-chevron-down'}`} aria-hidden="true" />
											<span className="ac-sessao__quando">{fmtDataHora(s.data_login)}</span>
											<span className="ac-muted">
												{fmtDuracao(s.duracao_segundos)} · {resumirNavegador(s.navegador)} · {s.telas.length} {s.telas.length === 1 ? 'tela' : 'telas'} · {s.acoes.length} {s.acoes.length === 1 ? 'ação' : 'ações'}
											</span>
										</button>
										{aberta && (
											<div className="ac-sessao__corpo">
												<DetalheSessao telas={s.telas} acoes={s.acoes} alteracoes={s.alteracoes} />
											</div>
										)}
									</li>
								);
							})}
						</ol>
					)}

					{modo === 'todas' && sessoes.length < dados.total_sessoes && (
						<button type="button" className="ac-botao ac-botao--mais" disabled={carregandoMais} onClick={carregarMais}>
							{carregandoMais ? 'Carregando…' : `Carregar mais (${sessoes.length} de ${dados.total_sessoes})`}
						</button>
					)}
				</>
			)}
		</div>
	);
}

export default PorUsuario;
