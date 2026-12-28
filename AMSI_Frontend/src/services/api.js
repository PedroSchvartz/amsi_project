import { getToken, logout } from './auth';
import { loadingBus } from './loadingContext';

const BASE_URL = import.meta.env.VITE_API_URL;
const DB_SLEEP_MS = Number(import.meta.env.VITE_DB_SLEEP_MS ?? 120_000);

// Callback registrado pelo MonitorSessao — chamado direto no 401, sem evento de window
let _onSessaoExpirada = null;
export const setSessaoExpiradaCallback = (cb) => { _onSessaoExpirada = cb; };

// Marca o instante em que a última requisição terminou com sucesso.
// Inicializado com Date.now() para não disparar retry em erros imediatos
// logo após o app ser carregado.
let ultimaRespostaOk = Date.now();

// `silencioso`: não aciona o overlay global de carregamento. Usado em cargas de
// fundo (ex.: popular os selects de filtro ao abrir uma tela) que não devem
// mostrar "carregando" — o retry de banco adormecido continua valendo.
async function fetchComLoading(url, options, { silencioso = false } = {}) {
	if (!silencioso) loadingBus.iniciar();
	try {
		const res = await fetch(url, options);
		ultimaRespostaOk = Date.now();
		return res;
	} catch (err) {
		if (err instanceof TypeError) {
			// Banco Vercel adormecido: tenta novamente uma vez após delay
			if (Date.now() - ultimaRespostaOk > DB_SLEEP_MS) {
				try {
					await new Promise((r) => setTimeout(r, 4000));
					const res = await fetch(url, options);
					ultimaRespostaOk = Date.now();
					return res;
				} catch {
					// retry também falhou — cai no throw abaixo
				}
			}
			throw new Error('', { cause: err });
		}
		throw err;
	} finally {
		if (!silencioso) loadingBus.finalizar();
	}
}

// ─── Utilitário interno ────────────────────────────────────────────────────

function authHeaders() {
	return {
		'Content-Type': 'application/json',
		Authorization: `Bearer ${getToken()}`
	};
}

async function handleResponse(response, { noLogout = false, comTotal = false } = {}) {
	// Atualiza expiresAt com o header do backend (sliding session)
	const sessionExpires = response.headers.get('X-Session-Expires');
	if (sessionExpires) {
		localStorage.setItem('expiresAt', sessionExpires);
	}

	if (response.status === 401) {
		if (!noLogout) {
			logout();
			_onSessaoExpirada?.();
			throw new Error('sessao-expirada');
		}
	}
	if (!response.ok) {
		const error = await response.json().catch(() => ({}));
		const detail = error.detail;
		if (detail) {
			const message = Array.isArray(detail)
				? detail.map((e) => e.msg).join(', ')
				: detail;
			throw new Error(message);
		}
		const fallbacks = {
			400: 'Requisição inválida — verifique os dados enviados.',
			403: 'Sem permissão para esta ação.',
			404: 'Registro não encontrado.',
			409: 'Conflito: registro já existe ou possui dependências.',
			422: 'Dados inválidos — verifique os campos.',
			500: 'Erro interno do servidor. Tente novamente mais tarde.',
		};
		throw new Error(fallbacks[response.status] ?? `Erro ${response.status}.`);
	}
	const dados = await response.json();
	if (comTotal) {
		// X-Total-Count: total do conjunto filtrado (sem o limite da página). Exposto no CORS
		// pelo backend. Ausente/ inválido → cai no tamanho da página (degrada sem quebrar).
		const raw = response.headers.get('X-Total-Count');
		const total = raw != null ? Number(raw) : dados.length;
		return { itens: dados, total: Number.isFinite(total) ? total : dados.length };
	}
	return dados;
}

// ======================
// 🌐 AMBIENTE
// GET / → { status, ambiente }. Rótulo do cabeçalho: qual backend/banco está conectado.
// APP_ENV 'production' → Produção; qualquer outro (development/demo) → Sandbox.
// ======================

