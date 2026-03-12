# Product Requirements Document (PRD)
## Team: 8 | Connector: Cisco Duo

---

### 1. Product Overview

#### Purpose and Scope

This document defines the technical design and product requirements for the Cisco Duo standalone connector. The connector is a Dockerized Python application that:

1. **Ingests** authentication logs, activity/audit logs, and administrator logs from the Cisco Duo Admin API v2 on a 10-minute schedule.
2. **Transforms** all ingested events into OCSF 1.7 format (Authentication [3002] and Account Change [3001]).
3. **Publishes** transformed events to a local Kafka instance with at-least-once delivery guarantee.
4. **Exposes** action endpoints to enable/disable Duo users on demand via a REST API.

The connector handles exactly **one set of Duo credentials per container instance**.

#### Target Users

- **Security Operations (SOC) teams** consuming normalized OCSF events from Kafka for SIEM/analytics.
- **IT administrators** triggering user enable/disable actions through the connector's REST API.
- **Platform engineers** deploying and managing the connector container.

#### Key Features

| Feature | Description |
|---------|-------------|
| **Credential Validation** | Fail-fast startup; graceful shutdown on runtime credential expiry |
| **Scheduled Ingestion** | 10-minute polling with concurrency control (mutex) |
| **OCSF Transformation** | Strict OCSF 1.7 mapping for Authentication [3002] and Account Change [3001] |
| **Kafka Publishing** | JSON serialization, at-least-once delivery, exponential backoff retries |
| **Action API** | `/action/{actionName}` for `enable_user` and `disable_user` |
| **State Persistence** | High-water mark checkpointing survives container restarts |
| **Signal Handling** | Graceful shutdown on SIGTERM/SIGINT |

---

### 2. Functional Requirements

#### FR-1: Credential Management

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-1.1 | Container accepts Duo credentials (`DUO_INTEGRATION_KEY`, `DUO_SECRET_KEY`, `DUO_API_HOSTNAME`) via environment variables or a mounted config file. | Must |
| FR-1.2 | On startup, validate credentials by calling `GET /admin/v1/info/summary`. | Must |
| FR-1.3 | If validation returns `401 Unauthorized` or a network error, the container must **exit immediately** with a non-zero exit code and a clear error log message. | Must |
| FR-1.4 | During runtime, if **3 consecutive** API calls return `401 Unauthorized`, initiate graceful shutdown (drain in-flight work, flush Kafka producer, exit). | Must |
| FR-1.5 | Credentials must never be logged in plaintext. Log only the first 4 characters of `integration_key` for debugging. | Must |
| FR-1.6 | Support loading credentials from a `.env` file for local development. | Should |

#### FR-2: Scheduled Ingestion

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-2.1 | All ingestion jobs start automatically at container startup. | Must |
| FR-2.2 | Ingestion jobs execute every **10 minutes**. | Must |
| FR-2.3 | A mutex/lock mechanism prevents overlapping job executions. If the previous job is still running when the next interval fires, the next execution is **skipped** and a warning is logged. | Must |
| FR-2.4 | Three independent ingestion jobs run on the same 10-minute schedule: (a) Authentication Logs, (b) Activity Logs, (c) Administrator Logs. | Must |
| FR-2.5 | On first run (no persisted state), use a configurable lookback window (default: **24 hours**) as `mintime`. | Must |
| FR-2.6 | On subsequent runs, set `mintime` to the last successfully processed event timestamp + 1 ms. | Must |
| FR-2.7 | Always set `maxtime` to `current_time - 120,000 ms` (2-minute delay) for v2 log endpoints. | Must |
| FR-2.8 | Page through all results until no `next_offset` remains (v2) or all events retrieved (v1). Use `limit=1000` for maximum throughput. | Must |
| FR-2.9 | Persist high-water mark (last processed timestamp per job type) to `/data/state.json` on a mounted volume after each successful batch. | Must |
| FR-2.10 | If state file is corrupted or unreadable, fall back to the default lookback window and log a warning. | Should |

