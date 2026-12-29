import { useState, useEffect, useMemo, useRef, Fragment } from 'react';
import { getAcessosResumo, getAcessos, getAcoesDaSessao, getUsers } from '../services/api';
import { useToast } from '../components/ToastStack.jsx';
import DetalheSessao from '../components/acessos/DetalheSessao.jsx';
import PorTela from '../components/acessos/PorTela.jsx';
import PorUsuario from '../components/acessos/PorUsuario.jsx';
import { ENTIDADES, rotuloAcao, dois, fmtDataHora, fmtDuracao, resumirNavegador } from '../components/acessos/util.js';
import '../styles/acessos.css';

export { fmtDuracao, resumirNavegador };

const POR_PAGINA = 25;
const MAX_DIAS_GRAFICO = 120;

const FILTRO_ENTIDADES = ['lancamento', 'clifor', 'usuario', 'tipo_conta', 'endereco', 'contato', 'mes_status'];
const ORDENACOES = [
	['acessos', 'Acessos'],
	['acoes', 'Ações'],
	['tempo_segundos', 'Tempo de uso'],
	['ultimo_acesso', 'Último acesso']
];
const PRESETS = [
	[7, 'Últimos 7 dias'],
	[30, 'Últimos 30 dias'],
	[90, 'Últimos 90 dias']
];

const semAcesso = (n) => (n === 1 ? '1 usuário nunca acessou o sistema' : `${n} usuários nunca acessaram o sistema`);
const paraIso = (d) => `${d.getFullYear()}-${dois(d.getMonth() + 1)}-${dois(d.getDate())}`;
const diasAtras = (n) => {
	const d = new Date();
	d.setDate(d.getDate() - n);
	return paraIso(d);
};
// "2026-12-01" -> Date local (sem o deslocamento de fuso do parse UTC).
const deIso = (iso) => {
	const [a, m, d] = iso.split('-').map(Number);
	return new Date(a, m - 1, d);
};
const curto = (iso) => `${iso.slice(8, 10)}/${iso.slice(5, 7)}`;

// Preenche os dias sem acesso com 0 (senão o gráfico "encolhe" e mente sobre o ritmo).
export const diasDoPeriodo = (inicio, fim, porDia) => {
	const mapa = Object.fromEntries(porDia.map((d) => [d.dia, d.acessos]));
	const out = [];
	for (let d = deIso(inicio); paraIso(d) <= fim && out.length < 400; d.setDate(d.getDate() + 1)) {
		const iso = paraIso(d);
		out.push({ dia: iso, acessos: mapa[iso] || 0 });
	}
	return out;
};

function Dado({ rotulo, valor, sub }) {
	return (
		<div className="ac-resumo__dado">
			<dt>{rotulo}</dt>
			<dd>{valor}</dd>
			{sub && <span className="ac-muted">{sub}</span>}
		</div>
	);
}

function GraficoDias({ dias }) {
	const max = Math.max(1, ...dias.map((d) => d.acessos));
	const total = dias.reduce((s, d) => s + d.acessos, 0);
	const pico = dias.reduce((p, d) => (d.acessos > p.acessos ? d : p), dias[0] || { acessos: 0, dia: '' });
	if (dias.length > MAX_DIAS_GRAFICO) {
		return <p className="ac-muted">Período longo demais para o gráfico diário (máx. {MAX_DIAS_GRAFICO} dias). Use a lista abaixo.</p>;
	}
	return (
		<div>
			<div
				className="ac-barras"
				role="img"
				aria-label={`Acessos por dia: ${total} no período${pico.acessos ? `, pico de ${pico.acessos} em ${curto(pico.dia)}` : ''}`}
			>
				{dias.map((d) => (
					<div key={d.dia} className="ac-barras__col" title={`${curto(d.dia)}: ${d.acessos} acesso${d.acessos === 1 ? '' : 's'}`}>
						<span
							className={`ac-barras__barra${d.acessos === 0 ? ' ac-barras__barra--zero' : ''}`}
							style={{ height: d.acessos === 0 ? undefined : `${Math.max(4, (d.acessos / max) * 100)}%` }}
						/>
					</div>
				))}
			</div>
			<div className="ac-barras__eixo">
				<span>{dias.length ? curto(dias[0].dia) : ''}</span>
				<span>máx. {max}/dia</span>
				<span>{dias.length ? curto(dias[dias.length - 1].dia) : ''}</span>
			</div>
			<details className="ac-tabela-dias">
				<summary>Ver como tabela</summary>
				<table className="ac-tabela">
					<thead>
						<tr>
							<th scope="col">Dia</th>
							<th scope="col">Acessos</th>
						</tr>
					</thead>
					<tbody>
						{dias
							.filter((d) => d.acessos > 0)
							.map((d) => (
								<tr key={d.dia}>
									<td data-label="Dia">{curto(d.dia)}</td>
									<td data-label="Acessos">{d.acessos}</td>
								</tr>
							))}
					</tbody>
				</table>
			</details>
		</div>
	);
}

