import { useState, useEffect } from 'react';
import { getMesesStatus, setMesStatus, deleteMesStatus } from '../services/api';
import { useToast } from '../components/ToastStack.jsx';
import ModalConfirm from '../components/ModalConfirm.jsx';

const NOMES_MES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
const ROTULO = { fechado: 'Fechado', em_analise: 'Em análise' };

// "2026-09-01" -> "2026-09" (chave de competência da API)
const comp = (dataIso) => dataIso.slice(0, 7);
const rotuloMes = (dataIso) => {
	const [ano, m] = dataIso.split('-').map(Number);
	return `${NOMES_MES[m - 1]}/${ano}`;
};

function mesAtual() {
	const d = new Date();
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
}

/**
 * Parâmetros → Status do Mês. O Admin cadastra se cada mês está "Fechado" ou
 * "Em análise"; o dashboard mostra isso como tag. Só informativo (não trava
 * lançamentos). Mês sem cadastro aparece como "Em análise". Acesso: Admin (gate na rota).
 */
function MesStatusPage() {
	const { mostrarToast } = useToast();
	const [lista, setLista] = useState([]);
	const [loading, setLoading] = useState(true);
	const [mes, setMes] = useState(mesAtual());
	const [status, setStatus] = useState('fechado');
	const [confirmarRemover, setConfirmarRemover] = useState(null);

	const carregar = async () => {
		try {
			setLoading(true);
			setLista(await getMesesStatus());
		} catch (err) {
			mostrarToast(err.message || 'Erro ao carregar status dos meses', 'erro');
		} finally {
			setLoading(false);
		}
	};

	useEffect(() => {
		carregar();
	}, []);

	const salvar = async (competencia, novoStatus) => {
		try {
			await setMesStatus(competencia, novoStatus);
			mostrarToast('Status do mês salvo.');
			carregar();
		} catch (err) {
			mostrarToast(err.message || 'Erro ao salvar status do mês', 'erro');
		}
	};

	const remover = async () => {
		try {
			await deleteMesStatus(comp(confirmarRemover.competencia));
			mostrarToast('Cadastro removido; o mês volta a "Em análise".');
		} catch (err) {
			mostrarToast(err.message || 'Erro ao remover status do mês', 'erro');
		} finally {
			setConfirmarRemover(null);
			carregar();
		}
	};

	const cardStyle = { background: 'var(--bg-card)', borderRadius: 12, border: '1px solid var(--border)' };
	// Mesmo rótulo das demais telas de formulário (ex.: ParametrizacaoEditModal).
	const rotuloStyle = { display: 'block', fontSize: '0.8rem', fontWeight: 600, color: 'var(--text-muted)' };

	return (
		<div style={{ maxWidth: 720, margin: '0 auto', padding: '24px 16px' }}>
			{confirmarRemover && (
				<ModalConfirm
					titulo="Remover status do mês"
					mensagem={`Remover o cadastro de ${rotuloMes(confirmarRemover.competencia)}? O mês volta a aparecer como "Em análise".`}
					textoBotaoConfirmar="Remover"
					textoBotaoCancelar="Cancelar"
					onConfirmar={remover}
					onCancelar={() => setConfirmarRemover(null)}
					variante="perigo"
				/>
			)}

			<h2 style={{ margin: '0 0 6px', fontFamily: 'var(--font-display)' }}>Status do Mês</h2>
			<p style={{ margin: '0 0 20px', color: 'var(--text-muted)', fontSize: '0.875rem' }}>
				Aparece como tag no Dashboard. É só informativo: não bloqueia lançamentos. Mês sem cadastro aparece como "Em análise".
			</p>

			<form
				onSubmit={(e) => {
					e.preventDefault();
					if (mes) salvar(mes, status);
				}}
				style={{ ...cardStyle, padding: 16, display: 'flex', gap: 12, alignItems: 'flex-end', flexWrap: 'wrap', marginBottom: 20 }}
			>
				<div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
					<label htmlFor="ms-mes" style={rotuloStyle}>Mês</label>
					<input id="ms-mes" type="month" value={mes} onChange={(e) => setMes(e.target.value)} required />
				</div>
				<div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
					<label htmlFor="ms-status" style={rotuloStyle}>Status</label>
					<select id="ms-status" value={status} onChange={(e) => setStatus(e.target.value)}>
						<option value="fechado">Fechado</option>
						<option value="em_analise">Em análise</option>
					</select>
				</div>
				<button
					type="submit"
					style={{ padding: '8px 18px', borderRadius: 8, border: 'none', background: 'var(--primary)', color: 'var(--bg-card)', fontWeight: 600, fontSize: '0.875rem', cursor: 'pointer' }}
				>
					Salvar
				</button>
			</form>

			{loading ? (
				<p style={{ color: 'var(--text-muted)' }}>Carregando...</p>
			) : lista.length === 0 ? (
				<p style={{ color: 'var(--text-muted)' }}>Nenhum mês cadastrado.</p>
			) : (
					<ul style={{ ...cardStyle, listStyle: 'none', margin: 0, padding: 0, maxHeight: '55vh', overflowY: 'auto' }}>
						{lista.map((m, i) => (
							<li
								key={m.competencia}
								style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, padding: '12px 14px', borderBottom: i < lista.length - 1 ? '1px solid var(--border)' : 'none' }}
							>
								<div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
									<span style={{ fontWeight: 600 }}>{rotuloMes(m.competencia)}</span>
									<span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>{ROTULO[m.status]}</span>
								</div>
								<div style={{ display: 'flex', gap: 6 }}>
									<button
										onClick={() => salvar(comp(m.competencia), m.status === 'fechado' ? 'em_analise' : 'fechado')}
										style={{ padding: '6px 12px', borderRadius: 6, border: '1px solid var(--border-control)', background: 'transparent', color: 'var(--text)', cursor: 'pointer', fontSize: '0.8rem' }}
									>
										{m.status === 'fechado' ? 'Reabrir (em análise)' : 'Fechar mês'}
									</button>
									<button
										onClick={() => setConfirmarRemover(m)}
										aria-label={`Remover ${rotuloMes(m.competencia)}`}
										style={{ padding: '6px 12px', borderRadius: 6, border: '1px solid var(--badge-vencido-border)', background: 'transparent', color: 'var(--badge-vencido-fg)', cursor: 'pointer', fontSize: '0.8rem' }}
									>
										<i className="bi bi-trash"></i>
									</button>
								</div>
							</li>
						))}
					</ul>
			)}
		</div>
	);
}

export default MesStatusPage;