#### FR-3: Data Transformation

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-3.1 | All events must be transformed to **OCSF 1.7** schema before publishing to Kafka. | Must |
| FR-3.2 | Authentication logs (from `GET /admin/v2/logs/authentication`) map to **Authentication [3002]**. | Must |
| FR-3.3 | Activity logs (from `GET /admin/v2/logs/activity`) map to **Account Change [3001]**. | Must |
| FR-3.4 | Administrator logs (from `GET /admin/v1/logs/administrator`) map to **Account Change [3001]**. | Must |
| FR-3.5 | Every OCSF event must include static metadata fields: `metadata.product.vendor_name = "Cisco"`, `metadata.product.name = "Duo Security"`, `metadata.version = "1.7.0"`. | Must |
| FR-3.6 | `type_uid` must be computed as `class_uid * 100 + activity_id`. | Must |
| FR-3.7 | Timestamps must be normalized to **epoch milliseconds**. v1 admin log timestamps (seconds) must be multiplied by 1000. | Must |
| FR-3.8 | `status_id` mapping for auth logs: `success` → 1, `denied`/`failure` → 2, `fraud` → 2, `error` → 99. | Must |
| FR-3.9 | `severity_id` mapping for auth logs: `success` → 1 (Informational), `denied` → 2 (Low), `fraud` → 4 (High), `error` → 3 (Medium). | Must |
| FR-3.10 | `disposition_id` mapping for auth logs: `success` → 1 (Allowed), `denied` → 2 (Blocked), `fraud` → 2 (Blocked), `error` → 0 (Unknown). | Must |
| FR-3.11 | `activity_id` mapping for auth logs: `authentication` → 1 (Logon), `enrollment` → 99 (Other). | Must |
| FR-3.12 | `activity_id` mapping for account change logs: `user_create` → 1, `user_update` → 3, `user_delete` → 4, status change to disabled → 5, status change to active → 6, others → 99. | Must |
| FR-3.13 | Deduplication: Activity logs and admin logs may overlap. Deduplicate using event unique identifiers (`activity_id` for v2, composite `timestamp+action+object` for v1) before Kafka publish. | Should |
| FR-3.14 | Unmapped Duo fields should be preserved in an `unmapped` dictionary within the OCSF event. | Should |
| FR-3.15 | Events that fail transformation must be logged with full context and skipped (not block the batch). | Must |

#### FR-4: Kafka Publishing

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-4.1 | Publish OCSF events as **JSON-serialized** messages to Kafka. | Must |
| FR-4.2 | Topic naming convention: `ocsf.cisco_duo.{event_type}` where `event_type` is `authentication` or `account_change`. | Must |
| FR-4.3 | Delivery guarantee: **At-least-once**. Enable `acks=all` on the Kafka producer. | Must |
| FR-4.4 | On publish failure, retry with **exponential backoff** (base: 1s, max: 60s, max retries: 5). | Must |
| FR-4.5 | After exhausting retries, log the failed event with full payload and continue processing the remaining batch. | Must |
| FR-4.6 | Use Duo event `txid` (auth logs) or `activity_id` (activity logs) as the Kafka message key for ordering within partitions. | Should |
| FR-4.7 | Flush the Kafka producer buffer before graceful shutdown. | Must |
| FR-4.8 | Kafka broker address configurable via `KAFKA_BOOTSTRAP_SERVERS` environment variable (default: `localhost:9092`). | Must |

#### FR-5: Action Endpoints

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-5.1 | Expose a single REST API pattern: `POST /action/{actionName}`. | Must |
| FR-5.2 | Supported actions: `enable_user`, `disable_user`. | Must |
| FR-5.3 | Request body (JSON): | Must |

**`disable_user` Request:**
```json
{
  "user_id": "DUXXXXXXXXXXXXXXXXXX"
}
```

**`disable_user` Response (Success):**
```json
{
  "status": "success",
  "message": "User disabled successfully",
  "data": {
    "user_id": "DUXXXXXXXXXXXXXXXXXX",
    "username": "jsmith",
    "status": "disabled"
  }
}
```

**`enable_user` Request:**
```json
{
  "user_id": "DUXXXXXXXXXXXXXXXXXX"
}
```

**`enable_user` Response (Success):**
```json
{
  "status": "success",
  "message": "User enabled successfully",
  "data": {
    "user_id": "DUXXXXXXXXXXXXXXXXXX",
    "username": "jsmith",
    "status": "active"
  }
}
```

| ID | Requirement | Priority |
|----|-------------|----------|
| FR-5.4 | Optionally accept `username` instead of `user_id`. If `username` is provided, resolve to `user_id` via `GET /admin/v1/users?username={username}`. | Should |
| FR-5.5 | If the user is managed by directory sync, return HTTP 409 Conflict with message: `"User is managed by directory sync and cannot be modified via API"`. | Must |
| FR-5.6 | If `user_id` is not found, return HTTP 404 Not Found. | Must |
| FR-5.7 | If an unsupported `actionName` is provided, return HTTP 400 Bad Request. | Must |
| FR-5.8 | All action responses use a consistent JSON envelope: `{"status": "success|error", "message": "...", "data": {...}}`. | Must |

---

### 3. Non-Functional Requirements

#### Performance

| Metric | Target |
|--------|--------|
| **Ingestion Latency** | Events available in Kafka within 15 minutes of occurrence (10-min poll interval + 2-min API delay + processing) |
| **Throughput** | Process up to 10,000 events per polling cycle without timeout |
| **API Response Time** | Action endpoints respond within 5 seconds (excluding Duo API latency) |
| **Startup Time** | Container ready (credentials validated, scheduler started, API serving) within 30 seconds |

#### Reliability

| Metric | Target |
|--------|--------|
| **Uptime** | 99.5% (accounts for scheduled restarts and Duo API outages) |
| **Data Loss** | Zero data loss under normal operation (at-least-once guarantee) |
| **Error Rate** | < 0.1% transformation failures on well-formed Duo API responses |
| **Recovery** | Automatic recovery from transient failures via exponential backoff; manual restart required for credential invalidation |

