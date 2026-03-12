# Development Roadmap Tasks (Cisco Duo Connector)

> Tracking file generated from `prd.md`. Check items off as work is completed.

## 0) Project Setup & Repo Hygiene

- [ ] Create/confirm final repository structure matches PRD “Project Structure” section
- [ ] Add/confirm Python version target (3.11+) for local + Docker
- [ ] Create/confirm dependency files
  - [ ] `requirements.txt` (runtime)
  - [ ] `requirements-dev.txt` (test/lint)
- [ ] Add/confirm `.env.example` for all required env vars
- [ ] Add/confirm `.dockerignore`
- [ ] Add/confirm `README.md` with local dev + Docker Compose run instructions
- [ ] Add/confirm `docs/API_Ref.md`
- [ ] Add/confirm `docs/ocsf_mapping.md`

## 1) Configuration & Secrets (Guardrails)

- [ ] Implement settings loader (`src/config.py`)
  - [ ] Load `DUO_INTEGRATION_KEY`, `DUO_SECRET_KEY`, `DUO_API_HOSTNAME`
  - [ ] Load Kafka + scheduler + state settings (`KAFKA_BOOTSTRAP_SERVERS`, `INGESTION_INTERVAL_MINUTES`, `LOOKBACK_HOURS`, `STATE_FILE_PATH`, `LOG_LEVEL`, `API_PORT`, `MAX_AUTH_FAILURES`)
  - [ ] Support local development `.env` loading
- [ ] Enforce secret-handling rules
  - [ ] Never log secrets (skey, full ikey)
  - [ ] Mask ikey to first 4 characters only in logs

## 2) Logging & Observability

- [ ] Implement structured logging configuration (JSON preferred)
  - [ ] Honor `LOG_LEVEL`
  - [ ] Redact sensitive fields in all logs (tokens, secrets, PII where applicable)
- [ ] Define connector health state model (in-memory)
  - [ ] Track `credentials_valid`
  - [ ] Track `kafka_connected` (best-effort)
  - [ ] Track `scheduler_running`
  - [ ] Track `last_ingestion` timestamps per job type

## 3) Duo API Client (Admin API v1/v2 as per PRD)

- [ ] Implement Duo client wrapper (`src/connectors/cisco_duo/client.py`)
  - [ ] Use official `duo_client` library for request signing
  - [ ] Centralize request execution and error mapping
  - [ ] Enforce HTTPS/TLS verification (never disable)
  - [ ] Add timeouts and bounded retries for transient failures
- [ ] Implement consistent handling for:
  - [ ] `401 Unauthorized` tracking (consecutive counter; reset on success)
  - [ ] `429 Too Many Requests` exponential backoff retry
  - [ ] `5xx` exponential backoff retry (bounded)
  - [ ] Network failures (timeouts/DNS/TLS)

## 4) Credential Validation & Runtime Credential Failure Policy

- [ ] Implement startup credential validator (`src/core/credential_validator.py`)
  - [ ] Call `GET /admin/v1/info/summary`
  - [ ] Fail-fast (exit non-zero) on `401` or network error
- [ ] Implement runtime policy for credential revocation
  - [ ] If 3 consecutive `401` (or `MAX_AUTH_FAILURES`) from any Duo API call
    - [ ] Initiate graceful shutdown (stop scheduler, drain, flush Kafka, exit non-zero)

## 5) State Persistence (High-Water Marks)

- [ ] Implement state manager (`src/core/state_manager.py`)
  - [ ] Read/write JSON state at `STATE_FILE_PATH` (default `/data/state.json`)
  - [ ] Maintain separate high-water marks per job type
    - [ ] `authentication_logs`
    - [ ] `activity_logs`
    - [ ] `administrator_logs`
  - [ ] On first run, compute `mintime` using `LOOKBACK_HOURS` (default 24h)
  - [ ] On subsequent runs, set `mintime = last_processed_ts + 1ms`
  - [ ] If state file corrupted/unreadable, fall back to default lookback and log warning

## 6) OCSF Models (1.7.0) & Shared Transformer Utilities

- [ ] Implement OCSF base utilities (`src/transformers/ocsf_base.py`)
  - [ ] Populate required static metadata
    - [ ] `metadata.product.vendor_name = "Cisco"`
    - [ ] `metadata.product.name = "Duo Security"`
    - [ ] `metadata.version = "1.7.0"`
  - [ ] Compute `type_uid = class_uid * 100 + activity_id`
  - [ ] Timestamp normalization helpers to epoch ms
- [ ] Implement Pydantic models
  - [ ] `src/models/ocsf_authentication.py` (Authentication [3002])
  - [ ] `src/models/ocsf_account_change.py` (Account Change [3001])

## 7) Transformers: Duo → OCSF

### 7.1 Authentication Logs → OCSF Authentication [3002]

