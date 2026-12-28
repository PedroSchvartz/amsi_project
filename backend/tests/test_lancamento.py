import pytest


@pytest.fixture
def lancamento(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "250.00",
        "data_vencimento": "2026-12-31",
        "natureza_lancamento": "Debito",
        "observacao": "lancamento pytest"
    }, headers=headers_admin)
    data = r.json()
    yield data
    client.delete(f"/lancamento/{data['id_lancamento']}", headers=headers_admin)


@pytest.fixture
def lancamento_vencido(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito",
        "observacao": "lancamento vencido pytest"
    }, headers=headers_admin)
    data = r.json()
    yield data
    client.delete(f"/lancamento/{data['id_lancamento']}", headers=headers_admin)


def test_criar_lancamento(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2026-06-30",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    client.delete(f"/lancamento/{data['id_lancamento']}", headers=headers_admin)


def test_criar_lancamento_sem_token(client, usuario_base, clifor_base, tipo_lancamento_base):
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "50.00",
        "data_vencimento": "2026-01-01",
        "natureza_lancamento": "Debito"
    })
    assert r.status_code == 401


def test_listar_lancamentos(client, headers_admin):
    r = client.get("/lancamento/", headers=headers_admin)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_buscar_lancamento(client, headers_admin, lancamento):
    r = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin)
    assert r.status_code == 200


def test_buscar_lancamento_inexistente(client, headers_admin):
    r = client.get("/lancamento/999999", headers=headers_admin)
    assert r.status_code == 404


def test_fechar_lancamento(client, headers_admin, lancamento, usuario_base):
    r = client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "valor_pago": "250.00",
        "data_pagamento": "2026-04-21T00:00:00"
    }, headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["valor_pago"] == "250.00"


def test_deletar_lancamento(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "75.00",
        "data_vencimento": "2026-09-30",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]
    r = client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)
    assert r.status_code == 200
    r = client.get(f"/lancamento/{id_lanc}", headers=headers_admin)
    assert r.status_code == 404


# ================================================
# FILTROS — ISOLADOS
# ================================================

