// Formatadores e rótulos compartilhados pela página de Histórico de Acesso e seus componentes.

const ROTULO_ACAO = { criar: 'Criar', editar: 'Editar', apagar: 'Apagar' };
// Chave que o backend grava em log_atividade.entidade -> nome para o usuário.
export const ENTIDADES = {
	lancamento: 'lançamento',
	clifor: 'cadastro de clifor',
	usuario: 'usuário',
	tipo_conta: 'tipo de conta',
	endereco: 'endereço',
	contato: 'contato',
	mes_status: 'status do mês',
	login: 'sessão',
	auth: 'autenticação'
};

export const nomeEntidade = (e) => (e ? ENTIDADES[e] || e : 'outros');
export const rotuloAcao = (acao, entidade) => `${ROTULO_ACAO[acao] || acao} ${nomeEntidade(entidade)}`;

export const dois = (n) => String(n).padStart(2, '0');

export const fmtDataHora = (iso) =>
	iso
		? new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
		: '—';
export const fmtHora = (iso) => new Date(iso).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });

export const fmtDuracao = (seg) => {
	if (seg === null || seg === undefined) return '—';
	if (seg < 60) return '< 1 min';
	const min = Math.floor(seg / 60);
	if (min < 60) return `${min} min`;
	return `${Math.floor(min / 60)} h ${dois(min % 60)} min`;
};

// User-Agent -> "Chrome · Windows". Só o suficiente para reconhecer o aparelho; o texto bruto fica no title.
export const resumirNavegador = (ua = '') => {
	const nav = /Edg\//.test(ua) ? 'Edge' : /OPR\//.test(ua) ? 'Opera' : /Firefox\//.test(ua) ? 'Firefox' : /Chrome\//.test(ua) ? 'Chrome' : /Safari\//.test(ua) ? 'Safari' : null;
	const so = /Windows/.test(ua) ? 'Windows' : /Android/.test(ua) ? 'Android' : /iPhone|iPad/.test(ua) ? 'iOS' : /Mac OS/.test(ua) ? 'macOS' : /Linux/.test(ua) ? 'Linux' : null;
	return [nav, so].filter(Boolean).join(' · ') || ua.slice(0, 40) || '—';
};
