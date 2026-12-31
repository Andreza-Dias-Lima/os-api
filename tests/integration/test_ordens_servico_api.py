from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from fastapi.testclient import TestClient

from src.main import app
from src.models.ordem_servico import OrdemServico
from src.models.outbox_event import OutboxEvent
from src.repositories.ordem_servico_repository import OrdemServicoRepository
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
    assert body["version"] == 1


def test_criacao_persiste_ordem_e_evento_outbox_juntos(
    client,
    test_session_factory
):
    correlation = "outbox-api-correlation"
    trace = "abcdef1234567890abcdef1234567890"
    response = client.post(
        "/ordens-servico",
        headers={
            "Idempotency-Key": "outbox-atomic-001",
            "Authorization": f"Bearer {create_access_token('123')}",
            "X-Correlation-Id": correlation,
            "X-Trace-Id": trace
        },
        json={
            "solicitante_id": "123",
            "descricao": "Teste de outbox transacional"
        }
    )
    order_id = response.json()["id"]

    with test_session_factory() as db:
        order = db.get(OrdemServico, order_id)
        events = db.query(OutboxEvent).all()

    assert response.status_code == 201
    assert response.headers["X-Correlation-Id"] == correlation
    assert response.headers["X-Trace-Id"] == trace
    assert order is not None
    assert len(events) == 1
    assert events[0].payload["ordem_id"] == order_id
    assert events[0].payload["correlation_id"] == correlation
    assert events[0].payload["trace_id"] == trace
    assert events[0].status == "PENDING"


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
    assert len(
        client.get(
            "/ordens-servico",
            headers={"Authorization": headers["Authorization"]}
        ).json()
    ) == 1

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
        json={"descricao": "Descrição atualizada", "version": 1}
    )
    assert atualizada.status_code == 200
    assert atualizada.json()["descricao"] == "Descrição atualizada"
    assert atualizada.json()["version"] == 2

    conflito = client.put(
        f"/ordens-servico/{ordem_id}",
        headers=auth,
        json={"descricao": "Atualização com versão antiga", "version": 1}
    )
    assert conflito.status_code == 409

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

    different_payload = client.post(
        "/ordens-servico",
        headers={**auth_123, "Idempotency-Key": "auth-004"},
        json={**payload, "descricao": "Payload diferente"}
    )
    assert different_payload.status_code == 409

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


def test_requisicoes_concorrentes_com_mesma_chave_criam_uma_ordem(
    client,
    monkeypatch
):
    barrier = Barrier(2)

    class SynchronizedRequesterClient:
        def exists(self, requester_id):
            barrier.wait(timeout=10)
            return requester_id == "123"

    monkeypatch.setattr(
        "src.api.ordem_servico.get_requester_client",
        lambda: SynchronizedRequesterClient()
    )
    headers = {
        "Authorization": f"Bearer {create_access_token('123')}",
        "Idempotency-Key": "concurrent-001"
    }
    payload = {
        "solicitante_id": "123",
        "descricao": "Requisição concorrente"
    }

    with TestClient(app) as second_client:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                client.post,
                "/ordens-servico",
                headers=headers,
                json=payload
            )
            second = executor.submit(
                second_client.post,
                "/ordens-servico",
                headers=headers,
                json=payload
            )
            responses = [first.result(timeout=20), second.result(timeout=20)]

    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json() == responses[1].json()
    assert len(client.get("/ordens-servico", headers=headers).json()) == 1


def test_atualizacoes_concorrentes_com_mesma_versao_retornam_conflito(
    client,
    monkeypatch
):
    auth = {"Authorization": f"Bearer {create_access_token('123')}"}
    criada = client.post(
        "/ordens-servico",
        headers={**auth, "Idempotency-Key": "version-001"},
        json={
            "solicitante_id": "123",
            "descricao": "Versão inicial"
        }
    )
    ordem_id = criada.json()["id"]
    barrier = Barrier(2)
    update_original = OrdemServicoRepository.atualizar_descricao

    def synchronized_update(repository, *args):
        barrier.wait(timeout=10)
        return update_original(repository, *args)

    monkeypatch.setattr(
        OrdemServicoRepository,
        "atualizar_descricao",
        synchronized_update
    )

    with TestClient(app) as second_client:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first = executor.submit(
                client.put,
                f"/ordens-servico/{ordem_id}",
                headers=auth,
                json={"descricao": "Alteração A", "version": 1}
            )
            second = executor.submit(
                second_client.put,
                f"/ordens-servico/{ordem_id}",
                headers=auth,
                json={"descricao": "Alteração B", "version": 1}
            )
            responses = [first.result(timeout=20), second.result(timeout=20)]

    assert sorted(response.status_code for response in responses) == [200, 409]
    resposta_atualizada = next(
        response for response in responses if response.status_code == 200
    )
    assert resposta_atualizada.json()["version"] == 2
    assert client.get(
        f"/ordens-servico/{ordem_id}",
        headers=auth
    ).json() == resposta_atualizada.json()