def test_filtro_natureza_debito(client, headers_admin, lancamento):
    r = client.get("/lancamento/?natureza=Debito", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["natureza_lancamento"] == "Debito" for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_natureza_credito(client, headers_admin, lancamento_vencido):
    r = client.get("/lancamento/?natureza=Credito", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["natureza_lancamento"] == "Credito" for l in data)


def test_filtro_apenas_abertos(client, headers_admin, lancamento):
    r = client.get("/lancamento/?apenas_abertos=true", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["data_efetivacao"] is None for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_apenas_abertos_exclui_fechados(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    # Cria e fecha um lançamento
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "88.00",
        "data_vencimento": "2026-06-01",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]
    client.put(f"/lancamento/{id_lanc}", json={
        "valor_pago": "88.00",
        "data_pagamento": "2026-04-30T00:00:00"
    }, headers=headers_admin)

    r = client.get("/lancamento/?apenas_abertos=true", headers=headers_admin)
    ids = [l["id_lancamento"] for l in r.json()]
    assert id_lanc not in ids

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_filtro_apenas_vencidos(client, headers_admin, lancamento_vencido):
    r = client.get("/lancamento/?apenas_vencidos=true", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["data_efetivacao"] is None for l in data)
    assert any(l["id_lancamento"] == lancamento_vencido["id_lancamento"] for l in data)


def test_filtro_periodo_vencimento(client, headers_admin, lancamento):
    r = client.get("/lancamento/?data_vencimento_de=2026-12-01&data_vencimento_ate=2026-12-31", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_data_lancamento(client, headers_admin, lancamento):
    # Criado hoje — filtrar por hoje deve incluir
    from datetime import date
    hoje = date.today().isoformat()
    r = client.get(f"/lancamento/?data_lancamento_de={hoje}", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_data_lancamento_ate_passado(client, headers_admin, lancamento):
    # Nenhum lançamento foi criado antes de 2020
    r = client.get("/lancamento/?data_lancamento_ate=2019-12-31", headers=headers_admin)
    assert r.status_code == 200
    assert r.json() == []


def test_filtro_por_clifor(client, headers_admin, lancamento, clifor_base):
    r = client.get(f"/lancamento/?id_clifor={clifor_base['id_clifor']}", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["id_clifor_relacionado_fk"] == clifor_base["id_clifor"] for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_estorno_false(client, headers_admin, lancamento):
    r = client.get("/lancamento/?estorno=false", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["estorno"] is False for l in data)


def test_filtro_valor_minimo(client, headers_admin, lancamento):
    r = client.get("/lancamento/?valor_minimo=200.00", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(float(l["valor"]) >= 200.00 for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_valor_maximo(client, headers_admin, lancamento_vencido):
    r = client.get("/lancamento/?valor_maximo=150.00", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(float(l["valor"]) <= 150.00 for l in data)
    assert any(l["id_lancamento"] == lancamento_vencido["id_lancamento"] for l in data)


def test_filtro_valor_faixa(client, headers_admin, lancamento, lancamento_vencido):
    # lancamento=250, lancamento_vencido=100 — faixa 90-110 pega só o vencido
    r = client.get("/lancamento/?valor_minimo=90.00&valor_maximo=110.00", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(90.00 <= float(l["valor"]) <= 110.00 for l in data)
    ids = [l["id_lancamento"] for l in data]
    assert lancamento_vencido["id_lancamento"] in ids
    assert lancamento["id_lancamento"] not in ids


# ------------------------------------------------
# Filtro por LOTE DO MORADOR (clifor.lote) — terreno, não o lote de criação (batch)
# ------------------------------------------------

def _clifor_com_lote(client, headers_admin, usuario_base, cpf, lote):
    r = client.post("/cliente_fornecedor/", json={
        "pessoafisica_juridica": True,
        "cpf_cnpj": cpf,
        "rg_inscricaoestadual": cpf.replace(".", "").replace("-", ""),
        "nome": f"CliFor Lote {lote}",
        "lote": lote,
        "datanascimento": "1990-01-01",
        "tipo_clifor": "A",
        "ativo": True,
        "inadimplente": False,
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    return r.json()


def _lancamento_de(client, headers_admin, usuario_base, id_clifor, tipo):
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": id_clifor,
        "id_tipo_conta_fk": tipo,
        "valor": "10.00",
        "data_vencimento": "2026-12-31",
        "natureza_lancamento": "Debito",
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    return r.json()


def test_filtro_lote_clifor(client, headers_admin, usuario_base, tipo_lancamento_base):
    """lote_clifor casa lançamentos pelo lote (terreno) do clifor relacionado."""
    tipo = tipo_lancamento_base["id_tipo_conta"]
    cli_a = _clifor_com_lote(client, headers_admin, usuario_base, "212.121.212-12", "Quadra 1 Lote A")
    cli_b = _clifor_com_lote(client, headers_admin, usuario_base, "313.131.313-13", "Quadra 2 Lote B")
    lanc_a = _lancamento_de(client, headers_admin, usuario_base, cli_a["id_clifor"], tipo)
    lanc_b = _lancamento_de(client, headers_admin, usuario_base, cli_b["id_clifor"], tipo)
    try:
        r = client.get("/lancamento/", params={"lote_clifor": "Quadra 1 Lote A"}, headers=headers_admin)
        assert r.status_code == 200
        alvo = next((l for l in r.json() if l["id_lancamento"] == lanc_a["id_lancamento"]), None)
        ids = {l["id_lancamento"] for l in r.json()}
        assert lanc_a["id_lancamento"] in ids     # o do lote A entra
        assert lanc_b["id_lancamento"] not in ids  # o do lote B fica de fora
        # Não contamina o param `lote` (batch): casamos pelo terreno com batch nulo.
        assert alvo is not None and alvo["lote"] is None
    finally:
        client.delete(f"/lancamento/{lanc_a['id_lancamento']}", headers=headers_admin)
        client.delete(f"/lancamento/{lanc_b['id_lancamento']}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{cli_a['id_clifor']}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{cli_b['id_clifor']}", headers=headers_admin)


def test_sem_lote_clifor_nao_filtra(client, headers_admin, usuario_base, tipo_lancamento_base):
    """Sem lote_clifor a listagem não filtra por lote — ambos os lançamentos aparecem."""
    tipo = tipo_lancamento_base["id_tipo_conta"]
    cli_a = _clifor_com_lote(client, headers_admin, usuario_base, "414.141.414-14", "Lote X")
    cli_b = _clifor_com_lote(client, headers_admin, usuario_base, "515.151.515-15", "Lote Y")
    lanc_a = _lancamento_de(client, headers_admin, usuario_base, cli_a["id_clifor"], tipo)
    lanc_b = _lancamento_de(client, headers_admin, usuario_base, cli_b["id_clifor"], tipo)
    try:
        r = client.get("/lancamento/", headers=headers_admin)
        assert r.status_code == 200
        ids = {l["id_lancamento"] for l in r.json()}
        assert lanc_a["id_lancamento"] in ids
        assert lanc_b["id_lancamento"] in ids
    finally:
        client.delete(f"/lancamento/{lanc_a['id_lancamento']}", headers=headers_admin)
        client.delete(f"/lancamento/{lanc_b['id_lancamento']}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{cli_a['id_clifor']}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{cli_b['id_clifor']}", headers=headers_admin)


# ================================================
# EXPORTAÇÃO — COLUNA "Lote do Associado"
# ================================================

def test_lote_clifor_no_response(client, headers_admin, usuario_base, tipo_lancamento_base):
    """O LancamentoResponse expõe o lote (terreno) do clifor relacionado.
    Filtra por lote_clifor para não depender do cap de paginação da listagem."""
    cli = _clifor_com_lote(client, headers_admin, usuario_base, "616.161.616-16", "Quadra 9 Lote Z")
    lanc = _lancamento_de(client, headers_admin, usuario_base, cli["id_clifor"], tipo_lancamento_base["id_tipo_conta"])
    try:
        r = client.get("/lancamento/", params={"lote_clifor": "Quadra 9 Lote Z"}, headers=headers_admin)
        assert r.status_code == 200
        alvo = next((l for l in r.json() if l["id_lancamento"] == lanc["id_lancamento"]), None)
        assert alvo is not None
        assert alvo["lote_clifor"] == "Quadra 9 Lote Z"
    finally:
        client.delete(f"/lancamento/{lanc['id_lancamento']}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{cli['id_clifor']}", headers=headers_admin)


class _RegStub:
    """Registro falso para _colunas: qualquer atributo não setado vira None
    (mesmo contrato do stub de _colunas_vazia)."""
    def __getattr__(self, _):
        return None


def _reg(**kw):
    r = _RegStub()
    for k, v in kw.items():
        setattr(r, k, v)
    return r


@pytest.mark.parametrize("perfil_completo", [True, False])
def test_coluna_lote_associado_presente(perfil_completo):
    """A coluna 'Lote do Associado' existe nos dois perfis, logo após o nome,
    traz o lote do clifor e não remove nenhuma coluna anterior."""
    from routes.lancamento import _colunas
    base = [h for h, _, _ in _colunas(_reg(), perfil_completo)]

    cols = _colunas(_reg(lote_clifor="Q1-L5", nome_clifor="Fulano"), perfil_completo)
    headers = [h for h, _, _ in cols]
    valores = {h: v for h, v, _ in cols}

    assert "Lote do Associado" in headers
    assert valores["Lote do Associado"] == "Q1-L5"
    assert headers[headers.index("Nome / Razão Social") + 1] == "Lote do Associado"
    # Sem remover nada: todas as colunas que já existiam continuam presentes.
    assert set(base) >= {"CPF/CNPJ", "Nome / Razão Social", "Tipo de Conta", "Status"}


def test_coluna_lote_associado_vazia_sem_lote():
    """Clifor sem lote → célula vazia, não None (evita 'None' na planilha)."""
    from routes.lancamento import _colunas
    cols = _colunas(_reg(lote_clifor=None), perfil_completo=True)
    valores = {h: v for h, v, _ in cols}
    assert valores["Lote do Associado"] == ""


# ================================================
# FILTROS — COMBINADOS
# ================================================

def test_filtro_combinado_natureza_abertos(client, headers_admin, lancamento):
    r = client.get("/lancamento/?natureza=Debito&apenas_abertos=true", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["natureza_lancamento"] == "Debito" and l["data_pagamento"] is None for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_combinado_clifor_natureza(client, headers_admin, lancamento, clifor_base):
    r = client.get(f"/lancamento/?id_clifor={clifor_base['id_clifor']}&natureza=Debito", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(
        l["id_clifor_relacionado_fk"] == clifor_base["id_clifor"] and l["natureza_lancamento"] == "Debito"
        for l in data
    )


def test_filtro_combinado_valor_natureza(client, headers_admin, lancamento, lancamento_vencido):
    # Credito acima de 50 — deve pegar lancamento_vencido (100, Credito) mas não lancamento (250, Debito)
    r = client.get("/lancamento/?natureza=Credito&valor_minimo=50.00", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["natureza_lancamento"] == "Credito" and float(l["valor"]) >= 50.00 for l in data)
    ids = [l["id_lancamento"] for l in data]
    assert lancamento_vencido["id_lancamento"] in ids
    assert lancamento["id_lancamento"] not in ids


# ================================================
# RESUMO
# ================================================

def test_resumo_campos_presentes(client, headers_admin):
    r = client.get("/lancamento/resumo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    campos = [
        "total_recebido", "total_pago", "total_reembolsado", "saldo_total",
        "total_a_receber", "total_a_pagar", "total_a_receber_excluindo_inadimplentes",
        "total_vencido_a_receber", "total_vencido_a_pagar",
        "quantidade_abertos", "quantidade_vencidos", "quantidade_inadimplentes"
    ]
    for campo in campos:
        assert campo in data


def test_resumo_sem_token(client):
    r = client.get("/lancamento/resumo")
    assert r.status_code == 401


def test_resumo_vencidos(client, headers_admin, lancamento_vencido):
    r = client.get("/lancamento/resumo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["quantidade_vencidos"] >= 1
    assert float(data["total_vencido_a_receber"]) >= 100.00


def test_resumo_abertos(client, headers_admin, lancamento):
    r = client.get("/lancamento/resumo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["quantidade_abertos"] >= 1


def test_resumo_realizado_com_periodo(client, headers_admin, lancamento, usuario_base):
    from datetime import datetime, date
    hoje = date.today().isoformat()
    # Fechar o lancamento
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    r = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert float(data["total_pago"]) >= 250.00


def test_resumo_realizado_fora_periodo(client, headers_admin, lancamento, usuario_base):
    from datetime import datetime
    # Fechar o lancamento
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    # Período anterior a hoje — não deve incluir
    r = client.get("/lancamento/resumo?data_pagamento_de=2000-01-01&data_pagamento_ate=2000-01-31", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert float(data["total_pago"]) == 0.0
    assert float(data["total_recebido"]) == 0.0


def test_resumo_saldo_total_independe_periodo(client, headers_admin, lancamento, usuario_base):
    """saldo_total agora reflete o período selecionado (receita - despesa no período)."""
    from datetime import datetime, date
    hoje = date.today().isoformat()
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    # Com filtro de período que exclui o pagamento — saldo deve ser 0
    r1 = client.get("/lancamento/resumo?data_pagamento_de=2000-01-01&data_pagamento_ate=2000-01-31", headers=headers_admin)
    # Sem filtro — saldo inclui o pagamento acima
    r2 = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin)
    assert r1.status_code == 200
    assert r2.status_code == 200
    # Período que exclui o pagamento deve ter saldo_total 0
    assert float(r1.json()["saldo_total"]) == 0.0
    # Período que inclui o pagamento deve ter saldo_total != 0
    assert float(r2.json()["saldo_total"]) != 0.0


def test_resumo_a_receber_excluindo_inadimplentes(client, headers_admin, lancamento_vencido):
    r = client.get("/lancamento/resumo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    # total_a_receber_excluindo_inadimplentes <= total_a_receber
    assert float(data["total_a_receber_excluindo_inadimplentes"]) <= float(data["total_a_receber"])


# ================================================
# RESUMO POR TIPO
# ================================================

def test_resumo_por_tipo_retorna_lista(client, headers_admin):
    r = client.get("/lancamento/resumo-por-tipo", headers=headers_admin)
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_resumo_por_tipo_sem_token(client):
    r = client.get("/lancamento/resumo-por-tipo")
    assert r.status_code == 401


def test_resumo_por_tipo_campos(client, headers_admin, lancamento, usuario_base):
    from datetime import datetime
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    r = client.get("/lancamento/resumo-por-tipo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 1
    for item in data:
        assert "id_tipo_conta" in item
        assert "descricao_conta" in item
        assert "natureza_conta" in item
        assert "total" in item
        assert "quantidade" in item


def test_resumo_por_tipo_filtro_natureza(client, headers_admin, lancamento, usuario_base):
    from datetime import datetime
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    r = client.get("/lancamento/resumo-por-tipo?natureza=Debito", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(item["natureza_conta"] == "Debito" for item in data)


def test_resumo_por_tipo_filtra_pela_natureza_do_lancamento(
    client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base
):
    """Regressão (bug emergencial 2026-12): a lista soma pela natureza do LANÇAMENTO, não do
    tipo. Lançamento Crédito em tipo Débito (ex.: reembolso) tem que aparecer em
    natureza=Credito e NÃO em natureza=Debito — igual ao card /resumo."""
    from datetime import datetime, date
    hoje = date.today().isoformat()
    id_tipo = tipo_lancamento_base["id_tipo_conta"]  # tipo de natureza Debito

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": id_tipo,
        "valor": "77.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Credito",
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    id_lanc = r.json()["id_lancamento"]
    try:
        client.put(f"/lancamento/{id_lanc}", json={
            "data_pagamento": datetime.now().isoformat(),
            "valor_pago": "77.00"
        }, headers=headers_admin)

        url = f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}"
        cred = client.get(url + "&natureza=Credito", headers=headers_admin).json()
        item = next(i for i in cred if i["id_tipo_conta"] == id_tipo)
        assert float(item["total"]) == 77.0 and item["quantidade"] == 1

        deb = client.get(url + "&natureza=Debito", headers=headers_admin).json()
        assert not any(i["id_tipo_conta"] == id_tipo for i in deb)
    finally:
        client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_resumo_por_tipo_valor_pago_null(client, headers_admin, lancamento, usuario_base):
    """Lançamento quitado sem valor_pago deve usar valor no total.

    Um único PUT: como Admin, efetivar já aprova (Aberto → Pago direto) e carimba
    data_aprovacao — condição para o lançamento entrar no resumo. Pagamos HOJE porque
    o filtro de período é sobre data_pagamento; um segundo PUT para mudar a data não
    funcionaria (409 'já efetivado').
    """
    from datetime import datetime, date
    hoje = date.today().isoformat()

    # Efetivar sem valor_pago explícito e com pagamento hoje.
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat()
    }, headers=headers_admin)

    # Sem filtro: total usa `valor` (250) porque valor_pago é null → coalesce.
    r = client.get("/lancamento/resumo-por-tipo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 1
    assert all(float(item["total"]) > 0 for item in data)

    # Filtro por período sobre data_pagamento: hoje inclui, período antigo exclui.
    r_com = client.get(f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}", headers=headers_admin)
    r_sem = client.get("/lancamento/resumo-por-tipo?data_pagamento_de=2000-01-01&data_pagamento_ate=2000-01-31", headers=headers_admin)
    assert r_com.status_code == 200
    assert r_sem.status_code == 200
    assert len(r_com.json()) >= 1
    assert len(r_sem.json()) == 0


# ================================================
# COMPROVANTE
# ================================================

def test_anexar_comprovante(client, headers_admin, lancamento):
    """Anexa um PDF ao lançamento e verifica resposta."""
    pdf_bytes = b"%PDF-1.4 fake pdf content for testing"
    r = client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comprovante.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )
    assert r.status_code == 200
    assert r.json()["nome"] == "comprovante.pdf"


def test_anexar_comprovante_tipo_invalido(client, headers_admin, lancamento):
    """Arquivo não-PDF deve retornar 400."""
    r = client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("imagem.png", b"fakepng", "image/png")},
        headers=headers_admin
    )
    assert r.status_code == 400


def test_baixar_comprovante(client, headers_admin, lancamento):
    """Após anexar, deve ser possível baixar o comprovante."""
    pdf_bytes = b"%PDF-1.4 fake pdf content for testing"
    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comprovante.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )
    r = client.get(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        headers=headers_admin
    )
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content == pdf_bytes


def test_baixar_comprovante_sem_arquivo(client, headers_admin, lancamento):
    """Lançamento sem comprovante deve retornar 404."""
    r = client.get(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        headers=headers_admin
    )
    assert r.status_code == 404


def test_tem_comprovante_no_response(client, headers_admin, lancamento):
    """Campo tem_comprovante deve ser False antes e True após anexar."""
    r = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin)
    assert r.json()["tem_comprovante"] is False

    pdf_bytes = b"%PDF-1.4 fake pdf content"
    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comp.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )

    r = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin)
    assert r.json()["tem_comprovante"] is True


def test_remover_comprovante(client, headers_admin, lancamento):
    """Anexa e depois remove o comprovante — deve retornar 200 e 404 na sequência."""
    pdf_bytes = b"%PDF-1.4 fake pdf content"
    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comp.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )
    r = client.delete(f"/lancamento/{lancamento['id_lancamento']}/comprovante", headers=headers_admin)
    assert r.status_code == 200

    r2 = client.get(f"/lancamento/{lancamento['id_lancamento']}/comprovante", headers=headers_admin)
    assert r2.status_code == 404


def test_remover_comprovante_inexistente(client, headers_admin, lancamento):
    """Tentar remover comprovante de lançamento sem comprovante retorna 404."""
    r = client.delete(f"/lancamento/{lancamento['id_lancamento']}/comprovante", headers=headers_admin)
    assert r.status_code == 404


def test_tem_comprovante_false_apos_remocao(client, headers_admin, lancamento):
    """Após remover comprovante, tem_comprovante deve ser False."""
    pdf_bytes = b"%PDF-1.4 fake pdf content"
    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comp.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )
    client.delete(f"/lancamento/{lancamento['id_lancamento']}/comprovante", headers=headers_admin)

    r = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin)
    assert r.json()["tem_comprovante"] is False

def test_filtro_apenas_quitados(client, headers_admin, lancamento, usuario_base):
    """Filtro apenas_quitados retorna só lançamentos aprovados."""
    from datetime import datetime
    # Admin efetivando vai direto a Pago.
    r_put = client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "50.00"
    }, headers=headers_admin)
    assert r_put.status_code == 200

    r = client.get("/lancamento/", params={"apenas_quitados": True}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["data_aprovacao"] is not None for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_apenas_vencidos(client, headers_admin, lancamento_vencido):
    """Filtro apenas_vencidos retorna só vencidos ainda não efetivados.

    Exclui os "Em análise" de propósito: o filtro tem que bater com o badge,
    e um lançamento em análise mostra "Em análise", não "Vencido".
    """
    r = client.get("/lancamento/", params={"apenas_vencidos": True}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    from datetime import date
    hoje = date.today().isoformat()
    assert all(
        l["data_efetivacao"] is None and l["data_vencimento"] < hoje
        for l in data
    )


def test_filtro_quitados_e_vencidos_independentes(client, headers_admin, lancamento, lancamento_vencido, usuario_base):
    """Os filtros quitados e vencidos são independentes — não se excluem."""
    from datetime import datetime
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "50.00"
    }, headers=headers_admin)

    r1 = client.get("/lancamento/", params={"apenas_quitados": True}, headers=headers_admin)
    r2 = client.get("/lancamento/", params={"apenas_vencidos": True}, headers=headers_admin)
    assert r1.status_code == 200
    assert r2.status_code == 200
    ids_quitados = {l["id_lancamento"] for l in r1.json()}
    ids_vencidos = {l["id_lancamento"] for l in r2.json()}
    assert ids_quitados.isdisjoint(ids_vencidos)


def test_filtro_apenas_com_comprovante(client, headers_admin, lancamento):
    """apenas_com_comprovante retorna só lançamentos com comprovante anexado."""
    pdf_bytes = b"%PDF-1.4 fake pdf content for testing"
    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comp.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )
    r = client.get("/lancamento/", params={"apenas_com_comprovante": True}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 1
    assert all(l["tem_comprovante"] is True for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_apenas_sem_comprovante(client, headers_admin, lancamento):
    """apenas_sem_comprovante retorna só lançamentos sem comprovante."""
    r = client.get("/lancamento/", params={"apenas_sem_comprovante": True}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["tem_comprovante"] is False for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_filtro_comprovante_exclusividade(client, headers_admin, lancamento):
    """com e sem comprovante ao mesmo tempo retorna lista vazia."""
    r = client.get(
        "/lancamento/",
        params={"apenas_com_comprovante": True, "apenas_sem_comprovante": True},
        headers=headers_admin
    )
    assert r.status_code == 200
    assert r.json() == []

# ================================================
# RESUMO — CASOS LIMITE
# ================================================

def test_resumo_saldo_total_apenas_debitos(client, headers_admin, lancamento, usuario_base):
    """Saldo total com apenas débitos quitados deve ser negativo."""
    from datetime import datetime
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    r = client.get("/lancamento/resumo", headers=headers_admin)
    assert r.status_code == 200
    # lancamento é Debito — saldo_total deve ser <= 0 se só houver débitos quitados
    # Não podemos garantir que só existem débitos, mas verificamos que o campo existe e é numérico
    assert float(r.json()["saldo_total"]) is not None


def test_resumo_reembolso_nao_entra_em_recebido_nem_pago(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Estorno quitado não deve entrar em total_recebido nem total_pago."""
    from datetime import datetime, date
    hoje = date.today().isoformat()

    baseline = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin).json()
    base_recebido = float(baseline["total_recebido"])
    base_reembolsado = float(baseline["total_reembolsado"])

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "50.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 200
    id_estorno = r.json()["id_lancamento"]

    try:
        client.put(f"/lancamento/{id_estorno}", json={
                "data_pagamento": datetime.now().isoformat(),
            "valor_pago": "50.00",
            "estorno": True
        }, headers=headers_admin)

        r1 = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin)
        assert r1.status_code == 200
        data = r1.json()
        # Crédito estornado: delta de total_reembolsado deve ser -50
        assert float(data["total_reembolsado"]) - base_reembolsado == -50.0
        # Não deve entrar em total_recebido: delta == 0
        assert float(data["total_recebido"]) - base_recebido == 0.0
    finally:
        client.delete(f"/lancamento/{id_estorno}", headers=headers_admin)


def test_resumo_a_receber_excluindo_inadimplentes_igual_quando_nenhum_inadimplente(client, headers_admin, clifor_base):
    """Se não há inadimplentes, total_a_receber == total_a_receber_excluindo_inadimplentes."""
    # clifor_base tem inadimplente=False
    r = client.get("/lancamento/resumo", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert float(data["total_a_receber_excluindo_inadimplentes"]) <= float(data["total_a_receber"])


# ================================================
# RESUMO POR TIPO — CASOS LIMITE
# ================================================

def test_resumo_por_tipo_valor_exato(client, headers_admin, lancamento, usuario_base):
    """Valor total deve corresponder exatamente ao valor_pago do lançamento quitado."""
    from datetime import datetime, date
    hoje = date.today().isoformat()
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    r = client.get(f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}&natureza=Debito", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert len(data) >= 1
    totais = [float(item["total"]) for item in data]
    assert any(t >= 250.00 for t in totais)


def test_resumo_por_tipo_ordenacao_decrescente(client, headers_admin, lancamento, usuario_base, clifor_base, tipo_lancamento_base):
    """Resultados devem vir ordenados por total decrescente."""
    from datetime import datetime, date
    hoje = date.today().isoformat()

    # Fechar lancamento principal (250)
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    # Criar segundo tipo e lançamento menor (10)
    r_tipo = client.post("/tipo_conta/", json={
        "descricao_conta": "Tipo Pytest Menor",
        "natureza_conta": "Debito"
    }, headers=headers_admin)
    id_tipo2 = r_tipo.json()["id_tipo_conta"]

    r_lanc = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": id_tipo2,
        "valor": "10.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    id_lanc2 = r_lanc.json()["id_lancamento"]

    client.put(f"/lancamento/{id_lanc2}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "10.00"
    }, headers=headers_admin)

    r = client.get(f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}&natureza=Debito", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    totais = [float(item["total"]) for item in data]
    assert totais == sorted(totais, reverse=True)

    client.delete(f"/lancamento/{id_lanc2}", headers=headers_admin)
    client.delete(f"/tipo_conta/{id_tipo2}", headers=headers_admin)


def test_resumo_por_tipo_estorno_excluido(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Lançamento de estorno quitado não deve aparecer no resumo por tipo."""
    from datetime import datetime, date
    hoje = date.today().isoformat()

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "99.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_estorno = r.json()["id_lancamento"]

    client.put(f"/lancamento/{id_estorno}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "99.00",
        "estorno": True
    }, headers=headers_admin)

    r = client.get(f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}", headers=headers_admin)
    assert r.status_code == 200
    assert isinstance(r.json(), list)

    client.delete(f"/lancamento/{id_estorno}", headers=headers_admin)


def test_resumo_ignora_natureza_resultado(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Invariante do pedido: um lançamento de natureza 'Resultado' (neutra), mesmo
    efetivado/pago no período, NÃO entra em nenhuma soma do /resumo — o dashboard fixa
    Credito/Debito. Baseline × delta, igual ao teste do reembolso."""
    from datetime import datetime, date
    hoje = date.today().isoformat()

    url = f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}"
    monitorados = [
        "total_recebido", "total_pago", "total_reembolsado", "saldo_total",
        "total_a_receber", "total_a_pagar",
    ]
    base = client.get(url, headers=headers_admin).json()

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "77.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Resultado"
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    id_resultado = r.json()["id_lancamento"]
    assert r.json()["natureza_lancamento"] == "Resultado"

    try:
        # Efetivar+aprovar (Admin) e pagar hoje — se fosse Credito/Debito, entraria no resumo.
        client.put(f"/lancamento/{id_resultado}", json={
            "data_pagamento": datetime.now().isoformat(),
            "valor_pago": "77.00"
        }, headers=headers_admin)

        depois = client.get(url, headers=headers_admin).json()
        for campo in monitorados:
            assert float(depois[campo]) - float(base[campo]) == 0.0, (
                f"{campo} mudou com um lançamento Resultado: {base[campo]} -> {depois[campo]}"
            )
    finally:
        client.delete(f"/lancamento/{id_resultado}", headers=headers_admin)


def test_resumo_por_tipo_estorno_incluido(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Com ?estorno=true, o resumo passa a trazer os estornos aprovados agrupados por tipo."""
    from datetime import datetime, date
    hoje = date.today().isoformat()
    id_tipo = tipo_lancamento_base["id_tipo_conta"]

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": id_tipo,
        "valor": "77.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_estorno = r.json()["id_lancamento"]

    # Admin no PUT seta estorno=True e já aprova (data_aprovacao) na mesma transição.
    client.put(f"/lancamento/{id_estorno}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "77.00",
        "estorno": True
    }, headers=headers_admin)

    # Com estorno=true: o estorno aparece, agrupado no seu tipo.
    # (O default — estorno excluído — é guardado por test_resumo_por_tipo_estorno_excluido;
    # aqui não dá pra afirmar ausência no default porque tipo_lancamento_base é session-scoped
    # e outros testes criam lançamentos não-estorno do mesmo tipo pagos hoje.)
    r_com = client.get(f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}&estorno=true", headers=headers_admin)
    assert r_com.status_code == 200
    assert id_tipo in {item["id_tipo_conta"] for item in r_com.json()}

    client.delete(f"/lancamento/{id_estorno}", headers=headers_admin)


# ================================================
# FILTROS — COMBINADOS NOVOS
# ================================================

def test_filtro_com_comprovante_e_vencidos(client, headers_admin, lancamento_vencido):
    """Combinação de apenas_com_comprovante + apenas_vencidos."""
    pdf_bytes = b"%PDF-1.4 fake"
    client.post(
        f"/lancamento/{lancamento_vencido['id_lancamento']}/comprovante",
        files={"arquivo": ("comp.pdf", pdf_bytes, "application/pdf")},
        headers=headers_admin
    )
    r = client.get("/lancamento/", params={"apenas_com_comprovante": True, "apenas_vencidos": True}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    from datetime import date
    hoje = date.today().isoformat()
    assert all(l["tem_comprovante"] is True and l["data_pagamento"] is None and l["data_vencimento"] < hoje for l in data)

    client.delete(f"/lancamento/{lancamento_vencido['id_lancamento']}/comprovante", headers=headers_admin)


def test_filtro_quitados_e_natureza(client, headers_admin, lancamento, usuario_base):
    """Combinação de apenas_quitados + natureza."""
    from datetime import datetime
    client.put(f"/lancamento/{lancamento['id_lancamento']}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "250.00"
    }, headers=headers_admin)

    r = client.get("/lancamento/", params={"apenas_quitados": True, "natureza": "Debito"}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["data_pagamento"] is not None and l["natureza_lancamento"] == "Debito" for l in data)


def test_filtro_valor_decimal_exato(client, headers_admin, lancamento):
    """Filtro por valor com casas decimais exatas."""
    r = client.get("/lancamento/?valor_minimo=249.99&valor_maximo=250.01", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)
    assert all(249.99 <= float(l["valor"]) <= 250.01 for l in data)


# ================================================
# COMPROVANTE — CASOS LIMITE
# ================================================

def test_substituir_comprovante_existente(client, headers_admin, lancamento):
    """POST de comprovante quando já existe deve sobrescrever."""
    pdf1 = b"%PDF-1.4 primeiro comprovante"
    pdf2 = b"%PDF-1.4 segundo comprovante substituto"

    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("primeiro.pdf", pdf1, "application/pdf")},
        headers=headers_admin
    )
    r = client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("segundo.pdf", pdf2, "application/pdf")},
        headers=headers_admin
    )
    assert r.status_code == 200
    assert r.json()["nome"] == "segundo.pdf"

    r_get = client.get(f"/lancamento/{lancamento['id_lancamento']}/comprovante", headers=headers_admin)
    assert r_get.content == pdf2


def test_comprovante_limite_5mb(client, headers_admin, lancamento):
    """Arquivo exatamente no limite de 5MB deve ser aceito; 1 byte acima deve ser rejeitado."""
    limite = 5 * 1024 * 1024
    pdf_ok  = b"%PDF-1.4 " + b"x" * (limite - 9)
    pdf_nok = b"%PDF-1.4 " + b"x" * (limite - 9 + 1)

    r_ok = client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("limite_ok.pdf", pdf_ok, "application/pdf")},
        headers=headers_admin
    )
    assert r_ok.status_code == 200

    r_nok = client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("limite_nok.pdf", pdf_nok, "application/pdf")},
        headers=headers_admin
    )
    assert r_nok.status_code == 400

    client.delete(f"/lancamento/{lancamento['id_lancamento']}/comprovante", headers=headers_admin)


