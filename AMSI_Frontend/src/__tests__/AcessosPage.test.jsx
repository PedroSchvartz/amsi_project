/** Histórico de Acesso: ranking, gráfico por dia, filtros da lista e detalhe da sessão. */

import { render, screen, waitFor, fireEvent, within } from '@testing-library/react';
import AcessosPage, { fmtDuracao, resumirNavegador, diasDoPeriodo } from '../pages/AcessosPage.jsx';
import * as api from '../services/api.js';

vi.mock('../services/api.js', () => ({
	getAcessosResumo: vi.fn(),
	getAcessos: vi.fn(),
	getAcoesDaSessao: vi.fn(),
	getUsers: vi.fn(),
	getAcessosPorTela: vi.fn(),
	getAcessosDoUsuario: vi.fn()
}));
vi.mock('../components/ToastStack.jsx', () => ({ useToast: () => ({ mostrarToast: vi.fn() }) }));

const resumo = {
	totais: { acessos: 12, usuarios_ativos: 2, acoes: 30, nunca_acessaram: 2 },
	por_usuario: [
		{ id_usuario: 1, nome: 'Ana Admin', perfil: 'Administrador', acessos: 8, acoes: 10, tempo_segundos: 7500, ultimo_acesso: '2026-12-20T10:00:00' },
		{ id_usuario: 2, nome: 'Beto Operador', perfil: 'Operador', acessos: 4, acoes: 20, tempo_segundos: 0, ultimo_acesso: '2026-12-21T09:00:00' }
	],
	por_acao: [
		{ acao: 'criar', entidade: 'lancamento', total: 15 },
		{ acao: 'apagar', entidade: 'tipo_conta', total: 5 }
	],
	por_dia: [{ dia: '2026-12-20', acessos: 3 }],
	nunca_acessaram: [
		{ id_usuario: 9, nome: 'Zeca Morador', perfil: 'Consulta' },
		{ id_usuario: 10, nome: 'Zilda Moradora', perfil: 'Consulta' }
	]
};
const sessao = {
	id_login: 77, id_usuario: 1, nome: 'Ana Admin', perfil: 'Administrador', data_login: '2026-12-20T10:00:00',
	ultima_atividade: '2026-12-20T10:30:00', duracao_segundos: 1800, navegador: 'Mozilla/5.0 (Windows NT 10.0) Chrome/120 Safari/537', ip: '10.0.0.9', qtd_acoes: 2
};

const porTela = {
	inicio: '2026-11-27', fim: '2026-12-26',
	telas: [
		{
			tela: 'dashboard', rotulo: 'Dashboard',
			acessaram: [{ id_usuario: 1, nome: 'Carla Dashboard', perfil: 'Administrador', sessoes: 3, ultima_visita: '2026-12-20T10:00:00' }],
			nao_acessaram: [{ id_usuario: 2, nome: 'Davi Ausente', perfil: 'Operador' }]
		},
		{ tela: 'lancamentos', rotulo: 'Lançamentos', acessaram: [], nao_acessaram: [{ id_usuario: 2, nome: 'Davi Ausente', perfil: 'Operador' }] }
	]
};
const mkSessao = (id, extra = {}) => ({
	id_login: id, data_login: '2026-12-20T10:00:00', ultima_atividade: '2026-12-20T10:30:00', duracao_segundos: 1800,
	navegador: 'Chrome/120 Windows', ip: '10.0.0.9', telas: [{ tela: 'dashboard', rotulo: 'Dashboard', entrada: '2026-12-20T10:01:00' }],
	acoes: [{ timestamp: '2026-12-20T10:05:00', acao: 'criar', entidade: 'lancamento', id_entidade: 5, descricao: 'POST /lancamento/' }],
	alteracoes: [], ...extra
});
const doUsuario = {
	usuario: { id_usuario: 1, nome: 'Ana Admin', perfil: 'Administrador', ultimo_acesso: '2026-12-20T10:00:00' },
	total_sessoes: 2,
	sessoes: [mkSessao(101), mkSessao(100, { telas: [{ tela: 'usuarios', rotulo: 'Usuários', entrada: '2026-12-19T09:00:00' }], acoes: [] })]
};

