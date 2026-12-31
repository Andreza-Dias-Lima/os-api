from tests.conftest import create_access_token


def test_deve_criar_ordem(client):

    response = client.post(
        "/ordens-servico",
        headers={
            "Idempotency-Key": "integration-001",
            "Authorization": f"Bearer {create_access_token('123')}"
        },
        json={
            "solicitante_id": "123",
            "descricao": "Teste integração"
        }
    )

    assert response.status_code == 201

    body = response.json()

    assert body["status"] == "CRIADA"

    assert body["solicitante_id"] == "123"

def test_deve_retornar_404_para_solicitante_invalido(client):

    response = client.post(
        "/ordens-servico",
        headers={
            "Idempotency-Key": "integration-002",
            "Authorization": f"Bearer {create_access_token('999')}"
        },
        json={
            "solicitante_id": "999",
            "descricao": "Teste"
        }
    )

    assert response.status_code == 404

    body = response.json()

    assert body["type"] == "/errors/not-found"

def test_nao_deve_criar_ordem_duplicada(client):

    payload = {
        "solicitante_id": "123",
        "descricao": "Teste Idempotência"
    }

    headers = {
        "Idempotency-Key": "integration-003",
        "Authorization": f"Bearer {create_access_token('123')}"
    }

    response_1 = client.post(
        "/ordens-servico",
        headers=headers,
        json=payload
    )

    response_2 = client.post(
        "/ordens-servico",
        headers=headers,
        json=payload
    )

    assert response_1.json() == (
        response_2.json()
    )

def test_deve_retornar_correlation_id(client):

    response = client.post(
        "/ordens-servico",
        headers={
            "Idempotency-Key": "integration-004",
            "Authorization": f"Bearer {create_access_token('123')}"
        },
        json={
            "solicitante_id": "123",
            "descricao": "Teste Correlation"
        }
    )

    assert (
        "x-correlation-id"
        in response.headers
    )


def test_crud_deve_permitir_apenas_os_do_proprietario(client):
    auth = {"Authorization": f"Bearer {create_access_token('123')}"}
    criada = client.post(
        "/ordens-servico",
        headers={**auth, "Idempotency-Key": "crud-001"},
        json={
            "solicitante_id": "123",
            "descricao": "Solicitação original"
        }
    )
    assert criada.status_code == 201
    ordem_id = criada.json()["id"]

    assert client.get(
        f"/ordens-servico/{ordem_id}",
        headers=auth
    ).status_code == 200
    assert len(client.get("/ordens-servico", headers=auth).json()) == 1

    atualizada = client.put(
        f"/ordens-servico/{ordem_id}",
        headers=auth,
        json={"descricao": "Descrição atualizada"}
    )
    assert atualizada.status_code == 200
    assert atualizada.json()["descricao"] == "Descrição atualizada"

    outro_solicitante = {
        "Authorization": f"Bearer {create_access_token('456')}"
    }
    assert client.get(
        f"/ordens-servico/{ordem_id}",
        headers=outro_solicitante
    ).status_code == 404

    excluida = client.delete(
        f"/ordens-servico/{ordem_id}",
        headers=auth
    )
    assert excluida.status_code == 204
    assert client.get(
        f"/ordens-servico/{ordem_id}",
        headers=auth
    ).status_code == 404


def test_autenticacao_validacao_e_idempotencia_cruzada(client):
    payload = {
        "solicitante_id": "123",
        "descricao": "Descrição válida"
    }
    assert client.post(
        "/ordens-servico",
        headers={"Idempotency-Key": "auth-001"},
        json=payload
    ).status_code == 401
    assert client.get(
        "/ordens-servico",
        headers={"Authorization": "Bearer token-invalido"}
    ).status_code == 401

    auth_123 = {"Authorization": f"Bearer {create_access_token('123')}"}
    assert client.post(
        "/ordens-servico",
        headers={**auth_123, "Idempotency-Key": "auth-002"},
        json={**payload, "solicitante_id": "456"}
    ).status_code == 403
    assert client.post(
        "/ordens-servico",
        headers={**auth_123, "Idempotency-Key": "auth-003"},
        json={**payload, "descricao": " x "}
    ).status_code == 422

    first = client.post(
        "/ordens-servico",
        headers={**auth_123, "Idempotency-Key": "auth-004"},
        json=payload
    )
    assert first.status_code == 201

    auth_456 = {"Authorization": f"Bearer {create_access_token('456')}"}
    conflict = client.post(
        "/ordens-servico",
        headers={**auth_456, "Idempotency-Key": "auth-004"},
        json={
            "solicitante_id": "456",
            "descricao": "Outra solicitação"
        }
    )
    assert conflict.status_code == 409