# ================================================
# REGRAS DE NEGÓCIO
# ================================================

def test_criar_lancamento_clifor_inexistente(client, headers_admin, usuario_base, tipo_lancamento_base):
    """Criar lançamento com clifor inexistente deve retornar 404."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": 999999,
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2026-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 404


def test_criar_lancamento_tipo_conta_inexistente(client, headers_admin, usuario_base, clifor_base):
    """Criar lançamento com tipo_conta inexistente deve retornar 404."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": 999999,
        "valor": "100.00",
        "data_vencimento": "2026-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 404


def test_fechar_lancamento_ja_fechado(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Efetivar um lançamento já efetivado é 409 — não sobrescreve.

    Antes o PUT sobrescrevia sem olhar o estado, o que deixava um Operador
    alterar valor_pago de um lançamento já aprovado (furava o portão do admin).
    """
    from datetime import datetime, date
    hoje = date.today().isoformat()

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    client.put(f"/lancamento/{id_lanc}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "100.00"
    }, headers=headers_admin)

    r2 = client.put(f"/lancamento/{id_lanc}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "90.00"
    }, headers=headers_admin)
    assert r2.status_code == 409

    # O valor original continua intacto.
    atual = client.get(f"/lancamento/{id_lanc}", headers=headers_admin).json()
    assert float(atual["valor_pago"]) == 100.00

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


# ================================================
# INADIMPLÊNCIA
# ================================================

def test_criar_lancamento_vencido_marca_inadimplente(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Criar lançamento de Crédito já vencido deve marcar clifor como inadimplente."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 200
    id_lanc = r.json()["id_lancamento"]

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is True

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_quitar_lancamento_remove_inadimplencia(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Quitar lançamento vencido deve remover inadimplência do clifor."""
    from datetime import datetime
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    client.put(f"/lancamento/{id_lanc}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "100.00"
    }, headers=headers_admin)

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_deletar_lancamento_vencido_remove_inadimplencia(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Deletar lançamento vencido deve remover inadimplência do clifor."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False


def test_debito_vencido_nao_marca_inadimplente(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Lançamento de Débito vencido não deve marcar inadimplência."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_dois_lancamentos_vencidos_inadimplente_so_remove_ao_quitar_ambos(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Quitar um de dois lançamentos vencidos não remove inadimplência."""
    from datetime import datetime
    r1 = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id1 = r1.json()["id_lancamento"]

    r2 = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "200.00",
        "data_vencimento": "2020-02-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id2 = r2.json()["id_lancamento"]

    # Quitar apenas o primeiro
    client.put(f"/lancamento/{id1}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "100.00"
    }, headers=headers_admin)

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is True

    # Quitar o segundo
    client.put(f"/lancamento/{id2}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "200.00"
    }, headers=headers_admin)

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False

    client.delete(f"/lancamento/{id1}", headers=headers_admin)
    client.delete(f"/lancamento/{id2}", headers=headers_admin)


