/**
 * Dashboard: filtro de mês único, card Resultado (Receitas − Despesas + lançamentos
 * Resultado do mês anterior) e lista Resultado como última seção, para todos os perfis.
 */

import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import Dashboard from '../pages/dashboard.jsx';
import * as api from '../services/api.js';

vi.mock('../services/api.js', () => ({
	getLancamentosResumo: vi.fn(),
	getResumoPorTipo: vi.fn(),
	getClifors: vi.fn(() => Promise.resolve([])),
	getMesStatus: vi.fn()
}));

let consulta = false;
vi.mock('../services/auth', () => ({ isConsulta: () => consulta }));
vi.mock('../services/cache', () => ({ getCache: () => null, setCache: vi.fn() }));
vi.mock('react-router-dom', () => ({
	Link: ({ children }) => <a>{children}</a>,
	useNavigate: () => vi.fn()
}));

function prepararApi() {
	api.getLancamentosResumo.mockResolvedValue({ total_recebido: 2970, total_pago: 475 });
	api.getResumoPorTipo.mockImplementation((p) => {
		if (p.natureza === 'Resultado')
			return Promise.resolve([
				{ id_tipo_conta: 1, descricao_conta: 'Saldo anterior', total: 1000, quantidade: 1 },
				{ id_tipo_conta: 2, descricao_conta: 'Ajuste', total: 300, quantidade: 2 }
			]);
		return Promise.resolve([]);
	});
}

beforeEach(() => {
	vi.clearAllMocks();
	prepararApi();
	api.getMesStatus.mockResolvedValue({ status: 'em_analise', definido: false });
});

describe('Tag do status do mês', () => {
	beforeEach(() => {
		consulta = false;
	});

	it('mês fechado mostra a tag "Mês fechado" na linha acima dos KPIs', async () => {
		api.getMesStatus.mockResolvedValue({ status: 'fechado', definido: true });
		const { container } = render(<Dashboard />);
		const tag = await screen.findByText('Mês fechado');
		expect(tag.className).toContain('dash-mes-tag--fechado');
		expect(container.querySelector('.dash-bloco__head').contains(tag)).toBe(true);
	});

	it('mês sem cadastro mostra "Mês em análise"', async () => {
		const { container } = render(<Dashboard />);
		await screen.findByText('Mês em análise');
		expect(container.querySelector('.dash-mes-tag--analise')).not.toBeNull();
	});

	it('pede o status do mês pesquisado (AAAA-MM)', async () => {
		render(<Dashboard />);
		await screen.findByText('Mês em análise');
		expect(api.getMesStatus.mock.calls[0][0]).toMatch(/^\d{4}-\d{2}$/);
	});

	it('se a consulta do status falhar, o dashboard carrega sem a tag', async () => {
		api.getMesStatus.mockRejectedValue(new Error('falhou'));
		const { container } = render(<Dashboard />);
		await screen.findByText('Resultado');
		expect(container.querySelector('.dash-mes-tag')).toBeNull();
	});
});

describe.each([false, true])('Dashboard (consulta=%s)', (ehConsulta) => {
	beforeEach(() => {
		consulta = ehConsulta;
	});

	it('seletor de mês conforme o perfil e nenhum card Saldo', async () => {
		const { container } = render(<Dashboard />);
		await screen.findByText('Resultado');
		// Admin/Operador: um único campo de mês. Consulta: 3 botões, sem o campo.
		expect(container.querySelectorAll('input[type="month"]')).toHaveLength(ehConsulta ? 0 : 1);
		expect(screen.queryByText('Saldo')).toBeNull();
	});

	it('Resultado = receitas − despesas + Σ Resultado do mês anterior', async () => {
		render(<Dashboard />);
		// 2970 − 475 + 1000 + 300 = 3795
		await screen.findByText('3.795,00');
		const chamada = api.getResumoPorTipo.mock.calls.find(([p]) => p.natureza === 'Resultado')[0];
		const hoje = new Date();
		const ant = new Date(hoje.getFullYear(), hoje.getMonth() - 2, 1); // mês anterior ao selecionado (padrão = mês passado)
		expect(chamada.data_pagamento_de).toBe(
			`${ant.getFullYear()}-${String(ant.getMonth() + 1).padStart(2, '0')}-01`
		);
	});

	it('lista Resultado fica logo abaixo de Receitas/Despesas, no 1º bloco', async () => {
		const { container } = render(<Dashboard />);
		await screen.findByText('Saldo anterior');
		const primeiro = container.querySelector('section.dash-bloco');
		const cols = primeiro.querySelector('.dash-cols');
		const card = cols.nextElementSibling;
		expect(card.textContent).toContain('Saldo anterior');
		expect(card.textContent).toContain('Resultado de');
	});
});