- [ ] Implement transformer (`src/transformers/ocsf_authentication.py`)
  - [ ] Map timestamp to epoch ms
  - [ ] Implement `status_id` mapping
    - [ ] `success → 1`
    - [ ] `denied/failure/fraud → 2`
    - [ ] `error → 99`
  - [ ] Implement `severity_id` mapping
    - [ ] `success → 1`
    - [ ] `denied → 2`
    - [ ] `fraud → 4`
    - [ ] `error → 3`
  - [ ] Implement `disposition_id` mapping
    - [ ] `success → 1`
    - [ ] `denied/fraud → 2`
    - [ ] `error → 0`
  - [ ] Implement `activity_id` mapping
    - [ ] `authentication → 1`
    - [ ] `enrollment → 99`
  - [ ] Preserve unmapped Duo fields into `unmapped` (when enabled/required)
  - [ ] Transformation failure policy: log context, skip event

### 7.2 Activity Logs (v2) → OCSF Account Change [3001]

- [ ] Implement transformer (`src/transformers/ocsf_account_change.py`) for v2 activity logs
  - [ ] Map `action.name` → `activity_id` per PRD
    - [ ] `user_create → 1`
    - [ ] `user_update → 3`
    - [ ] `user_delete → 4`
    - [ ] status change disabled → 5
    - [ ] status change active → 6
    - [ ] others → 99
  - [ ] Map timestamp to epoch ms
  - [ ] Preserve unmapped fields into `unmapped` (when enabled/required)
  - [ ] Transformation failure policy: log context, skip event

### 7.3 Administrator Logs (v1) → OCSF Account Change [3001]

- [ ] Extend transformer support for v1 admin logs
  - [ ] Multiply v1 timestamps (seconds) by 1000
  - [ ] Build unique identifier per PRD (composite `timestamp+action+object`)

### 7.4 Deduplication (Should)

- [ ] Implement best-effort deduplication between v2 activity logs and v1 admin logs
  - [ ] Keying strategy
    - [ ] v2: `activity_id`
    - [ ] v1: composite `{timestamp}_{action}_{object}`
  - [ ] Apply deduplication before Kafka publish

## 8) Kafka Producer & Publishing Semantics

- [ ] Implement Kafka producer wrapper (`src/kafka/producer.py`)
  - [ ] JSON serialization for message value
  - [ ] Topics
    - [ ] `ocsf.cisco_duo.authentication`
    - [ ] `ocsf.cisco_duo.account_change`
  - [ ] At-least-once settings
    - [ ] `acks=all`
  - [ ] Retry on publish failure
    - [ ] Exponential backoff base 1s, max 60s, max retries 5
    - [ ] After retries exhausted: log full event payload and continue
  - [ ] Message keys (Should)
    - [ ] Auth logs: `txid`
    - [ ] Activity logs: `activity_id`
  - [ ] Flush on shutdown

## 9) Ingestion Jobs (Scheduler-Driven)

### 9.1 Scheduler Core

- [ ] Implement APScheduler setup (`src/core/scheduler.py`)
  - [ ] Start all ingestion jobs on container startup
  - [ ] Use `INGESTION_INTERVAL_MINUTES` (default 10)
  - [ ] Mutex/lock per job type
    - [ ] If previous run still executing: skip next run and log warning

### 9.2 Shared Ingestion Window Logic

- [ ] Implement time window computation helper
  - [ ] `maxtime = now_ms - 120000` (2-minute delay)
  - [ ] `mintime` from state (or lookback on first run)
  - [ ] Paging parameters `limit=1000`

### 9.3 Auth Logs Ingestor (v2)

- [ ] Implement (`src/connectors/cisco_duo/ingestors/auth_logs.py`)
  - [ ] Page through results until no `next_offset`
  - [ ] Transform each event (Authentication [3002])
  - [ ] Publish to Kafka topic
  - [ ] Persist high-water mark after successful batch

### 9.4 Activity Logs Ingestor (v2)

- [ ] Implement (`src/connectors/cisco_duo/ingestors/activity_logs.py`)
  - [ ] Page through results until no `next_offset`
  - [ ] Transform each event (Account Change [3001])
  - [ ] Publish to Kafka topic
  - [ ] Persist high-water mark after successful batch

### 9.5 Administrator Logs Ingestor (v1)

- [ ] Implement (`src/connectors/cisco_duo/ingestors/admin_logs.py`)
  - [ ] Page forward using `mintime` strategy until all events retrieved
  - [ ] Transform each event (Account Change [3001])
  - [ ] Publish to Kafka topic
  - [ ] Persist high-water mark after successful batch

## 10) REST API (Actions + Health)

- [ ] Implement FastAPI app (`src/api/server.py`)
  - [ ] Bind to configured `API_PORT` (default 8080)
  - [ ] Provide `/health` endpoint
- [ ] Implement routes (`src/api/routes.py`)
  - [ ] `POST /action/{actionName}`
  - [ ] Supported actions
    - [ ] `enable_user`
    - [ ] `disable_user`
  - [ ] Unsupported action → HTTP 400