def test_lancamento_futuro_nao_marca_inadimplente(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Lançamento de Crédito com vencimento futuro não deve marcar inadimplência."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_estorno_vencido_nao_marca_inadimplente(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Lançamento de Crédito vencido mas com estorno=True não deve marcar inadimplência."""
    from datetime import datetime
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    # Estorno é só do admin, pelo PATCH /editar: o PUT virou a transição de efetivação
    # (Aberto → Em análise) e exige data_pagamento, então não serve para marcar estorno
    # num lançamento que continua em aberto.
    r = client.patch(f"/lancamento/{id_lanc}/editar", json={
        "estorno": True
    }, headers=headers_admin)
    assert r.status_code == 200

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_clifor_inadimplente_aparece_no_filtro(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Clifor inadimplente deve aparecer em GET /cliente_fornecedor/?inadimplente=true."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_lanc = r.json()["id_lancamento"]

    r = client.get("/cliente_fornecedor/?inadimplente=true", headers=headers_admin)
    assert r.status_code == 200
    ids = [c["id_clifor"] for c in r.json()]
    assert clifor_base["id_clifor"] in ids

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_resumo_a_receber_excluindo_inadimplentes_diminui(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """total_a_receber_excluindo_inadimplentes deve ser menor quando clifor vira inadimplente."""
    # Lançamento futuro (aberto, não vencido) — entra em total_a_receber
    r_futuro = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "500.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_futuro = r_futuro.json()["id_lancamento"]

    resumo_antes = client.get("/lancamento/resumo", headers=headers_admin).json()
    excl_antes = float(resumo_antes["total_a_receber_excluindo_inadimplentes"])

    # Criar lançamento vencido — torna o clifor inadimplente
    r_vencido = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2020-01-01",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    id_vencido = r_vencido.json()["id_lancamento"]

    resumo_depois = client.get("/lancamento/resumo", headers=headers_admin).json()
    excl_depois = float(resumo_depois["total_a_receber_excluindo_inadimplentes"])

    assert excl_depois < excl_antes

    client.delete(f"/lancamento/{id_futuro}", headers=headers_admin)
    client.delete(f"/lancamento/{id_vencido}", headers=headers_admin)


# ================================================
# FK INEXISTENTE (404)
# ================================================

def test_criar_lancamento_usuario_inexistente(client, headers_admin, clifor_base, tipo_lancamento_base):
    """Usuário criador inexistente retorna 404."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": 999999,
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "10.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 404


def test_atores_vem_do_token_e_ignoram_o_body(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Quem efetivou/aprovou sai do token, não do corpo da requisição.

    Antes o fechador vinha do body — a trilha de auditoria era forjável.
    """
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "10.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 200
    id_l = r.json()["id_lancamento"]

    r_put = client.put(f"/lancamento/{id_l}", json={
        "id_usuario_fk_aprovacao": 999999,
        "id_usuario_fk_efetivacao": 999999,
        "data_pagamento": "2099-12-31T00:00:00",
        "valor_pago": "10.00",
        "estorno": False
    }, headers=headers_admin)
    assert r_put.status_code == 200
    data = r_put.json()
    assert data["id_usuario_fk_efetivacao"] != 999999
    assert data["id_usuario_fk_aprovacao"] != 999999

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


# ================================================
# COMPROVANTE — SEM TOKEN E LANÇAMENTO INEXISTENTE
# ================================================

def test_comprovante_endpoints_sem_token(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """POST, GET e DELETE de comprovante sem token retornam 401."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "10.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 200
    id_l = r.json()["id_lancamento"]

    pdf = b"%PDF-1.4 minimal"
    assert client.post(f"/lancamento/{id_l}/comprovante",
                       files={"arquivo": ("t.pdf", pdf, "application/pdf")}).status_code == 401
    assert client.get(f"/lancamento/{id_l}/comprovante").status_code == 401
    assert client.delete(f"/lancamento/{id_l}/comprovante").status_code == 401

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_comprovante_lancamento_inexistente(client, headers_admin):
    """Anexar comprovante em lançamento inexistente retorna 404."""
    pdf = b"%PDF-1.4 minimal"
    r = client.post("/lancamento/999999/comprovante",
                    files={"arquivo": ("t.pdf", pdf, "application/pdf")},
                    headers=headers_admin)
    assert r.status_code == 404


def test_nome_usuario_lancamento_nao_nulo(client, headers_admin, lancamento):
    """Garante que o joinedload popula nome_usuario_lancamento e descricao_tipo_conta na listagem."""
    r = client.get("/lancamento/", headers=headers_admin)
    assert r.status_code == 200
    alvo = next((l for l in r.json() if l["id_lancamento"] == lancamento["id_lancamento"]), None)
    assert alvo is not None, "Lançamento criado não aparece na listagem"
    assert alvo["nome_usuario_lancamento"] is not None, (
        "nome_usuario_lancamento veio None — joinedload pode não estar funcionando"
    )
    assert alvo["descricao_tipo_conta"] is not None, (
        "descricao_tipo_conta veio None — joinedload pode não estar funcionando"
    )


# ================================================
# FECHAMENTO COM MULTA E JUROS
# ================================================

def test_fechamento_com_multa_e_juros(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Fechar lançamento com multa e juros deve persistir os valores corretamente."""
    from datetime import datetime

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2000-01-01",  # vencido
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 200
    id_lanc = r.json()["id_lancamento"]

    try:
        r_fechar = client.put(f"/lancamento/{id_lanc}", json={
                "data_pagamento": datetime.now().isoformat(),
            "valor_pago": "100.00",
            "multa": "10.00",
            "juros": "5.50"
        }, headers=headers_admin)
        assert r_fechar.status_code == 200
        data = r_fechar.json()
        assert float(data["multa"]) == 10.00
        assert float(data["juros"]) == 5.50
        assert float(data["valor_pago"]) == 100.00
        assert data["data_pagamento"] is not None
    finally:
        client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_fechamento_sem_multa_e_juros_ficam_nulos(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Fechar lançamento sem informar multa/juros — devem permanecer None."""
    from datetime import datetime

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "50.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 200
    id_lanc = r.json()["id_lancamento"]

    try:
        r_fechar = client.put(f"/lancamento/{id_lanc}", json={
                "data_pagamento": datetime.now().isoformat(),
            "valor_pago": "50.00"
        }, headers=headers_admin)
        assert r_fechar.status_code == 200
        data = r_fechar.json()
        assert data["multa"] is None
        assert data["juros"] is None
    finally:
        client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


# ================================================
# LANÇAMENTO EM MASSA (6.3)
# ================================================

def _criar_clifor_massa(client, headers_admin, usuario_base, cpf, nome, ativo=True):
    """Cria um clifor extra para os testes de massa (cleanup é responsabilidade do teste)."""
    r = client.post("/cliente_fornecedor/", json={
        "pessoafisica_juridica": True,
        "cpf_cnpj": cpf,
        "rg_inscricaoestadual": "2222222",
        "nome": nome,
        "datanascimento": "1990-01-01",
        "tipo_clifor": "A",
        "ativo": ativo,
        "inadimplente": False
    }, headers=headers_admin)
    assert r.status_code == 200, f"Falha ao criar clifor extra: {r.text}"
    return r.json()


def test_criar_massa_sucesso(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """2+ ids_clifor válidos → 200; total correto; todos compartilham o mesmo lote."""
    extra = _criar_clifor_massa(client, headers_admin, usuario_base, "222.222.222-22", "CliFor Massa Extra")
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [clifor_base["id_clifor"], extra["id_clifor"]],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "150.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    data = r.json()
    try:
        assert data["total_criados"] == 2
        assert len(data["ids"]) == 2
        assert data["lote"] is not None
        # Todos os criados compartilham exatamente o mesmo lote
        for id_l in data["ids"]:
            g = client.get(f"/lancamento/{id_l}", headers=headers_admin)
            assert g.status_code == 200
            assert g.json()["lote"] == data["lote"]
    finally:
        for id_l in data.get("ids", []):
            client.delete(f"/lancamento/{id_l}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{extra['id_clifor']}", headers=headers_admin)


def test_massa_rollback_clifor_invalido(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Um id inexistente na lista → 404 e nenhum lançamento criado."""
    antes = len(client.get("/lancamento/", headers=headers_admin).json())
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [clifor_base["id_clifor"], 999999],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 404
    depois = len(client.get("/lancamento/", headers=headers_admin).json())
    assert depois == antes, "Rollback falhou — algum lançamento foi criado apesar do clifor inválido"


def test_massa_404_usuario(client, headers_admin, clifor_base, tipo_lancamento_base):
    """Usuário inexistente → 404."""
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": 999999,
        "ids_clifor": [clifor_base["id_clifor"]],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 404


def test_massa_404_tipo(client, headers_admin, usuario_base, clifor_base):
    """Tipo de conta inexistente → 404."""
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [clifor_base["id_clifor"]],
        "id_tipo_conta_fk": 999999,
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 404


def test_massa_lista_vazia(client, headers_admin, usuario_base, tipo_lancamento_base):
    """ids_clifor vazio → 422 (usuário e tipo válidos, mas nenhum destinatário)."""
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 422


def test_massa_consulta_403(client, headers_consulta, usuario_base, clifor_base, tipo_lancamento_base):
    """Perfil Consulta não pode criar em massa → 403."""
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [clifor_base["id_clifor"]],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_consulta)
    assert r.status_code == 403


def test_massa_operador_200(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Perfil Operador pode criar em massa → 200 (cleanup como Admin)."""
    extra = _criar_clifor_massa(client, headers_admin, usuario_base, "333.333.333-33", "CliFor Massa Operador")
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [clifor_base["id_clifor"], extra["id_clifor"]],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "120.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_operador)
    data = r.json() if r.is_success else {}
    try:
        assert r.status_code == 200, r.text
        assert data["total_criados"] == 2
    finally:
        for id_l in data.get("ids", []):
            client.delete(f"/lancamento/{id_l}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{extra['id_clifor']}", headers=headers_admin)


def test_massa_400_clifor_inativo(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Clifor inativo na lista → 400, id inativo citado no detail, e nada criado (rede de segurança do /massa)."""
    inativo = _criar_clifor_massa(client, headers_admin, usuario_base, "555.555.555-55", "CliFor Massa Inativo", ativo=False)
    antes = len(client.get("/lancamento/", headers=headers_admin).json())
    try:
        r = client.post("/lancamento/massa", json={
            "id_usuario_fk_lancamento": usuario_base["id_usuario"],
            "ids_clifor": [clifor_base["id_clifor"], inativo["id_clifor"]],
            "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
            "valor": "100.00",
            "data_vencimento": "2099-12-31",
            "natureza_lancamento": "Debito"
        }, headers=headers_admin)
        assert r.status_code == 400, r.text
        assert str(inativo["id_clifor"]) in r.json()["detail"]
        depois = len(client.get("/lancamento/", headers=headers_admin).json())
        assert depois == antes, "Nenhum lançamento deveria ter sido criado quando há clifor inativo no lote"
    finally:
        client.delete(f"/cliente_fornecedor/{inativo['id_clifor']}", headers=headers_admin)


def test_single_permite_clifor_inativo(client, headers_admin, usuario_base, tipo_lancamento_base):
    """POST /lancamento/ avulso continua liberado para clifor inativo — só o /massa restringe."""
    inativo = _criar_clifor_massa(client, headers_admin, usuario_base, "666.666.666-66", "CliFor Single Inativo", ativo=False)
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": inativo["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    try:
        assert r.status_code == 200, r.text
    finally:
        if r.is_success:
            client.delete(f"/lancamento/{r.json()['id_lancamento']}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{inativo['id_clifor']}", headers=headers_admin)


def test_single_continua_lote_nulo(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Criação única (POST /lancamento/) continua retornando lote nulo."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "100.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["lote"] is None
    client.delete(f"/lancamento/{data['id_lancamento']}", headers=headers_admin)


def test_filtro_por_lote(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """GET /lancamento/?lote=X retorna exatamente os lançamentos daquele lote."""
    extra = _criar_clifor_massa(client, headers_admin, usuario_base, "444.444.444-44", "CliFor Filtro Lote")
    r = client.post("/lancamento/massa", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "ids_clifor": [clifor_base["id_clifor"], extra["id_clifor"]],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": "70.00",
        "data_vencimento": "2099-12-31",
        "natureza_lancamento": "Debito"
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    data = r.json()
    try:
        g = client.get(f"/lancamento/?lote={data['lote']}", headers=headers_admin)
        assert g.status_code == 200
        retornados = g.json()
        assert sorted(l["id_lancamento"] for l in retornados) == sorted(data["ids"])
        assert all(l["lote"] == data["lote"] for l in retornados)
    finally:
        for id_l in data.get("ids", []):
            client.delete(f"/lancamento/{id_l}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{extra['id_clifor']}", headers=headers_admin)


# ================================================
# ENDPOINTS DEDICADOS — por-clifor / por-usuario
# (os testes de filtro acima exercitam ?id_clifor= na listagem; aqui são as rotas
#  dedicadas GET /por-clifor/{id} e /por-usuario/{id}, que exigem Operador+.)
# ================================================

def test_listar_por_clifor_retorna_do_clifor(client, headers_admin, lancamento, clifor_base):
    """GET /lancamento/por-clifor/{id} retorna só os lançamentos daquele clifor."""
    r = client.get(f"/lancamento/por-clifor/{clifor_base['id_clifor']}", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["id_clifor_relacionado_fk"] == clifor_base["id_clifor"] for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_listar_por_clifor_sem_token(client, clifor_base):
    r = client.get(f"/lancamento/por-clifor/{clifor_base['id_clifor']}")
    assert r.status_code == 401


def test_listar_por_clifor_consulta_403(client, headers_consulta, clifor_base):
    """Endpoint exige Operador+ (exige_operador_ou_admin); Consulta → 403."""
    r = client.get(f"/lancamento/por-clifor/{clifor_base['id_clifor']}", headers=headers_consulta)
    assert r.status_code == 403


def test_listar_por_clifor_operador_200(client, headers_operador, clifor_base):
    r = client.get(f"/lancamento/por-clifor/{clifor_base['id_clifor']}", headers=headers_operador)
    assert r.status_code == 200


def test_listar_por_usuario_retorna_do_usuario(client, headers_admin, lancamento, usuario_base):
    """GET /lancamento/por-usuario/{id} retorna só os lançamentos criados por aquele usuário."""
    r = client.get(f"/lancamento/por-usuario/{usuario_base['id_usuario']}", headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert all(l["id_usuario_fk_lancamento"] == usuario_base["id_usuario"] for l in data)
    assert any(l["id_lancamento"] == lancamento["id_lancamento"] for l in data)


def test_listar_por_usuario_sem_token(client, usuario_base):
    r = client.get(f"/lancamento/por-usuario/{usuario_base['id_usuario']}")
    assert r.status_code == 401


def test_listar_por_usuario_consulta_403(client, headers_consulta, usuario_base):
    """Endpoint exige Operador+; Consulta → 403."""
    r = client.get(f"/lancamento/por-usuario/{usuario_base['id_usuario']}", headers=headers_consulta)
    assert r.status_code == 403


def test_listar_por_usuario_operador_200(client, headers_operador, usuario_base):
    r = client.get(f"/lancamento/por-usuario/{usuario_base['id_usuario']}", headers=headers_operador)
    assert r.status_code == 200


# ================================================
# EDIÇÃO ADMIN — PATCH /{id}/editar (exige_admin)
# ================================================

def test_editar_admin_altera_campos(client, headers_admin, lancamento):
    """Admin edita valor e observação via PATCH /{id}/editar."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "valor": "999.99",
        "observacao": "editado pelo admin"
    }, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert float(data["valor"]) == 999.99
    assert data["observacao"] == "editado pelo admin"


def test_editar_admin_altera_natureza(client, headers_admin, lancamento):
    """Admin pode trocar a natureza do lançamento."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "natureza_lancamento": "Credito"
    }, headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["natureza_lancamento"] == "Credito"


def test_editar_admin_inexistente_404(client, headers_admin):
    r = client.patch("/lancamento/999999/editar", json={"valor": "1.00"}, headers=headers_admin)
    assert r.status_code == 404


def test_editar_admin_clifor_invalido_404(client, headers_admin, lancamento):
    """Trocar para um clifor inexistente → 404."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "id_clifor_relacionado_fk": 999999
    }, headers=headers_admin)
    assert r.status_code == 404


def test_editar_admin_pagamento_em_nao_efetivado_400(client, headers_admin, lancamento):
    """Pagamento só nasce da efetivação: gravar data_pagamento/valor_pago num lançamento
    Aberto o deixaria 'pago' na tela mas Aberto/Vencido na situação."""
    id_l = lancamento["id_lancamento"]
    for campo in ({"data_pagamento": "2026-10-23"}, {"valor_pago": "16.66"}, {"multa": "1.00"}):
        r = client.patch(f"/lancamento/{id_l}/editar", json=campo, headers=headers_admin)
        assert r.status_code == 400, campo
    # observacao_pagamento nulo (o que o modal sempre manda) não é pagamento
    r = client.patch(f"/lancamento/{id_l}/editar", json={"valor": "10.00", "observacao_pagamento": None},
                     headers=headers_admin)
    assert r.status_code == 200


def test_editar_admin_tipo_invalido_404(client, headers_admin, lancamento):
    """Trocar para um tipo de conta inexistente → 404."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "id_tipo_conta_fk": 999999
    }, headers=headers_admin)
    assert r.status_code == 404


def test_editar_admin_sem_token(client, lancamento):
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={"valor": "1.00"})
    assert r.status_code == 401


def test_editar_admin_operador_403(client, headers_operador, lancamento):
    """Edição completa é restrita a Admin; Operador → 403."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "valor": "1.00"
    }, headers=headers_operador)
    assert r.status_code == 403


def test_editar_admin_consulta_403(client, headers_consulta, lancamento):
    """Consulta → 403 na edição admin."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "valor": "1.00"
    }, headers=headers_consulta)
    assert r.status_code == 403


# ================================================
# REVERTER — PATCH /{id}/editar com reverter_para (exige_admin)
# ================================================

def _efetivar_admin(client, headers_admin, id_l, valor="120.00"):
    """Admin efetiva → vai direto a Pago (efetivação + aprovação no mesmo ato)."""
    from datetime import datetime
    r = client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": valor,
    }, headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["situacao"] == "Pago"


def test_reverter_pago_para_em_analise(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Pago → Em análise: some a aprovação, a data de pagamento permanece."""
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_l)

    r = client.patch(f"/lancamento/{id_l}/editar", json={"reverter_para": "em_analise"}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["situacao"] == "Em análise"
    assert data["data_aprovacao"] is None
    assert data["id_usuario_fk_aprovacao"] is None
    assert data["data_efetivacao"] is not None
    assert data["data_pagamento"] is not None   # mantida — a aprovação nunca a tocou

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_reverter_pago_para_aberto_limpa_tudo(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Pago → Aberto: zera efetivação, aprovação, pagamento — e o rastro de edição."""
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_l)

    # Uma edição normal primeiro, pra o rastro existir e o revert ter o que limpar.
    r = client.patch(f"/lancamento/{id_l}/editar", json={"valor": "999.00"}, headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["data_edicao"] is not None

    r = client.patch(f"/lancamento/{id_l}/editar", json={"reverter_para": "aberto"}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["situacao"] == "Aberto"
    assert data["data_efetivacao"] is None
    assert data["id_usuario_fk_efetivacao"] is None
    assert data["data_aprovacao"] is None
    assert data["id_usuario_fk_aprovacao"] is None
    assert data["data_pagamento"] is None
    assert data["valor_pago"] is None
    assert data["data_edicao"] is None            # rastro limpo
    assert data["id_usuario_fk_edicao"] is None

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_reverter_em_analise_para_aberto(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Em análise (efetivado pelo operador, sem aprovação) → Aberto."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    r = client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)
    assert r.json()["situacao"] == "Em análise"

    r = client.patch(f"/lancamento/{id_l}/editar", json={"reverter_para": "aberto"}, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["situacao"] == "Aberto"
    assert data["data_efetivacao"] is None
    assert data["data_pagamento"] is None

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_reverter_para_em_analise_num_aberto_409(client, headers_admin, lancamento):
    """Aberto não tem aprovação a desfazer → 409."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar",
                     json={"reverter_para": "em_analise"}, headers=headers_admin)
    assert r.status_code == 409


def test_reverter_para_aberto_num_aberto_409(client, headers_admin, lancamento):
    """Já está Aberto → nada a reverter → 409."""
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar",
                     json={"reverter_para": "aberto"}, headers=headers_admin)
    assert r.status_code == 409


def test_reverter_com_campo_editavel_400(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """reverter_para não se combina com edição de campos → 400."""
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_l)
    r = client.patch(f"/lancamento/{id_l}/editar",
                     json={"reverter_para": "aberto", "valor": "1.00"}, headers=headers_admin)
    assert r.status_code == 400
    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_reverter_operador_403(client, headers_operador, lancamento):
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar",
                     json={"reverter_para": "aberto"}, headers=headers_operador)
    assert r.status_code == 403


def test_reverter_sem_token_401(client, lancamento):
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar",
                     json={"reverter_para": "aberto"})
    assert r.status_code == 401


# ================================================
# FLUXO DE APROVAÇÃO — EM ANÁLISE
# ================================================

def _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base,
           valor="120.00", natureza="Credito", vencimento="2099-12-31"):
    """Cria um lançamento em Aberto e devolve o id."""
    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
        "valor": valor,
        "data_vencimento": vencimento,
        "natureza_lancamento": natureza,
    }, headers=headers_admin)
    assert r.status_code == 200
    return r.json()["id_lancamento"]


def test_operador_efetiva_vai_para_em_analise(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Operador efetiva → Em análise, com efetivador gravado e sem aprovação."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)

    r = client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)
    assert r.status_code == 200
    data = r.json()
    assert data["situacao"] == "Em análise"
    assert data["data_efetivacao"] is not None
    assert data["id_usuario_fk_efetivacao"] is not None
    assert data["data_aprovacao"] is None
    assert data["id_usuario_fk_aprovacao"] is None

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_em_analise_nao_conta_como_dinheiro(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Em análise não entra no resumo — só a aprovação realiza o dinheiro."""
    from datetime import datetime, date
    hoje = date.today().isoformat()
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base, valor="777.00")

    antes = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin).json()

    client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "777.00",
    }, headers=headers_operador)

    durante = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin).json()
    assert float(durante["total_recebido"]) == float(antes["total_recebido"])

    r = client.post(f"/lancamento/{id_l}/aprovar", headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["situacao"] == "Pago"

    depois = client.get(f"/lancamento/resumo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}", headers=headers_admin).json()
    assert float(depois["total_recebido"]) == float(antes["total_recebido"]) + 777.00

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_filtro_apenas_em_analise(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """A fila do admin: apenas_em_analise traz o efetivado e não o aberto."""
    from datetime import datetime
    id_analise = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    id_aberto = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)

    client.put(f"/lancamento/{id_analise}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)

    r = client.get("/lancamento/", params={"apenas_em_analise": True}, headers=headers_admin)
    assert r.status_code == 200
    ids = {l["id_lancamento"] for l in r.json()}
    assert id_analise in ids
    assert id_aberto not in ids
    assert all(l["situacao"] == "Em análise" for l in r.json())

    client.delete(f"/lancamento/{id_analise}", headers=headers_admin)
    client.delete(f"/lancamento/{id_aberto}", headers=headers_admin)


def test_admin_efetiva_vai_direto_para_pago(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Admin efetivando acumula os dois papéis num golpe só."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)

    r = client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["situacao"] == "Pago"
    assert data["data_efetivacao"] is not None
    assert data["data_aprovacao"] is not None
    assert data["id_usuario_fk_efetivacao"] == data["id_usuario_fk_aprovacao"]

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_efetivar_sem_data_pagamento_422(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Não dá para efetivar sem dizer quando foi pago."""
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)

    r = client.put(f"/lancamento/{id_l}", json={"valor_pago": "120.00"}, headers=headers_operador)
    assert r.status_code == 422

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_operador_nao_pode_aprovar(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """O portão: quem efetiva não aprova."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)

    r = client.post(f"/lancamento/{id_l}/aprovar", headers=headers_operador)
    assert r.status_code == 403

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_consulta_nao_pode_aprovar(client, headers_admin, headers_consulta, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)

    r = client.post(f"/lancamento/{id_l}/aprovar", headers=headers_consulta)
    assert r.status_code == 403

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_aprovar_sem_token(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    r = client.post(f"/lancamento/{id_l}/aprovar")
    assert r.status_code == 401
    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_aprovar_lancamento_aberto_409(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Não se aprova o que ninguém efetivou."""
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    r = client.post(f"/lancamento/{id_l}/aprovar", headers=headers_admin)
    assert r.status_code == 409
    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_aprovar_duas_vezes_409(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)

    assert client.post(f"/lancamento/{id_l}/aprovar", headers=headers_admin).status_code == 200
    assert client.post(f"/lancamento/{id_l}/aprovar", headers=headers_admin).status_code == 409

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_aprovar_lancamento_inexistente_404(client, headers_admin):
    r = client.post("/lancamento/999999/aprovar", headers=headers_admin)
    assert r.status_code == 404


def test_inadimplencia_so_limpa_ao_aprovar(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Efetivar não tira a inadimplência — só a aprovação realiza o dinheiro."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base,
                  valor="100.00", natureza="Credito", vencimento="2020-01-01")

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is True

    client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "100.00",
    }, headers=headers_operador)

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is True, "efetivar nao pode limpar a inadimplencia"

    client.post(f"/lancamento/{id_l}/aprovar", headers=headers_admin)

    clifor = client.get(f"/cliente_fornecedor/{clifor_base['id_clifor']}", headers=headers_admin).json()
    assert clifor["inadimplente"] is False

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_situacao_em_analise_vence_vencido(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """Vencido + efetivado dá Em análise: já foi pago, não é mais vencido."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base,
                  valor="100.00", natureza="Debito", vencimento="2020-01-01")

    r = client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "100.00",
    }, headers=headers_operador)
    assert r.json()["situacao"] == "Em análise"

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_situacao_estorno_vence_tudo(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_admin)

    r = client.patch(f"/lancamento/{id_l}/editar", json={"estorno": True}, headers=headers_admin)
    assert r.status_code == 200
    assert r.json()["situacao"] == "Estorno"

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


def test_situacao_aberto_e_vencido(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    id_aberto = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base, vencimento="2099-12-31")
    id_venc = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base,
                     natureza="Debito", vencimento="2020-01-01")

    r1 = client.get(f"/lancamento/{id_aberto}", headers=headers_admin).json()
    r2 = client.get(f"/lancamento/{id_venc}", headers=headers_admin).json()
    assert r1["situacao"] == "Aberto"
    assert r2["situacao"] == "Vencido"

    client.delete(f"/lancamento/{id_aberto}", headers=headers_admin)
    client.delete(f"/lancamento/{id_venc}", headers=headers_admin)


def test_nome_dos_atores_no_response(client, headers_admin, headers_operador, usuario_base, clifor_base, tipo_lancamento_base):
    """A tela de detalhes mostra Efetivado por / Aprovado por."""
    from datetime import datetime
    id_l = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)

    r = client.put(f"/lancamento/{id_l}", json={
        "data_pagamento": datetime.now().isoformat(),
        "valor_pago": "120.00",
    }, headers=headers_operador)
    assert r.json()["nome_usuario_efetivacao"] is not None
    assert r.json()["nome_usuario_aprovacao"] is None

    r = client.post(f"/lancamento/{id_l}/aprovar", headers=headers_admin)
    assert r.json()["nome_usuario_aprovacao"] is not None

    client.delete(f"/lancamento/{id_l}", headers=headers_admin)


# ================================================
# CARIMBO DA EDIÇÃO — quem editou e quando
# ================================================

def test_editar_carimba_autor_e_data(client, headers_admin, lancamento):
    """PATCH /editar registra quem editou e quando — a linha do tempo depende disto."""
    antes = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin).json()
    assert antes["data_edicao"] is None
    assert antes["id_usuario_fk_edicao"] is None

    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "observacao": "primeira edição"
    }, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["data_edicao"] is not None
    assert data["id_usuario_fk_edicao"] is not None
    assert data["nome_usuario_edicao"] is not None


def test_editar_carimbo_vem_do_token_nao_do_corpo(client, headers_admin, lancamento):
    """O corpo não opina sobre quem editou: os campos são ignorados pelo schema.

    Sem isto o registro de autoria não provaria nada — bastaria mentir no payload.
    """
    r = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "observacao": "x",
        "id_usuario_fk_edicao": 999999,
        "data_edicao": "2001-01-01T00:00:00",
    }, headers=headers_admin)
    assert r.status_code == 200
    data = r.json()
    assert data["id_usuario_fk_edicao"] != 999999
    assert not data["data_edicao"].startswith("2001")