beforeEach(() => {
	vi.clearAllMocks();
	api.getAcessosResumo.mockResolvedValue(resumo);
	api.getAcessos.mockResolvedValue({ total: 1, itens: [sessao] });
	api.getAcessosPorTela.mockResolvedValue(porTela);
	api.getAcessosDoUsuario.mockResolvedValue(doUsuario);
	api.getUsers.mockResolvedValue([{ id_usuario: 2, nome: 'Beto Operador' }, { id_usuario: 1, nome: 'Ana Admin' }]);
	api.getAcoesDaSessao.mockResolvedValue({
		telas: [{ tela: 'dashboard', rotulo: 'Dashboard', entrada: '2026-12-20T10:01:00' }],
		acoes: [{ timestamp: '2026-12-20T10:05:00', acao: 'criar', entidade: 'lancamento', id_entidade: 5, descricao: 'POST /lancamento/' }],
		alteracoes: [{ timestamp: '2026-12-20T10:20:00', operacao: 'U', entidade: 'tipo_conta', id_entidade: '5', mudancas: { descricao_conta: { antes: 'X', depois: 'Y' }, senha: { alterado: true } } }]
	});
});

describe('helpers', () => {
	it('fmtDuracao', () => {
		expect(fmtDuracao(null)).toBe('—');
		expect(fmtDuracao(20)).toBe('< 1 min');
		expect(fmtDuracao(1800)).toBe('30 min');
		expect(fmtDuracao(7500)).toBe('2 h 05 min');
	});
	it('resumirNavegador', () => {
		expect(resumirNavegador('Mozilla/5.0 (Windows NT 10.0) Chrome/120 Safari/537')).toBe('Chrome · Windows');
		expect(resumirNavegador('Mozilla/5.0 (Linux; Android 14) Chrome/120 Mobile Safari/537')).toBe('Chrome · Android');
		expect(resumirNavegador('')).toBe('—');
	});
	it('diasDoPeriodo preenche dias sem acesso com zero', () => {
		const d = diasDoPeriodo('2026-12-19', '2026-12-21', [{ dia: '2026-12-20', acessos: 3 }]);
		expect(d).toEqual([{ dia: '2026-12-19', acessos: 0 }, { dia: '2026-12-20', acessos: 3 }, { dia: '2026-12-21', acessos: 0 }]);
	});
});

