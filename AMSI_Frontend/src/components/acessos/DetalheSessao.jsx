import { fmtHora, rotuloAcao, nomeEntidade } from './util';

const VERBO = { I: 'Criou', U: 'Alterou', D: 'Apagou' };

// O que uma sessão fez: telas visitadas, ações e campos alterados. Usado na lista de sessões e na linha do tempo por usuário.
function DetalheSessao({ telas = [], acoes = [], alteracoes = [] }) {
	if (telas.length === 0 && acoes.length === 0 && alteracoes.length === 0) {
		return <p className="ac-muted">Nada registrado nesta sessão: ela não abriu telas rastreadas nem gravou dados.</p>;
	}
	return (
		<>
			{telas.length > 0 && (
				<>
					<h3 className="ac-detalhe__sub ac-detalhe__sub--primeiro">Telas visitadas</h3>
					<ul className="ac-telas">
						{telas.map((t) => (
							<li key={t.tela} className="ac-tela-chip">
								{t.rotulo} <time>{fmtHora(t.entrada)}</time>
							</li>
						))}
					</ul>
				</>
			)}
			{acoes.length > 0 && (
				<>
					<h3 className="ac-detalhe__sub">Ações</h3>
					<ul className="ac-linha-do-tempo">
						{acoes.map((a, i) => (
							<li key={i}>
								<time>{fmtHora(a.timestamp)}</time> <strong>{rotuloAcao(a.acao, a.entidade)}</strong>
								{a.id_entidade ? <span className="ac-muted"> #{a.id_entidade}</span> : null}
								<span className="ac-muted ac-codigo"> {a.descricao}</span>
							</li>
						))}
					</ul>
				</>
			)}
			{alteracoes.length > 0 && (
				<>
					<h3 className="ac-detalhe__sub">Campos alterados</h3>
					<ul className="ac-linha-do-tempo">
						{alteracoes.map((a, i) => (
							<li key={i}>
								<time>{fmtHora(a.timestamp)}</time>{' '}
								<strong>
									{VERBO[a.operacao]} {nomeEntidade(a.entidade)} #{a.id_entidade}
								</strong>
								{a.operacao === 'U' && (
									<ul className="ac-campos">
										{Object.entries(a.mudancas).map(([campo, v]) => (
											<li key={campo}>
												{campo}:{' '}
												{v.alterado ? (
													<em>alterado (valor não registrado)</em>
												) : (
													<>
														<span className="ac-antes">{String(v.antes ?? '—')}</span> → <span>{String(v.depois ?? '—')}</span>
													</>
												)}
											</li>
										))}
									</ul>
								)}
							</li>
						))}
					</ul>
				</>
			)}
		</>
	);
}

export default DetalheSessao;
