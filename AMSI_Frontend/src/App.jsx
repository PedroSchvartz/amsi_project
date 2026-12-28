import { useState, useEffect, useRef, lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, useNavigate, useLocation } from 'react-router-dom';
import LoginPage from './pages/LoginPage';
import HomePage from './components/Home';
import 'bootstrap-icons/font/bootstrap-icons.css';

import PrivateRoute from './components/PrivateRoute';
import Layout from './components/Layout';
import { LoadingProvider, useLoading } from './services/loadingContext';
import { ToastProvider } from './components/ToastStack';
import { ExportacaoProvider } from './services/exportacaoContext';
import { logout } from './services/auth';
import { setSessaoExpiradaCallback } from './services/api';
import NotFoundPage from './pages/NotFoundPage';

// Telas carregadas sob demanda: o bundle inicial deixou de levar recharts/markdown/highlight para quem só abre o Login.
const UserListPage = lazy(() => import('./pages/UserListPage'));
const ClientRegisterPage = lazy(() => import('./pages/ClientRegisterPage'));
const ClientListPage = lazy(() => import('./pages/ClientListPage'));
const ClientEditPage = lazy(() => import('./pages/ClientEditPage'));
const ListaLancamentosPage = lazy(() => import('./pages/ListaLancamentosPage'));
const DefinirSenhaPage = lazy(() => import('./pages/DefinirSenhaPage'));
const Dashboard = lazy(() => import('./pages/dashboard'));
const TipoContaPage = lazy(() => import('./pages/TipoContaPage'));
const ParametrizacoesPage = lazy(() => import('./pages/ParametrizacoesPage'));
const MesStatusPage = lazy(() => import('./pages/MesStatusPage'));
const AcessosPage = lazy(() => import('./pages/AcessosPage'));
const DemoRegistroPage = lazy(() => import('./pages/DemoRegistroPage'));
const BacklogPage = lazy(() => import('./pages/BacklogPage'));
const ChangelogPage = lazy(() => import('./pages/ChangelogPage'));

/* ════════════════════════════════════════
   SPINNER GLOBAL DE CARREGAMENTO
   Corrigido: cor hardcoded #8da87c → var(--primary)
   ════════════════════════════════════════ */
function Spinner() {
	const { carregando } = useLoading();
	if (!carregando) return null;

	return (
		<div
			style={{
				position: 'fixed',
				inset: 0,
				background: 'rgba(0,0,0,0.25)',
				display: 'flex',
				alignItems: 'center',
				justifyContent: 'center',
				zIndex: 9999
			}}
		>
			<div
				style={{
					width: 48,
					height: 48,
					border: '5px solid rgba(255,255,255,0.3)',
					/* Usa variável CSS do tema em vez de cor hardcoded */
					borderTop: '5px solid var(--primary)',
					borderRadius: '50%',
					animation: 'spin 0.7s linear infinite'
				}}
			/>
			<style>{`@keyframes spin { to { transform: rotate(360deg); } }`}</style>
		</div>
	);
}

/* ════════════════════════════════════════
   MONITOR DE REDE (offline / online)
   ════════════════════════════════════════ */
function MonitorRede() {
	const [offline, setOffline] = useState(!navigator.onLine);

	useEffect(() => {
		const onOffline = () => setOffline(true);
		const onOnline  = () => { setOffline(false); window.location.reload(); };
		window.addEventListener('offline', onOffline);
		window.addEventListener('online',  onOnline);
		return () => {
			window.removeEventListener('offline', onOffline);
			window.removeEventListener('online',  onOnline);
		};
	}, []);

	if (!offline) return null;

	return (
		<div style={{
			position: 'fixed',
			top: 0, left: 0, right: 0,
			background: '#b91c1c',
			color: '#fff',
			textAlign: 'center',
			padding: '10px 16px',
			fontSize: '0.85rem',
			fontWeight: 600,
			zIndex: 10000,
			display: 'flex',
			alignItems: 'center',
			justifyContent: 'center',
			gap: '8px'
		}}>
			<i className="bi bi-wifi-off" />
			Sem conexão com a internet — aguardando reconexão…
		</div>
	);
}

/* ════════════════════════════════════════
   MONITOR DE SESSÃO EXPIRADA
   ════════════════════════════════════════ */
