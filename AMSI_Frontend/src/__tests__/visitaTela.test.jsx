/** Beacon de visita: mapeia rota -> slug, 1 envio por tela por sessão de login, nunca quebra a navegação. */

import { renderHook } from '@testing-library/react';
import { slugDaRota, useVisitaTela } from '../services/visitaTela.js';
import * as api from '../services/api.js';

vi.mock('../services/api.js', () => ({ postVisitaTela: vi.fn() }));

let n = 0;
const novaSessao = () => localStorage.setItem('token', `tok-${++n}`);

beforeEach(() => {
	vi.clearAllMocks();
	api.postVisitaTela.mockResolvedValue(undefined);
	novaSessao();
});

describe('slugDaRota', () => {
	it('mapeia as rotas conhecidas', () => {
		const casos = {
			'/dashboard': 'dashboard', '/home': 'home', '/usuarios': 'usuarios', '/cliente_fornecedor': 'clientes',
			'/cliente_fornecedor/novo': 'clientes', '/cliente_fornecedor/7/editar': 'clientes', '/lancamentos': 'lancamentos',
			'/tipo_conta': 'tipo_conta', '/parametrizacoes': 'parametrizacoes', '/mes-status': 'mes_status',
			'/acessos': 'acessos', '/backlog': 'backlog', '/changelog': 'changelog', '/dashboard/': 'dashboard'
		};
		Object.entries(casos).forEach(([rota, slug]) => expect(slugDaRota(rota)).toBe(slug));
	});
	it('rota desconhecida, login e raiz não geram visita', () => {
		['/', '/definir-senha', '/nao-existe', '/demo-registro'].forEach((r) => expect(slugDaRota(r)).toBeNull());
	});
});

describe('useVisitaTela', () => {
	it('envia a visita da rota atual e dedupe por tela na mesma sessão', () => {
		const { rerender } = renderHook(({ p }) => useVisitaTela(p), { initialProps: { p: '/dashboard' } });
		expect(api.postVisitaTela).toHaveBeenCalledWith('dashboard');
		rerender({ p: '/lancamentos' });
		rerender({ p: '/dashboard' });
		expect(api.postVisitaTela.mock.calls.map((c) => c[0])).toEqual(['dashboard', 'lancamentos']);
	});

	it('nova sessão de login (token novo) volta a enviar', () => {
		const { rerender } = renderHook(({ p }) => useVisitaTela(p), { initialProps: { p: '/home' } });
		novaSessao();
		rerender({ p: '/backlog' });
		rerender({ p: '/home' });
		expect(api.postVisitaTela.mock.calls.map((c) => c[0])).toEqual(['home', 'backlog', 'home']);
	});

	it('não envia em rota desconhecida nem sem token', () => {
		renderHook(() => useVisitaTela('/nao-existe'));
		localStorage.clear();
		renderHook(() => useVisitaTela('/acessos'));
		expect(api.postVisitaTela).not.toHaveBeenCalled();
	});

	it('erro da API é ignorado (não derruba a tela nem gera rejeição)', async () => {
		api.postVisitaTela.mockRejectedValue(new Error('500'));
		const { rerender } = renderHook(({ p }) => useVisitaTela(p), { initialProps: { p: '/changelog' } });
		await Promise.resolve();
		rerender({ p: '/usuarios' });
		expect(api.postVisitaTela).toHaveBeenCalledTimes(2);
	});
});