function AcessosPage() {
	const { mostrarToast } = useToast();
	const [inicio, setInicio] = useState(diasAtras(29));
	const [fim, setFim] = useState(paraIso(new Date()));
	const [resumo, setResumo] = useState(null);
	const [carregandoResumo, setCarregandoResumo] = useState(true);
	const [ordenar, setOrdenar] = useState('acessos');
	const [verTodos, setVerTodos] = useState(false);

	const [usuarios, setUsuarios] = useState([]);
	const [filtro, setFiltro] = useState({ id_usuario: '', perfil: '', acao: '', entidade: '' });
	const [pagina, setPagina] = useState(0);
	const [lista, setLista] = useState({ total: 0, itens: [] });
	const [carregandoLista, setCarregandoLista] = useState(true);
	const [erroLista, setErroLista] = useState(false);
	const [aberto, setAberto] = useState(null);
	const [detalhes, setDetalhes] = useState({});
	const listaRef = useRef(null);
	const [eixo, setEixo] = useState('tela'); // 'tela' | 'usuario'
	const [usuarioSel, setUsuarioSel] = useState('');

	const periodoValido = inicio && fim && inicio <= fim;

	useEffect(() => {
		getUsers()
			.then((u) => setUsuarios([...u].sort((a, b) => a.nome.localeCompare(b.nome, 'pt-BR'))))
			.catch((err) => mostrarToast(err.message || 'Erro ao carregar usuários', 'erro'));
	}, []);

	useEffect(() => {
		if (!periodoValido) return;
		let cancelado = false;
		setCarregandoResumo(true);
		getAcessosResumo({ inicio, fim })
			.then((r) => !cancelado && setResumo(r))
			.catch((err) => !cancelado && mostrarToast(err.message || 'Erro ao carregar o resumo de acessos', 'erro'))
			.finally(() => !cancelado && setCarregandoResumo(false));
		return () => {
			cancelado = true;
		};
	}, [inicio, fim]);

	useEffect(() => {
		if (!periodoValido) return;
		let cancelado = false;
		setCarregandoLista(true);
		setErroLista(false);
		getAcessos({ inicio, fim, ...filtro, limit: POR_PAGINA, offset: pagina * POR_PAGINA })
			.then((r) => !cancelado && setLista(r))
			.catch((err) => {
				if (cancelado) return;
				setErroLista(true);
				mostrarToast(err.message || 'Erro ao carregar os acessos', 'erro');
			})
			.finally(() => !cancelado && setCarregandoLista(false));
		return () => {
			cancelado = true;
		};
	}, [inicio, fim, filtro, pagina]);

	const mudarPeriodo = (i, f) => {
		setInicio(i);
		setFim(f);
		setPagina(0);
		setAberto(null);
	};
	const mudarFiltro = (campo, valor) => {
		setFiltro((f) => ({ ...f, [campo]: valor }));
		setPagina(0);
		setAberto(null);
	};
	const presetAtivo = (dias) => fim === paraIso(new Date()) && inicio === diasAtras(dias - 1);

	const ranking = useMemo(() => {
		if (!resumo) return [];
		return [...resumo.por_usuario].sort((a, b) => {
			const va = a[ordenar] ?? '';
			const vb = b[ordenar] ?? '';
			return va < vb ? 1 : va > vb ? -1 : a.nome.localeCompare(b.nome, 'pt-BR');
		});
	}, [resumo, ordenar]);
	const visiveis = verTodos ? ranking : ranking.slice(0, 10);
	const maxAcessos = Math.max(1, ...ranking.map((u) => u.acessos));
	const maxAcao = Math.max(1, ...(resumo?.por_acao || []).map((a) => a.total));
	const dias = useMemo(() => (resumo && periodoValido ? diasDoPeriodo(inicio, fim, resumo.por_dia) : []), [resumo, inicio, fim, periodoValido]);

	// Sem escolha, o eixo "Por usuário" abre no último a acessar (como "Por tela" abre na mais visitada).
	const ultimoAcessou = useMemo(() => (resumo?.por_usuario || []).reduce((m, u) => (u.ultimo_acesso && (!m || u.ultimo_acesso > m.ultimo_acesso) ? u : m), null), [resumo]);
	const idUsuario = usuarioSel || (ultimoAcessou ? String(ultimoAcessou.id_usuario) : '');

	const abrirUsuario = (id) => {
		setUsuarioSel(String(id));
		setEixo('usuario');
	};

	const verDoUsuario = (id) => {
		mudarFiltro('id_usuario', String(id));
		listaRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'start' });
	};

	const alternar = async (id) => {
		if (aberto === id) return setAberto(null);
		setAberto(id);
		if (detalhes[id]) return;
		try {
			const d = await getAcoesDaSessao(id);
			setDetalhes((m) => ({ ...m, [id]: d }));
		} catch (err) {
			mostrarToast(err.message || 'Erro ao carregar as ações da sessão', 'erro');
			setAberto(null);
		}
	};

	const ultimaPagina = Math.max(0, Math.ceil(lista.total / POR_PAGINA) - 1);
	const filtrosAtivos = Object.values(filtro).some(Boolean);

	return (
		<div className="ac-pagina">
			<header className="ac-cabecalho">
				<div>
					<h1 className="ac-titulo">Histórico de Acesso</h1>
					<p className="ac-muted">Quem entrou, por quanto tempo, que telas abriu e o que fez. Ações de gravação (criar, editar, apagar) e a primeira visita a cada tela por sessão ficam registradas.</p>
				</div>
			</header>

			<section className="ac-periodo" aria-label="Período">
				<div className="ac-chips" role="group" aria-label="Atalhos de período">
					{PRESETS.map(([dias, rotulo]) => (
						<button
							key={dias}
							type="button"
							className={`ac-chip${presetAtivo(dias) ? ' ac-chip--ativo' : ''}`}
							aria-pressed={presetAtivo(dias)}
							onClick={() => mudarPeriodo(diasAtras(dias - 1), paraIso(new Date()))}
						>
							{rotulo}
						</button>
					))}
				</div>
				<div className="ac-campo">
					<label htmlFor="ac-inicio">De</label>
					<input id="ac-inicio" type="date" value={inicio} max={fim} onChange={(e) => mudarPeriodo(e.target.value, fim)} />
				</div>
				<div className="ac-campo">
					<label htmlFor="ac-fim">Até</label>
					<input id="ac-fim" type="date" value={fim} min={inicio} onChange={(e) => mudarPeriodo(inicio, e.target.value)} />
				</div>
				{!periodoValido && (
					<p className="ac-erro" role="alert">
						A data inicial não pode ser maior que a final.
					</p>
				)}
			</section>

			{periodoValido && resumo && (
				<dl className="ac-resumo" aria-label="Totais do período">
					<Dado rotulo="Acessos" valor={resumo.totais.acessos} sub="sessões iniciadas" />
					<Dado rotulo="Usuários ativos" valor={resumo.totais.usuarios_ativos} sub="entraram ou agiram" />
					<Dado rotulo="Ações" valor={resumo.totais.acoes} sub="criar, editar, apagar" />
					<Dado rotulo="Nunca acessaram" valor={resumo.totais.nunca_acessaram} sub="usuários cadastrados" />
				</dl>
			)}

			<section className="ac-cartao" aria-labelledby="ac-eixos-t">
				<div className="ac-cartao__topo">
					<h2 id="ac-eixos-t" className="ac-cartao__titulo">
						Quem acessou o quê
					</h2>
					<div className="ac-chips" role="group" aria-label="Consultar por">
						<button type="button" className={`ac-chip${eixo === 'tela' ? ' ac-chip--ativo' : ''}`} aria-pressed={eixo === 'tela'} onClick={() => setEixo('tela')}>
							Por tela
						</button>
						<button type="button" className={`ac-chip${eixo === 'usuario' ? ' ac-chip--ativo' : ''}`} aria-pressed={eixo === 'usuario'} onClick={() => setEixo('usuario')}>
							Por usuário
						</button>
					</div>
				</div>
				{eixo === 'tela' ? (
					<PorTela inicio={inicio} fim={fim} periodoValido={periodoValido} onVerUsuario={abrirUsuario} />
				) : (
					<PorUsuario usuarios={usuarios} id={idUsuario} onMudarId={setUsuarioSel} inicio={inicio} fim={fim} periodoValido={periodoValido} />
				)}
			</section>

			{periodoValido && resumo && (
				<>
					<div className="ac-colunas">
						<section className="ac-cartao ac-cartao--ranking" aria-labelledby="ac-rank-t">
							<div className="ac-cartao__topo">
								<h2 id="ac-rank-t" className="ac-cartao__titulo">
									Ranking de usuários
								</h2>
								<div className="ac-campo ac-campo--linha">
									<label htmlFor="ac-ordenar">Ordenar por</label>
									<select id="ac-ordenar" value={ordenar} onChange={(e) => setOrdenar(e.target.value)}>
										{ORDENACOES.map(([v, r]) => (
											<option key={v} value={v}>
												{r}
											</option>
										))}
									</select>
								</div>
							</div>
							{ranking.length === 0 ? (
								<p className="ac-vazio">Nenhum acesso neste período. Tente ampliar as datas.</p>
							) : (
								<>
									<table className="ac-tabela ac-tabela--ranking">
										<thead>
											<tr>
												<th scope="col">#</th>
												<th scope="col">Usuário</th>
												<th scope="col">Acessos</th>
												<th scope="col">Ações</th>
												<th scope="col">Tempo de uso</th>
												<th scope="col">Último acesso</th>
											</tr>
										</thead>
										<tbody>
											{visiveis.map((u, i) => (
												<tr key={u.id_usuario}>
													<td data-label="Posição" className="ac-tabela__pos">
														{i + 1}
													</td>
													<td data-label="Usuário">
														<button type="button" className="ac-link" onClick={() => verDoUsuario(u.id_usuario)} title="Ver os acessos deste usuário">
															{u.nome}
														</button>
														<span className="ac-muted ac-perfil">{u.perfil}</span>
													</td>
													<td data-label="Acessos">
														<span className="ac-celula-barra">
															<span className="ac-celula-barra__trilho" aria-hidden="true">
																<span className="ac-celula-barra__preench" style={{ width: `${(u.acessos / maxAcessos) * 100}%` }} />
															</span>
															<strong>{u.acessos}</strong>
														</span>
													</td>
													<td data-label="Ações">{u.acoes}</td>
													<td data-label="Tempo de uso">{u.tempo_segundos ? fmtDuracao(u.tempo_segundos) : '—'}</td>
													<td data-label="Último acesso">{fmtDataHora(u.ultimo_acesso)}</td>
												</tr>
											))}
										</tbody>
									</table>
									{ranking.length > 10 && (
										<button type="button" className="ac-botao-texto" onClick={() => setVerTodos((v) => !v)}>
											{verTodos ? 'Mostrar só os 10 primeiros' : `Ver todos os ${ranking.length} usuários`}
										</button>
									)}
								</>
							)}
						</section>

						<div className="ac-lateral">
							<section className="ac-cartao" aria-labelledby="ac-dia-t">
								<h2 id="ac-dia-t" className="ac-cartao__titulo">
									Acessos por dia
								</h2>
								{resumo.totais.acessos === 0 ? <p className="ac-vazio">Sem acessos no período.</p> : <GraficoDias dias={dias} />}
							</section>

							<section className="ac-cartao" aria-labelledby="ac-acao-t">
								<h2 id="ac-acao-t" className="ac-cartao__titulo">
									Ações mais frequentes
								</h2>
								{resumo.por_acao.length === 0 ? (
									<p className="ac-vazio">Nenhuma ação registrada no período.</p>
								) : (
									<ol className="ac-hbarras">
										{resumo.por_acao.slice(0, 6).map((a) => (
											<li key={`${a.acao}-${a.entidade}`} className="ac-hbarras__item">
												<span className="ac-hbarras__rotulo">{rotuloAcao(a.acao, a.entidade)}</span>
												<span className="ac-celula-barra__trilho" aria-hidden="true">
													<span className="ac-celula-barra__preench" style={{ width: `${(a.total / maxAcao) * 100}%` }} />
												</span>
												<strong className="ac-hbarras__valor">{a.total}</strong>
											</li>
										))}
									</ol>
								)}
							</section>

							{resumo.nunca_acessaram.length > 0 && (
								<details className="ac-cartao ac-nunca">
									<summary>{semAcesso(resumo.nunca_acessaram.length)}</summary>
									<ul>
										{resumo.nunca_acessaram.map((u) => (
											<li key={u.id_usuario}>
												{u.nome} <span className="ac-muted">· {u.perfil}</span>
											</li>
										))}
									</ul>
								</details>
							)}
						</div>
					</div>
				</>
			)}
			{periodoValido && carregandoResumo && !resumo && <p className="ac-muted">Carregando…</p>}

			<section className="ac-cartao" ref={listaRef} aria-labelledby="ac-lista-t">
				<h2 id="ac-lista-t" className="ac-cartao__titulo">
					Acessos detalhados
				</h2>
				<div className="ac-filtros">
					<div className="ac-campo">
						<label htmlFor="ac-f-usuario">Usuário</label>
						<select id="ac-f-usuario" value={filtro.id_usuario} onChange={(e) => mudarFiltro('id_usuario', e.target.value)}>
							<option value="">Todos</option>
							{usuarios.map((u) => (
								<option key={u.id_usuario} value={u.id_usuario}>
									{u.nome}
								</option>
							))}
						</select>
					</div>
					<div className="ac-campo">
						<label htmlFor="ac-f-perfil">Perfil</label>
						<select id="ac-f-perfil" value={filtro.perfil} onChange={(e) => mudarFiltro('perfil', e.target.value)}>
							<option value="">Todos</option>
							<option value="Administrador">Administrador</option>
							<option value="Operador">Operador</option>
							<option value="Consulta">Consulta</option>
						</select>
					</div>
					<div className="ac-campo">
						<label htmlFor="ac-f-acao">Ação</label>
						<select id="ac-f-acao" value={filtro.acao} onChange={(e) => mudarFiltro('acao', e.target.value)}>
							<option value="">Todas</option>
							<option value="criar">Criar</option>
							<option value="editar">Editar</option>
							<option value="apagar">Apagar</option>
						</select>
					</div>
					<div className="ac-campo">
						<label htmlFor="ac-f-entidade">Sobre</label>
						<select id="ac-f-entidade" value={filtro.entidade} onChange={(e) => mudarFiltro('entidade', e.target.value)}>
							<option value="">Qualquer coisa</option>
							{FILTRO_ENTIDADES.map((e) => (
								<option key={e} value={e}>
									{ENTIDADES[e]}
								</option>
							))}
						</select>
					</div>
					{filtrosAtivos && (
						<button
							type="button"
							className="ac-botao-texto"
							onClick={() => {
								setFiltro({ id_usuario: '', perfil: '', acao: '', entidade: '' });
								setPagina(0);
							}}
						>
							Limpar filtros
						</button>
					)}
				</div>

				{filtro.id_usuario && (
					<p className="ac-ativo">
						Mostrando só os acessos de <strong>{usuarios.find((u) => String(u.id_usuario) === filtro.id_usuario)?.nome || 'usuário selecionado'}</strong>
						<button type="button" className="ac-botao-texto" onClick={() => mudarFiltro('id_usuario', '')}>
							Ver todos
						</button>
					</p>
				)}

				{lista.itens.length === 0 ? (
					<p className="ac-vazio" role={erroLista ? 'alert' : undefined}>
						{carregandoLista ? 'Carregando…' : erroLista ? 'Não foi possível carregar os acessos. Tente de novo em instantes.' : 'Nenhum acesso com esses filtros. Ajuste o período ou limpe os filtros.'}
					</p>
				) : (
					<table className="ac-tabela ac-tabela--lista" aria-busy={carregandoLista}>
						<thead>
							<tr>
								<th scope="col">Entrada</th>
								<th scope="col">Usuário</th>
								<th scope="col">Duração</th>
								<th scope="col">Ações</th>
								<th scope="col">Aparelho</th>
								<th scope="col">
									<span className="ac-sr">Detalhes</span>
								</th>
							</tr>
						</thead>
						<tbody>
							{lista.itens.map((s) => {
								const det = detalhes[s.id_login];
								return (
									<Fragment key={s.id_login}>
										<tr className={aberto === s.id_login ? 'ac-linha--aberta' : ''}>
											<td data-label="Entrada">{fmtDataHora(s.data_login)}</td>
											<td data-label="Usuário">
												{s.nome}
												<span className="ac-muted ac-perfil">{s.perfil}</span>
											</td>
											<td data-label="Duração">{fmtDuracao(s.duracao_segundos)}</td>
											<td data-label="Ações">{s.qtd_acoes}</td>
											<td data-label="Aparelho" title={s.navegador}>
												{resumirNavegador(s.navegador)}
												<span className="ac-muted ac-perfil">{s.ip}</span>
											</td>
											<td className="ac-tabela__acao">
												<button
													type="button"
													className="ac-botao-icone"
													aria-expanded={aberto === s.id_login}
													aria-label={`${aberto === s.id_login ? 'Ocultar' : 'Ver'} o que ${s.nome} fez nesta sessão`}
													onClick={() => alternar(s.id_login)}
												>
													<i className={`bi ${aberto === s.id_login ? 'bi-chevron-up' : 'bi-chevron-down'}`} aria-hidden="true" />
													<span className="ac-botao-icone__txt">{aberto === s.id_login ? 'Ocultar' : 'Detalhes'}</span>
												</button>
											</td>
										</tr>
										{aberto === s.id_login && (
											<tr className="ac-detalhe">
												<td colSpan={6}>
													{!det ? <p className="ac-muted">Carregando…</p> : <DetalheSessao telas={det.telas} acoes={det.acoes} alteracoes={det.alteracoes} />}
													</td>
											</tr>
										)}
									</Fragment>
								);
							})}
						</tbody>
					</table>
				)}

				{lista.total > POR_PAGINA && (
					<nav className="ac-paginacao" aria-label="Paginação dos acessos">
						<button type="button" className="ac-botao" disabled={pagina === 0} onClick={() => setPagina((p) => p - 1)}>
							Anterior
						</button>
						<span className="ac-muted">
							{pagina * POR_PAGINA + 1}–{Math.min((pagina + 1) * POR_PAGINA, lista.total)} de {lista.total}
						</span>
						<button type="button" className="ac-botao" disabled={pagina >= ultimaPagina} onClick={() => setPagina((p) => p + 1)}>
							Próxima
						</button>
					</nav>
				)}
			</section>
		</div>
	);
}

export default AcessosPage;