export const getAmbiente = async () => {
	try {
		const response = await fetchComLoading(`${BASE_URL}/`, {}, { silencioso: true });
		const { ambiente } = await response.json();
		return ambiente === 'production' ? 'Produção' : 'Sandbox';
	} catch {
		// Backend inacessível: não arriscar rotular errado — não exibe nada.
		return null;
	}
};

// ======================
// 🔐 AUTH
// response POST /auth/token: { access_token, token_type, primeiro_acesso }
// ======================

export const loginUser = async (email, senha) => {
	let response;
	try {
		response = await fetchComLoading(`${BASE_URL}/auth/token`, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({ email, senha })
		});
	} catch {
		// fetchComLoading lança em falha de rede (backend inacessível / banco adormecido).
		// Não é credencial inválida — sinalizamos problema de conexão.
		const error = new Error('Falha na conexão com o servidor. Tente novamente mais tarde.');
		error.status = 0;
		throw error;
	}
	const data = await response.json().catch(() => ({}));
	if (!response.ok) {
		// 401 é a única hipótese de credencial inválida. 5xx indica falha do servidor/banco —
		// não devemos sugerir que a senha está errada.
		let message;
		if (response.status === 401) {
			message = data?.detail?.[0]?.msg || data?.detail || 'Usuário ou senha inválidos';
		} else if (response.status >= 500) {
			message = 'Falha na conexão com o banco de dados. Tente novamente mais tarde.';
		} else {
			message = data?.detail?.[0]?.msg || data?.detail || 'Não foi possível entrar. Tente novamente.';
		}
		const error = new Error(message);
		error.status = response.status;
		throw error;
	}
	return data;
};

export const logoutUser = async () => {
	const response = await fetchComLoading(`${BASE_URL}/auth/logout`, {
		method: 'POST',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { senha_atual, senha_nova }
export const trocarSenha = async ({ senha_atual, nova_senha }) => {
	const response = await fetchComLoading(`${BASE_URL}/auth/trocar-senha`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify({ senha_atual, senha_nova: nova_senha })
	});
	return handleResponse(response, { noLogout: true });
};

// Autoatendimento de e-mail: usuário que entrou só pelo CPF (sem e-mail) cadastra o
// próprio e-mail. Salva direto (o backend valida formato + domínio). body: { email }
export const cadastrarEmail = async (email) => {
	const response = await fetchComLoading(`${BASE_URL}/auth/cadastrar-email`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify({ email })
	});
	return handleResponse(response, { noLogout: true });
};

// ─── Definição / recuperação de senha por token (rotas públicas, sem auth) ──────
// O backend nunca trafega senha: envia por e-mail um link com token de uso único
// (#token=). Estes três endpoints consomem esse fluxo. noLogout: true porque o
// usuário ainda não tem sessão — um 401 eventual não deve limpar o localStorage.

// Autoatendimento "esqueci a senha". Busca por Login (aceita login ou e-mail). Responde
// 200 com mensagem de sucesso quando reconhece o Login e ele tem e-mail; caso contrário
// retorna erro (handleResponse lança) com a mensagem a corrigir. body: { login }
export const esqueciSenha = async (login) => {
	const response = await fetchComLoading(`${BASE_URL}/auth/esqueci-senha`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ login })
	});
	return handleResponse(response, { noLogout: true });
};

// Valida o token do link SEM consumir — permite saudar o usuário pelo nome e
// detectar link expirado antes de ele digitar a senha. → { valido, nome }
export const validarTokenSenha = async (token) => {
	const response = await fetchComLoading(`${BASE_URL}/auth/validar-token-senha`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ token })
	});
	return handleResponse(response, { noLogout: true });
};

// Consome o token e grava a nova senha; o backend já devolve a sessão (auto-login).
// → { access_token, token_type, primeiro_acesso }
export const definirSenha = async ({ token, senha_nova }) => {
	const response = await fetchComLoading(`${BASE_URL}/auth/definir-senha`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ token, senha_nova })
	});
	return handleResponse(response, { noLogout: true });
};

