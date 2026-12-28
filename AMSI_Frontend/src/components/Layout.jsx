import { Suspense, useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useLocation, Outlet } from 'react-router-dom';
import ErrorBoundary from './ErrorBoundary';
import '../styles/layout.css';
import logo from '../assets/AMBSI_Logo.webp';
import { logout, isAdmin, isOperador, isConsulta } from '../services/auth';
import { logoutUser } from '../services/api';
import PerfilPopup from './PerfilCompletoPopup.jsx';
import TrocarSenhaModal from './TrocarSenhaModal.jsx';
import { useVisitaTela } from '../services/visitaTela';

function Layout() {
	const navigate = useNavigate();
	const location = useLocation();
	useVisitaTela(location.pathname);

	const [menuAberto, setMenuAberto] = useState(false);
	const [trocarSenhaAberto, setTrocarSenhaAberto] = useState(false);
	const [perfilAberto, setPerfilAberto] = useState(false);
	const [paramAberto, setParamAberto] = useState(false); // dropdown "Parâmetros" (desktop)
	const paramRef = useRef(null);
	const admin = isAdmin();
	const operador = isOperador();
	const consulta = isConsulta();

	// Fecha o menu mobile ao redimensionar para desktop via CSS breakpoint
	// (não precisamos mais de isMobile via JS para controle visual — usamos CSS)
	useEffect(() => {
		const handleResize = () => {
			if (window.innerWidth > 768) {
				setMenuAberto(false);
			}
		};
		window.addEventListener('resize', handleResize);
		return () => window.removeEventListener('resize', handleResize);
	}, []);

	const toggleMenu = () => {
		setMenuAberto((v) => !v);
		// Scroll to top apenas quando abrir o menu
		if (!menuAberto) window.scrollTo({ top: 0, behavior: 'smooth' });
	};

	const handleSair = async () => {
		try {
			await logoutUser();
		} catch {
			// logout no servidor é melhor-esforço: a sessão local sai de qualquer jeito
		}
		logout();
		navigate('/');
	};

	// Fecha o dropdown "Parâmetros" ao navegar
	useEffect(() => {
		setParamAberto(false);
	}, [location.pathname]);

	// Fecha o dropdown "Parâmetros" ao clicar fora dele
	useEffect(() => {
		if (!paramAberto) return;
		const handleClickFora = (e) => {
			if (paramRef.current && !paramRef.current.contains(e.target)) {
				setParamAberto(false);
			}
		};
		document.addEventListener('mousedown', handleClickFora);
		return () => document.removeEventListener('mousedown', handleClickFora);
	}, [paramAberto]);

	const usuarioLocal = JSON.parse(localStorage.getItem('user') || 'null');
	const nomeUsuario = usuarioLocal?.nome || 'Usuário';
	const isActive = (path) => location.pathname === path;
	const paramAtivo = isActive('/tipo_conta') || isActive('/parametrizacoes') || isActive('/mes-status') || isActive('/acessos');

	const menuLinks = [
		(admin || operador || consulta) && { to: '/dashboard', label: 'Dashboard', icon: 'bi-speedometer2' },
		admin && { to: '/usuarios', label: 'Usuários', icon: 'bi-people' },
		(admin || operador || consulta) && { to: '/lancamentos', label: 'Lançamentos', icon: 'bi-journal-text' },
		(admin || operador) && { to: '/cliente_fornecedor', label: 'Clientes / Fornecedores', icon: 'bi-person-lines-fill' }
	].filter(Boolean);

	return (
		<div className="layout-wrapper">

			{/* Skip link — primeiro Tab pula a navegação e vai ao conteúdo (WCAG 2.4.1) */}
			<a href="#conteudo" className="skip-link">
				Pular para o conteúdo
			</a>

			{/* ── Popup de perfil ── */}
			{perfilAberto && usuarioLocal && (
				<PerfilPopup usuario={usuarioLocal} onFechar={() => setPerfilAberto(false)} />
			)}

			{/* ── Modal "Trocar Senha" ── */}
			{trocarSenhaAberto && (
				<TrocarSenhaModal usuario={usuarioLocal} onFechar={() => setTrocarSenhaAberto(false)} />
			)}

			{/* ════════════════════════════════════════
			    TOPBAR
			    ════════════════════════════════════════ */}
			<header className="layout-topbar">

				{/* Logo + nome do sistema */}
				<Link to="/home" className="layout-topbar__brand">
					<img src={logo} alt="AMBSI Logo" className="layout-topbar__logo" />
					<span className="layout-topbar__title">
						Associação de Moradores do Bosque de Santa Isabel
					</span>
				</Link>

				{/* Ações do lado direito — apenas desktop */}
				<div className="layout-topbar__actions layout-topbar__actions--desktop">
					<button
						className="layout-topbar__user-btn"
						onClick={() => setPerfilAberto(true)}
						title="Ver perfil"
					>
						<i className="bi bi-person-circle" />
						<span>{nomeUsuario}</span>
					</button>
				</div>

				{/* Botão hamburger — apenas mobile (Bootstrap Icons) */}
				<button
					className="layout-topbar__hamburger"
					onClick={toggleMenu}
					aria-label={menuAberto ? 'Fechar menu' : 'Abrir menu'}
					aria-expanded={menuAberto}
				>
					{/* Alterna entre ícone de menu e X */}
					<i className={menuAberto ? 'bi bi-x-lg' : 'bi bi-list'} />
				</button>
			</header>

			{/* ════════════════════════════════════════
			    MENU MOBILE (dropdown)
			    ════════════════════════════════════════ */}
			<nav
				className={`layout-menu-mobile ${menuAberto ? 'layout-menu-mobile--aberto' : ''}`}
				aria-label="Menu de navegação"
			>

				{/* Links de navegação */}
				{menuLinks.map((link) => (
					<Link
						key={link.to}
						to={link.to}
						className={`layout-menu-mobile__item ${isActive(link.to) ? 'layout-menu-mobile__item--active' : ''}`}
						onClick={() => setMenuAberto(false)}
					>
						<i className={`bi ${link.icon}`} />
						{link.label}
					</Link>
				))}

				{/* Parâmetros — só Admin; itens indentados sob o cabeçalho */}
				{admin && (
					<>
						<div className="layout-menu-mobile__header">
							<i className="bi bi-sliders" />
							Parâmetros
						</div>
						<Link
							to="/tipo_conta"
							className={`layout-menu-mobile__item layout-menu-mobile__subitem ${isActive('/tipo_conta') ? 'layout-menu-mobile__item--active' : ''}`}
							onClick={() => setMenuAberto(false)}
						>
							<i className="bi bi-tags" />
							Tipos de Contas
						</Link>
						<Link
							to="/parametrizacoes"
							className={`layout-menu-mobile__item layout-menu-mobile__subitem ${isActive('/parametrizacoes') ? 'layout-menu-mobile__item--active' : ''}`}
							onClick={() => setMenuAberto(false)}
						>
							<i className="bi bi-sliders2" />
							Parametrizar Lançamentos
						</Link>
						<Link
							to="/mes-status"
							className={`layout-menu-mobile__item layout-menu-mobile__subitem ${isActive('/mes-status') ? 'layout-menu-mobile__item--active' : ''}`}
							onClick={() => setMenuAberto(false)}
						>
							<i className="bi bi-calendar-check" />
							Status do Mês
						</Link>
						<Link
							to="/acessos"
							className={`layout-menu-mobile__item layout-menu-mobile__subitem ${isActive('/acessos') ? 'layout-menu-mobile__item--active' : ''}`}
							onClick={() => setMenuAberto(false)}
						>
							<i className="bi bi-clock-history" />
							Histórico de Acesso
						</Link>
					</>
				)}

				{/* Separador */}
				<div className="layout-menu-mobile__separator" />

				{/* Perfil do usuário */}
				<button
					className="layout-menu-mobile__item"
					onClick={() => { setMenuAberto(false); setPerfilAberto(true); }}
				>
					<i className="bi bi-person-circle" />
					{nomeUsuario}
				</button>

				{/* Trocar Senha */}
				<button
					className="layout-menu-mobile__item"
					onClick={() => { setMenuAberto(false); setTrocarSenhaAberto(true); }}
				>
					<i className="bi bi-key" />
					Trocar Senha
				</button>

				{/* Sair */}
				<button className="layout-menu-mobile__item layout-menu-mobile__item--sair" onClick={handleSair}>
					<i className="bi bi-box-arrow-right" />
					Sair
				</button>
			</nav>

			{/* ════════════════════════════════════════
			    MENU HORIZONTAL — DESKTOP
			    ════════════════════════════════════════ */}
			<nav className="layout-menu-desktop">
				<div className="layout-menu-desktop__links">
					{menuLinks.map((link) => (
						<Link
							key={link.to}
							to={link.to}
							className={`layout-menu-desktop__item ${isActive(link.to) ? 'layout-menu-desktop__item--active' : ''}`}
						>
							<i className={`bi ${link.icon}`} />
							{link.label}
						</Link>
					))}

					{/* Parâmetros — dropdown por clique, só Admin */}
					{admin && (
						<div className="layout-param" ref={paramRef}>
							<button
								type="button"
								className={`layout-menu-desktop__item layout-param__trigger ${paramAtivo ? 'layout-menu-desktop__item--active' : ''}`}
								onClick={() => setParamAberto((v) => !v)}
								aria-expanded={paramAberto}
								aria-haspopup="true"
							>
								<i className="bi bi-sliders" />
								Parâmetros
								<i className={`bi bi-chevron-down layout-param__caret ${paramAberto ? 'layout-param__caret--aberto' : ''}`} />
							</button>
							{paramAberto && (
								<div className="layout-param__menu">
									<Link
										to="/tipo_conta"
										className={`layout-param__item ${isActive('/tipo_conta') ? 'layout-param__item--active' : ''}`}
										onClick={() => setParamAberto(false)}
									>
										<i className="bi bi-tags" />
										Tipos de Contas
									</Link>
									<Link
										to="/parametrizacoes"
										className={`layout-param__item ${isActive('/parametrizacoes') ? 'layout-param__item--active' : ''}`}
										onClick={() => setParamAberto(false)}
									>
										<i className="bi bi-sliders2" />
										Parametrizar Lançamentos
									</Link>
									<Link
										to="/mes-status"
										className={`layout-param__item ${isActive('/mes-status') ? 'layout-param__item--active' : ''}`}
										onClick={() => setParamAberto(false)}
									>
										<i className="bi bi-calendar-check" />
										Status do Mês
									</Link>
									<Link
										to="/acessos"
										className={`layout-param__item ${isActive('/acessos') ? 'layout-param__item--active' : ''}`}
										onClick={() => setParamAberto(false)}
									>
										<i className="bi bi-clock-history" />
										Histórico de Acesso
									</Link>
								</div>
							)}
						</div>
					)}
				</div>

				<div className="layout-menu-desktop__acoes">
					<button
						className="layout-menu-desktop__trocar"
						onClick={() => setTrocarSenhaAberto(true)}
					>
						<i className="bi bi-key" />
						Trocar Senha
					</button>
					<button className="layout-menu-desktop__sair" onClick={handleSair}>
						<i className="bi bi-box-arrow-right" />
						Sair
					</button>
				</div>
			</nav>

			{/* ════════════════════════════════════════
			    CONTEÚDO PRINCIPAL
			    ════════════════════════════════════════ */}
			<main id="conteudo" tabIndex={-1} className="layout-content">
				<ErrorBoundary>
					<Suspense fallback={null}>
						<Outlet />
					</Suspense>
				</ErrorBoundary>
			</main>

			{/* ════════════════════════════════════════
			    RODAPÉ
			    ════════════════════════════════════════ */}
			<footer className="layout-footer">
				<span className="layout-footer__nome">
					{/* Texto abreviado no mobile via CSS */}
					<span className="d-none d-sm-inline">AMBSI — Associação de Moradores do Bosque de Santa Isabel</span>
					<span className="d-inline d-sm-none">AMBSI</span>
				</span>
				<span>© {new Date().getFullYear()}</span>
			</footer>
		</div>
	);
}

export default Layout;