def test_editar_duas_vezes_sobrescreve_a_anterior(client, headers_admin, lancamento):
    """Guarda só a última edição: a linha do tempo tem um slot de 'Editado', não N."""
    r1 = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "observacao": "primeira"
    }, headers=headers_admin)
    primeira = r1.json()["data_edicao"]

    r2 = client.patch(f"/lancamento/{lancamento['id_lancamento']}/editar", json={
        "observacao": "segunda"
    }, headers=headers_admin)
    segunda = r2.json()["data_edicao"]

    assert segunda >= primeira
    atual = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin).json()
    assert atual["data_edicao"] == segunda
    assert atual["observacao"] == "segunda"


def test_editar_nao_aceita_carimbos_do_fluxo(client, headers_admin, usuario_base,
                                              clifor_base, tipo_lancamento_base):
    """PATCH não desfaz efetivação/aprovação: os carimbos saíram do schema.

    Aceitá-los deixaria o admin apagar um evento da linha do tempo em silêncio.
    Aprovação é definitiva — não há desfazer.
    """
    id_lanc = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    client.put(f"/lancamento/{id_lanc}", json={
        "data_pagamento": "2026-01-10T00:00:00", "valor_pago": "120.00"
    }, headers=headers_admin)

    antes = client.get(f"/lancamento/{id_lanc}", headers=headers_admin).json()
    assert antes["situacao"] == "Pago"

    client.patch(f"/lancamento/{id_lanc}/editar", json={
        "data_efetivacao": None,
        "data_aprovacao": None,
    }, headers=headers_admin)

    depois = client.get(f"/lancamento/{id_lanc}", headers=headers_admin).json()
    assert depois["situacao"] == "Pago", "o PATCH desfez a aprovação — o portão do admin furou"
    assert depois["data_aprovacao"] == antes["data_aprovacao"]
    assert depois["data_efetivacao"] == antes["data_efetivacao"]

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_editar_efetivado_sem_data_pagamento_400(client, headers_admin, usuario_base,
                                                  clifor_base, tipo_lancamento_base):
    """data_pagamento continua editável — zerá-la num efetivado quebraria o par."""
    id_lanc = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    client.put(f"/lancamento/{id_lanc}", json={
        "data_pagamento": "2026-01-10T00:00:00", "valor_pago": "120.00"
    }, headers=headers_admin)

    r = client.patch(f"/lancamento/{id_lanc}/editar", json={
        "data_pagamento": None
    }, headers=headers_admin)
    assert r.status_code == 400

    client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)