function MonitorSessao() {
	const [expirado, setExpirado] = useState(false);
	const navigate = useNavigate();
	const location = useLocation();
	const intervalRef = useRef(null);

	// Callback direto do api.js quando um 401 é recebido nesta aba
	useEffect(() => {
		setSessaoExpiradaCallback(() => setExpirado(true));
		return () => setSessaoExpiradaCallback(null);
	}, []);

	// Detecta logout disparado em outra aba (localStorage.clear())
	useEffect(() => {
		const handleStorage = (e) => {
			if (e.key !== null) return;
			if (location.pathname === '/') return;
			setExpirado(true);
		};
		window.addEventListener('storage', handleStorage);
		return () => window.removeEventListener('storage', handleStorage);
	}, [location.pathname]);

	// Verificação periódica do prazo da sessão (sliding session)
	useEffect(() => {
		intervalRef.current = setInterval(() => {
			const token = localStorage.getItem('token');
			const expiresAt = localStorage.getItem('expiresAt');
			if (!token || !expiresAt) return;
			if (location.pathname === '/') return;
			if (Date.now() > Number(expiresAt)) {
				setExpirado(true);
			}
		}, 30000);
		return () => clearInterval(intervalRef.current);
	}, [location.pathname]);

	const handleFechar = () => {
		setExpirado(false);
		logout();
		navigate('/');
	};

	if (!expirado || location.pathname === '/') return null;

	return (
		<div
			style={{
				position: 'fixed',
				inset: 0,
				background: 'rgba(0,0,0,0.5)',
				display: 'flex',
				alignItems: 'center',
				justifyContent: 'center',
				zIndex: 9998
			}}
		>
			<div
				style={{
					background: 'var(--bg-card)',
					padding: '32px',
					borderRadius: '12px',
					maxWidth: '360px',
					width: '90%',
					textAlign: 'center',
					border: '1px solid var(--border)',
					boxShadow: '0 16px 40px rgba(0,0,0,0.2)'
				}}
			>
				<i
					className="bi bi-shield-lock"
					style={{ fontSize: '2rem', color: 'var(--primary)', marginBottom: '12px', display: 'block' }}
				/>
				<h3
					style={{
						fontFamily: 'var(--font-display)',
						fontSize: '1.2rem',
						color: 'var(--text)',
						marginBottom: '8px'
					}}
				>
					Sessão expirada
				</h3>
				<p
					style={{
						fontSize: '0.875rem',
						color: 'var(--text-muted)',
						marginBottom: '24px'
					}}
				>
					Faça login novamente para continuar.
				</p>
				<button
					onClick={handleFechar}
					style={{
						background: 'var(--primary)',
						color: '#fff',
						border: 'none',
						borderRadius: '6px',
						padding: '10px 24px',
						cursor: 'pointer',
						fontWeight: 600,
						fontSize: '0.875rem',
						transition: 'background 0.2s ease'
					}}
				>
					Ir para o Login
				</button>
			</div>
		</div>
	);
}

/* ════════════════════════════════════════
   APP — Roteamento principal
   ════════════════════════════════════════ */
function App() {
	return (
		<ToastProvider>
		<ExportacaoProvider>
		<LoadingProvider>
			<Spinner />
			<BrowserRouter>
				<MonitorRede />
				<MonitorSessao />
				<Suspense fallback={null}>
				<Routes>
					{/* Páginas públicas */}
					<Route path="/" element={<LoginPage />} />
					<Route path="/demo-registro" element={<DemoRegistroPage />} />
					{/* Definição de senha por token (link do e-mail) — sem sessão */}
					<Route path="/definir-senha" element={<DefinirSenhaPage />} />

						{/* Rotas protegidas — com Layout (topbar + menu + footer) */}
					<Route
						element={
							<PrivateRoute>
								<Layout />
							</PrivateRoute>
						}
					>
						<Route path="/home" element={<HomePage />} />

						<Route
							path="/dashboard"
							element={
								<PrivateRoute minPerfil="Consulta">
									<Dashboard />
								</PrivateRoute>
							}
						/>

						<Route
							path="/usuarios"
							element={
								<PrivateRoute adminOnly>
									<UserListPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/backlog"
							element={
								<PrivateRoute adminOnly>
									<BacklogPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/changelog"
							element={
								<PrivateRoute adminOnly>
									<ChangelogPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/cliente_fornecedor"
							element={
								<PrivateRoute minPerfil="Operador">
									<ClientListPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/cliente_fornecedor/novo"
							element={
								<PrivateRoute minPerfil="Operador">
									<ClientRegisterPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/cliente_fornecedor/:id/editar"
							element={
								<PrivateRoute minPerfil="Operador">
									<ClientEditPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/lancamentos"
							element={
								<PrivateRoute minPerfil="Consulta">
									<ListaLancamentosPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/tipo_conta"
							element={
								<PrivateRoute adminOnly>
									<TipoContaPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/parametrizacoes"
							element={
								<PrivateRoute adminOnly>
									<ParametrizacoesPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/mes-status"
							element={
								<PrivateRoute adminOnly>
									<MesStatusPage />
								</PrivateRoute>
							}
						/>

						<Route
							path="/acessos"
							element={
								<PrivateRoute adminOnly>
									<AcessosPage />
								</PrivateRoute>
							}
						/>
						<Route path="*" element={<NotFoundPage />} />
					</Route>
					<Route path="*" element={<NotFoundPage />} />
				</Routes>
				</Suspense>
			</BrowserRouter>
		</LoadingProvider>
		</ExportacaoProvider>
		</ToastProvider>
	);
}

export default App;