#### Security

| Requirement | Details |
|-------------|---------|
| **Credential Storage** | Environment variables or mounted config file; never stored in code or images |
| **Secret Logging** | Credentials never logged in plaintext; mask all but first 4 characters |
| **Network** | All Duo API communication over HTTPS/TLS 1.2+ |
| **Container** | Run as non-root user; minimal base image; no unnecessary packages |
| **API Access** | Action endpoints are internal-only; no authentication required (network isolation assumed) |

**Assumption:** The action API is accessed within a trusted network boundary (e.g., Kubernetes cluster). If external access is needed, authentication middleware (e.g., API key) should be added separately.

#### Scalability

| Constraint | Details |
|------------|---------|
| **One credential set per container** | Horizontal scaling by deploying multiple containers with different credentials |
| **No inter-container coordination** | Each container is fully independent |
| **Concurrent job limit** | 1 per job type (mutex ensures no overlap) |

---

### 4. System Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Docker Container                             │
│                                                                     │
│  ┌──────────────┐     ┌──────────────────────────────────────────┐  │
│  │  Startup      │     │           Main Application               │  │
│  │  Sequence     │     │                                          │  │
│  │              │     │  ┌────────────┐    ┌──────────────────┐  │  │
│  │ 1. Load Env  │     │  │ Scheduler  │    │  REST API Server │  │  │
│  │ 2. Validate  │────▶│  │ (APSchedul)│    │  (FastAPI+Uvicorn│  │  │
│  │    Creds     │     │  │            │    │                  │  │  │
│  │ 3. Init Kafka│     │  │ ┌────────┐ │    │  POST /action/   │  │  │
│  │ 4. Start     │     │  │ │Job:Auth│ │    │   {actionName}   │  │  │
│  │    Scheduler │     │  │ │Logs    │ │    │                  │  │  │
│  │ 5. Start API │     │  │ ├────────┤ │    │  ┌────────────┐  │  │  │
│  └──────────────┘     │  │ │Job:Act │ │    │  │  Action     │  │  │  │
│                       │  │ │Logs    │ │    │  │  Handler    │  │  │  │
│                       │  │ ├────────┤ │    │  └──────┬─────┘  │  │  │
│                       │  │ │Job:Admn│ │    │         │        │  │  │
│                       │  │ │Logs    │ │    └─────────┼────────┘  │  │
│                       │  │ └───┬────┘ │              │           │  │
│                       │  └─────┼──────┘              │           │  │
│                       │        │                     │           │  │
│                       │        ▼                     ▼           │  │
│                       │  ┌──────────────────────────────────┐    │  │
│                       │  │         Duo API Client            │    │  │
│                       │  │   (duo_client_python + HMAC-SHA1) │    │  │
│                       │  └──────────────┬───────────────────┘    │  │
│                       │                 │                        │  │
│                       │        ┌────────┴────────┐               │  │
│                       │        ▼                 ▼               │  │
│                       │  ┌───────────┐   ┌──────────────┐       │  │
│                       │  │   OCSF    │   │   Response   │       │  │
│                       │  │Transformer│   │   Formatter  │       │  │
│                       │  │  (1.7)    │   │  (Actions)   │       │  │
│                       │  └─────┬─────┘   └──────────────┘       │  │
│                       │        │                                 │  │
│                       │        ▼                                 │  │
│                       │  ┌──────────────┐  ┌────────────────┐   │  │
│                       │  │Kafka Producer│  │ State Manager  │   │  │
│                       │  │(at-least-once│  │(/data/state.json│   │  │
│                       │  └──────┬───────┘  └────────────────┘   │  │
│                       │         │                                │  │
│                       └─────────┼────────────────────────────────┘  │
│                                 │                                   │
└─────────────────────────────────┼───────────────────────────────────┘
                                  │
                                  ▼
                          ┌──────────────┐       ┌──────────────────┐
                          │   Kafka      │       │  Cisco Duo       │
                          │   Broker     │       │  Admin API       │
                          │ (localhost:  │       │  (HTTPS/443)     │
                          │  9092)       │       │                  │
                          └──────────────┘       └──────────────────┘
```

#### Component Descriptions

| Component | Responsibility |
|-----------|---------------|
| **Credential Validator** | Loads credentials from environment/config; calls `GET /admin/v1/info/summary` to validate; exits on failure. |
| **Scheduler** | APScheduler-based; triggers 3 ingestion jobs every 10 minutes; enforces mutex per job type. |
| **Duo API Client** | Wraps `duo_client_python`; handles HMAC-SHA1 signing, pagination, rate-limit retries, and error detection. |
| **OCSF Transformer** | Converts raw Duo API responses into OCSF 1.7 JSON. Separate transformation logic for Authentication [3002] and Account Change [3001]. |
| **Kafka Producer** | Publishes OCSF JSON to Kafka topics with at-least-once delivery and exponential backoff retries. |
| **REST API Server** | FastAPI + Uvicorn; serves `POST /action/{actionName}`; delegates to Action Handler. |
| **Action Handler** | Validates action requests; calls Duo API Client for user modification; formats responses. |
| **State Manager** | Reads/writes high-water marks to `/data/state.json`; handles corruption recovery. |
| **Signal Handler** | Catches SIGTERM/SIGINT; triggers graceful shutdown sequence (stop scheduler → drain jobs → flush Kafka → exit). |

---

### 5. Data Flow

#### Ingestion Flow

```
┌───────────┐     ┌──────────┐     ┌────────────┐     ┌────────────┐     ┌─────────────┐     ┌───────────┐
│ Scheduler │────▶│  Mutex   │────▶│ Duo API    │────▶│   OCSF     │────▶│   Kafka     │────▶│  State    │
│ (10 min)  │     │  Check   │     │ Client     │     │ Transformer│     │  Producer   │     │ Manager   │
│           │     │          │     │            │     │            │     │             │     │ (persist  │
│           │     │ skip if  │     │ paginate   │     │ [3002] or  │     │ topic:      │     │  hwm)     │
│           │     │ locked   │     │ all pages  │     │ [3001]     │     │ ocsf.cisco_ │     │           │
│           │     │          │     │            │     │            │     │ duo.*       │     │           │
└───────────┘     └──────────┘     └────────────┘     └────────────┘     └─────────────┘     └───────────┘
```

**Detailed Ingestion Steps:**

1. **Scheduler fires** — APScheduler triggers the ingestion job (one of: auth_logs, activity_logs, admin_logs).
2. **Mutex check** — Acquire a threading lock for the specific job type. If the lock is held (previous run still active), skip this execution and log a warning.
3. **Read state** — State Manager reads the high-water mark for this job type from `/data/state.json`.
4. **Compute time window** — Set `mintime` from state (or default lookback). Set `maxtime` to `now() - 120,000 ms`.
5. **Fetch from Duo API** — Duo API Client calls the appropriate endpoint with `mintime`, `maxtime`, `limit=1000`, `sort=ts:asc`. Pages through all results using `next_offset`.
6. **Transform** — Each raw event is passed through the OCSF Transformer to produce an OCSF 1.7 JSON object.
7. **Publish to Kafka** — Each transformed event is published to the appropriate Kafka topic. On failure, retry with exponential backoff.
8. **Update state** — After successful processing, update the high-water mark in `/data/state.json`.
9. **Release mutex** — Release the threading lock.

#### Action Flow

```
┌───────────┐     ┌──────────┐     ┌────────────┐     ┌────────────┐     ┌───────────┐
│  HTTP     │────▶│  Action  │────▶│ Duo API    │────▶│  Response  │────▶│  HTTP     │
│  Request  │     │  Handler │     │ Client     │     │  Formatter │     │  Response │
│  POST     │     │          │     │            │     │            │     │           │
│  /action/ │     │ validate │     │ POST user  │     │ format     │     │ 200/4xx/  │
│  {name}   │     │ input    │     │ status     │     │ result     │     │ 5xx       │
└───────────┘     └──────────┘     └────────────┘     └────────────┘     └───────────┘
```

**Detailed Action Steps:**

1. **Receive request** — FastAPI receives `POST /action/{actionName}` with JSON body.
2. **Validate** — Action Handler checks: (a) `actionName` is supported, (b) request body contains `user_id` or `username`, (c) input format is valid.
3. **Resolve user** — If `username` provided instead of `user_id`, call `GET /admin/v1/users?username={username}` to resolve.
4. **Execute** — Call `POST /admin/v1/users/[user_id]` with `status=disabled` or `status=active`.
5. **Handle errors** — Catch Duo API errors (404 user not found, 409 directory-synced user, 401 credential issue).
6. **Format response** — Return consistent JSON envelope with status, message, and data.

#### Graceful Shutdown Flow

```
┌──────────┐     ┌───────────┐     ┌────────────┐     ┌───────────┐     ┌──────────┐
│ SIGTERM/ │────▶│   Stop    │────▶│  Wait for  │────▶│   Flush   │────▶│   Exit   │
│ SIGINT   │     │ Scheduler │     │  In-Flight │     │   Kafka   │     │  Code 0  │
│          │     │           │     │  Jobs      │     │  Producer │     │          │
└──────────┘     └───────────┘     └────────────┘     └───────────┘     └──────────┘
```

---

### 6. Interface Specifications

#### REST API Endpoints

##### `POST /action/disable_user`

**Request:**
```json
{
  "user_id": "DUXXXXXXXXXXXXXXXXXX"
}
```
*Alternative (optional):*
```json
{
  "username": "jsmith"
}
```

**Response (200 OK):**
```json
{
  "status": "success",
  "message": "User disabled successfully",
  "data": {
    "user_id": "DUXXXXXXXXXXXXXXXXXX",
    "username": "jsmith",
    "status": "disabled"
  }
}
```

**Response (404 Not Found):**
```json
{
  "status": "error",
  "message": "User not found",
  "data": null
}
```

**Response (409 Conflict):**
```json
{
  "status": "error",
  "message": "User is managed by directory sync and cannot be modified via API",
  "data": null
}
```

**Response (400 Bad Request):**
```json
{
  "status": "error",
  "message": "Missing required field: user_id or username",
  "data": null
}
```

##### `POST /action/enable_user`

Same request/response structure as `disable_user`, with `status: "active"` in the success response.

##### `POST /action/{unsupported_action}`

**Response (400 Bad Request):**
```json
{
  "status": "error",
  "message": "Unsupported action: {unsupported_action}. Supported actions: enable_user, disable_user",
  "data": null
}
```

##### `GET /health`

**Response (200 OK):**
```json
{
  "status": "healthy",
  "credentials_valid": true,
  "kafka_connected": true,
  "scheduler_running": true,
  "last_ingestion": {
    "authentication_logs": "2026-02-24T02:30:00Z",
    "activity_logs": "2026-02-24T02:30:00Z",
    "administrator_logs": "2026-02-24T02:30:00Z"
  }
}
```

#### Kafka Topics

##### Topic: `ocsf.cisco_duo.authentication`

**Source:** `GET /admin/v2/logs/authentication`

**Message Key:** `txid` (string)

**Message Value (OCSF Authentication [3002] example):**
```json
{
  "class_uid": 3002,
  "class_name": "Authentication",
  "category_uid": 3,
  "category_name": "Identity & Access Management",
  "activity_id": 1,
  "activity_name": "Logon",
  "type_uid": 300201,
  "type_name": "Authentication: Logon",
  "time": 1581620180351,
  "status_id": 1,
  "status": "success",
  "status_detail": "user_approved",
  "severity_id": 1,
  "severity": "Informational",
  "disposition_id": 1,
  "disposition": "Allowed",
  "metadata": {
    "uid": "340a23e3-23f3-23c1-87dc-1491a23dfdbb",
    "product": {
      "vendor_name": "Cisco",
      "name": "Duo Security"
    },
    "version": "1.7.0"
  },
  "user": {
    "uid": "DU3KC77WJ06Y5HIV7XKQ",
    "name": "narroway@example.com",
    "groups": [
      {"name": "Duo Users"},
      {"name": "CorpHQ Users"}
    ]
  },
  "auth_factors": [
    {"factor_type": "duo_push"}
  ],
  "src_endpoint": {
    "ip": "169.232.89.219",
    "os": {
      "name": "Mac OS X",
      "version": "10.14.1"
    },
    "agent_list": [
      {"name": "Chrome", "version": "67.0.3396.99"}
    ],
    "location": {
      "city": "Ann Arbor",
      "country": "United States",
      "region": "Michigan"
    }
  },
  "dst_endpoint": {
    "uid": "DIY231J8BR23QK4UKBY8",
    "svc_name": "Acme Corp IdP"
  },
  "device": {
    "name": "My iPhone X (734-555-2342)",
    "ip": "192.168.225.254",
    "location": {
      "city": "Ann Arbor",
      "country": "United States",
      "region": "Michigan"
    }
  },
  "unmapped": {
    "email": "narroway@example.com",
    "event_type": "authentication",
    "trusted_endpoint_status": "not trusted"
  }
}
```

##### Topic: `ocsf.cisco_duo.account_change`

**Source:** `GET /admin/v2/logs/activity` and `GET /admin/v1/logs/administrator`

**Message Key:** `activity_id` (string) for v2 activity logs; composite `{timestamp}_{action}_{object}` for v1 admin logs

**Message Value (OCSF Account Change [3001] example):**
```json
{
  "class_uid": 3001,
  "class_name": "Account Change",
  "category_uid": 3,
  "category_name": "Identity & Access Management",
  "activity_id": 3,
  "activity_name": "Change",
  "type_uid": 300103,
  "type_name": "Account Change: Change",
  "time": 1679410282591,
  "status_id": 2,
  "status": "FAILURE",
  "severity_id": 1,
  "severity": "Informational",
  "metadata": {
    "uid": "720b8360-078b-47c4-adc7-7968df1caef0",
    "product": {
      "vendor_name": "Cisco",
      "name": "Duo Security"
    },
    "version": "1.7.0"
  },
  "actor": {
    "user": {
      "uid": "DU64TKJPJ0SHFWKO2LNBC",
      "name": "sogilby",
      "type": "user"
    }
  },
  "user": {
    "uid": "WAUKH0IMTGP00L90LT4KM",
    "name": "WAUKH0IMTG3EDD4DT4KM"
  },
  "src_endpoint": {
    "ip": "172.34.40.116",
    "location": {
      "city": "Ann Arbor",
      "country": "United States",
      "region": "Michigan"
    }
  },
  "unmapped": {
    "target_type": "webauthn_credential",
    "application": {
      "key": "DILSVDEYH66TBHKIXGR9",
      "name": "Acme Corp",
      "type": "websdk"
    }
  }
}
```

#### Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DUO_INTEGRATION_KEY` | Yes | — | Duo Admin API integration key (ikey) |
| `DUO_SECRET_KEY` | Yes | — | Duo Admin API secret key (skey) |
| `DUO_API_HOSTNAME` | Yes | — | Duo API hostname (e.g., `api-XXXXXXXX.duosecurity.com`) |
| `KAFKA_BOOTSTRAP_SERVERS` | No | `localhost:9092` | Kafka broker address |
| `INGESTION_INTERVAL_MINUTES` | No | `10` | Polling interval in minutes |
| `LOOKBACK_HOURS` | No | `24` | Initial lookback window in hours (first run) |
| `STATE_FILE_PATH` | No | `/data/state.json` | Path for state persistence file |
| `LOG_LEVEL` | No | `INFO` | Logging level (DEBUG, INFO, WARNING, ERROR) |
| `API_PORT` | No | `8080` | Port for the REST API server |
| `MAX_AUTH_FAILURES` | No | `3` | Consecutive 401s before graceful shutdown |

---

### 7. Error Handling Strategy

#### API Errors

| Error | Detection | Response |
|-------|-----------|----------|
| `401 Unauthorized` | HTTP status code from Duo API | Increment consecutive auth failure counter. After `MAX_AUTH_FAILURES` consecutive failures, initiate graceful shutdown. Reset counter on any successful request. |
| `429 Too Many Requests` | HTTP status code from Duo API | Retry with exponential backoff (base: 2s, multiplier: 2x, max: 60s). Log warning. |
| `400 Bad Request` | HTTP status code from Duo API | Log error with full request context. Skip the failed request and continue. |
| `404 Not Found` (actions) | HTTP status code from Duo API | Return 404 to the caller with descriptive message. |
| `500 Internal Server Error` | HTTP status code from Duo API | Retry with exponential backoff (up to 3 retries). If all fail, log error and skip. |

#### Network Failures

| Error | Detection | Response |
|-------|-----------|----------|
| Connection timeout | `requests.ConnectionError` or `requests.Timeout` | Retry with exponential backoff (base: 2s, max: 60s, max retries: 3). |
| DNS resolution failure | `socket.gaierror` | Log critical error. If at startup, fail-fast. If at runtime, retry; after 3 failures, trigger graceful shutdown. |
| TLS handshake failure | SSL-related exceptions | Log critical error. Fail-fast at startup; retry at runtime. |

#### Credential Expiry

| Scenario | Detection | Response |
|----------|-----------|----------|
| Startup validation failure | `401` from `GET /admin/v1/info/summary` | Exit immediately with exit code 1 and error log. |
| Runtime credential revocation | 3 consecutive `401` responses from any Duo API call | Stop scheduler, drain in-flight jobs, flush Kafka, exit with code 1. |

#### Kafka Failures

| Error | Detection | Response |
|-------|-----------|----------|
| Broker unavailable | `KafkaError` on produce | Retry with exponential backoff (base: 1s, max: 60s, max retries: 5). |
| Topic does not exist | `KafkaError` on produce | Log error. If `auto.create.topics.enable` is off on the broker, fail and skip batch. |
| Serialization error | JSON encode failure | Log the malformed event, skip it, continue with next event. |
| Producer flush timeout | Timeout during shutdown | Log warning; exit anyway after a 10-second grace period. |

#### Transformation Errors

| Error | Detection | Response |
|-------|-----------|----------|
| Missing required Duo field | `KeyError` or `None` check during mapping | Log warning with event context. Set OCSF field to `null` or default where schema allows; skip event if critical field missing. |
| Unexpected data type | `TypeError` during conversion | Log warning. Skip the individual event; do not fail the batch. |
| Timestamp parse failure | `ValueError` during ISO8601/epoch conversion | Log warning. Skip the individual event. |

---

### 8. Testing Strategy

#### Unit Tests

**Scope:** All individual components tested in isolation with mocked dependencies.

| Component | Test Focus | Examples |
|-----------|------------|---------|
| **OCSF Transformer (Auth)** | Field mapping accuracy, edge cases | Verify `result=success` → `status_id=1`; verify `factor=duo_push` maps correctly; test missing optional fields |
| **OCSF Transformer (Account Change)** | Activity ID mapping, timestamp normalization | Verify `user_create` → `activity_id=1`; verify v1 timestamps multiplied by 1000 |
| **Duo API Client** | Pagination, error handling | Mock paginated responses; verify all pages fetched; test 401/429/500 handling |
| **State Manager** | Read/write/corruption recovery | Write state, read it back; corrupt file, verify fallback to default lookback |
| **Action Handler** | Input validation, user resolution | Test missing `user_id`; test `username` resolution; test unsupported action |
| **Credential Validator** | Startup pass/fail | Mock 200 → pass; mock 401 → fail-fast |
| **Kafka Producer** | Retry logic, serialization | Mock broker failure; verify exponential backoff; test JSON serialization |
| **Scheduler** | Mutex/lock behavior | Simulate long-running job; verify next execution skipped |

#### Integration Tests

**Scope:** Multi-component flows with mock external services (Duo API, Kafka).

| Test Scenario | Description |
|---------------|-------------|
| **Full ingestion pipeline (positive)** | Mock Duo API returns paginated auth logs → verify OCSF events published to mock Kafka topic with correct schema |
| **Full ingestion pipeline (empty response)** | Mock Duo API returns empty results → verify no Kafka messages, state unchanged |
| **Action: disable user (positive)** | Mock Duo API returns modified user → verify 200 response with correct body |
| **Action: disable user (directory-synced)** | Mock Duo API returns error for directory-managed user → verify 409 response |
| **Action: enable user (user not found)** | Mock Duo API returns 404 → verify 404 response |
| **Credential failure at startup** | Mock Duo API returns 401 on info/summary → verify container exits with code 1 |
| **Credential failure at runtime** | Mock Duo API returns 401 on 3 consecutive calls → verify graceful shutdown |
| **Kafka broker down** | Mock Kafka unavailable → verify exponential backoff retries, events eventually published when broker recovers |
| **Pagination exhaustion** | Mock Duo API returns 3 pages of results → verify all events processed |

#### End-to-End Tests

**Scope:** Full system running in Docker with mock Duo API server and local Kafka.

| Test Scenario | Description |
|---------------|-------------|
| **E2E-1: Full lifecycle** | Start container → wait for first ingestion cycle → verify events in Kafka → call disable_user → verify response → stop container → restart → verify state restored |
| **E2E-2: Fail-fast startup** | Start container with invalid credentials → verify exit code 1 within 30 seconds |
| **E2E-3: Graceful shutdown** | Start container → send SIGTERM → verify scheduler stopped, Kafka flushed, exit code 0 |
| **E2E-4: Concurrent job skip** | Configure mock API with slow responses → verify skip log when next interval fires |

#### Test Coverage Target

| Area | Target |
|------|--------|
| **Overall line coverage** | ≥ 80% |
| **OCSF Transformer** | ≥ 90% (critical path) |
| **Action Handler** | ≥ 90% (critical path) |
| **Duo API Client** | ≥ 85% |
| **Other components** | ≥ 75% |

---

### 9. Development Plan

#### Project Structure

```
connector-Cisco-Duo-team-8/
├── README.md
├── Dockerfile
├── docker-compose.yml              # App + Kafka + Zookeeper
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── .dockerignore
├── docs/
│   ├── analysis.md
│   ├── prd.md
│   ├── api_reference.md            # REST API endpoint documentation
│   └── ocsf_mapping.md             # Detailed OCSF 1.7 field mapping reference
├── src/
│   ├── __init__.py
│   ├── main.py                     # Entry point: startup sequence, signal handling
│   ├── config.py                   # Environment variable loading and validation
│   ├── core/
│   │   ├── __init__.py
│   │   ├── credential_validator.py # Duo credential validation at startup
│   │   ├── scheduler.py            # APScheduler setup, mutex/lock logic
│   │   ├── shutdown_handler.py     # SIGTERM/SIGINT graceful shutdown logic
│   │   └── state_manager.py        # High-water mark persistence (/data/state.json)
│   ├── transformers/
│   │   ├── __init__.py
│   │   ├── ocsf_base.py            # Base transformer with shared OCSF metadata/utilities
│   │   ├── ocsf_authentication.py  # Duo auth log → OCSF Authentication [3002]
│   │   └── ocsf_account_change.py  # Duo activity/admin log → OCSF Account Change [3001]
│   ├── kafka/
│   │   ├── __init__.py
│   │   └── producer.py             # Kafka producer with at-least-once delivery & retry logic
│   ├── api/
│   │   ├── __init__.py
│   │   ├── server.py               # FastAPI app definition + Uvicorn startup
│   │   └── routes.py               # Action routes (/action/{actionName}) + health check
│   ├── connectors/
│   │   └── cisco_duo/
│   │       ├── __init__.py
│   │       ├── client.py           # Duo API client wrapper (HMAC-SHA1, pagination, errors)
│   │       ├── ingestors/
│   │       │   ├── __init__.py
│   │       │   ├── auth_logs.py    # Authentication log fetcher + pipeline
│   │       │   ├── activity_logs.py# Activity/audit log fetcher + pipeline
│   │       │   └── admin_logs.py   # Administrator log fetcher + pipeline
│   │       └── actions/
│   │           ├── __init__.py
│   │           ├── enable_user.py  # Enable user action handler
│   │           └── disable_user.py # Disable user action handler
│   └── models/
│       ├── __init__.py
│       ├── ocsf_authentication.py  # Pydantic model for OCSF Authentication [3002]
│       ├── ocsf_account_change.py  # Pydantic model for OCSF Account Change [3001]
│       └── requests.py             # Pydantic models for API request/response
├── tests/
│   ├── __init__.py
│   ├── unit/
│   │   ├── test_transformer_auth.py
│   │   ├── test_transformer_account_change.py
│   │   ├── test_duo_client.py
│   │   ├── test_state_manager.py
│   │   ├── test_action_handler.py
│   │   ├── test_credential_validator.py
│   │   ├── test_kafka_producer.py
│   │   └── test_scheduler.py
│   ├── integration/
│   │   ├── test_ingestion_pipeline.py
│   │   ├── test_action_endpoints.py
│   │   └── test_credential_lifecycle.py
│   └── e2e/
│       ├── test_full_lifecycle.py
│       ├── test_failfast.py
│       └── mock_duo_server.py
└── .github/
    └── workflows/                   # CI/CD pipeline definitions
```

#### Development Timeline

##### Day 4–5: Environment Setup + Core Framework

| Task | Deliverable |
|------|------------|
| Initialize project structure | Directory layout, `__init__.py` files |
| Docker environment | `Dockerfile`, `docker-compose.yml` (app + Kafka + Zookeeper) |
| Dependency management | `requirements.txt`, `requirements-dev.txt` |
| Configuration module | `config.py` — load and validate environment variables |
| Credential validator | `credential_validator.py` — call `GET /admin/v1/info/summary`, fail-fast logic |
| Logging framework | Structured logging with `LOG_LEVEL` support |
| Signal handler | SIGTERM/SIGINT handling in `main.py` |
| Unit tests | Tests for config loading, credential validation |

##### Day 6–7: OCSF Transformer + Kafka Integration

| Task | Deliverable |
|------|------------|
| OCSF Pydantic models | `ocsf_authentication.py`, `ocsf_account_change.py` |
| Auth log transformer | `transformers/authentication.py` — full field mapping per analysis doc |
| Account change transformer | `transformers/account_change.py` — full field mapping per analysis doc |
| Kafka producer | `kafka_producer.py` — JSON serialization, at-least-once, exponential backoff |
| Topic configuration | Auto-create topics or document manual creation |
| Unit tests | Transformer tests (positive/negative), Kafka producer retry tests |

##### Day 8–9: Scheduler + API Client

| Task | Deliverable |
|------|------------|
| Duo API client wrapper | `duo_client.py` — pagination (v2 cursor, v1 mintime), error handling |
| Scheduler | `scheduler.py` — APScheduler, 10-minute interval, mutex per job type |
| State manager | `state_manager.py` — read/write `/data/state.json`, corruption recovery |
| Unit tests | Pagination tests (mocked), scheduler mutex tests, state manager tests |

##### Day 10–11: Ingestion Endpoints

| Task | Deliverable |
|------|------------|
| Auth log ingestion job | `ingestion/auth_logs.py` — fetch, transform, publish pipeline |
| Activity log ingestion job | `ingestion/activity_logs.py` — fetch, transform, publish pipeline |
| Admin log ingestion job | `ingestion/admin_logs.py` — fetch, transform, publish pipeline |
| Deduplication logic | Composite key check between activity and admin logs |
| Time window logic | `maxtime = now - 120s`, `mintime` from state |
| Integration tests | Full ingestion pipeline with mock Duo API |

##### Day 12–13: Action Endpoints

| Task | Deliverable |
|------|------------|
| FastAPI server | `api/server.py` — app setup, Uvicorn integration |
| Action handler | `api/actions.py` — enable_user, disable_user with validation |
| Health endpoint | `api/health.py` — system status check |
| Error responses | 400, 404, 409 handling for all edge cases |
| Username resolution | Optional `username` → `user_id` lookup |
| Integration tests | Action endpoint tests (positive + negative) |

##### Day 14–15: Integration + Testing

| Task | Deliverable |
|------|------------|
| Component integration | Wire all components together in `main.py` startup sequence |
| E2E test setup | Mock Duo server, Docker Compose test environment |
| E2E tests | Full lifecycle, fail-fast, graceful shutdown, concurrent skip |
| Bug fixes | Address issues found during integration testing |
| Documentation | Update `README.md` with setup, configuration, and usage instructions |

##### Day 16: Final Refinement

| Task | Deliverable |
|------|------------|
| Code cleanup | Remove dead code, consistent formatting, lint checks |
| Performance review | Verify throughput targets with large mock datasets |
| Security review | Confirm no credential leaks in logs, non-root container user |
| Documentation finalization | Final pass on README, inline comments, docstrings |
| Coverage report | Generate and verify ≥ 80% line coverage |

---

### Appendix: Assumptions

1. Kafka broker is pre-provisioned and accessible at the configured `KAFKA_BOOTSTRAP_SERVERS` address.
2. Kafka topics are auto-created or pre-created by the deployment environment.
3. The REST API (`/action/{actionName}`) is accessed within a trusted network; no authentication is required at the connector level.
4. One container instance manages exactly one set of Duo credentials.
5. The mounted volume at `/data/` is persistent across container restarts.
6. Duo Admin API rate limits are not explicitly documented; the 10-minute polling interval is assumed to be well within acceptable limits.
7. The `duo_client_python` library supports all required endpoints and handles HMAC-SHA1 signing correctly.
8. Administrator logs (v1) and activity logs (v2) may have overlapping events; deduplication is best-effort.
