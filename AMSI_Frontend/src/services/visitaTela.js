import { useEffect } from 'react';
import { postVisitaTela } from './api';
import { getToken } from './auth';

// pathname -> slug aceito por POST /acessos/tela. Rota fora da lista (login, 404...) não gera visita.
const ROTAS = {
	'/dashboard': 'dashboard',
	'/home': 'home',
	'/usuarios': 'usuarios',
	'/lancamentos': 'lancamentos',
	'/tipo_conta': 'tipo_conta',
	'/parametrizacoes': 'parametrizacoes',
	'/mes-status': 'mes_status',
	'/acessos': 'acessos',
	'/backlog': 'backlog',
	'/changelog': 'changelog'
};

export const slugDaRota = (pathname) => {
	if (pathname === '/cliente_fornecedor' || pathname.startsWith('/cliente_fornecedor/')) return 'clientes';
	return ROTAS[pathname.replace(/\/+$/, '')] ?? null;
};

// No máximo 1 envio por tela por sessão de login: o Set zera quando o token muda (login novo/logout).
let tokenDaSessao = null;
const enviadas = new Set();

export const useVisitaTela = (pathname) => {
	useEffect(() => {
		const slug = slugDaRota(pathname);
		const token = getToken();
		if (!slug || !token) return;
		if (token !== tokenDaSessao) {
			tokenDaSessao = token;
			enviadas.clear();
		}
		if (enviadas.has(slug)) return;
		enviadas.add(slug);
		// Telemetria informativa: falha (rede, 5xx) nunca pode quebrar a navegação, então é ignorada.
		postVisitaTela(slug).catch(() => {});
	}, [pathname]);
};
