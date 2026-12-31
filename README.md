# API de Ordens de Serviço

API REST construída com FastAPI e PostgreSQL.

## Executar localmente

Requisitos: Python 3, Docker e OpenSSL.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d
```

Configure `JWT_SECRET_KEY` no arquivo `.env` com uma chave aleatória de pelo menos 32 bytes. Gere uma com:

```bash
openssl rand -hex 32
```

Depois execute:

```bash
alembic upgrade head
uvicorn src.main:app --reload
```

A documentação interativa fica em <http://127.0.0.1:8000/docs>.

## API

As rotas de ordens exigem um token JWT válido. O `sub` do token identifica o solicitante.

| Método | Rota | Ação |
| --- | --- | --- |
| `POST` | `/ordens-servico` | Cria uma ordem; exige `Idempotency-Key` |
| `GET` | `/ordens-servico` | Lista as ordens do solicitante |
| `GET` | `/ordens-servico/{id}` | Consulta uma ordem |
| `PUT` | `/ordens-servico/{id}` | Atualiza uma ordem |
| `DELETE` | `/ordens-servico/{id}` | Exclui uma ordem |

`GET /health` verifica a API, `GET /db-check` verifica o banco e `GET /metrics` expõe métricas Prometheus.

## Testes

```bash
python -m pytest
```

## Worker de eventos

Para executar o worker Outbox em outro terminal:

```bash
python -m src.workers.outbox_worker
```
