/** Parâmetros → Status do Mês: lista, salva (upsert) e remove o status dos meses. */

import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import MesStatusPage from '../pages/MesStatusPage.jsx';
import * as api from '../services/api.js';

vi.mock('../services/api.js', () => ({
	getMesesStatus: vi.fn(),
	setMesStatus: vi.fn(),
	deleteMesStatus: vi.fn()
}));
vi.mock('../components/ToastStack.jsx', () => ({ useToast: () => ({ mostrarToast: vi.fn() }) }));

beforeEach(() => {
	vi.clearAllMocks();
	api.getMesesStatus.mockResolvedValue([
		{ competencia: '2026-11-01', status: 'em_analise', definido: true },
		{ competencia: '2026-10-01', status: 'fechado', definido: true }
	]);
	api.setMesStatus.mockResolvedValue({});
	api.deleteMesStatus.mockResolvedValue({});
});

describe('MesStatusPage', () => {
	it('lista os meses cadastrados com o status em português', async () => {
		render(<MesStatusPage />);
		await screen.findByText('Novembro/2026');
		expect(screen.getByText('Outubro/2026')).toBeTruthy();
		expect(screen.getByText('Fechado', { selector: 'span' })).toBeTruthy();
		expect(screen.getByText('Em análise', { selector: 'span' })).toBeTruthy();
	});

	it('salvar envia a competência AAAA-MM e o status escolhido', async () => {
		render(<MesStatusPage />);
		await screen.findByText('Novembro/2026');
		fireEvent.change(screen.getByLabelText('Mês'), { target: { value: '2026-12' } });
		fireEvent.change(screen.getByLabelText('Status'), { target: { value: 'em_analise' } });
		fireEvent.click(screen.getByRole('button', { name: 'Salvar' }));
		await waitFor(() => expect(api.setMesStatus).toHaveBeenCalledWith('2026-12', 'em_analise'));
	});

	it('o botão da linha alterna o status do mês', async () => {
		render(<MesStatusPage />);
		await screen.findByText('Outubro/2026');
		fireEvent.click(screen.getByRole('button', { name: 'Reabrir (em análise)' }));
		await waitFor(() => expect(api.setMesStatus).toHaveBeenCalledWith('2026-10', 'em_analise'));
		fireEvent.click(screen.getByRole('button', { name: 'Fechar mês' }));
		await waitFor(() => expect(api.setMesStatus).toHaveBeenCalledWith('2026-11', 'fechado'));
	});

	it('remover pede confirmação e só então apaga', async () => {
		render(<MesStatusPage />);
		await screen.findByText('Outubro/2026');
		fireEvent.click(screen.getByRole('button', { name: 'Remover Outubro/2026' }));
		expect(api.deleteMesStatus).not.toHaveBeenCalled();
		fireEvent.click(await screen.findByRole('button', { name: 'Remover' }));
		await waitFor(() => expect(api.deleteMesStatus).toHaveBeenCalledWith('2026-10'));
	});
});
