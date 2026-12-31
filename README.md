# API Ordem de Serviço

API REST para criação e gestão de Ordens de Serviço, desenvolvida utilizando princípios de arquitetura moderna, resiliência, consistência e observabilidade.

---

## 🏗 Arquitetura

```mermaid
graph TD
    Client[Cliente / Consumer] --> FastAPI[FastAPI]
    FastAPI --> Controller[Controller / Router]
    Controller --> Service[Service Layer]
    Service --> Repository[Repository Layer]
    Repository --> PostgreSQL[(PostgreSQL)]
```

---

## 🚀 Configuração do Ambiente

### 1. Clonar o Repositório
```bash
git clone <url-do-repositorio>
cd os-api
```

### 2. Criar e Ativar o Ambiente Virtual
* **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .\.venv\Scripts\activate
  ```
* **Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### Configurar JWT
A API exige um JWT assinado com HS256 em todas as rotas de ordens. Configure uma chave aleatória com pelo menos 32 bytes em `JWT_SECRET_KEY` (por exemplo, no arquivo `.env`):
```env
JWT_SECRET_KEY=<resultado-de-openssl-rand-hex-32>
```
Gere o valor com `openssl rand -hex 32`.
O token deve conter os claims `sub` (ID do solicitante) e `exp`. A emissão do token é responsabilidade do provedor de identidade; esta API valida tokens, mas não emite credenciais. O `sub` determina as OS que o usuário pode consultar, atualizar ou excluir.

### 3. Instalar Dependências
```bash
pip install -r requirements.txt
```

### 4. Subir o Banco de Dados (PostgreSQL)
```bash
docker compose up -d
```
Para verificar se o container está rodando:
```bash
docker ps
```

### 5. Executar as Migrations
```bash
alembic upgrade head
```
A migração também corrige bancos que já tinham sido marcados como atualizados, mas não possuíam a tabela `ordens_servico`, sem apagar o volume ou os demais dados.

### 6. Executar a Aplicação
```bash
uvicorn src.main:app --reload
```

---

## 📖 Documentação & Endpoints

### Swagger UI
Acesse a documentação interativa em: `http://127.0.0.1:8000/docs`

---

### Health Check
Verifica a disponibilidade da aplicação.

* **Endpoint:** `GET /health`
* **Response (200 OK):**
  ```json
  {
    "status": "healthy"
  }
  ```

---

### Criar Ordem de Serviço
Cria uma nova ordem de serviço no sistema.

* **Endpoint:** `POST /ordens-servico` (201 Created)
* **Headers:**
  | Header | Tipo | Descrição |
  | :--- | :--- | :--- |
  | `Authorization` | Bearer JWT | Token com `sub` igual ao `solicitante_id` |
  | `Idempotency-Key` | String | Chave única para controle de idempotência |
  | `X-Correlation-Id` | String | Identificador de correlação, ecoado na resposta |
  | `X-Trace-Id` | 32 caracteres hexadecimais | Identificador de trace, ecoado na resposta |

* **Request Body:**
  ```json
  {
    "solicitante_id": "123",
    "descricao": "Troca de equipamento"
  }
  ```

### Consultar, atualizar e excluir ordens
Todas as rotas exigem `Authorization: Bearer <JWT>` e só expõem ordens cujo `solicitante_id` corresponde ao `sub` do token.

| Método | Endpoint | Operação |
| :--- | :--- | :--- |
| `GET` | `/ordens-servico` | Lista as ordens do solicitante autenticado |
| `GET` | `/ordens-servico/{id}` | Consulta uma ordem própria |
| `PUT` | `/ordens-servico/{id}` | Atualiza a descrição (3–500 caracteres) usando a versão esperada |
| `DELETE` | `/ordens-servico/{id}` | Exclui uma ordem própria (204 No Content) |

IDs de ordens inexistentes ou pertencentes a outro solicitante retornam `404`.
O corpo do `PUT` inclui `version` e `descricao`, por exemplo `{"version":1,"descricao":"Descrição atualizada"}`. A resposta incrementa a versão; se ela estiver desatualizada, a API retorna `409 Conflict` sem sobrescrever a alteração concorrente.

* **Response (201 Created):**
  ```json
  {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "solicitante_id": "123",
    "descricao": "Troca de equipamento",
    "status": "CRIADA",
    "version": 1
  }
  ```