describe('Consulta: seção Período com 3 botões', () => {
	beforeEach(() => {
		consulta = true;
	});

	it('3 botões (2 meses atrás | anterior | atual), mês anterior pressionado (padrão)', async () => {
		const { container } = render(<Dashboard />);
		await screen.findByText('Resultado');
		const botoes = [...container.querySelectorAll('.dash-periodo__mes')];
		expect(botoes).toHaveLength(3);
		expect(botoes.map((b) => b.getAttribute('aria-pressed'))).toEqual(['false', 'true', 'false']);
		const hoje = new Date();
		const esperado = [-2, -1, 0].map((o) => {
			const d = new Date(hoje.getFullYear(), hoje.getMonth() + o, 1);
			return String(d.getFullYear()).slice(-2);
		});
		botoes.forEach((b, i) => expect(b.textContent).toContain(`/${esperado[i]}`));
	});

	it('clicar em outro mês carrega aquele mês e move a seleção', async () => {
		const { container } = render(<Dashboard />);
		await screen.findByText('Resultado');
		const botoes = () => [...container.querySelectorAll('.dash-periodo__mes')];
		const hoje = new Date();
		const alvo = new Date(hoje.getFullYear(), hoje.getMonth() - 2, 1);
		const mm = String(alvo.getMonth() + 1).padStart(2, '0');
		fireEvent.click(botoes()[0]);
		await waitFor(() => {
			const chamadas = api.getLancamentosResumo.mock.calls;
			expect(chamadas[chamadas.length - 1][0].data_pagamento_de).toBe(`${alvo.getFullYear()}-${mm}-01`);
		});
		expect(botoes().map((b) => b.getAttribute('aria-pressed'))).toEqual(['true', 'false', 'false']);
	});
});

it('KPIs Receitas/Despesas/Resultado: modal traz o texto do tooltip como subtítulo', async () => {
	consulta = false;
	render(<Dashboard />);
	await screen.findByText('Resultado');
	for (const [titulo, texto] of [
		['Receitas', 'Total dos recebimentos'],
		['Despesas', 'Total dos pagamentos'],
		['Resultado', 'Saldo em caixa']
	]) {
		fireEvent.click(screen.getAllByText(titulo)[0]);
		expect(await screen.findByText(texto)).toBeTruthy();
		fireEvent.click(screen.getByText('✕'));
	}
});

it('mês anterior de janeiro é dezembro do ano anterior', async () => {
	consulta = false;
	const { container } = render(<Dashboard />);
	await screen.findByText('Resultado');
	fireEvent.change(container.querySelector('input[type="month"]'), { target: { value: '2027-01' } });
	fireEvent.click(screen.getByText(/Pesquisar/));
	await waitFor(() => {
		const chamadas = api.getResumoPorTipo.mock.calls.filter(([p]) => p.natureza === 'Resultado');
		const ultima = chamadas[chamadas.length - 1][0];
		expect(ultima.data_pagamento_de).toBe('2026-12-01');
		expect(ultima.data_pagamento_ate).toBe('2026-12-31');
	});
});
