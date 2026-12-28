import { useState, useEffect } from 'react';
import { getAcessosPorTela } from '../../services/api';
import { fmtDataHora } from './util';

// Eixo "Por tela": quem abriu e quem nunca abriu cada tela no período. Clicar num nome abre o eixo "Por usuário".
function PorTela({ inicio, fim, periodoValido, onVerUsuario }) {
	const [dados, setDados] = useState(null);
	const [carregando, setCarregando] = useState(true);
	const [erro, setErro] = useState(false);
	const [tentativa, setTentativa] = useState(0);
	const [slug, setSlug] = useState('');

	useEffect(() => {
		if (!periodoValido) return;
		let cancelado = false;
		setCarregando(true);
		setErro(false);
		getAcessosPorTela({ inicio, fim })
			.then((r) => !cancelado && setDados(r))
			.catch(() => !cancelado && setErro(true))
			.finally(() => !cancelado && setCarregando(false));
		return () => {
			cancelado = true;
		};
	}, [inicio, fim, periodoValido, tentativa]);

	if (!periodoValido) return <p className="ac-vazio">Corrija o período acima para ver quem acessou cada tela.</p>;
	if (erro) {
		return (
			<p className="ac-erro" role="alert">
				Não foi possível carregar os acessos por tela.{' '}
				<button type="button" className="ac-botao-texto" onClick={() => setTentativa((t) => t + 1)}>
					Tentar de novo
				</button>
			</p>
		);
	}
	if (!dados) return <p className="ac-muted">{carregando ? 'Carregando…' : ''}</p>;

	const telas = dados.telas || [];
	// Sem escolha do usuário, abre a tela mais visitada (a primeira da lista pode estar vazia e a tela parecer quebrada).
	const maisVisitada = telas.reduce((m, t) => (t.acessaram.length > (m?.acessaram.length ?? -1) ? t : m), null);
	const atual = telas.find((t) => t.tela === slug) || maisVisitada;
	if (!atual) return <p className="ac-vazio">Nenhuma tela rastreada ainda. As visitas passam a aparecer a partir do próximo acesso dos usuários.</p>;

	return (
		<div aria-busy={carregando}>
			<div className="ac-campo ac-campo--seletor">
				<label htmlFor="ac-sel-tela">Escolha a tela</label>
				<select id="ac-sel-tela" value={atual.tela} onChange={(e) => setSlug(e.target.value)}>
					{telas.map((t) => (
						<option key={t.tela} value={t.tela}>
							{t.rotulo}
						</option>
					))}
				</select>
			</div>

			<div className="ac-duas-listas">
				<section aria-labelledby="ac-acessaram-t">
					<h3 id="ac-acessaram-t" className="ac-subtitulo">
						Acessaram ({atual.acessaram.length})
					</h3>
					{atual.acessaram.length === 0 ? (
						<p className="ac-vazio">Ninguém abriu “{atual.rotulo}” neste período. Amplie as datas para ver visitas mais antigas.</p>
					) : (
						<ul className="ac-pessoas">
							{atual.acessaram.map((u) => (
								<li key={u.id_usuario}>
									<button type="button" className="ac-usuario-btn" onClick={() => onVerUsuario(u.id_usuario)} title="Ver o histórico deste usuário">
										{u.nome}
									</button>
									<span className="ac-muted ac-perfil">{u.perfil}</span>
									<span className="ac-muted">
										{u.sessoes} {u.sessoes === 1 ? 'sessão' : 'sessões'} · última visita {fmtDataHora(u.ultima_visita)}
									</span>
								</li>
							))}
						</ul>
					)}
				</section>

				<section aria-labelledby="ac-nao-acessaram-t">
					<h3 id="ac-nao-acessaram-t" className="ac-subtitulo">
						Não acessaram ({atual.nao_acessaram.length})
					</h3>
					{atual.nao_acessaram.length === 0 ? (
						<p className="ac-vazio">Todos os usuários ativos já abriram “{atual.rotulo}” neste período.</p>
					) : (
						<ul className="ac-pessoas ac-pessoas--linha">
							{atual.nao_acessaram.map((u) => (
								<li key={u.id_usuario}>
									<button type="button" className="ac-usuario-btn" onClick={() => onVerUsuario(u.id_usuario)} title="Ver o histórico deste usuário">
										{u.nome}
									</button>
									<span className="ac-muted ac-perfil">{u.perfil}</span>
								</li>
							))}
						</ul>
					)}
				</section>
			</div>
		</div>
	);
}

export default PorTela;