Exemplo de resposta incluindo os identificadores de observabilidade:
```http
HTTP/1.1 201 Created
X-Correlation-Id: requisicao-local-01
X-Trace-Id: abcdef1234567890abcdef1234567890
Content-Type: application/json

{"id":"550e8400-e29b-41d4-a716-446655440000","solicitante_id":"123","descricao":"Troca de equipamento","status":"CRIADA","version":1}
```

Exemplo de chamada:
```bash
curl -i -X POST http://127.0.0.1:8000/ordens-servico \
  -H "Authorization: Bearer $TOKEN" \
  -H "Idempotency-Key: exemplo-001" \
  -H "X-Correlation-Id: requisicao-local-01" \
  -H "X-Trace-Id: abcdef1234567890abcdef1234567890" \
  -H "Content-Type: application/json" \
  -d '{"solicitante_id":"123","descricao":"Troca de equipamento"}'
```

---

### ⚠️ Validação de Solicitante
Antes da criação da Ordem de Serviço, o sistema valida a existência do solicitante através de um serviço externo (atualmente implementado como *Fake Client*).

* **Solicitantes válidos para teste:** `123`, `456`, `789`.

### Health checks e métricas

* `GET /health` verifica se o processo da API está respondendo; não verifica o banco.
* `GET /db-check` executa `SELECT 1` e retorna `200` quando o PostgreSQL está acessível.
* `GET /metrics` expõe contadores e histogramas HTTP no formato Prometheus. Essa rota não é incluída nas próprias métricas.

Exemplo de saída de métricas:
```text
os_api_http_requests_total{method="GET",route="/health",status="200"} 12
os_api_http_request_duration_seconds_bucket{method="GET",route="/health",status="200",le="+Inf"} 12
os_api_http_request_duration_seconds_sum{method="GET",route="/health",status="200"} 0.0042
os_api_http_request_duration_seconds_count{method="GET",route="/health",status="200"} 12
```

---

### ❌ Tratamento de Erros (Problem Details)
Os erros da API seguem o padrão da **RFC 7807**.

**Exemplo de erro (404 Not Found):**
```json
{
  "type": "/errors/not-found",
  "title": "Solicitante não encontrado",
  "status": 404,
  "detail": "O solicitante informado não existe"
}
```

---

## 🔁 Idempotência

A API implementa controle de idempotência via header `Idempotency-Key` para evitar a criação duplicada de ordens em cenários de *retry*.
O banco impõe unicidade sobre a chave, inclusive para requisições simultâneas: a mesma chave e payload retorna a resposta já criada; reutilizar a chave com outro solicitante ou payload retorna `409 Conflict`.

### Fluxo de Execução
```mermaid
flowchart TD
    A[Request com Idempotency-Key] --> B{Chave Existe no Banco?}
    B -- Sim --> C[Retorna Resposta Salva]
    B -- Não --> D[Processa e Cria Ordem]
    D --> E[Salva Resposta com a Chave]
    E --> F[Retorna Resposta ao Cliente]
```

---

## 📬 Outbox Pattern

Para garantir a consistência transacional ao notificar outros sistemas, o **Outbox Pattern** é utilizado. A criação da Ordem de Serviço e do registro do evento ocorrem dentro da **mesma transação do banco de dados**.
Execute o worker em um processo separado com `python -m src.workers.outbox_worker`. O publicador de demonstração pode ser substituído pelo transporte do broker utilizado no ambiente.

### Fluxo do Outbox
```mermaid
flowchart TD
    A[Criar Ordem de Serviço] --> B[Criar Evento no Outbox]
    B --> C[Commit da Transação]
    C --> D[Worker Assíncrono]
    D --> E[Publicar Evento no Broker]
    E --> F[Marcar Evento como Publicado]
```

### Estrutura do Evento
```json
{
  "event_type": "ORDEM_SERVICO_CRIADA",
  "payload": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "solicitante_id": "123"
  }
}
```

### Status do Evento no Banco
* `PENDING`: aguardando envio.
* `PROCESSING`: reivindicado por um worker; leases expiradas podem ser retomadas.
* `RETRY_WAIT`: falha transitória com próxima tentativa agendada.
* `PUBLISHED`: confirmado pelo publicador.
* `DEAD_LETTER`: limite de cinco tentativas atingido; evento copiado para `dead_letter_events`.

O backoff exponencial agenda tentativas em 1, 2, 4 e 8 segundos (limitado a 60 segundos). O consumidor registra `event_id` em `processed_events` na mesma transação do handler para ignorar entregas duplicadas. Para efeitos em outro serviço, o handler também deve usar o ID do evento como chave idempotente do destino.

---