## 11) Action Implementations (Enable/Disable Duo Users)

- [ ] Define request/response models (`src/models/requests.py`)
  - [ ] Accept `user_id` (required) and `username` (optional “Should”)
  - [ ] Enforce consistent response envelope
    - [ ] `{"status": "success|error", "message": "...", "data": ...}`
- [ ] Implement username resolution (Should)
  - [ ] `GET /admin/v1/users?username={username}` → resolve `user_id`
- [ ] Implement directory-sync constraint
  - [ ] If directory-synced user: return HTTP 409 with exact PRD message
- [ ] Implement disable user action (`src/connectors/cisco_duo/actions/disable_user.py`)
  - [ ] Call `POST /admin/v1/users/[user_id]` with `status=disabled`
  - [ ] Handle 404 user not found → return HTTP 404
- [ ] Implement enable user action (`src/connectors/cisco_duo/actions/enable_user.py`)
  - [ ] Call `POST /admin/v1/users/[user_id]` with `status=active`
  - [ ] Handle 404 user not found → return HTTP 404
- [ ] (From analysis success criteria) Publish action outcome as OCSF Account Change [3001] to Kafka (if included in scope)

## 12) Graceful Shutdown & Signal Handling

- [ ] Implement shutdown handler (`src/core/shutdown_handler.py`)
  - [ ] Catch SIGTERM/SIGINT
  - [ ] Stop scheduler
  - [ ] Wait for in-flight jobs to complete (bounded)
  - [ ] Flush Kafka producer
  - [ ] Exit cleanly
- [ ] Wire startup/shutdown sequence (`src/main.py`)
  - [ ] Load config
  - [ ] Validate credentials (fail-fast)
  - [ ] Initialize Kafka producer
  - [ ] Start scheduler
  - [ ] Start API server

## 13) Dockerization & Local Runtime

- [ ] Create/confirm `Dockerfile`
  - [ ] Run as non-root user
  - [ ] Minimal base image
  - [ ] No hardcoded credentials
- [ ] Create/confirm `docker-compose.yml`
  - [ ] App container
  - [ ] Local Kafka + Zookeeper
  - [ ] Mounted volume for `/data` persistence
  - [ ] Environment variable wiring

## 14) Testing

### 14.1 Unit Tests

- [ ] Transformers
  - [ ] Auth transformer mapping tests (status/severity/disposition/activity_id)
  - [ ] Account change transformer mapping tests (activity_id mapping + timestamps)
- [ ] Duo client
  - [ ] Pagination behavior tests (v2 next_offset)
  - [ ] v1 admin logs paging tests
  - [ ] Error handling tests (401/429/5xx)
- [ ] State manager
  - [ ] Read/write state
  - [ ] Corruption fallback behavior
- [ ] Kafka producer
  - [ ] Retry/backoff behavior
  - [ ] Serialization failure handling
- [ ] Scheduler
  - [ ] Mutex skip behavior
- [ ] Credential validator
  - [ ] Pass/fail-fast behaviors

### 14.2 Integration Tests

- [ ] Ingestion pipeline (mock Duo API + mock Kafka)
  - [ ] Paginated auth logs → OCSF → Kafka
  - [ ] Empty results → no publish
  - [ ] Pagination exhaustion across multiple pages
- [ ] Action endpoints (FastAPI test client + mocked Duo)
  - [ ] Disable user success
  - [ ] Enable user success
  - [ ] Unsupported action → 400
  - [ ] Missing body field → 400
  - [ ] User not found → 404
  - [ ] Directory-synced user → 409
- [ ] Credential lifecycle
  - [ ] Startup invalid creds → exit code 1
  - [ ] Runtime 3 consecutive 401 → graceful shutdown

### 14.3 End-to-End Tests (Docker)

- [ ] Full lifecycle
  - [ ] Start container
  - [ ] Verify first ingestion publishes to Kafka
  - [ ] Call disable_user and verify response
  - [ ] Stop and restart; verify state restored
- [ ] Fail-fast startup with invalid credentials
- [ ] Graceful shutdown on SIGTERM
- [ ] Concurrent job skip (slow mock responses)

### 14.4 Coverage Targets

- [ ] Overall line coverage ≥ 80%
- [ ] Transformers ≥ 90%
- [ ] Action handler ≥ 90%
- [ ] Duo client ≥ 85%

## 15) CI/CD (Optional but recommended)

- [ ] Add `.github/workflows` pipeline
  - [ ] Run unit + integration tests
  - [ ] Enforce formatting/linting (if included)
  - [ ] Coverage reporting gate (≥80%)

## 16) Security Review Checklist (Guardrails)

- [ ] Verify no logs contain credentials/tokens (including exception traces)
- [ ] Verify TLS verification is never disabled (`verify=False` prohibited)
- [ ] Verify timeouts are set for all outbound HTTP calls
- [ ] Verify input validation for all REST inputs (Pydantic)
- [ ] Verify container runs as non-root and minimal permissions

