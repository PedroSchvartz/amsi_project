import { useState, useEffect, useCallback, useRef } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { getLancamentosResumo, getResumoPorTipo, getClifors, getMesStatus } from '../services/api';
import { isConsulta } from '../services/auth';
import { getCache, setCache } from '../services/cache';
import '../styles/dashboard.css';

function formatarValor(v) {
	if (v == null || isNaN(v)) return '0,00';
	return parseFloat(v)
		.toFixed(2)
		.replace('.', ',')
		.replace(/\B(?=(\d{3})+(?!\d))/g, '.');
}

// ── Seletor de período (data de pagamento) ──────────────────────────────────
// A fonte única de verdade é `mes` — um único <input type="month">.
// `mesParaDia` resolve o mês no 1º/último dia; o padrão de abertura é o mês PASSADO (mês corrente ainda está em andamento).
function ym(offsetMeses = 0) {
	const d = new Date();
	d.setDate(1); // trava no dia 1 antes de deslocar, senão 31→mês seguinte
	d.setMonth(d.getMonth() + offsetMeses);
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

const MES_PADRAO = () => ym(-1); // mês-calendário anterior (De = Até)

function mesParaDia(mesAno, fim = false) {
	if (!mesAno) return undefined;
	const [ano, mes] = mesAno.split('-').map(Number);
	if (fim) {
		const ultimo = new Date(ano, mes, 0).getDate();
		return `${ano}-${String(mes).padStart(2, '0')}-${ultimo}`;
	}
	return `${ano}-${String(mes).padStart(2, '0')}-01`;
}

function computarParams(mes) {
	const params = {};
	const de = mesParaDia(mes, false);
	const ate = mesParaDia(mes, true);
	if (de) params.data_pagamento_de = de;
	if (ate) params.data_pagamento_ate = ate;
	return params;
}

// Mês imediatamente anterior a "AAAA-MM" (jan → dez do ano anterior).
function mesAnterior(mes) {
	const [ano, m] = mes.split('-').map(Number);
	const d = new Date(ano, m - 2, 1);
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

const NOMES_MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
function rotuloMes(mes) {
	const [ano, m] = mes.split('-').map(Number);
	return `${NOMES_MES[m - 1]}/${ano}`;
}

// Perfil Consulta: botões dos 3 últimos meses (rótulo "Setembro/26", abreviado "Set/26" no celular).
const MESES_COMPLETO = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
function partesMes(mes) {
	const [ano, m] = mes.split('-').map(Number);
	const completo = MESES_COMPLETO[m - 1];
	return { completo, abrev: completo.slice(0, 3), ano2: String(ano).slice(-2) };
}

function faixaTexto(de, ate) {
	if (!de && !ate) return 'todo o histórico';
	const fmt = (iso) => (iso ? iso.split('-').reverse().join('/') : '…');
	return `${fmt(de)} a ${fmt(ate)}`;
}

// ── Definições de cada KPI ──────────────────────────────────────────────────
// A descrição precisa bater com o backend: realizados = APROVADO pelo admin (o que
// virou caixa); pendentes = EM ABERTO (ainda não efetivado); "em análise" = efetivado
// aguardando aprovação (não é caixa nem aberto). Ver /lancamento/resumo.
const KPI_INFO = {
	receita_recebida: {
		tooltip: 'Total dos recebimentos',
		subtitulo: 'Total dos recebimentos',
		titulo: 'Receitas',
		descricao:
			'Soma dos lançamentos de natureza Crédito já APROVADOS pelo administrador, com pagamento dentro do período selecionado (recorte pela data de pagamento). Só o que o admin aprovou conta como caixa — lançamentos ainda "Em análise" não entram aqui. Estornos/reembolsos são contabilizados à parte.'
	},
	despesa_paga: {
		tooltip: 'Total dos pagamentos',
		subtitulo: 'Total dos pagamentos',
		titulo: 'Despesas',
		descricao:
			'Soma dos lançamentos de natureza Débito já APROVADOS pelo administrador, com pagamento dentro do período selecionado. Só o que foi aprovado conta como saída de caixa — lançamentos "Em análise" não entram. Estornos/reembolsos são contabilizados à parte.'
	},
	resultado: {
		tooltip: 'Saldo em caixa',
		subtitulo: 'Saldo em caixa',
		titulo: 'Resultado',
		descricao:
			'Receitas menos Despesas do mês selecionado, somadas aos lançamentos de natureza Resultado do mês anterior (lista no fim da página). Considera apenas lançamentos aprovados. Positivo indica superávit; negativo, déficit. Ignora estornos e tudo que ainda não foi aprovado.'
	},
	a_receber: {
		tooltip: 'Créditos em aberto, ainda não efetivados.',
		titulo: 'A Receber',
		descricao:
			'Soma dos lançamentos de natureza Crédito ainda EM ABERTO (nunca efetivados) e que não são estorno. É o que a associação tem a receber, independentemente do período. Não inclui os que já estão "Em análise" — esses aparecem no card Em Análise.'
	},
	a_pagar: {
		tooltip: 'Débitos em aberto, ainda não efetivados.',
		titulo: 'A Pagar',
		descricao:
			'Soma dos lançamentos de natureza Débito ainda EM ABERTO (nunca efetivados) e que não são estorno. São compromissos pendentes da associação, independentemente do período. Não inclui os que já estão "Em análise".'
	},
	em_analise: {
		tooltip: 'Lançamentos efetivados aguardando aprovação do admin.',
		titulo: 'Em Análise',
		descricao:
			'Quantidade de lançamentos que já foram efetivados (alguém registrou o pagamento) mas ainda aguardam a aprovação do administrador. Enquanto não aprovados, NÃO contam como caixa — por isso ficam fora de Receitas/Despesas e também de A Receber/A Pagar. É a fila de aprovação.'
	},
	inadimplencia: {
		tooltip: 'Créditos em aberto e vencidos.',
		titulo: 'Inadimplência',
		descricao:
			'Soma dos lançamentos de Crédito ainda EM ABERTO cuja data de vencimento já passou. É o valor que deveria ter entrado e não entrou. Lançamentos "Em análise" não contam: alguém já registrou o pagamento, então não se cobra de novo.'
	}
};

// ── Filtros que cada KPI pré-aplica ao navegar para a lista ─────────────────
// Cada linha espelha EXATAMENTE o recorte do backend, para o total do card bater com
// a soma da lista ao clicar "Discriminar". Realizados usam a data do período; a posição
// atual (aberto / em análise / vencido) independe do período.
const KPI_FILTROS = {
	receita_recebida: { natureza: 'Credito', apenas_quitados: 'true', estorno: 'false', usarData: true },
	despesa_paga:     { natureza: 'Debito',  apenas_quitados: 'true', estorno: 'false', usarData: true },
	a_receber:        { natureza: 'Credito', apenas_abertos: 'true',    estorno: 'false', usarData: false },
	a_pagar:          { natureza: 'Debito',  apenas_abertos: 'true',    estorno: 'false', usarData: false },
	em_analise:       { natureza: '',        apenas_em_analise: 'true', estorno: 'false', usarData: false },
	inadimplencia:    { natureza: 'Credito', apenas_vencidos: 'true',   estorno: 'false', usarData: false }
};

// ── Componente KpiCard com tooltip e popup ──────────────────────────────────
function KpiCard({ infoKey, icon, iconClass, label, value, sub, valueClass, onDiscriminar }) {
	const [hover, setHover] = useState(false);
	const [popup, setPopup] = useState(false);
	const info = KPI_INFO[infoKey];

	return (
		<>
			<div
				className="dash-kpi-card dash-kpi-card--interativo"
				onMouseEnter={() => setHover(true)}
				onMouseLeave={() => setHover(false)}
				onClick={() => setPopup(true)}
				style={{ cursor: 'pointer', position: 'relative' }}
			>
				<div className={`dash-kpi-card__icon ${iconClass}`}>
					<i className={`bi ${icon}`} />
				</div>
				<span className="dash-kpi-card__label">{label}</span>
				<span className={`dash-kpi-card__value${valueClass ? ` ${valueClass}` : ''}`}>{value}</span>
				{sub && <span className="dash-kpi-card__sub">{sub}</span>}

				{hover && <div className="dash-kpi-tooltip">{info.tooltip}</div>}
			</div>

			{popup && (
				<div
					style={{
						position: 'fixed',
						inset: 0,
						background: 'rgba(0,0,0,0.5)',
						display: 'flex',
						alignItems: 'center',
						justifyContent: 'center',
						zIndex: 9990,
						padding: 20
					}}
					onClick={() => setPopup(false)}
				>
					<div
						style={{
							background: 'var(--bg-card)',
							borderRadius: 14,
							maxWidth: 480,
							width: '100%',
							padding: '32px 36px',
							boxShadow: '0 16px 48px var(--shadow)'
						}}
						onClick={(e) => e.stopPropagation()}
					>
						<div
							style={{
								display: 'flex',
								justifyContent: 'space-between',
								alignItems: 'center',
								marginBottom: 16
							}}
						>
							<h4
								style={{
									margin: 0,
									fontFamily: 'var(--font-display)',
									color: 'var(--primary)',
									fontWeight: 700
								}}
							>
								{info.titulo}
							</h4>
							<button
								onClick={() => setPopup(false)}
								style={{
									background: 'transparent',
									border: 'none',
									cursor: 'pointer',
									fontSize: '1.2rem',
									color: 'var(--text-muted)'
								}}
							>
								✕
							</button>
						</div>
						{info.subtitulo && (
							<p style={{ margin: '-8px 0 16px', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
								{info.subtitulo}
							</p>
						)}
						<p style={{ margin: 0, fontSize: '0.9rem', color: 'var(--text)', lineHeight: 1.7 }}>
							{info.descricao}
						</p>
						{onDiscriminar && (
						<div style={{ borderTop: '1px solid var(--border)', marginTop: 20, paddingTop: 16, textAlign: 'right' }}>
							<button
								onClick={() => { setPopup(false); onDiscriminar(); }}
								style={{
									padding: '8px 16px',
									borderRadius: 8,
									border: 'none',
									background: 'var(--primary)',
									color: '#fff',
									fontWeight: 600,
									fontSize: '0.82rem',
									cursor: 'pointer',
									display: 'inline-flex',
									alignItems: 'center',
									gap: 6
								}}
							>
								<i className="bi bi-list-ul" /> Ver os lançamentos deste indicador
							</button>
						</div>
						)}
					</div>
				</div>
			)}
		</>
	);
}

// ── Dashboard ───────────────────────────────────────────────────────────────
function Dashboard() {
	const navigate = useNavigate();
	const [resumo, setResumo] = useState(null);
	const [porTipoDespesa, setPorTipoDespesa] = useState([]);
	const [porTipoReceita, setPorTipoReceita] = useState([]);
	const [porTipoEstorno, setPorTipoEstorno] = useState([]); // só Admin/Operador
	const [porTipoResultado, setPorTipoResultado] = useState([]); // lançamentos Resultado do mês anterior
	const [mesResultado, setMesResultado] = useState(mesAnterior(MES_PADRAO()));
	const [inadimplentes, setInadimplentes] = useState([]);
	const [mesStatus, setMesStatus] = useState(null); // { status, definido } do mês pesquisado; null = indisponível
	const [carregando, setCarregando] = useState(false);
	const [erro, setErro] = useState('');
	const [populado, setPopulado] = useState(false); // true após a 1ª busca

	// Seleção do período (rascunho) — um único input de mês, fonte única de verdade.
	const [mes, setMes] = useState(MES_PADRAO());
	// Range efetivamente carregado (dias) — usado pelo cabeçalho e pelo "Discriminar".
	const [aplicado, setAplicado] = useState({ data_pagamento_de: undefined, data_pagamento_ate: undefined });
	const [pendente, setPendente] = useState(false);

	// `meta` viaja junto no cache para que resultado E controles reidratem juntos ao voltar.
	const carregarDados = useCallback(async (params, meta) => {
		setCarregando(true);
		setErro('');
		try {
			// Estornos só interessam a Admin/Operador — Consulta não vê a lista nem dispara a busca.
			const buscaEstorno = isConsulta()
				? Promise.resolve([])
				: getResumoPorTipo({ ...params, estorno: true });
			// Resultado: lançamentos de natureza Resultado do mês ANTERIOR ao selecionado.
			const paramsAnterior = computarParams(mesAnterior(meta.mes));
			const [res, despesas, receitas, clifors, estornos, resultados, statusMes] = await Promise.all([
				getLancamentosResumo(params),
				getResumoPorTipo({ ...params, natureza: 'Debito' }),
				getResumoPorTipo({ ...params, natureza: 'Credito' }),
				getClifors({ inadimplente: true }),
				buscaEstorno,
				getResumoPorTipo({ ...paramsAnterior, natureza: 'Resultado' }),
				// A tag é informativa: se falhar, o dashboard segue sem ela.
				getMesStatus(meta.mes).catch(() => null)
			]);
			setResumo(res);
			setPorTipoDespesa(despesas);
			setPorTipoReceita(receitas);
			setPorTipoEstorno(estornos);
			setPorTipoResultado(resultados);
			setMesResultado(mesAnterior(meta.mes));
			setInadimplentes(clifors);
			setMesStatus(statusMes);
			setPopulado(true);
			setCache('dashboard', {
				resumo: res,
				porTipoDespesa: despesas,
				porTipoReceita: receitas,
				porTipoEstorno: estornos,
				porTipoResultado: resultados,
				inadimplentes: clifors,
				mesStatus: statusMes,
				...meta
			});
		} catch (err) {
			if (err.message !== 'sessao-expirada')
				setErro(err.message || 'Erro ao carregar dados do dashboard.');
		} finally {
			setCarregando(false);
		}
	}, []);

	// Ao abrir: se já houve pesquisa nesta sessão, reidrata o resultado (e a seleção) do
	// cache; senão, carrega automaticamente o período padrão (mês atual) — sem exigir o
	// clique em "Pesquisar". `mes` já vem no default do useState.
	useEffect(() => {
		const cache = getCache('dashboard');
		// Cache antigo (formato mesDe/mesAte, sem `mes`) é descartado.
		if (cache && cache.mes) {
			setResumo(cache.resumo);
			setPorTipoDespesa(cache.porTipoDespesa);
			setPorTipoReceita(cache.porTipoReceita);
			setPorTipoEstorno(cache.porTipoEstorno || []);
			setPorTipoResultado(cache.porTipoResultado || []);
			setMesResultado(mesAnterior(cache.mes));
			setInadimplentes(cache.inadimplentes);
			setMesStatus(cache.mesStatus ?? null);
			setAplicado(cache.aplicado);
			setMes(cache.mes);
			setPendente(false);
			setPopulado(true);
			return;
		}
		const params = computarParams(mes);
		const aplicadoNovo = {
			data_pagamento_de: params.data_pagamento_de,
			data_pagamento_ate: params.data_pagamento_ate
		};
		setAplicado(aplicadoNovo);
		carregarDados(params, { aplicado: aplicadoNovo, mes });
		// eslint-disable-next-line react-hooks/exhaustive-deps
	}, []);

	const handleMesChange = (valor) => {
		setMes(valor);
		setPendente(true);
	};

	const aplicar = (m = mes) => {
		if (!m) return; // input limpo: nada a pesquisar
		const params = computarParams(m);
		const aplicadoNovo = {
			data_pagamento_de: params.data_pagamento_de,
			data_pagamento_ate: params.data_pagamento_ate
		};
		setAplicado(aplicadoNovo);
		carregarDados(params, { aplicado: aplicadoNovo, mes: m });
		setPendente(false);
	};

	// Consulta: clicar num mês equivale a escolhê-lo no calendário e pesquisar.
	const selecionarMes = (m) => {
		setMes(m);
		aplicar(m);
	};
	const mesesConsulta = [ym(-2), ym(-1), ym(0)];

	const resultado =
		parseFloat(resumo?.total_recebido ?? 0) -
		parseFloat(resumo?.total_pago ?? 0) +
		porTipoResultado.reduce((s, t) => s + parseFloat(t.total ?? 0), 0);

	const botaoPendente = populado && pendente;
	const rotuloAplicar = botaoPendente ? '⚠ Pesquisar' : 'Pesquisar';

	const discriminar = (infoKey) => {
		const cfg = KPI_FILTROS[infoKey];
		const q = new URLSearchParams({ origemDashboard: '1' });
		if (cfg.natureza) q.set('natureza', cfg.natureza);
		if (cfg.apenas_abertos) q.set('apenas_abertos', cfg.apenas_abertos);
		if (cfg.apenas_vencidos) q.set('apenas_vencidos', cfg.apenas_vencidos);
		if (cfg.apenas_em_analise) q.set('apenas_em_analise', cfg.apenas_em_analise);
		if (cfg.apenas_quitados) q.set('apenas_quitados', cfg.apenas_quitados);
		if (cfg.estorno) q.set('estorno', cfg.estorno);
		if (cfg.usarData && aplicado.data_pagamento_de)
			q.set('data_pagamento_de', aplicado.data_pagamento_de);
		if (cfg.usarData && aplicado.data_pagamento_ate)
			q.set('data_pagamento_ate', aplicado.data_pagamento_ate);
		navigate(`/lancamentos?${q.toString()}`);
	};

	return (
		<div className="dash-container">
			<div className="dash-header">
				<div>
					<h1 className="dash-header__title">Dashboard</h1>
					<p className="dash-header__subtitle">Visão geral financeira</p>
				</div>
			</div>

			{isConsulta() ? (
				<div className="dash-periodo dash-periodo--consulta">
					<span className="dash-periodo__label">
						Período
						{mesesConsulta.includes(mes) && (
							<span className="dash-periodo__mesnome"> · {partesMes(mes).completo}</span>
						)}
					</span>
					<div className="dash-periodo__meses">
						{mesesConsulta.map((m) => {
							const p = partesMes(m);
							return (
								<button
									key={m}
									type="button"
									aria-pressed={m === mes}
									onClick={() => selecionarMes(m)}
									className={`dash-periodo__mes${m === mes ? ' dash-periodo__mes--ativo' : ''}`}
								>
									<span className="dash-periodo__mes-completo">{p.completo}/{p.ano2}</span>
									<span className="dash-periodo__mes-abrev">{p.abrev}/{p.ano2}</span>
								</button>
							);
						})}
					</div>
				</div>
			) : (
			<div className="dash-periodo">
				<span className="dash-periodo__label">Mês de referência (data de pagamento)</span>
				<div className="dash-periodo__livre">
					<input
						type="month"
						value={mes}
						onChange={(e) => handleMesChange(e.target.value)}
						className="dash-periodo__input"
						aria-label="Mês de referência"
					/>
				</div>
				<button
					onClick={() => aplicar()}
					className={`dash-periodo__btn${botaoPendente ? ' dash-periodo__btn--pendente' : ' dash-periodo__btn--ativo'}`}
					title="Aplicar filtros"
				>
					{rotuloAplicar}
				</button>
			</div>
			)}

			{erro && (
				<div className="dash-erro">
					<i className="bi bi-exclamation-triangle" />
					{erro}
				</div>
			)}

			{carregando ? (
				<div className="dash-loading">
					<i className="bi bi-arrow-repeat" /> Carregando dados...
				</div>
			) : !populado ? (
				<div className="dash-vazio">
					<i className="bi bi-bar-chart-line" />
					<p>Escolha um período e clique em <strong>Pesquisar</strong> para carregar os indicadores.</p>
				</div>
			) : (
				<>
					{/* ── Primeira seção (dinheiro realizado = aprovado) — sem título na tela ── */}
					<section className="dash-bloco">
						<div className="dash-bloco__head">
							<span className="dash-bloco__faixa">
								<i className="bi bi-calendar3" /> {faixaTexto(aplicado.data_pagamento_de, aplicado.data_pagamento_ate)}
							</span>
							{mesStatus && (
								<span
									className={`dash-mes-tag dash-mes-tag--${mesStatus.status === 'fechado' ? 'fechado' : 'analise'}`}
									title={mesStatus.definido ? undefined : 'Status ainda não cadastrado em Parâmetros'}
								>
									<i className={`bi ${mesStatus.status === 'fechado' ? 'bi-lock-fill' : 'bi-hourglass-split'}`} />
									Mês {mesStatus.status === 'fechado' ? 'fechado' : 'em análise'}
								</span>
							)}
						</div>
						<div className="dash-kpi-grid dash-kpi-grid--trio">
							<KpiCard
								infoKey="receita_recebida"
								icon="bi-arrow-down-circle"
								iconClass="dash-kpi-card__icon--receita"
								label="Receitas"
								value={formatarValor(resumo?.total_recebido)}
								valueClass="dash-kpi-card__value--positivo"
								onDiscriminar={isConsulta() ? undefined : () => discriminar('receita_recebida')}
							/>
							<KpiCard
								infoKey="despesa_paga"
								icon="bi-arrow-up-circle"
								iconClass="dash-kpi-card__icon--despesa"
								label="Despesas"
								value={formatarValor(resumo?.total_pago)}
								valueClass="dash-kpi-card__value--negativo"
								onDiscriminar={isConsulta() ? undefined : () => discriminar('despesa_paga')}
							/>
							<KpiCard
								infoKey="resultado"
								icon="bi-wallet2"
								iconClass="dash-kpi-card__icon--saldo"
								label="Resultado"
								value={formatarValor(resultado)}
								valueClass={
									resultado >= 0
										? 'dash-kpi-card__value--positivo'
										: 'dash-kpi-card__value--negativo'
								}
							/>
						</div>

						{/* ── Rankings por tipo (dentro do período) ── */}
						<div className="dash-cols">
							<div className="dash-section">
								<div className="dash-section__header">
									<h2 className="dash-section__title">
										<i className="bi bi-arrow-down-circle me-2" style={{ color: '#16a34a' }} />
										Receitas
									</h2>
									{porTipoReceita.length > 0 && (
										<span className="dash-section__badge">{porTipoReceita.length}</span>
									)}
								</div>
								{porTipoReceita.length === 0 ? (
									<p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', margin: 0 }}>
										<i className="bi bi-check-circle me-2" style={{ color: '#16a34a' }} />
										Nenhuma receita no período.
									</p>
								) : (
									<div className="dash-table-scroll">
									<table className="dash-table">
										<thead>
											<tr>
												<th>Tipo</th>
												<th>Total</th>
												<th>Qtd</th>
											</tr>
										</thead>
										<tbody>
											{porTipoReceita.map((t) => (
												<tr key={t.id_tipo_conta}>
													<td style={{ fontWeight: 500 }}>{t.descricao_conta}</td>
													<td className="dash-valor--positivo">{formatarValor(t.total)}</td>
													<td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
														{t.quantidade}
													</td>
												</tr>
											))}
										</tbody>
									</table>
									</div>
								)}
							</div>

							<div className="dash-section">
								<div className="dash-section__header">
									<h2 className="dash-section__title">
										<i className="bi bi-arrow-up-circle me-2" style={{ color: '#b91c1c' }} />
										Despesas
									</h2>
									{porTipoDespesa.length > 0 && (
										<span className="dash-section__badge">{porTipoDespesa.length}</span>
									)}
								</div>
								{porTipoDespesa.length === 0 ? (
									<p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', margin: 0 }}>
										<i className="bi bi-check-circle me-2" style={{ color: '#16a34a' }} />
										Nenhuma despesa no período.
									</p>
								) : (
									<div className="dash-table-scroll">
									<table className="dash-table">
										<thead>
											<tr>
												<th>Tipo</th>
												<th>Total</th>
												<th>Qtd</th>
											</tr>
										</thead>
										<tbody>
											{porTipoDespesa.map((t) => (
												<tr key={t.id_tipo_conta}>
													<td style={{ fontWeight: 500 }}>{t.descricao_conta}</td>
													<td className="dash-valor--negativo">{formatarValor(t.total)}</td>
													<td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
														{t.quantidade}
													</td>
												</tr>
											))}
										</tbody>
									</table>
									</div>
								)}
							</div>
						</div>

						{/* ── Resultado: lançamentos de natureza Resultado do mês ANTERIOR (todos os perfis).
						     A soma desta lista entra no card Resultado. ── */}
						<div className="dash-section">
							<div className="dash-section__header">
								<h2 className="dash-section__title">
									<i className="bi bi-wallet2 me-2" style={{ color: 'var(--primary)' }} />
									Resultado de {rotuloMes(mesResultado)}
								</h2>
								{porTipoResultado.length > 0 && (
									<span className="dash-section__badge">{porTipoResultado.length}</span>
								)}
							</div>
							{porTipoResultado.length === 0 ? (
								<p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', margin: 0 }}>
									<i className="bi bi-check-circle me-2" style={{ color: '#16a34a' }} />
									Nenhum lançamento de Resultado no mês anterior.
								</p>
							) : (
								<div className="dash-table-scroll">
									<table className="dash-table">
										<thead>
											<tr>
												<th>Tipo</th>
												<th>Total</th>
												<th>Qtd</th>
											</tr>
										</thead>
										<tbody>
											{porTipoResultado.map((t) => (
												<tr key={t.id_tipo_conta}>
													<td style={{ fontWeight: 500 }}>{t.descricao_conta}</td>
													<td style={{ fontWeight: 600 }}>{formatarValor(t.total)}</td>
													<td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
														{t.quantidade}
													</td>
												</tr>
											))}
										</tbody>
									</table>
								</div>
							)}
						</div>
					</section>

					{/* ── Posição atual (fotografia de hoje; independe do período) —
					     oculta para o perfil Consulta (só vê a primeira seção). ── */}
					{!isConsulta() && (
					<section className="dash-bloco">
						<div className="dash-bloco__head">
							<h2 className="dash-bloco__titulo">Posição atual</h2>
							<span className="dash-bloco__faixa">
								<i className="bi bi-clock-history" /> fotografia de hoje · independe do período
							</span>
						</div>
						<div className="dash-kpi-grid">
							<KpiCard
								infoKey="a_receber"
								icon="bi-hourglass-split"
								iconClass="dash-kpi-card__icon--receita"
								label="A Receber"
								value={formatarValor(resumo?.total_a_receber)}
								valueClass="dash-kpi-card__value--positivo"
								onDiscriminar={() => discriminar('a_receber')}
							/>
							<KpiCard
								infoKey="a_pagar"
								icon="bi-hourglass-split"
								iconClass="dash-kpi-card__icon--despesa"
								label="A Pagar"
								value={formatarValor(resumo?.total_a_pagar)}
								valueClass="dash-kpi-card__value--negativo"
								onDiscriminar={() => discriminar('a_pagar')}
							/>
							<KpiCard
								infoKey="inadimplencia"
								icon="bi-person-x"
								iconClass="dash-kpi-card__icon--inadimplente"
								label="Inadimplência"
								value={formatarValor(resumo?.total_inadimplencia)}
								valueClass="dash-kpi-card__value--negativo"
								onDiscriminar={() => discriminar('inadimplencia')}
							/>
							<KpiCard
								infoKey="em_analise"
								icon="bi-hourglass-top"
								iconClass="dash-kpi-card__icon--analise"
								label="Em Análise"
								value={resumo?.quantidade_em_analise ?? 0}
								sub="aguardando aprovação"
								onDiscriminar={() => discriminar('em_analise')}
							/>
						</div>

						{/* ── Estornos / Reembolsos (lista por tipo; filtrada pelo período De–Até). ── */}
						<div className="dash-section">
							<div className="dash-section__header">
								<h2 className="dash-section__title">
									<i className="bi bi-arrow-left-right me-2" style={{ color: 'var(--primary)' }} />
									Estornos / Reembolsos
								</h2>
								{porTipoEstorno.length > 0 && (
									<span className="dash-section__badge">{porTipoEstorno.length}</span>
								)}
							</div>
							{porTipoEstorno.length === 0 ? (
								<p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', margin: 0 }}>
									<i className="bi bi-check-circle me-2" style={{ color: '#16a34a' }} />
									Nenhum estorno no período.
								</p>
							) : (
								<table className="dash-table">
									<thead>
										<tr>
											<th>Tipo</th>
											<th>Total</th>
											<th>Qtd</th>
										</tr>
									</thead>
									<tbody>
										{porTipoEstorno.map((t) => (
											<tr key={t.id_tipo_conta}>
												<td style={{ fontWeight: 500 }}>{t.descricao_conta}</td>
												<td style={{ fontWeight: 600 }}>{formatarValor(t.total)}</td>
												<td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
													{t.quantidade}
												</td>
											</tr>
										))}
									</tbody>
								</table>
							)}
						</div>

						{/* ── Inadimplentes ── */}
						<div className="dash-section">
							<div className="dash-section__header">
								<h2 className="dash-section__title">
									<i className="bi bi-person-x me-2" style={{ color: 'var(--primary)' }} />
									Inadimplentes
								</h2>
								{inadimplentes.length > 0 && (
									<span className="dash-section__badge">{inadimplentes.length}</span>
								)}
							</div>
							{inadimplentes.length === 0 ? (
								<p style={{ color: 'var(--text-muted)', fontSize: '0.875rem', margin: 0 }}>
									<i className="bi bi-check-circle me-2" style={{ color: '#16a34a' }} />
									Nenhum cliente inadimplente.
								</p>
							) : (
								<table className="dash-table">
									<thead>
										<tr>
											<th>Nome</th>
											<th>Tipo</th>
											<th>Status</th>
										</tr>
									</thead>
									<tbody>
										{inadimplentes.slice(0, 8).map((c) => (
											<tr key={c.id_clifor}>
												<td style={{ fontWeight: 500 }}>{c.nome}</td>
												<td style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>
													{c.tipo_clifor === 'C'
														? 'Cliente'
														: c.tipo_clifor === 'F'
															? 'Fornecedor'
															: 'Associado'}
												</td>
												<td>
													<span className="dash-badge-inadimplente">
														<i className="bi bi-exclamation-circle" /> Inadimplente
													</span>
												</td>
											</tr>
										))}
									</tbody>
								</table>
							)}
							{inadimplentes.length > 8 && (
								<div style={{ marginTop: 12, textAlign: 'right' }}>
									<Link
										to="/cliente_fornecedor"
										style={{
											fontSize: '0.8rem',
											color: 'var(--primary)',
											textDecoration: 'none',
											fontWeight: 600
										}}
									>
										Ver todos ({inadimplentes.length}) →
									</Link>
								</div>
							)}
						</div>
					</section>
					)}

				</>
			)}
		</div>
	);
}

export default Dashboard;
