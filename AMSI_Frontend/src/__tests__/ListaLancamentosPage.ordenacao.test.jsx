/**
 * Ordenação da listagem: indicador sempre visível (padrão = vencimento crescente, igual ao
 * backend) e duplo clique no cabeçalho ordena / inverte a coluna já ordenada.
 */

import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import ListaLancamentosPage from '../pages/ListaLancamentosPage.jsx';
import * as api from '../services/api.js';

const ROW = {
	id_lancamento: 1,
	id_clifor_relacionado_fk: 10,
	nome_clifor: 'Marcio Luiz Silva Schvartz - L 16',
	id_tipo_conta_fk: 23,
	descricao_tipo_conta: 'Mensalidade',
	natureza_lancamento: 'Credito',
	data_vencimento: '2026-05-20',
	data_pagamento: null,
	valor: 100,
	valor_pago: 100,
	multa: null,
	juros: null,
	situacao: 'Aberto',
	tem_comprovante: false,
	estorno: false
};

const TOTAL = 120; // > POR_PAGINA (50) → 3 páginas

vi.mock('../services/api.js', () => ({
	getLancamentosPaginado: vi.fn(() => Promise.resolve({ itens: [{ ...ROW }], total: TOTAL })),
	getCliforDoUsuario: vi.fn(() => Promise.resolve(null)),
	getTiposConta: vi.fn(() => Promise.resolve([])),
	getClifors: vi.fn(() => Promise.resolve([])),
	getLotesClifor: vi.fn(() => Promise.resolve([])),
	fecharLancamento: vi.fn(),
	aprovarLancamento: vi.fn(),
	abonarLancamento: vi.fn(() => Promise.resolve({})),
	editarLancamento: vi.fn(() => Promise.resolve({})),
	deleteLancamento: vi.fn(() => Promise.resolve({})),
	anexarComprovante: vi.fn(),
	baixarComprovante: vi.fn(),
	removerComprovante: vi.fn(),
	getUser: vi.fn()
}));

vi.mock('../services/auth', () => ({
	isAdmin: () => true,
	isConsulta: () => false,
	hasPerfilMinimo: () => true,
	getUserFromToken: () => ({ sub: '1' })
}));

vi.mock('../services/cache', () => ({
	getCache: () => null,
	setCache: vi.fn()
}));

vi.mock('react-router-dom', () => ({
	useSearchParams: () => [new URLSearchParams()]
}));

vi.mock('../components/ToastStack.jsx', () => ({
	useToast: () => ({ mostrarToast: vi.fn() })
}));

vi.mock('../services/exportacaoContext.jsx', () => ({
	useExportacao: () => ({ iniciar: vi.fn() })
}));

vi.mock('../components/LancamentoModal.jsx', () => ({ default: () => null }));
vi.mock('../components/LoteLancamentosModal.jsx', () => ({ default: () => null }));
vi.mock('../components/ModalConfirm.jsx', () => ({
	default: ({ textoBotaoConfirmar, onConfirmar }) => <button onClick={onConfirmar}>{`Confirmar ${textoBotaoConfirmar}`}</button>
}));
vi.mock('../components/PerfilCompletoPopup.jsx', () => ({ default: () => null }));
vi.mock('../components/ExportarLancamentosModal.jsx', () => ({ default: () => null }));
vi.mock('../components/SituacaoBadge.jsx', () => ({
	default: ({ situacao }) => <span>{situacao}</span>,
	CLASSE_SITUACAO: {
		Estorno: 'badge-estorno',
		Pago: 'badge-pago',
		'Em análise': 'badge-analise',
		Abonado: 'badge-abonado',
		Vencido: 'badge-vencido',
		Aberto: 'badge-aberto'
	}
}));
vi.mock('../components/TimelineLancamentoModal.jsx', () => ({
	default: () => null,
	ultimaInteracao: () => null,
	formatarCarimbo: () => ''
}));

beforeEach(() => {
	vi.clearAllMocks();
	api.getLancamentosPaginado.mockResolvedValue({ itens: [{ ...ROW }], total: 1 });
	api.abonarLancamento.mockResolvedValue({});
});

const ultimaChamada = () => api.getLancamentosPaginado.mock.calls.at(-1)[0];

describe('ListaLancamentosPage — ordenação', () => {
	it('padrão: vencimento crescente, indicado no cabeçalho e na legenda', async () => {
		const { container } = render(<ListaLancamentosPage />);
		fireEvent.click(await screen.findByRole('button', { name: /Pesquisar/ }));
		await waitFor(() => expect(api.getLancamentosPaginado).toHaveBeenCalled());
		expect(ultimaChamada()).toEqual(expect.objectContaining({ ordenar_por: 'vencimento', ordem: 'asc' }));
		const ativo = container.querySelector('th[aria-sort="ascending"]');
		expect(ativo.textContent).toContain('Vencimento');
		expect(ativo.textContent).toContain('▲');
		expect(screen.getByText(/Ordenado por/).textContent).toContain('crescente');
	});

	it('duplo clique em outra coluna ordena por ela (crescente)', async () => {
		render(<ListaLancamentosPage />);
		fireEvent.click(await screen.findByRole('button', { name: /Pesquisar/ }));
		await waitFor(() => expect(api.getLancamentosPaginado).toHaveBeenCalled());
		fireEvent.doubleClick(screen.getByText('Vl. Lançamento'));
		await waitFor(() =>
			expect(ultimaChamada()).toEqual(expect.objectContaining({ ordenar_por: 'valor', ordem: 'asc', skip: 0 }))
		);
	});

	it('duplo clique na coluna já ordenada inverte a ordem', async () => {
		render(<ListaLancamentosPage />);
		fireEvent.click(await screen.findByRole('button', { name: /Pesquisar/ }));
		await waitFor(() => expect(api.getLancamentosPaginado).toHaveBeenCalled());
		fireEvent.doubleClick(screen.getByText('Vencimento', { selector: 'th' }));
		await waitFor(() =>
			expect(ultimaChamada()).toEqual(expect.objectContaining({ ordenar_por: 'vencimento', ordem: 'desc' }))
		);
		fireEvent.doubleClick(screen.getByText('Vencimento', { selector: 'th' }));
		await waitFor(() =>
			expect(ultimaChamada()).toEqual(expect.objectContaining({ ordenar_por: 'vencimento', ordem: 'asc' }))
		);
	});

	it('Enter no cabeçalho focado também ordena (teclado)', async () => {
		render(<ListaLancamentosPage />);
		fireEvent.click(await screen.findByRole('button', { name: /Pesquisar/ }));
		await waitFor(() => expect(api.getLancamentosPaginado).toHaveBeenCalled());
		const th = screen.getByText('Status', { selector: '.ll-th-longo' }).closest('th');
		fireEvent.keyDown(th, { key: 'Enter' });
		await waitFor(() =>
			expect(ultimaChamada()).toEqual(expect.objectContaining({ ordenar_por: 'status', ordem: 'asc' }))
		);
	});
});
