/**
 * Contrato (decisão registrada no changelog): depois do login TODOS os perfis caem no
 * /dashboard — nem um link com ?redirect= desvia para outra tela.
 */

import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import Login from '../components/Login.jsx';
import * as api from '../services/api.js';

const navigate = vi.fn();

vi.mock('../services/api.js', () => ({
	loginUser: vi.fn(),
	getUser: vi.fn(),
	getDemoStatus: vi.fn(() => Promise.resolve({ demo_ativo: false })),
	esqueciSenha: vi.fn()
}));

vi.mock('react-router-dom', () => ({
	useNavigate: () => navigate,
	// ?redirect= apontando para outra tela: deve ser ignorado
	useSearchParams: () => [{ get: (k) => (k === 'redirect' ? '/lancamentos' : null) }],
	Link: ({ children }) => children
}));

beforeEach(() => {
	vi.clearAllMocks();
	api.getDemoStatus.mockResolvedValue({ demo_ativo: false });
	api.getUser.mockResolvedValue({ id_usuario: 1, tipo: 'Admin' });
});

it('login bem-sucedido vai sempre para /dashboard, mesmo com ?redirect=', async () => {
	// JWT mínimo: header.payload.assinatura, payload = {"sub":"1","exp":9999999999}
	const payload = btoa(JSON.stringify({ sub: '1', exp: 9999999999 }));
	api.loginUser.mockResolvedValue({ access_token: `h.${payload}.s` });

	render(<Login />);
	fireEvent.change(await screen.findByLabelText(/CPF ou Email/i), { target: { value: 'a@b.c' } });
	fireEvent.change(screen.getByLabelText('Senha'), { target: { value: 'x' } });
	fireEvent.click(screen.getByRole('button', { name: 'Entrar' }));

	await waitFor(() => expect(navigate).toHaveBeenCalledWith('/dashboard'));
	expect(navigate).not.toHaveBeenCalledWith('/lancamentos');
});