## 🔍 Observabilidade & Logs

### Logs estruturados, Correlation ID e Trace ID

Cada requisição HTTP aceita um `X-Correlation-Id` seguro e um `X-Trace-Id` hexadecimal de 32 caracteres; se estiverem ausentes ou inválidos, a API gera novos IDs. Ambos são devolvidos nos headers de resposta e incluídos nos logs JSON junto com método, rota, status e duração.

Quando uma OS é criada, os IDs são gravados no evento Outbox. O worker restaura esse contexto ao processar o evento para manter a rastreabilidade assíncrona. Tokens, corpos de requisição e dados de credenciais não são incluídos nos logs.

Exemplo de log:
```text
{"timestamp":"2026-12-30T23:00:00+00:00","level":"INFO","logger":"os-api","message":"http_request","correlation_id":"requisicao-local-01","trace_id":"abcdef1234567890abcdef1234567890","method":"GET","route":"/health","status_code":200,"duration_ms":1.234}
```

### Comportamento diante de falhas

* Erros esperados de validação, autenticação, autorização e concorrência mantêm seus status HTTP (`422`, `401`, `403` e `409`, por exemplo); solicitante inexistente retorna `404` em Problem Details.
* Exceções não tratadas, como indisponibilidade do banco em `/db-check`, retornam `500 Internal Server Error` sem expor detalhes internos. A API registra o tipo da exceção, rota, status, duração, Correlation ID e Trace ID, e incrementa as métricas de erro.
* Falhas de transporte sinalizadas como `EventPublishError` são registradas e agendadas para retry; após o limite, o evento vai para a DLQ. Exceções inesperadas são estruturadas no log e propagadas, sem marcar o evento como publicado; o lease expirado permite recuperação após 300 segundos. O worker inclui os IDs gravados no evento nos logs.

---

## 🗄️ Banco de Dados

Tabelas principais gerenciadas pelo **Alembic**:
* `ordens_servico`
* `idempotency_keys`
* `outbox_events`
* `dead_letter_events`
* `processed_events`
* `alembic_version`

---

## 🧪 Testes

### Executar a suíte de testes completa
```bash
python -m pytest -vv
```

Para executar os testes de observabilidade e de falhas:
```bash
python -m pytest -vv \
  tests/integration/test_observability.py \
  tests/integration/test_outbox_worker.py
```

### Escopo de Cobertura
* **Testes Unitários:**
  * Service Layer
  * Regras de Idempotência
  * Validação de Solicitante Inválido
  * Health Check
* **Testes de Integração:**
  * CRUD e autorização por proprietário
  * Validação JWT e de entrada
  * Respostas em Padrão RFC 7807 (Problem Details)
  * Validação prática do header `Idempotency-Key`
  * Deduplicação com requisições concorrentes
  * Conflito de atualizações concorrentes via versão otimista
  * Criação de todas as tabelas pelas migrações Alembic em banco vazio
  * Propagação e validação de Correlation ID e Trace ID
  * Logs estruturados e métricas HTTP
  * Falha simulada de banco sem vazamento de detalhes internos
  * Retry, DLQ e contexto de rastreamento no worker

---

## 📐 Decisões Arquiteturais

* **Repository Pattern:** Desacopla as regras de negócio da camada de acesso a dados, facilitando a criação de testes e mocks.
* **Idempotência:** Protege o sistema contra duplicidade de dados causada por instabilidades de rede e retries dos clientes.
* **Outbox Pattern:** Assegura *eventual consistency* e evita o problema de *dual-write* sem depender de transações distribuídas pesadas.
* **Logs JSON e IDs de contexto:** Formato estruturado facilita indexação; IDs validados são ecoados na resposta e persistidos nos eventos para atravessar o limite assíncrono.
* **Métricas HTTP em `/metrics`:** Contadores e histogramas usam templates de rota, evitando cardinalidade por IDs de recursos. São métricas em memória por processo, sem dependência de um SDK externo; cada réplica deve ser coletada pelo Prometheus.
* **Falhas sem vazamento de detalhes:** Respostas 500 são genéricas para o cliente; a causa é registrada nos logs e refletida no status das métricas.

---

## 🗺️ Roadmap de Evolução

- [ ] Autenticação via JWT
- [ ] Mecanismo de Retry com Exponential Backoff no Worker
- [ ] Implementação de Dead Letter Queue (DLQ)
- [ ] Integração com Apache Kafka / RabbitMQ
- [ ] Dashboard de Métricas e Dashboards com Grafana & Prometheus