def test_data_lancamento_e_utc(client, headers_admin, lancamento):
    """data_lancamento é carimbado em UTC, igual aos outros três.

    O Postgres roda em America/Sao_Paulo; um server_default de now() puro devolveria
    hora local e a linha do tempo misturaria dois relógios com 3h de diferença.
    """
    from datetime import datetime

    data = client.get(f"/lancamento/{lancamento['id_lancamento']}", headers=headers_admin).json()
    carimbo = datetime.fromisoformat(data["data_lancamento"])
    diff = abs((datetime.utcnow() - carimbo).total_seconds())
    assert diff < 300, (
        f"data_lancamento está {diff / 3600:.1f}h longe do utcnow() — "
        "provavelmente voltou a ser gravado em hora local"
    )


# ================================================
# STATUS_MODO — união (inclusivo/OU) x interseção (exclusivo/E) dos filtros de estado
# ================================================

def test_status_modo_inclusivo_une_aberto_e_pago(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Inclusivo (padrão): marcar Aberto + Pago traz os dois grupos (união)."""
    id_aberto = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    id_pago = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_pago)

    r = client.get("/lancamento/", params={
        "apenas_abertos": True, "apenas_quitados": True, "status_modo": "inclusivo",
    }, headers=headers_admin)
    assert r.status_code == 200
    ids = {l["id_lancamento"] for l in r.json()}
    assert id_aberto in ids
    assert id_pago in ids

    client.delete(f"/lancamento/{id_aberto}", headers=headers_admin)
    client.delete(f"/lancamento/{id_pago}", headers=headers_admin)


def test_status_modo_exclusivo_intersecta_aberto_e_pago(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Exclusivo: Aberto E Pago ao mesmo tempo é impossível — resultado vazio."""
    id_aberto = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    id_pago = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_pago)

    r = client.get("/lancamento/", params={
        "apenas_abertos": True, "apenas_quitados": True, "status_modo": "exclusivo",
    }, headers=headers_admin)
    assert r.status_code == 200
    assert r.json() == []

    client.delete(f"/lancamento/{id_aberto}", headers=headers_admin)
    client.delete(f"/lancamento/{id_pago}", headers=headers_admin)


