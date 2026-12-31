# API de Ordens de Serviço

API REST para ordens de serviço, construída com FastAPI e PostgreSQL.

## Executar

Requisitos: Python 3, Docker e OpenSSL (para gerar a chave JWT).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d
```

Gere uma chave JWT:

```bash
openssl rand -hex 32
```

Salve o valor em `.env`:

```env
JWT_SECRET_KEY=<chave-gerada>
```

Inicie as migrações e a API:

```bash
alembic upgrade head
uvicorn src.main:app --reload --host 0.0.0.0
```

A documentação interativa está em <http://127.0.0.1:8000/docs>.

## API

Todas as rotas de ordens exigem um JWT válido. O campo `sub` identifica o solicitante.

| Método | Rota | Ação |
| --- | --- | --- |
| `POST` | `/ordens-servico` | Cria uma ordem; exige `Idempotency-Key` |
| `GET` | `/ordens-servico` | Lista ordens com `limit` e `offset` |
| `GET` | `/ordens-servico/{id}` | Consulta uma ordem |
| `PATCH` | `/ordens-servico/{id}` | Atualiza a descrição e exige a versão atual |
| `PUT` | `/ordens-servico/{id}` | Rota depreciada; use `PATCH` |
| `DELETE` | `/ordens-servico/{id}` | Exclui uma ordem |

O solicitante é obtido do JWT; o corpo de criação contém apenas `descricao`.
Repetir a mesma `Idempotency-Key` com o mesmo corpo reproduz a resposta;
reutilizá-la com dados diferentes retorna `409`. Erros usam Problem Details.

`GET /health` verifica a API; `GET /db-check`, o banco; e `GET /metrics` expõe métricas Prometheus.

## Observabilidade local

`docker compose up -d` também inicia Prometheus e Jaeger:

- Prometheus: <http://localhost:9090> (métricas e alertas)
- Jaeger: <http://localhost:16686> (traces)

Configure `OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317` no `.env` para
enviar traces à Jaeger. Execute o worker em outro terminal:

```bash
python -m src.workers.outbox_worker
```

O worker expõe métricas na porta `8001`; a API, na `8000`.
Restrinja essas portas e os painéis em ambientes públicos.

## Arquitetura

API, serviço e worker dependem de contratos (`Protocol`). Os provedores injetam implementações concretas. Repositórios e entidades continuam usando SQLAlchemy.

## Testes

```bash
python -m pytest
```