describe('AcessosPage', () => {
	it('mostra totais e o ranking com tempo de uso formatado', async () => {
		render(<AcessosPage />);
		await screen.findByText('Ana Admin', { selector: 'button' });
		const ranking = screen.getAllByRole('table')[0];
		expect(within(ranking).getByText('2 h 05 min')).toBeTruthy();
		expect(screen.getByText('Beto Operador', { selector: 'button' })).toBeTruthy();
		expect(screen.getByText('Criar lançamento')).toBeTruthy();
		expect(screen.getByText('Apagar tipo de conta')).toBeTruthy();
	});

	it('pede o resumo com o período padrão de 30 dias', async () => {
		render(<AcessosPage />);
		await waitFor(() => expect(api.getAcessosResumo).toHaveBeenCalled());
		const { inicio, fim } = api.getAcessosResumo.mock.calls[0][0];
		expect((new Date(fim) - new Date(inicio)) / 86400000).toBe(29);
	});

	it('ordenar o ranking muda a primeira linha', async () => {
		render(<AcessosPage />);
		await screen.findByText('Ana Admin', { selector: 'button' });
		const nomes = () => screen.getAllByRole('button').filter((b) => b.classList.contains('ac-link')).map((b) => b.textContent);
		expect(nomes()[0]).toBe('Ana Admin'); // mais acessos
		fireEvent.change(screen.getByLabelText('Ordenar por'), { target: { value: 'acoes' } });
		expect(nomes()[0]).toBe('Beto Operador'); // mais ações
	});

	it('clicar no usuário do ranking filtra a lista por ele e volta à página 1', async () => {
		render(<AcessosPage />);
		fireEvent.click(await screen.findByText('Beto Operador', { selector: 'button' }));
		await waitFor(() => {
			const ultimo = api.getAcessos.mock.calls.at(-1)[0];
			expect(ultimo.id_usuario).toBe('2');
			expect(ultimo.offset).toBe(0);
		});
		expect(screen.getByLabelText('Usuário').value).toBe('2');
	});

	it('filtros de ação e entidade vão para a API; limpar zera', async () => {
		render(<AcessosPage />);
		await screen.findByText('Ana Admin', { selector: 'td' });
		fireEvent.change(screen.getByLabelText('Ação'), { target: { value: 'apagar' } });
		fireEvent.change(screen.getByLabelText('Sobre'), { target: { value: 'lancamento' } });
		await waitFor(() => {
			const p = api.getAcessos.mock.calls.at(-1)[0];
			expect(p.acao).toBe('apagar');
			expect(p.entidade).toBe('lancamento');
		});
		fireEvent.click(screen.getByRole('button', { name: 'Limpar filtros' }));
		await waitFor(() => expect(api.getAcessos.mock.calls.at(-1)[0].acao).toBe(''));
	});

	it('o detalhe da sessão carrega sob demanda e mostra ações e campos alterados', async () => {
		render(<AcessosPage />);
		const botao = await screen.findByRole('button', { name: /Ver o que Ana Admin fez/ });
		expect(api.getAcoesDaSessao).not.toHaveBeenCalled();
		fireEvent.click(botao);
		await screen.findByText('Criar lançamento', { selector: 'strong' });
		expect(api.getAcoesDaSessao).toHaveBeenCalledWith(77);
		expect(screen.getByText(/Alterou tipo de conta #5/)).toBeTruthy();
		expect(screen.getByText('X')).toBeTruthy();
		expect(screen.getByText('Y')).toBeTruthy();
		expect(screen.getByText(/valor não registrado/)).toBeTruthy(); // senha nunca mostra valor
		expect(botao.getAttribute('aria-expanded')).toBe('true');
		expect(screen.getByText('Telas visitadas')).toBeTruthy();
		expect(screen.getByText('Dashboard', { selector: 'li', exact: false })).toBeTruthy();
	});

	it('período invertido mostra aviso e não chama a API de novo', async () => {
		render(<AcessosPage />);
		await screen.findByText('Ana Admin', { selector: 'button' });
		const chamadas = api.getAcessosResumo.mock.calls.length;
		fireEvent.change(screen.getByLabelText('De'), { target: { value: '2099-01-01' } });
		expect((await screen.findByRole('alert')).textContent).toMatch(/inicial não pode ser maior/);
		expect(api.getAcessosResumo.mock.calls.length).toBe(chamadas);
	});

	it('lista os usuários que nunca acessaram', async () => {
		render(<AcessosPage />);
		expect(await screen.findByText(/2 usuários nunca acessaram o sistema/)).toBeTruthy();
		expect(screen.getByText(/Zeca Morador/)).toBeTruthy();
	});
});

describe('Quem acessou o quê — por tela', () => {
	it('lista quem acessou e quem não acessou a primeira tela, com contagens', async () => {
		render(<AcessosPage />);
		await screen.findByText('Carla Dashboard');
		expect(screen.getByText('Acessaram (1)')).toBeTruthy();
		expect(screen.getByText('Não acessaram (1)')).toBeTruthy();
		expect(screen.getByText(/3 sessões/)).toBeTruthy();
		expect(screen.getByText('Davi Ausente')).toBeTruthy();
		expect(api.getAcessosPorTela.mock.calls[0][0]).toHaveProperty('inicio');
	});

	it('trocar de tela atualiza as listas e mostra vazio útil', async () => {
		render(<AcessosPage />);
		await screen.findByText('Carla Dashboard');
		fireEvent.change(screen.getByLabelText('Escolha a tela'), { target: { value: 'lancamentos' } });
		expect(screen.getByText('Acessaram (0)')).toBeTruthy();
		expect(screen.getByText(/Ninguém abriu “Lançamentos”/)).toBeTruthy();
	});

	it('clicar no usuário abre o eixo por usuário já com ele selecionado', async () => {
		render(<AcessosPage />);
		fireEvent.click(await screen.findByRole('button', { name: 'Carla Dashboard' }));
		await waitFor(() => expect(api.getAcessosDoUsuario).toHaveBeenCalled());
		expect(api.getAcessosDoUsuario.mock.calls[0][0]).toBe('1');
		expect(screen.getByLabelText('Ver usuário').value).toBe('1');
	});

	it('erro mostra alerta com nova tentativa', async () => {
		api.getAcessosPorTela.mockRejectedValueOnce(new Error('x'));
		render(<AcessosPage />);
		expect((await screen.findByRole('alert')).textContent).toMatch(/Não foi possível carregar os acessos por tela/);
		fireEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }));
		await screen.findByText('Carla Dashboard');
	});
});