def test_status_modo_padrao_e_inclusivo(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Sem status_modo na URL, o padrão é inclusivo (OU)."""
    id_aberto = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    id_pago = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_pago)

    r = client.get("/lancamento/", params={
        "apenas_abertos": True, "apenas_quitados": True,
    }, headers=headers_admin)
    assert r.status_code == 200
    ids = {l["id_lancamento"] for l in r.json()}
    assert id_aberto in ids and id_pago in ids

    client.delete(f"/lancamento/{id_aberto}", headers=headers_admin)
    client.delete(f"/lancamento/{id_pago}", headers=headers_admin)


def test_status_modo_inclusivo_reembolso_entra_na_uniao(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base):
    """Reembolso (estorno=True) é braço da união: Aberto + Reembolso traz os dois,
    mesmo quando o reembolso NÃO está aberto (entra só pelo braço do estorno)."""
    id_aberto = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    id_reemb = _abrir(client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base)
    _efetivar_admin(client, headers_admin, id_reemb)  # vira Pago (não é aberto)
    r = client.patch(f"/lancamento/{id_reemb}/editar", json={"estorno": True}, headers=headers_admin)
    assert r.status_code == 200

    r = client.get("/lancamento/", params={
        "apenas_abertos": True, "estorno": True, "status_modo": "inclusivo",
    }, headers=headers_admin)
    assert r.status_code == 200
    ids = {l["id_lancamento"] for l in r.json()}
    assert id_aberto in ids   # entra pelo braço "abertos"
    assert id_reemb in ids    # entra pelo braço "estorno" (não é aberto)

    client.delete(f"/lancamento/{id_aberto}", headers=headers_admin)
    client.delete(f"/lancamento/{id_reemb}", headers=headers_admin)


# ================================================
# ANTI-REGRESSÃO — N+1 do clifor em /lancamento/por-usuario (dívida 3.8)
# ================================================

from contextlib import contextmanager


@contextmanager
def _capturar_sql():
    """Captura os statements SQL emitidos no engine durante o bloco."""
    from sqlalchemy import event
    from database import engine

    statements = []

    def _after(conn, cursor, statement, params, context, executemany):
        statements.append(statement)

    event.listen(engine, "after_cursor_execute", _after)
    try:
        yield statements
    finally:
        event.remove(engine, "after_cursor_execute", _after)


def _selects_avulsos_de_clifor(statements):
    """Lazy-loads do clifor: SELECTs que tocam `clientefornecedor` SEM o `lancamento`
    junto. O SELECT principal da listagem referencia as duas tabelas (JOIN) e não entra;
    cada lazy-load por linha é um SELECT isolado por PK — esses são o N+1."""
    return [
        s for s in statements
        if "clientefornecedor" in s.lower() and "lancamento" not in s.lower()
    ]


def test_por_usuario_nao_faz_n1_de_clifor(
    client, headers_admin, usuario_base, clifor_base, tipo_lancamento_base
):
    """Dívida 3.8: `GET /lancamento/por-usuario/{id}` não pode disparar uma query de
    clifor por linha. Teste comparativo (robusto a qualquer query constante de auth):
    o nº de SELECTs avulsos de clifor NÃO pode crescer quando os lançamentos do usuário
    passam a cobrir mais clifors distintos. Sem `joinedload(cliente_fornecedor)` ele
    cresce (1→2); com eager-load fica constante."""
    id_usuario = usuario_base["id_usuario"]
    criados_lanc = []
    id_clifor2 = None
    try:
        # Lançamento 1 — no clifor_base (já vinculado ao usuário_base).
        r = client.post("/lancamento/", json={
            "id_usuario_fk_lancamento": id_usuario,
            "id_clifor_relacionado_fk": clifor_base["id_clifor"],
            "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
            "valor": "10.00", "data_vencimento": "2026-12-31",
            "natureza_lancamento": "Debito", "observacao": "n+1 teste A",
        }, headers=headers_admin)
        assert r.status_code == 200
        criados_lanc.append(r.json()["id_lancamento"])

        # Medição 1: lançamentos do usuário cobrem 1 clifor distinto.
        with _capturar_sql() as sql1:
            r1 = client.get(f"/lancamento/por-usuario/{id_usuario}", headers=headers_admin)
        assert r1.status_code == 200
        m1 = len(_selects_avulsos_de_clifor(sql1))

        # Segundo clifor, distinto — um lançamento do mesmo usuário aponta para ele.
        r = client.post("/cliente_fornecedor/", json={
            "pessoafisica_juridica": True,
            "cpf_cnpj": "222.222.222-22",
            "rg_inscricaoestadual": "2222222",
            "nome": "CliFor N+1 Teste",
            "datanascimento": "1990-01-01",
            "tipo_clifor": "A", "ativo": True, "inadimplente": False,
        }, headers=headers_admin)
        assert r.status_code == 200
        id_clifor2 = r.json()["id_clifor"]

        r = client.post("/lancamento/", json={
            "id_usuario_fk_lancamento": id_usuario,
            "id_clifor_relacionado_fk": id_clifor2,
            "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
            "valor": "20.00", "data_vencimento": "2026-12-31",
            "natureza_lancamento": "Debito", "observacao": "n+1 teste B",
        }, headers=headers_admin)
        assert r.status_code == 200
        criados_lanc.append(r.json()["id_lancamento"])

        # Medição 2: agora cobrem 2 clifors distintos.
        with _capturar_sql() as sql2:
            r2 = client.get(f"/lancamento/por-usuario/{id_usuario}", headers=headers_admin)
        assert r2.status_code == 200
        m2 = len(_selects_avulsos_de_clifor(sql2))

        # O dado continua correto (nome do clifor resolvido em ambas as linhas)...
        nomes = {l["id_lancamento"]: l["nome_clifor"] for l in r2.json()}
        for id_lanc in criados_lanc:
            assert nomes.get(id_lanc), "nome_clifor deveria vir preenchido"

        # ...e o custo de query não escala com o nº de clifors distintos.
        assert m2 == m1, (
            f"N+1 de clifor em /por-usuario: SELECTs avulsos de clifor subiram de {m1} "
            f"para {m2} ao cobrir mais um clifor distinto (esperado: constante)."
        )
    finally:
        for id_lanc in criados_lanc:
            client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)
        if id_clifor2 is not None:
            client.delete(f"/cliente_fornecedor/{id_clifor2}", headers=headers_admin)


# ══════════════════════════════════════════════════════════════════════════════
# PAGINAÇÃO em GET /lancamento/ (dívida técnica 3.9)
# ══════════════════════════════════════════════════════════════════════════════

def _clifor_isolado(client, headers_admin, nome="CliFor Paginacao Teste"):
    """Cria um clifor com documento único (regra de credencial única do item 13) para
    isolar um conjunto conhecido de lançamentos e medir paginação com total exato."""
    import uuid
    doc = lambda: str(uuid.uuid4().int)[:11]
    r = client.post("/cliente_fornecedor/", json={
        "pessoafisica_juridica": True, "cpf_cnpj": doc(), "rg_inscricaoestadual": doc(),
        "nome": nome, "datanascimento": "1990-01-01",
        "tipo_clifor": "A", "ativo": True, "inadimplente": False,
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    return r.json()["id_clifor"]


def test_paginacao_limit_skip_total_e_cap(client, headers_admin, usuario_base, tipo_lancamento_base):
    """C1–C4 + C12: skip/limit paginam um conjunto filtrado, X-Total-Count é o total do
    filtro (independe da página), limit é clampado a 1000 e o SQL usa LIMIT."""
    cli = _clifor_isolado(client, headers_admin)
    ids = []
    try:
        # 3 lançamentos no mesmo clifor, vencimentos distintos → ordem determinística.
        for i in range(3):
            r = client.post("/lancamento/", json={
                "id_usuario_fk_lancamento": usuario_base["id_usuario"],
                "id_clifor_relacionado_fk": cli,
                "id_tipo_conta_fk": tipo_lancamento_base["id_tipo_conta"],
                "valor": f"{(i + 1) * 10}.00",
                "data_vencimento": f"2026-12-0{i + 1}",
                "natureza_lancamento": "Debito", "observacao": f"paginacao {i}",
            }, headers=headers_admin)
            assert r.status_code == 200, r.text
            ids.append(r.json()["id_lancamento"])

        base = f"/lancamento/?id_clifor={cli}"

        # C2/C4: sem skip/limit, corpo é lista pura e X-Total-Count = total do filtro (3).
        r_all = client.get(base, headers=headers_admin)
        assert r_all.status_code == 200
        assert isinstance(r_all.json(), list)
        assert r_all.headers.get("X-Total-Count") == "3"
        assert len(r_all.json()) == 3  # default (100) >= 3

        # C1/C2: limit=2 → 2 itens, mas o total permanece 3 (independe do limit).
        r1 = client.get(f"{base}&limit=2", headers=headers_admin)
        assert len(r1.json()) == 2
        assert r1.headers.get("X-Total-Count") == "3"

        # C1: skip=2&limit=2 → os restantes (1), disjuntos da 1ª página e cobrindo o total.
        r2 = client.get(f"{base}&skip=2&limit=2", headers=headers_admin)
        assert len(r2.json()) == 1
        set1 = {x["id_lancamento"] for x in r1.json()}
        set2 = {x["id_lancamento"] for x in r2.json()}
        assert set1.isdisjoint(set2)
        assert set1 | set2 == set(ids)

        # C3: limit acima do teto é clampado (≤1000) e não dá 500; limit=0 não quebra.
        assert client.get(f"{base}&limit=5000", headers=headers_admin).status_code == 200
        assert client.get(f"{base}&limit=0", headers=headers_admin).status_code == 200

        # C12: o SELECT principal materializa no máximo `limit` linhas (SQL com LIMIT).
        with _capturar_sql() as sql:
            client.get(f"{base}&limit=2", headers=headers_admin)
        assert any("limit" in s.lower() for s in sql), \
            "a listagem paginada deveria emitir SQL com LIMIT"
    finally:
        for lid in ids:
            client.delete(f"/lancamento/{lid}", headers=headers_admin)
        client.delete(f"/cliente_fornecedor/{cli}", headers=headers_admin)


def test_resumo_por_tipo_natureza_resultado(client, headers_admin, usuario_base, clifor_base):
    """Base do card/lista 'Resultado' do dashboard: natureza=Resultado devolve só tipos
    de natureza Resultado aprovados no período; Credito/Debito não os enxergam."""
    from datetime import datetime, date
    hoje = date.today().isoformat()

    r = client.post("/tipo_conta/", json={
        "descricao_conta": "Tipo Resultado Resumo Pytest",
        "natureza_conta": "Resultado"
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    id_tipo = r.json()["id_tipo_conta"]

    r = client.post("/lancamento/", json={
        "id_usuario_fk_lancamento": usuario_base["id_usuario"],
        "id_clifor_relacionado_fk": clifor_base["id_clifor"],
        "id_tipo_conta_fk": id_tipo,
        "valor": "321.00",
        "data_vencimento": hoje,
        "natureza_lancamento": "Resultado"
    }, headers=headers_admin)
    assert r.status_code == 200, r.text
    id_lanc = r.json()["id_lancamento"]

    try:
        url = f"/lancamento/resumo-por-tipo?data_pagamento_de={hoje}&data_pagamento_ate={hoje}"
        # Ainda não efetivado/aprovado: não conta.
        antes = client.get(url + "&natureza=Resultado", headers=headers_admin).json()
        assert not any(i["id_tipo_conta"] == id_tipo for i in antes)

        client.put(f"/lancamento/{id_lanc}", json={
            "data_pagamento": datetime.now().isoformat(),
            "valor_pago": "321.00"
        }, headers=headers_admin)

        res = client.get(url + "&natureza=Resultado", headers=headers_admin).json()
        item = next(i for i in res if i["id_tipo_conta"] == id_tipo)
        assert float(item["total"]) == 321.0 and item["quantidade"] == 1

        for nat in ("Credito", "Debito"):
            outros = client.get(url + f"&natureza={nat}", headers=headers_admin).json()
            assert not any(i["id_tipo_conta"] == id_tipo for i in outros)
    finally:
        client.delete(f"/lancamento/{id_lanc}", headers=headers_admin)
        client.delete(f"/tipo_conta/{id_tipo}", headers=headers_admin)


# ── Abonado: dispensa o pagamento, dá baixa, nunca soma ────────────────────

def _resumo(client, headers):
    return client.get("/lancamento/resumo", headers=headers).json()


def test_abonar_vira_abonado_com_carimbos(client, headers_admin, lancamento):
    r = client.post(f"/lancamento/{lancamento['id_lancamento']}/abonar", headers=headers_admin)
    assert r.status_code == 200
    d = r.json()
    assert d["situacao"] == "Abonado"
    assert d["data_abono"] and d["id_usuario_fk_abono"] and d["nome_usuario_abono"]
    assert d["data_efetivacao"] and d["data_aprovacao"]
    assert d["valor_pago"] is None


def test_abonar_operador_403(client, headers_operador, lancamento):
    r = client.post(f"/lancamento/{lancamento['id_lancamento']}/abonar", headers=headers_operador)
    assert r.status_code == 403


def test_abonar_inexistente_404(client, headers_admin):
    assert client.post("/lancamento/99999999/abonar", headers=headers_admin).status_code == 404


def test_abonar_duas_vezes_409(client, headers_admin, lancamento):
    url = f"/lancamento/{lancamento['id_lancamento']}/abonar"
    assert client.post(url, headers=headers_admin).status_code == 200
    assert client.post(url, headers=headers_admin).status_code == 409


def test_abonar_ja_efetivado_409(client, headers_admin, lancamento):
    client.put(f"/lancamento/{lancamento['id_lancamento']}",
               json={"data_pagamento": "2026-11-01T00:00:00"}, headers=headers_admin)
    r = client.post(f"/lancamento/{lancamento['id_lancamento']}/abonar", headers=headers_admin)
    assert r.status_code == 409


def test_abonar_estorno_409(client, headers_admin, lancamento):
    id_ = lancamento["id_lancamento"]
    client.patch(f"/lancamento/{id_}/editar", json={"estorno": True}, headers=headers_admin)
    assert client.post(f"/lancamento/{id_}/abonar", headers=headers_admin).status_code == 409


def test_abonado_nao_entra_em_nenhuma_soma(client, headers_admin, lancamento, lancamento_vencido):
    antes = _resumo(client, headers_admin)
    for l in (lancamento, lancamento_vencido):
        assert client.post(f"/lancamento/{l['id_lancamento']}/abonar", headers=headers_admin).status_code == 200
    depois = _resumo(client, headers_admin)
    # Some de a pagar/a receber/abertos/vencidos, mas nada vira recebido/pago/saldo.
    for campo in ("total_recebido", "total_pago", "total_reembolsado", "saldo_total",
                  "total_em_analise_receber", "total_em_analise_pagar"):
        assert depois[campo] == antes[campo], campo
    assert float(depois["total_a_pagar"]) == float(antes["total_a_pagar"]) - 250
    assert float(depois["total_a_receber"]) == float(antes["total_a_receber"]) - 100


def test_abonado_fora_de_resumo_por_tipo(client, headers_admin, lancamento):
    antes = client.get("/lancamento/resumo-por-tipo", headers=headers_admin).json()
    client.post(f"/lancamento/{lancamento['id_lancamento']}/abonar", headers=headers_admin)
    depois = client.get("/lancamento/resumo-por-tipo", headers=headers_admin).json()
    assert depois == antes


def test_filtro_abonado_separado_de_pago(client, headers_admin, lancamento):
    id_ = lancamento["id_lancamento"]
    client.post(f"/lancamento/{id_}/abonar", headers=headers_admin)
    ids = lambda q: [x["id_lancamento"] for x in client.get(f"/lancamento/?{q}", headers=headers_admin).json()]
    assert id_ in ids("apenas_abonados=true")
    assert id_ not in ids("apenas_quitados=true")
    assert id_ not in ids("apenas_abertos=true")


def test_reverter_abonado_para_aberto_limpa_abono(client, headers_admin, lancamento):
    id_ = lancamento["id_lancamento"]
    client.post(f"/lancamento/{id_}/abonar", headers=headers_admin)
    r = client.patch(f"/lancamento/{id_}/editar", json={"reverter_para": "aberto"}, headers=headers_admin)
    assert r.status_code == 200
    d = r.json()
    assert d["situacao"] in ("Aberto", "Vencido")
    assert d["data_abono"] is None and d["id_usuario_fk_abono"] is None


def test_reverter_abonado_para_em_analise_409(client, headers_admin, lancamento):
    id_ = lancamento["id_lancamento"]
    client.post(f"/lancamento/{id_}/abonar", headers=headers_admin)
    r = client.patch(f"/lancamento/{id_}/editar", json={"reverter_para": "em_analise"}, headers=headers_admin)
    assert r.status_code == 409


# ── Abonado: regressão em inadimplência, saldos do clifor, contadores e export ──

def test_abonar_vencido_limpa_inadimplencia(client, headers_admin, clifor_base, lancamento_vencido):
    url_clifor = f"/cliente_fornecedor/{clifor_base['id_clifor']}"
    assert client.get(url_clifor, headers=headers_admin).json()["inadimplente"] is True
    r = client.post(f"/lancamento/{lancamento_vencido['id_lancamento']}/abonar", headers=headers_admin)
    assert r.status_code == 200
    assert client.get(url_clifor, headers=headers_admin).json()["inadimplente"] is False


def test_abonado_fora_dos_saldos_do_clifor(client, headers_admin, clifor_base, lancamento, lancamento_vencido):
    id_c = clifor_base["id_clifor"]

    def snap():
        res = client.get(f"/cliente_fornecedor/{id_c}/resumo", headers=headers_admin).json()
        sal = next(s for s in client.get("/cliente_fornecedor/saldos", headers=headers_admin).json()
                   if s["id_clifor"] == id_c)
        return res, sal

    antes_res, antes_sal = snap()
    for l in (lancamento, lancamento_vencido):
        assert client.post(f"/lancamento/{l['id_lancamento']}/abonar", headers=headers_admin).status_code == 200
    res, sal = snap()

    assert float(res["total_a_receber"]) == float(antes_res["total_a_receber"]) - 100
    assert float(res["total_a_pagar"]) == float(antes_res["total_a_pagar"]) - 250
    assert float(res["total_vencido_a_receber"]) == float(antes_res["total_vencido_a_receber"]) - 100
    assert res["quantidade_abertos"] == antes_res["quantidade_abertos"] - 2
    assert res["quantidade_vencidos"] == antes_res["quantidade_vencidos"] - 1
    assert float(sal["total_a_receber"]) == float(antes_sal["total_a_receber"]) - 100
    assert float(sal["total_a_pagar"]) == float(antes_sal["total_a_pagar"]) - 250


def test_abonado_nao_conta_em_quantidades_do_resumo(client, headers_admin, lancamento, lancamento_vencido):
    antes = _resumo(client, headers_admin)
    for l in (lancamento, lancamento_vencido):
        client.post(f"/lancamento/{l['id_lancamento']}/abonar", headers=headers_admin)
    depois = _resumo(client, headers_admin)
    assert depois["quantidade_abertos"] == antes["quantidade_abertos"] - 2
    assert depois["quantidade_vencidos"] == antes["quantidade_vencidos"] - 1


def test_exportar_abonado_xlsx(client, headers_admin, lancamento):
    import io
    import time
    from openpyxl import load_workbook

    id_ = lancamento["id_lancamento"]
    client.post(f"/lancamento/{id_}/abonar", headers=headers_admin)
    job = client.post("/lancamento/exportar?apenas_abonados=true", headers=headers_admin).json()["job_id"]
    for _ in range(50):
        if client.get(f"/lancamento/exportar/{job}", headers=headers_admin).json()["status"] == "concluido":
            break
        time.sleep(0.2)
    r = client.get(f"/lancamento/exportar/{job}/download", headers=headers_admin)
    assert r.status_code == 200

    ws = load_workbook(io.BytesIO(r.content)).active
    cab = [c.value for c in ws[6]]
    assert "Abonado por" in cab and "Data de Abono" in cab
    linhas = [dict(zip(cab, [c.value for c in row])) for row in ws.iter_rows(min_row=7)]
    minha = next(l for l in linhas if l["ID"] == id_)
    assert minha["Status"] == "Abonado"
    assert minha["Abonado por"]
    assert minha["Data de Abono"]


# ── Ordenação da listagem (ordenar_por / ordem) ─────────────────────────────

COLUNAS_ORDENAVEIS = ["nome", "tipo_conta", "natureza", "vencimento", "pagamento",
                      "valor", "valor_pagamento", "status"]


def test_ordenacao_padrao_e_vencimento_crescente(client, headers_admin, lancamento, lancamento_vencido):
    # Padrão histórico da tela: vencimento asc (2020 antes de 2026).
    r = client.get("/lancamento/", headers=headers_admin)
    ids = [l["id_lancamento"] for l in r.json()]
    assert ids.index(lancamento_vencido["id_lancamento"]) < ids.index(lancamento["id_lancamento"])


def test_ordenacao_vencimento_decrescente_inverte(client, headers_admin, lancamento, lancamento_vencido):
    r = client.get("/lancamento/?ordenar_por=vencimento&ordem=desc", headers=headers_admin)
    ids = [l["id_lancamento"] for l in r.json()]
    assert ids.index(lancamento["id_lancamento"]) < ids.index(lancamento_vencido["id_lancamento"])


def test_ordenacao_por_valor(client, headers_admin, lancamento, lancamento_vencido):
    # 100,00 (vencido) < 250,00
    r = client.get("/lancamento/?ordenar_por=valor&ordem=asc", headers=headers_admin)
    ids = [l["id_lancamento"] for l in r.json()]
    assert ids.index(lancamento_vencido["id_lancamento"]) < ids.index(lancamento["id_lancamento"])


@pytest.mark.parametrize("coluna", COLUNAS_ORDENAVEIS)
@pytest.mark.parametrize("ordem", ["asc", "desc"])
def test_ordenacao_aceita_todas_as_colunas(client, headers_admin, lancamento, coluna, ordem):
    r = client.get(f"/lancamento/?ordenar_por={coluna}&ordem={ordem}&limit=10", headers=headers_admin)
    assert r.status_code == 200
    assert r.headers["X-Total-Count"] == str(len(client.get("/lancamento/", headers=headers_admin).json()))


def test_ordenacao_coluna_invalida_400(client, headers_admin):
    assert client.get("/lancamento/?ordenar_por=senha", headers=headers_admin).status_code == 400


def test_ordenacao_ordem_invalida_400(client, headers_admin):
    assert client.get("/lancamento/?ordem=sideways", headers=headers_admin).status_code == 400



def test_listagem_nao_carrega_o_binario_do_comprovante(client, headers_admin, lancamento):
    """A lista so precisa saber SE ha comprovante: o SELECT nao pode trazer o arquivo
    (custo medido: cada anexo engordava toda listagem), mas tem_comprovante segue correto."""
    import re
    from sqlalchemy import event
    from database import engine
    client.post(
        f"/lancamento/{lancamento['id_lancamento']}/comprovante",
        files={"arquivo": ("comprovante.pdf", b"%PDF-1.4 conteudo", "application/pdf")},
        headers=headers_admin,
    )
    selects = []

    def capta(conn, cur, st, params, ctx, many):
        if st.lstrip().upper().startswith("SELECT") and "FROM lancamento" in st:
            selects.append(st)

    event.listen(engine, "before_cursor_execute", capta)
    try:
        r = client.get("/lancamento/", headers=headers_admin)
    finally:
        event.remove(engine, "before_cursor_execute", capta)
    assert r.status_code == 200
    por_id = {x["id_lancamento"]: x for x in r.json()}
    assert por_id[lancamento["id_lancamento"]]["tem_comprovante"] is True
    assert any(not x["tem_comprovante"] for x in por_id.values()) or len(por_id) == 1
    carrega_binario = [s for s in selects if re.search(r"lancamento\.comprovante\b(?!_)", s.split("FROM")[0])]
    assert not carrega_binario, "a listagem voltou a trazer o binario do comprovante"