// ======================
// 👤 USUÁRIOS
// ======================

export const getUsers = async (incluirExcluidos = false) => {
	const params = incluirExcluidos ? '?incluir_excluidos=true' : '';
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${params}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getUser = async (id_usuario) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { nome, login, email?, senha?, cargo, perfil_de_acesso, notificacao? }
// Login-only: login é a credencial. Sem e-mail, o admin manda a senha provisória; com
// e-mail, a senha é ignorada (o link "defina sua senha" governa). email='' vira null
// (EmailStr rejeita string vazia).
export const createUser = async (data) => {
	const temEmail = !!(data.email && data.email.trim());
	const body = {
		nome: data.nome,
		login: data.login,
		email: temEmail ? data.email : null,
		cargo: data.cargo || null,
		perfil_de_acesso: data.perfil_de_acesso,
		notificacao: data.notificacao ?? false
	};
	if (!temEmail) body.senha = data.senha;
	const response = await fetchComLoading(`${BASE_URL}/usuarios/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(body)
	});
	return handleResponse(response);
};

export const updateUser = async (id_usuario, data) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const deleteUser = async (id_usuario) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const resetarSenhaUsuario = async (id_usuario) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}/resetar-senha`, {
		method: 'POST',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// `email` opcional: quando informado, o backend cadastra o e-mail e notifica o usuário
// ("Salvar" na modal de conta sem e-mail). Sem e-mail → só reativa (backend notifica um
// e-mail já existente, se houver).
export const restaurarUsuario = async (id_usuario, { email } = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}/restaurar`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify({ email: email ?? null })
	});
	return handleResponse(response);
};
export const getCliforDoUsuario = async (id_usuario, { silencioso = false } = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}/clifor`, {
		method: 'GET',
		headers: authHeaders()
	}, { silencioso });
	if (response.status === 404) return null;
	return handleResponse(response, { noLogout: false });
};

export const getSugestaoClifor = async (id_usuario, nome = null) => {
	const params = nome ? `?nome=${encodeURIComponent(nome)}` : '';
	const response = await fetchComLoading(
		`${BASE_URL}/usuarios/${id_usuario}/clifor/sugestao${params}`,
		{
			method: 'GET',
			headers: authHeaders()
		}
	);
	return handleResponse(response);
};

export const associarCliforAoUsuario = async (id_usuario, id_clifor) => {
	const response = await fetchComLoading(
		`${BASE_URL}/usuarios/${id_usuario}/clifor/${id_clifor}/associar`,
		{
			method: 'POST',
			headers: authHeaders()
		}
	);
	return handleResponse(response);
};

export const desvincularCliforDoUsuario = async (id_usuario) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/${id_usuario}/clifor/desvincular`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Item 13: gera acesso (usuário com login = documento do clifor) a partir do clifor.
// Qualquer clifor pode virar usuário; senha inicial = 5 primeiros dígitos do documento.
export const gerarAcessoClifor = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/usuarios/clifor/${id_clifor}`, {
		method: 'POST',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 🏢 CLIENTE / FORNECEDOR
// ======================

export const getClifors = async (filtros = {}, { silencioso = false } = {}) => {
	const params = new URLSearchParams();
	if (filtros.nome) params.append('nome', filtros.nome);
	if (filtros.tipo_clifor) params.append('tipo_clifor', filtros.tipo_clifor);
	if (filtros.ativo != null) params.append('ativo', filtros.ativo);
	if (filtros.inadimplente != null) params.append('inadimplente', filtros.inadimplente);
	if (filtros.apenas_pendentes != null) params.append('apenas_pendentes', filtros.apenas_pendentes);
	if (filtros.pessoafisica_juridica != null)
		params.append('pessoafisica_juridica', filtros.pessoafisica_juridica);
	const query = params.toString() ? `?${params.toString()}` : '';
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/${query}`, {
		method: 'GET',
		headers: authHeaders()
	}, { silencioso });
	return handleResponse(response);
};

export const getClifor = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/${id_clifor}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getSaldosClifors = async () => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/saldos`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Lotes distintos cadastrados (não-nulos/não-vazios), ordenados — alimenta o filtro da listagem.
export const getLotesClifor = async ({ silencioso = false } = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/lotes`, {
		method: 'GET',
		headers: authHeaders()
	}, { silencioso });
	return handleResponse(response);
};

export const getCliforResumo = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/${id_clifor}/resumo`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { pessoafisica_juridica, cpf_cnpj, rg_inscricaoestadual, nome, datanascimento,
//         tipo_clifor ("C"|"F"|"A"), ativo?, inadimplente?, bloqueado?, associado? }
export const createClifor = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const updateClifor = async (id_clifor, data) => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/${id_clifor}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const anexarComprovante = async (id_lancamento, arquivo) => {
	const formData = new FormData();
	formData.append('arquivo', arquivo);
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}/comprovante`, {
		method: 'POST',
		headers: { Authorization: `Bearer ${localStorage.getItem('token')}` },
		body: formData
	});
	return handleResponse(response);
};

export const removerComprovante = async (id_lancamento) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}/comprovante`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const baixarComprovante = async (id_lancamento) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}/comprovante`, {
		method: 'GET',
		headers: authHeaders()
	});
	if (!response.ok) throw new Error('Comprovante não encontrado');
	const blob = await response.blob();
	const url = URL.createObjectURL(blob);
	window.open(url, '_blank');
};

export const deleteClifor = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/cliente_fornecedor/${id_clifor}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 📍 ENDEREÇO
// ======================

export const getEnderecos = async () => {
	const response = await fetchComLoading(`${BASE_URL}/endereco/`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getEndereco = async (id_endereco) => {
	const response = await fetchComLoading(`${BASE_URL}/endereco/${id_endereco}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getEnderecosPorClifor = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/endereco/por-clifor/${id_clifor}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { id_clifor_fk, logradouro, numero, bairro, cidade, uf, cep,
//         enderecoprimario?, complemento? }
export const createEndereco = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/endereco/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const updateEndereco = async (id_endereco, data) => {
	const response = await fetchComLoading(`${BASE_URL}/endereco/${id_endereco}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const deleteEndereco = async (id_endereco) => {
	const response = await fetchComLoading(`${BASE_URL}/endereco/${id_endereco}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 📞 CONTATO
// ======================

export const getContatos = async () => {
	const response = await fetchComLoading(`${BASE_URL}/contato/`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getContato = async (id_contato) => {
	const response = await fetchComLoading(`${BASE_URL}/contato/${id_contato}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getContatosPorClifor = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/contato/por-clifor/${id_clifor}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { id_clifor_fk, tipocontato, info_do_contato, contato_principal? }
export const createContato = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/contato/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const updateContato = async (id_contato, data) => {
	const response = await fetchComLoading(`${BASE_URL}/contato/${id_contato}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const deleteContato = async (id_contato) => {
	const response = await fetchComLoading(`${BASE_URL}/contato/${id_contato}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 💰 LANÇAMENTO
// ======================

// Filtros disponíveis (todos opcionais):
//   id_clifor, id_tipo_conta — number
//   natureza — "Debito" | "Credito"
//   apenas_abertos, apenas_vencidos, estorno — boolean
//   data_vencimento_de, data_vencimento_ate,
//   data_lancamento_de, data_lancamento_ate — string ISO (YYYY-MM-DD)
//   valor_minimo, valor_maximo — number

// Monta a query string dos filtros de lançamento. Compartilhada entre a listagem
// e a exportação — assim os dois nunca divergem nos parâmetros enviados.
function montarParamsLancamentos(filtros = {}) {
	const params = new URLSearchParams();
	if (filtros.id_clifor != null) params.append('id_clifor', filtros.id_clifor);
	if (filtros.id_tipo_conta != null) params.append('id_tipo_conta', filtros.id_tipo_conta);
	if (filtros.natureza) params.append('natureza', filtros.natureza);
	if (filtros.apenas_abertos != null) params.append('apenas_abertos', filtros.apenas_abertos);
	if (filtros.apenas_vencidos != null) params.append('apenas_vencidos', filtros.apenas_vencidos);
	if (filtros.apenas_em_analise != null)
		params.append('apenas_em_analise', filtros.apenas_em_analise);
	if (filtros.apenas_quitados != null) params.append('apenas_quitados', filtros.apenas_quitados);
	if (filtros.apenas_abonados != null) params.append('apenas_abonados', filtros.apenas_abonados);
	if (filtros.apenas_com_comprovante != null)
		params.append('apenas_com_comprovante', filtros.apenas_com_comprovante);
	if (filtros.apenas_sem_comprovante != null)
		params.append('apenas_sem_comprovante', filtros.apenas_sem_comprovante);
	if (filtros.data_vencimento_de) params.append('data_vencimento_de', filtros.data_vencimento_de);
	if (filtros.data_vencimento_ate)
		params.append('data_vencimento_ate', filtros.data_vencimento_ate);
	if (filtros.data_lancamento_de) params.append('data_lancamento_de', filtros.data_lancamento_de);
	if (filtros.data_lancamento_ate) params.append('data_lancamento_ate', filtros.data_lancamento_ate);
	if (filtros.data_pagamento_de) params.append('data_pagamento_de', filtros.data_pagamento_de);
	if (filtros.data_pagamento_ate) params.append('data_pagamento_ate', filtros.data_pagamento_ate);
	if (filtros.estorno != null) params.append('estorno', filtros.estorno);
	if (filtros.valor_minimo != null) params.append('valor_minimo', filtros.valor_minimo);
	if (filtros.valor_maximo != null) params.append('valor_maximo', filtros.valor_maximo);
	if (filtros.lote != null) params.append('lote', filtros.lote);
	if (filtros.lote_clifor != null) params.append('lote_clifor', filtros.lote_clifor);
	if (filtros.skip != null) params.append('skip', filtros.skip);
	if (filtros.limit != null) params.append('limit', filtros.limit);
	if (filtros.ordenar_por) params.append('ordenar_por', filtros.ordenar_por);
	if (filtros.ordem) params.append('ordem', filtros.ordem);
	return params.toString() ? `?${params.toString()}` : '';
}

export const getLancamentos = async (filtros = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${montarParamsLancamentos(filtros)}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Paginada: devolve { itens, total } lendo o X-Total-Count. Separada de getLancamentos de
// propósito — o LoteLancamentosModal e seus testes esperam o array puro, então o contrato
// antigo não muda. A tela de listagem usa esta.
export const getLancamentosPaginado = async (filtros = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${montarParamsLancamentos(filtros)}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response, { comTotal: true });
};

// ─── Exportação de lançamentos em .xlsx (assíncrona; ver exportacaoContext) ──────

// Inicia o job no backend (nova consulta com os filtros) → { job_id }.
export const iniciarExportacao = async (filtros = {}) => {
	const response = await fetchComLoading(
		`${BASE_URL}/lancamento/exportar${montarParamsLancamentos(filtros)}`,
		{ method: 'POST', headers: authHeaders() }
	);
	return handleResponse(response);
};

// Consulta o andamento → { status: 'processando'|'concluido'|'cancelado'|'erro', error }.
// Usa fetch direto (não fetchComLoading) porque é chamada em polling: passar pelo
// loading bus faria o overlay global piscar a cada verificação.
export const statusExportacao = async (jobId) => {
	const response = await fetch(`${BASE_URL}/lancamento/exportar/${jobId}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Baixa o arquivo pronto e dispara o download (não abre aba).
export const baixarExportacao = async (jobId) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/exportar/${jobId}/download`, {
		method: 'GET',
		headers: authHeaders()
	});
	if (!response.ok) throw new Error('Não foi possível baixar a exportação.');
	const agora = new Date();
	const p = (n) => String(n).padStart(2, '0');
	const nome = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') || '')?.[1]
		|| `lancamentos_${agora.getFullYear()}-${p(agora.getMonth() + 1)}-${p(agora.getDate())}_${p(agora.getHours())}-${p(agora.getMinutes())}-${p(agora.getSeconds())}.xlsx`;
	const blob = await response.blob();
	const url = URL.createObjectURL(blob);
	const a = document.createElement('a');
	a.href = url;
	a.download = nome;
	document.body.appendChild(a);
	a.click();
	a.remove();
	URL.revokeObjectURL(url);
};

// Pede ao backend para zipar e enviar o arquivo ao e-mail do usuário logado.
export const enviarExportacaoEmail = async (jobId) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/exportar/${jobId}/enviar-email`, {
		method: 'POST',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Cancela o job e avisa o backend para parar o processo.
export const cancelarExportacao = async (jobId) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/exportar/${jobId}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getLancamentosResumo = async (filtros = {}) => {
	const params = new URLSearchParams();
	if (filtros.data_pagamento_de) params.append('data_pagamento_de', filtros.data_pagamento_de);
	if (filtros.data_pagamento_ate) params.append('data_pagamento_ate', filtros.data_pagamento_ate);
	if (filtros.id_clifor != null) params.append('id_clifor', filtros.id_clifor);
	if (filtros.id_tipo_conta != null) params.append('id_tipo_conta', filtros.id_tipo_conta);
	if (filtros.natureza) params.append('natureza', filtros.natureza);
	const query = params.toString() ? `?${params.toString()}` : '';
	const response = await fetchComLoading(`${BASE_URL}/lancamento/resumo${query}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getResumoPorTipo = async (filtros = {}) => {
	const params = new URLSearchParams();
	if (filtros.data_pagamento_de) params.append('data_pagamento_de', filtros.data_pagamento_de);
	if (filtros.data_pagamento_ate) params.append('data_pagamento_ate', filtros.data_pagamento_ate);
	if (filtros.natureza) params.append('natureza', filtros.natureza);
	if (filtros.estorno != null) params.append('estorno', filtros.estorno);
	const query = params.toString() ? `?${params.toString()}` : '';
	const response = await fetchComLoading(`${BASE_URL}/lancamento/resumo-por-tipo${query}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getLancamento = async (id_lancamento) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getLancamentosPorClifor = async (id_clifor) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/por-clifor/${id_clifor}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getLancamentosPorUsuario = async (id_usuario) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/por-usuario/${id_usuario}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { id_usuario_fk_lancamento, id_clifor_relacionado_fk, id_tipo_conta_fk,
//         valor, data_vencimento, natureza_lancamento ("Debito"|"Credito"), observacao? }
export const createLancamento = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

// body: { ids_clifor: [...], id_usuario_fk_lancamento, id_tipo_conta_fk,
//         valor, data_vencimento, natureza_lancamento ("Debito"|"Credito"), observacao? }
export const createLancamentoMassa = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/massa`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

// Efetivação (Aberto → Em análise). Quem efetivou sai do token — o corpo não manda ator.
// body: { data_pagamento?, valor_pago?, multa?, juros?, observacao_pagamento?, estorno? }
export const fecharLancamento = async (id_lancamento, data) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

// Em análise → Pago. Só administrador; o aprovador sai do token no backend.
export const aprovarLancamento = async (id_lancamento) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}/aprovar`, {
		method: 'POST',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Aberto → Abonado (dispensa o pagamento, dá baixa; não soma em receita/despesa). Só administrador.
export const abonarLancamento = async (id_lancamento) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}/abonar`, {
		method: 'POST',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const deleteLancamento = async (id_lancamento) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const editarLancamento = async (id_lancamento, data) => {
	const response = await fetchComLoading(`${BASE_URL}/lancamento/${id_lancamento}/editar`, {
		method: 'PATCH',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

// ======================
// 🏷️ TIPO DE CONTA
// ======================

export const getTiposConta = async ({ silencioso = false } = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/tipo_conta/`, {
		method: 'GET',
		headers: authHeaders()
	}, { silencioso });
	return handleResponse(response);
};

export const getTipoConta = async (id_tipo_conta) => {
	const response = await fetchComLoading(`${BASE_URL}/tipo_conta/${id_tipo_conta}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { descricao_conta, natureza_conta ("Debito"|"Credito"), observacao? }
export const createTipoConta = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/tipo_conta/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const updateTipoConta = async (id_tipo_conta, data) => {
	const response = await fetchComLoading(`${BASE_URL}/tipo_conta/${id_tipo_conta}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const deleteTipoConta = async (id_tipo_conta) => {
	const response = await fetchComLoading(`${BASE_URL}/tipo_conta/${id_tipo_conta}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 🎯 PARAMETRIZAÇÃO
// ======================

// Seleções nomeadas de clifors por Tipo de Conta. Com id_tipo_conta, filtra as
// daquele tipo (usado no Novo Lançamento). Resposta de cada item:
// { id_parametrizacao, nome, id_tipo_conta_fk, descricao_tipo_conta, valor, ids_clifor, total }.
export const getParametrizacoes = async ({ id_tipo_conta } = {}) => {
	const url = id_tipo_conta != null
		? `${BASE_URL}/parametrizacao/?id_tipo_conta=${id_tipo_conta}`
		: `${BASE_URL}/parametrizacao/`;
	const response = await fetchComLoading(url, { method: 'GET', headers: authHeaders() });
	return handleResponse(response);
};

// body: { nome, id_tipo_conta_fk, valor?, ids_clifor: [...] } — só Admin.
export const createParametrizacao = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/parametrizacao/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

// Substituição completa (nome, tipo, valor e lista de clifors) — só Admin.
export const updateParametrizacao = async (id_parametrizacao, data) => {
	const response = await fetchComLoading(`${BASE_URL}/parametrizacao/${id_parametrizacao}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const deleteParametrizacao = async (id_parametrizacao) => {
	const response = await fetchComLoading(`${BASE_URL}/parametrizacao/${id_parametrizacao}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 🗓️ STATUS DO MÊS
// ======================

// competencia = "AAAA-MM". Qualquer perfil lê. Resposta: { competencia, status: 'fechado'|'em_analise',
// definido, atualizado_em }; mês sem cadastro volta { status: 'em_analise', definido: false }.
export const getMesStatus = async (competencia) => {
	const response = await fetchComLoading(`${BASE_URL}/mes-status/${competencia}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Só Admin: meses com status cadastrado (mais recente primeiro).
export const getMesesStatus = async () => {
	const response = await fetchComLoading(`${BASE_URL}/mes-status/`, { method: 'GET', headers: authHeaders() });
	return handleResponse(response);
};

// Só Admin: upsert. status = 'fechado' | 'em_analise'.
export const setMesStatus = async (competencia, status) => {
	const response = await fetchComLoading(`${BASE_URL}/mes-status/${competencia}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify({ status })
	});
	return handleResponse(response);
};

// Só Admin: remove o cadastro (mês volta a "Em análise").
export const deleteMesStatus = async (competencia) => {
	const response = await fetchComLoading(`${BASE_URL}/mes-status/${competencia}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 🕑 HISTÓRICO DE ACESSO (Admin)
// ======================

// params: { inicio, fim } em AAAA-MM-DD (datas inclusivas). Resposta: { totais, por_usuario,
// por_acao, por_dia, nunca_acessaram } — ver backend/routes/acessos.py.
const queryString = (params) => {
	const q = new URLSearchParams();
	Object.entries(params).forEach(([k, v]) => {
		if (v !== undefined && v !== null && v !== '') q.set(k, v);
	});
	const s = q.toString();
	return s ? `?${s}` : '';
};

export const getAcessosResumo = async (params = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/acessos/resumo${queryString(params)}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// params: { inicio, fim, id_usuario, perfil, acao: criar|editar|apagar, entidade, limit, offset }
// Resposta: { total, itens: [sessão] }.
export const getAcessos = async (params = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/acessos/${queryString(params)}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// O que uma sessão fez: { acoes: [...], alteracoes: [...] } (alteracoes só existe após a auditoria por campo).
export const getAcoesDaSessao = async (id_login) => {
	const response = await fetchComLoading(`${BASE_URL}/acessos/${id_login}/acoes`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Visitas às telas (beacon). Telemetria informativa: modo silencioso (sem overlay) e quem chama ignora o erro.
// Backend responde 204, idempotente por sessão e tela.
export const postVisitaTela = async (tela) => {
	const response = await fetchComLoading(
		`${BASE_URL}/acessos/tela`,
		{ method: 'POST', headers: authHeaders(), body: JSON.stringify({ tela }) },
		{ silencioso: true }
	);
	return handleResponse(response);
};

// Quem acessou / não acessou cada tela no período: { inicio, fim, telas: [{ tela, rotulo, acessaram, nao_acessaram }] }.
export const getAcessosPorTela = async (params = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/acessos/telas${queryString(params)}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// Histórico de um usuário, sessões da mais recente à mais antiga: { usuario, total_sessoes, sessoes: [...] }.
// params: { inicio, fim, limit (1-100), offset }; sem inicio/fim = histórico inteiro.
export const getAcessosDoUsuario = async (id_usuario, params = {}) => {
	const response = await fetchComLoading(`${BASE_URL}/acessos/usuario/${id_usuario}${queryString(params)}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 📋 LOGIN / SESSÕES
// ======================

export const getLogins = async () => {
	const response = await fetchComLoading(`${BASE_URL}/login/`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getLogin = async (id_login) => {
	const response = await fetchComLoading(`${BASE_URL}/login/${id_login}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

export const getLoginsPorUsuario = async (id_usuario) => {
	const response = await fetchComLoading(`${BASE_URL}/login/por-usuario/${id_usuario}`, {
		method: 'GET',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// body: { id_usuario_fk, dispositivo_logado, localizacao, navegador }
export const registrarLogin = async (data) => {
	const response = await fetchComLoading(`${BASE_URL}/login/`, {
		method: 'POST',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

// body: { data_logout? }
export const registrarLogout = async (id_login, data) => {
	const response = await fetchComLoading(`${BASE_URL}/login/${id_login}`, {
		method: 'PUT',
		headers: authHeaders(),
		body: JSON.stringify(data)
	});
	return handleResponse(response);
};

export const deleteLogin = async (id_login) => {
	const response = await fetchComLoading(`${BASE_URL}/login/${id_login}`, {
		method: 'DELETE',
		headers: authHeaders()
	});
	return handleResponse(response);
};

// ======================
// 🧪 DEMO — Auto-registro para ensaio
// Ativo apenas quando o backend está com APP_ENV=demo
// ======================

export const getDemoStatus = async () => {
	try {
		const response = await fetch(`${BASE_URL}/demo/status`);
		if (!response.ok) return { demo_ativo: false };
		return await response.json();
	} catch {
		return { demo_ativo: false };
	}
};

export const demoRegistro = async ({ nome, email, senha, cargo, perfil_de_acesso }) => {
	const response = await fetchComLoading(`${BASE_URL}/demo/registro`, {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ nome, email, senha, cargo, perfil_de_acesso })
	});
	const data = await response.json().catch(() => ({}));
	if (!response.ok) {
		const message = data?.detail || 'Erro ao criar conta.';
		throw new Error(message);
	}
	return data;
};
