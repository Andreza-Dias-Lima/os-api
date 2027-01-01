from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier

from fastapi.testclient import TestClient

from src.main import app
from src.models.ordem_servico import OrdemServico
from src.models.idempotency_key import IdempotencyKey
from src.models.outbox_event import OutboxEvent
from src.repositories.idempotency_repository import IdempotencyRepository
from src.repositories.ordem_servico_repository import OrdemServicoRepository
from tests.conftest import create_access_token


def test_deve_criar_ordem(client):

    response = client.post(
        "/ordens-servico",
        headers={
            "Idempotency-Key": "integration-001",
            "Authorization": f"Bearer {create_access_token('123')}"
        },
        json={"descricao": "Teste integração"}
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
        json={"descricao": "Teste de outbox transacional"}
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
        json={"descricao": "Teste"}
    )

    assert response.status_code == 404

    body = response.json()

    assert body["type"] == "urn:os-api:problem:requester-not-found"
    assert body["status"] == 404
    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )

def test_nao_deve_criar_ordem_duplicada(client):

    payload = {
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
        ).json()["items"]
    ) == 1

def test_deve_retornar_correlation_id(client):

    response = client.post(
        "/ordens-servico",
        headers={
            "Idempotency-Key": "integration-004",
            "Authorization": f"Bearer {create_access_token('123')}"
        },
        json={"descricao": "Teste Correlation"}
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
        json={"descricao": "Solicitação original"}
    )
    assert criada.status_code == 201
    ordem_id = criada.json()["id"]

    assert client.get(
        f"/ordens-servico/{ordem_id}",
        headers=auth
    ).status_code == 200
    page = client.get("/ordens-servico", headers=auth).json()
    assert page["total"] == 1
    assert len(page["items"]) == 1

    atualizada = client.patch(
        f"/ordens-servico/{ordem_id}",
        headers=auth,
        json={"descricao": "Descrição atualizada", "version": 1}
    )
    assert atualizada.status_code == 200
    assert atualizada.json()["descricao"] == "Descrição atualizada"
    assert atualizada.json()["version"] == 2

    atualizacao_put_depreciado = client.put(
        f"/ordens-servico/{ordem_id}",
        headers=auth,
        json={"descricao": "Atualização via PUT", "version": 2}
    )
    assert atualizacao_put_depreciado.status_code == 200
    assert atualizacao_put_depreciado.json()["version"] == 3

    conflito = client.patch(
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
    nao_encontrada = client.get(
        f"/ordens-servico/{ordem_id}",
        headers=auth
    )
    assert nao_encontrada.status_code == 404
    assert nao_encontrada.json()["type"] == (
        "urn:os-api:problem:order-not-found"
    )


def test_autenticacao_validacao_e_idempotencia_cruzada(client):
    payload = {
        "descricao": "Descrição válida"
    }
    missing_auth = client.post(
        "/ordens-servico",
        headers={"Idempotency-Key": "auth-001"},
        json=payload
    )
    assert missing_auth.status_code == 401
    assert missing_auth.headers["content-type"].startswith(
        "application/problem+json"
    )
    assert missing_auth.headers["www-authenticate"] == "Bearer"

    invalid_token = client.get(
        "/ordens-servico",
        headers={"Authorization": "Bearer token-invalido"}
    )
    assert invalid_token.status_code == 401
    assert invalid_token.json()["status"] == 401

    auth_123 = {"Authorization": f"Bearer {create_access_token('123')}"}
    extra_field = client.post(
        "/ordens-servico",
        headers={**auth_123, "Idempotency-Key": "auth-002"},
        json={**payload, "solicitante_id": "456"}
    )
    assert extra_field.status_code == 422
    assert extra_field.headers["content-type"].startswith(
        "application/problem+json"
    )
    assert extra_field.json()["errors"][0]["location"] == [
        "body",
        "solicitante_id"
    ]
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
    assert different_payload.headers["content-type"].startswith(
        "application/problem+json"
    )
    assert (
        different_payload.json()["type"]
        == "urn:os-api:problem:idempotency-conflict"
    )

    auth_456 = {"Authorization": f"Bearer {create_access_token('456')}"}
    separate_scope = client.post(
        "/ordens-servico",
        headers={**auth_456, "Idempotency-Key": "auth-004"},
        json={"descricao": "Outra solicitação"}
    )
    assert separate_scope.status_code == 201
    assert separate_scope.json()["id"] != first.json()["id"]


def test_chave_expirada_pode_ser_reutilizada_para_nova_ordem(
    client,
    test_session_factory
):
    auth = {"Authorization": f"Bearer {create_access_token('123')}"}
    headers = {**auth, "Idempotency-Key": "expires-001"}
    first = client.post(
        "/ordens-servico",
        headers=headers,
        json={"descricao": "Primeira ordem"}
    )
    assert first.status_code == 201

    with test_session_factory() as db:
        record = db.query(IdempotencyKey).one()
        record.expira_em = (
            datetime.now(UTC).replace(tzinfo=None) - timedelta(seconds=1)
        )
        db.commit()

    second = client.post(
        "/ordens-servico",
        headers=headers,
        json={"descricao": "Nova ordem após expiração"}
    )

    assert second.status_code == 201
    assert second.json()["id"] != first.json()["id"]
    with test_session_factory() as db:
        assert db.query(IdempotencyKey).count() == 1


def test_limpeza_remove_chaves_expiradas_em_lotes(client, test_session_factory):
    auth = {"Authorization": f"Bearer {create_access_token('123')}"}
    for key in ("cleanup-expired", "cleanup-active"):
        response = client.post(
            "/ordens-servico",
            headers={**auth, "Idempotency-Key": key},
            json={"descricao": key}
        )
        assert response.status_code == 201

    now = datetime.now(UTC).replace(tzinfo=None)
    with test_session_factory() as db:
        expired = (
            db.query(IdempotencyKey)
            .filter(IdempotencyKey.chave == "cleanup-expired")
            .one()
        )
        expired.expira_em = now - timedelta(seconds=1)
        db.commit()

        removed = IdempotencyRepository(db).remover_expiradas(now, limit=1)
        db.commit()

        assert removed == 1
        assert db.query(IdempotencyKey).count() == 1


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
        "src.api.dependencies.get_requester_client",
        lambda: SynchronizedRequesterClient()
    )
    headers = {
        "Authorization": f"Bearer {create_access_token('123')}",
        "Idempotency-Key": "concurrent-001"
    }
    payload = {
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
    assert len(
        client.get("/ordens-servico", headers=headers).json()["items"]
    ) == 1


def test_atualizacoes_concorrentes_com_mesma_versao_retornam_conflito(
    client,
    monkeypatch
):
    auth = {"Authorization": f"Bearer {create_access_token('123')}"}
    criada = client.post(
        "/ordens-servico",
        headers={**auth, "Idempotency-Key": "version-001"},
        json={"descricao": "Versão inicial"}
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
                client.patch,
                f"/ordens-servico/{ordem_id}",
                headers=auth,
                json={"descricao": "Alteração A", "version": 1}
            )
            second = executor.submit(
                second_client.patch,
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


def test_listagem_paginada_restringe_resultados_ao_solicitante(client):
    auth = {"Authorization": f"Bearer {create_access_token('123')}"}
    for index in range(3):
        response = client.post(
            "/ordens-servico",
            headers={
                **auth,
                "Idempotency-Key": f"page-{index}"
            },
            json={"descricao": f"Ordem {index}"}
        )
        assert response.status_code == 201

    page = client.get(
        "/ordens-servico",
        params={"limit": 2, "offset": 1},
        headers=auth
    )

    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert page.json()["limit"] == 2
    assert page.json()["offset"] == 1
    assert len(page.json()["items"]) == 2
    assert all(
        item["solicitante_id"] == "123"
        for item in page.json()["items"]
    )

    invalid_page = client.get(
        "/ordens-servico",
        params={"limit": 0},
        headers=auth
    )
    assert invalid_page.status_code == 422
    assert invalid_page.headers["content-type"].startswith(
        "application/problem+json"
    )


def test_openapi_documenta_contrato_e_erros_problem_details(client):
    schema = client.get("/openapi.json").json()
    create_operation = schema["paths"]["/ordens-servico"]["post"]
    list_operation = schema["paths"]["/ordens-servico"]["get"]
    update_operations = schema["paths"]["/ordens-servico/{ordem_id}"]

    request_schema_ref = (
        create_operation["requestBody"]["content"]["application/json"]
        ["schema"]["$ref"]
    )
    request_schema_name = request_schema_ref.rsplit("/", 1)[-1]
    request_fields = schema["components"]["schemas"][request_schema_name][
        "properties"
    ]
    assert "descricao" in request_fields
    assert "solicitante_id" not in request_fields

    idempotency_header = next(
        parameter for parameter in create_operation["parameters"]
        if parameter["name"].lower() == "idempotency-key"
    )
    assert "mesmo corpo" in idempotency_header["description"]
    assert "409" in create_operation["responses"]
    assert "application/problem+json" in (
        create_operation["responses"]["409"]["content"]
    )

    assert "limit" in {
        parameter["name"] for parameter in list_operation["parameters"]
    }
    assert "offset" in {
        parameter["name"] for parameter in list_operation["parameters"]
    }
    assert (
        list_operation["responses"]["200"]["content"]["application/json"]
        ["schema"]["$ref"].endswith("OrdemServicoPageResponse")
    )
    assert (
        "application/problem+json"
        in create_operation["responses"]["422"]["content"]
    )
    assert update_operations["patch"]["responses"]["409"]
    assert update_operations["put"]["deprecated"] is True
    assert "409" in update_operations["delete"]["responses"]