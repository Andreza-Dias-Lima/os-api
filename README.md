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
uvicorn src.main:app --reload
```

A documentação interativa está em <http://127.0.0.1:8000/docs>.

## API

Todas as rotas de ordens exigem um JWT válido. O campo `sub` identifica o solicitante.

| Método | Rota | Ação |
| --- | --- | --- |
| `POST` | `/ordens-servico` | Cria uma ordem; exige `Idempotency-Key` |
| `GET` | `/ordens-servico` | Lista as ordens do solicitante |
| `GET` | `/ordens-servico/{id}` | Consulta uma ordem |
| `PUT` | `/ordens-servico/{id}` | Atualiza uma ordem |
| `DELETE` | `/ordens-servico/{id}` | Exclui uma ordem |

`GET /health` verifica a API; `GET /db-check`, o banco; e `GET /metrics` expõe métricas Prometheus.

## Arquitetura

API, serviço e worker dependem de contratos (`Protocol`). Os provedores injetam implementações concretas. Repositórios e entidades continuam usando SQLAlchemy.

## Testes

```bash
python -m pytest
```

## Processador de eventos

Execute o processador Outbox em outro terminal:

```bash
python -m src.workers.outbox_worker
```