describe('Quem acessou o quê — por usuário', () => {
	// Sem ninguém "ativo" no período não há usuário padrão: o teste escolhe o usuário na mão, como o Admin faria.
	const abrir = async () => {
		api.getAcessosResumo.mockResolvedValue({ ...resumo, por_usuario: [] });
		render(<AcessosPage />);
		await screen.findByText('Carla Dashboard');
		fireEvent.click(screen.getByRole('button', { name: 'Por usuário' }));
		await waitFor(() => expect(screen.getByLabelText('Ver usuário').querySelectorAll('option').length).toBeGreaterThan(1));
		fireEvent.change(screen.getByLabelText('Ver usuário'), { target: { value: '1' } });
	};

	// Comportamento mudado de propósito (2026-12-28): antes abria vazio ("Escolha um usuário…") e parecia que nada carregava.
	it('sem escolha, abre já com o usuário que acessou por último no período', async () => {
		render(<AcessosPage />);
		fireEvent.click(await screen.findByRole('button', { name: 'Por usuário' }));
		await waitFor(() => expect(api.getAcessosDoUsuario).toHaveBeenCalled());
		expect(api.getAcessosDoUsuario.mock.calls[0][0]).toBe('2'); // Beto (21/12) acessou depois da Ana (20/12)
		expect(screen.getByLabelText('Ver usuário').value).toBe('2');
	});

	it('sem ninguém com acesso no período, orienta o próximo passo', async () => {
		api.getAcessosResumo.mockResolvedValue({ ...resumo, por_usuario: [] });
		render(<AcessosPage />);
		fireEvent.click(await screen.findByRole('button', { name: 'Por usuário' }));
		expect(screen.getByText(/Escolha um usuário para ver/)).toBeTruthy();
		expect(api.getAcessosDoUsuario).not.toHaveBeenCalled();
	});

	it('pede o histórico inteiro (sem período) 10 por vez e abre a sessão mais recente', async () => {
		await abrir();
		await screen.findByText(/Último acesso:/);
		const p = api.getAcessosDoUsuario.mock.calls[0][1];
		expect(p).toEqual({ limit: 10, offset: 0 });
		expect(screen.getAllByRole('button', { expanded: true }).length).toBe(1);
		expect(screen.getByText('Criar lançamento', { selector: 'strong' })).toBeTruthy();
		expect(screen.getByText('Telas visitadas')).toBeTruthy();
	});

	it('expandir outra sessão ("da vez X") mostra as telas dela; recolher esconde', async () => {
		await abrir();
		await screen.findByText(/Último acesso:/);
		const cabs = screen.getAllByRole('button').filter((b) => b.classList.contains('ac-sessao__cab'));
		expect(cabs.length).toBe(2);
		fireEvent.click(cabs[1]);
		expect(screen.getByText('Usuários', { selector: 'li', exact: false })).toBeTruthy();
		fireEvent.click(cabs[1]);
		expect(screen.queryByText('Usuários', { selector: 'li', exact: false })).toBeNull();
	});

	it('"Última vez" mostra só a sessão mais recente; "Todas as vezes" volta a lista', async () => {
		await abrir();
		await screen.findByText(/Último acesso:/);
		fireEvent.click(screen.getByRole('button', { name: 'Última vez' }));
		expect(screen.getAllByRole('button').filter((b) => b.classList.contains('ac-sessao__cab')).length).toBe(1);
		fireEvent.click(screen.getByRole('button', { name: 'Todas as vezes' }));
		expect(screen.getAllByRole('button').filter((b) => b.classList.contains('ac-sessao__cab')).length).toBe(2);
	});

	it('"Carregar mais" busca a próxima página e junta à lista', async () => {
		api.getAcessosDoUsuario.mockResolvedValueOnce({ ...doUsuario, total_sessoes: 3, sessoes: [mkSessao(101), mkSessao(100)] });
		api.getAcessosDoUsuario.mockResolvedValueOnce({ ...doUsuario, total_sessoes: 3, sessoes: [mkSessao(99)] });
		await abrir();
		fireEvent.click(await screen.findByRole('button', { name: /Carregar mais \(2 de 3\)/ }));
		await waitFor(() => expect(api.getAcessosDoUsuario.mock.calls[1][1]).toEqual({ limit: 10, offset: 2 }));
		await waitFor(() => expect(screen.getAllByRole('button').filter((b) => b.classList.contains('ac-sessao__cab')).length).toBe(3));
		expect(screen.queryByRole('button', { name: /Carregar mais/ })).toBeNull();
	});

	it('marcar "só o período" envia inicio/fim', async () => {
		await abrir();
		await screen.findByText(/Último acesso:/);
		fireEvent.click(screen.getByLabelText('Só o período selecionado acima'));
		await waitFor(() => expect(api.getAcessosDoUsuario.mock.calls.at(-1)[1]).toHaveProperty('inicio'));
		expect(api.getAcessosDoUsuario.mock.calls.at(-1)[1]).toHaveProperty('fim');
	});

	it('usuário sem sessões mostra vazio com o porquê e o próximo passo', async () => {
		api.getAcessosDoUsuario.mockResolvedValue({ ...doUsuario, total_sessoes: 0, sessoes: [] });
		await abrir();
		expect(await screen.findByText(/ainda não entrou no sistema/)).toBeTruthy();
	});

	it('erro mostra alerta com nova tentativa', async () => {
		api.getAcessosDoUsuario.mockRejectedValueOnce(new Error('x'));
		await abrir();
		expect((await screen.findByRole('alert')).textContent).toMatch(/Não foi possível carregar o histórico/);
		fireEvent.click(screen.getByRole('button', { name: 'Tentar de novo' }));
		await screen.findByText(/Último acesso:/);
	});
});
