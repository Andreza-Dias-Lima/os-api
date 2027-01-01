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
As chaves são isoladas por solicitante e operação (`POST /ordens-servico`)
e valem por 24 horas. Após esse prazo, a mesma chave inicia uma nova operação.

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

## Retenção e falhas do worker

Agende diariamente a remoção das chaves HTTP expiradas:

```bash
python -m src.maintenance.cleanup_idempotency_keys
```

Os marcadores de eventos consumidos são mantidos sem expiração enquanto não
houver um broker e uma janela máxima de replay definidos. Apagá-los antes
dessa janela poderia permitir que uma mensagem antiga reaplicasse seu efeito.

O worker aplica esta política:

- `EventPublishError`: falha transitória; retry com backoff exponencial e DLQ
  após cinco tentativas.
- `PermanentEventPublishError`: falha irrecuperável do evento; envio direto
  para a DLQ, sem parar o worker.
- Exceção inesperada ou falha de banco: encerra o processo. Configure um
  supervisor para reiniciá-lo; eventos com lease expiram e podem ser
  reivindicados novamente.

O publisher de console é apenas demonstrativo. Um adapter de broker deve
classificar falhas transitórias e permanentes usando esses tipos.

## Testes de concorrência no PostgreSQL

Os testes padrão usam SQLite. Para validar `SKIP LOCKED` e atualizações
concorrentes no PostgreSQL, crie um banco de teste separado:

```bash
docker compose exec postgres createdb -U postgres osdb_test
export TEST_POSTGRESQL_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/osdb_test
python -m pytest tests/integration/test_postgres_concurrency.py
```

O fixture recusa bancos cujo nome não termina em `_test` e remove as tabelas
criadas ao final; não aponte essa variável para um banco com dados que queira
preservar.

## Arquitetura

API, serviço e worker dependem de contratos (`Protocol`). Os provedores injetam implementações concretas. Repositórios e entidades continuam usando SQLAlchemy.
O handler do consumidor executa dentro da transação que grava a deduplicação;
efeitos externos precisam de uma Outbox própria ou de uma integração idempotente.

## Testes

```bash
python -m pytest
```
