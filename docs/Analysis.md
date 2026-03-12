# Connector Analysis Document
## Team: 8 | Connector: Cisco Duo

---

### 1. Executive Summary

#### Connector Purpose
The Cisco Duo Connector is a standalone, Docker-based integration that connects to the Cisco Duo Admin API v2 to ingest security event data (authentication logs, audit/activity logs, and MFA events) and execute user management actions (enable/disable user). All ingested data is transformed to OCSF 1.7 format and published to a local Kafka instance for downstream consumption.

#### Key Capabilities
- **Ingestion**: Automated polling of Cisco Duo authentication logs (`GET /admin/v2/logs/authentication`) and activity logs (`GET /admin/v2/logs/activity`) on a 10-minute schedule.
- **Actions**: On-demand user enable/disable via the Duo Admin API (`POST /admin/v1/users/[user_id]`), exposed through a single REST endpoint pattern `/action/{actionName}`.
- **Transformation**: Source events are mapped to OCSF 1.7 classes — Authentication (3002) for auth/MFA logs and Account Change (3001) for audit activity and user state changes.
- **Publishing**: Transformed events are published to Kafka topics using JSON serialization with at-least-once delivery guarantees.

#### Complexity Assessment
**Medium Complexity**
- The Duo Admin API uses HMAC-SHA1 signature-based authentication, which requires careful request signing but is well-documented with official Python client libraries available.
- Log endpoints use cursor-based pagination (`next_offset`) with a mandatory 2-minute data availability delay, requiring stateful offset tracking between ingestion cycles.
- OCSF 1.7 mapping is straightforward for the two target classes; Duo's own OCSF formatter (v1.2) cannot be used directly since we target OCSF 1.7, so custom transformation logic is required.
- User enable/disable actions are simple POST calls with a `status` field, but require prior user lookup by username to resolve `user_id`.

---

### 2. API Analysis

#### API Version and Documentation Links
| Item | Detail |
|------|--------|
| **API Name** | Cisco Duo Admin API |
| **Version** | v1 and v2 (v2 preferred where available) |
| **Documentation** | https://duo.com/docs/adminapi |
| **Official Python Client** | https://github.com/duosecurity/duo_client_python (`duo-client` PyPI package) |
| **Base URL Format** | `https://api-XXXXXXXX.duosecurity.com` |
| **Protocol** | HTTPS only (TLS 1.2+) |
| **Response Format** | JSON (`stat`, `response`, `metadata` keys) |

#### Authentication Method
**HMAC-SHA1 Signature via HTTP Basic Authentication**

Duo uses a custom HMAC-SHA1 signing scheme:
1. **Credentials Required**:
   - **Integration Key (ikey)**: Used as the HTTP Basic Auth username. Acts as the public identifier for the API client.
   - **Secret Key (skey)**: Used to generate the HMAC-SHA1 signature. Must be treated as a password — never exposed or shared.
   - **API Hostname**: The account-specific API endpoint (e.g., `api-XXXXXXXX.duosecurity.com`).

2. **Signature Construction**:
   - Build a canonical string from: date (RFC 2822), HTTP method, hostname, path, and URL-encoded sorted parameters.
   - Compute HMAC-SHA1 of the canonical string using the secret key.
   - Send as HTTP Basic Auth: `Authorization: Basic base64(ikey:hmac_signature)`.
   - Include `Date` header matching the signed date exactly.

3. **Credential Validation at Startup**:
   - Call `GET /admin/v1/info/summary` (or `GET /admin/v1/users?limit=1`) to verify credentials are valid.
   - If response `stat` is `FAIL` or HTTP 401 is returned, the container must fail-fast and not start.

4. **Required API Permissions** (configured in Duo Admin Panel):
   | Permission | Purpose |
   |------------|---------|
   | Grant read log | Read authentication, activity, and administrator logs |
   | Grant resource - Read | Retrieve user information (for user lookup by username) |
   | Grant resource - Write | Modify user status (enable/disable) |

#### Rate Limits and Quotas
| Constraint | Detail |
|------------|--------|
| **Log API recommendation** | No more than once per minute per log endpoint |
| **Log data availability delay** | 2-minute intentional delay; queries for data newer than 2 minutes return empty |
| **Log retention** | Up to 180 days |
| **Auth log page size** | Default: 100, Max: 1000 |
| **Activity log page size** | Default: 100, Max: 1000 |
| **Admin log page size** | Max 1000 earliest events per call |
| **User list page size** | Default: 100, Max: 300 |
| **General rate limit** | Not explicitly documented; Duo may return HTTP 429 on excessive requests |

#### API Endpoint Inventory

| Endpoint | Version | Method | Purpose | Permissions Required |
|----------|---------|--------|---------|---------------------|
| `/admin/v2/logs/authentication` | v2 | GET | Retrieve authentication logs | Grant read log |
| `/admin/v2/logs/activity` | v2 | GET | Retrieve activity/audit logs | Grant read log |
| `/admin/v1/logs/administrator` | v1 | GET | Retrieve administrator action logs | Grant read log |
| `/admin/v1/users` | v1 | GET | List/search users | Grant resource - Read |
| `/admin/v1/users/[user_id]` | v1 | POST | Modify user (enable/disable) | Grant resource - Write |
| `/admin/v1/info/summary` | v1 | GET | Account summary (credential validation) | Grant read information |

---

### 3. Use Case Mapping

#### Ingestion Use Cases

| Use Case | API Endpoint | HTTP Method | Data Format | Frequency |
|----------|--------------|-------------|-------------|-----------|
| Authentication Logs (MFA events) | `/admin/v2/logs/authentication` | GET | JSON (paged, `next_offset` cursor) | Every 10 minutes |
| Activity/Audit Logs | `/admin/v2/logs/activity` | GET | JSON (paged, `next_offset` cursor) | Every 10 minutes |
| Administrator Logs | `/admin/v1/logs/administrator` | GET | JSON (list, `mintime` paging) | Every 10 minutes |

**Ingestion Details — Authentication Logs**:
- **Parameters**: `mintime` (13-char ms timestamp), `maxtime`, `limit` (max 1000), `next_offset`, `sort` (ts:asc/ts:desc)
- **Pagination**: Cursor-based via `next_offset` (format: `"timestamp,txid"`); repeat calls until `next_offset` absent from metadata
- **Data Delay**: 2-minute buffer; `maxtime` must be set to `now - 2 minutes`
- **Key Response Fields**: `access_device`, `auth_device`, `application`, `user`, `factor`, `result`, `reason`, `isotimestamp`, `txid`, `event_type`
- **Result Values**: `success`, `denied`, `fraud`
- **Factor Values**: `duo_push`, `phone_call`, `sms_passcode`, `hardware_token`, `bypass_code`, `remembered_device`, `trusted_network`, `u2f_token`, `webauthn_credential`, `verified_duo_push`, and others

**Ingestion Details — Activity Logs**:
- **Parameters**: `mintime`, `maxtime`, `limit` (max 1000), `next_offset`, `sort`
- **Pagination**: Same cursor-based approach as authentication logs
- **Data Delay**: Same 2-minute buffer
- **Key Response Fields**: `action.name`, `actor`, `target`, `old_target`, `outcome`, `access_device`, `application`, `ts`, `activity_id`
- **Action Types**: `user_create`, `user_update`, `user_delete`, `admin_login`, `bypass_create`, `integration_create`, `policy_update`, `group_create`, and many others

**Ingestion Details — Administrator Logs**:
- **Parameters**: `mintime` (Unix timestamp in seconds)
- **Pagination**: Returns up to 1000 earliest events; use `mintime` from last record to page forward
- **Key Response Fields**: `action`, `description`, `object`, `username`, `timestamp`, `isotimestamp`

#### Action Use Cases

| Action | API Endpoint | HTTP Method | Required Parameters | Expected Response |
|--------|--------------|-------------|---------------------|-------------------|
| Disable User | `POST /admin/v1/users/[user_id]` | POST | `user_id` (path), `status=disabled` (body) | Modified user object (JSON) with `status: "disabled"` |
| Enable User | `POST /admin/v1/users/[user_id]` | POST | `user_id` (path), `status=active` (body) | Modified user object (JSON) with `status: "active"` |
| Lookup User (prerequisite) | `GET /admin/v1/users?username={username}` | GET | `username` (query) | User object(s) including `user_id` field |

**Action Flow**:
1. Caller invokes `POST /action/disable_user` or `POST /action/enable_user` with a JSON body containing the target `username`.
2. Connector resolves `username` → `user_id` via `GET /admin/v1/users?username={username}`.
3. Connector calls `POST /admin/v1/users/[user_id]` with `status=disabled` or `status=active`.
4. Response is transformed to OCSF Account Change (3001) and published to Kafka.

**Constraints**:
- Users managed by Active Directory or Entra ID sync **cannot** have their `disabled` status set via Admin API; the API will reject such requests. The `active` status also cannot be restored for users disabled by directory sync.
- Valid `status` values: `active`, `disabled`, `bypass`, `locked out`.

---

### 4. OCSF Mapping Strategy

#### Overview

All transformations target **OCSF v1.7.0** schema. Duo's built-in OCSF formatter (available via `formatter=1` parameter on auth logs) outputs OCSF v1.2 format, which is **not compatible** with our v1.7 target. Therefore, **custom transformation logic** is required for all event types.

**Reference**: https://schema.ocsf.io/1.7.0/

#### Mapping Table

| Source Data Type | OCSF Class | OCSF Class UID | OCSF Category | Kafka Topic | Mapping Notes |
|------------------|------------|-----------------|---------------|-------------|---------------|
| Authentication Logs | Authentication | 3002 | Identity & Access Management (3) | `ocsf.cisco_duo.authentication` | Direct mapping; auth result → `status_id`, MFA factor → `auth_factor` |
| Activity/Audit Logs | Account Change | 3001 | Identity & Access Management (3) | `ocsf.cisco_duo.account_change` | Activity action → `activity_id`; actor/target → OCSF Actor/User objects |
| Administrator Logs | Account Change | 3001 | Identity & Access Management (3) | `ocsf.cisco_duo.account_change` | Admin actions mapped as account changes; admin user → Actor |
| User Enable Action | Account Change | 3001 | Identity & Access Management (3) | `ocsf.cisco_duo.account_change` | `activity_id=3` (Update); status change → Account Change event |
| User Disable Action | Account Change | 3001 | Identity & Access Management (3) | `ocsf.cisco_duo.account_change` | `activity_id=3` (Update); status change → Account Change event |

#### Authentication Logs → OCSF Authentication (3002) — Field Mapping

| Duo Source Field | OCSF Field | Mapping Logic |
|------------------|------------|---------------|
| `isotimestamp` | `time` | Direct ISO8601 timestamp |
| `txid` | `metadata.uid` | Unique event identifier |
| `result` (`success`/`denied`/`fraud`) | `status_id` | `success` → 1 (Success), `denied`/`fraud` → 2 (Failure) |
| `result` | `status` | Direct string mapping |
| `reason` | `status_detail` | Authentication reason string |
| `factor` | `auth_factors[].factor_type` | Duo factor mapped to OCSF Authentication Factor object |
| `user.name` | `user.name` | Direct mapping |
| `user.key` | `user.uid` | Duo user_id as unique identifier |
| `access_device.ip` | `src_endpoint.ip` | Client/access device IP |
| `access_device.hostname` | `src_endpoint.hostname` | Client hostname |
| `access_device.os` | `src_endpoint.os.name` | Access device OS |
| `access_device.os_version` | `src_endpoint.os.version` | Access device OS version |
| `access_device.browser` | `http_request.user_agent` | Browser as user agent context |
| `access_device.location` | `src_endpoint.location` | GeoIP: city, country, state |
| `auth_device.ip` | `dst_endpoint.ip` | Auth device IP |
| `auth_device.name` | `dst_endpoint.name` | Auth device name |
| `auth_device.location` | `dst_endpoint.location` | Auth device GeoIP location |
| `application.name` | `service.name` | Duo-protected application name |
| `application.key` | `service.uid` | Application integration key |
| `event_type` (`authentication`/`enrollment`) | `activity_id` | `authentication` → 1 (Logon), `enrollment` → 99 (Other) |
| — | `class_uid` | Constant: `3002` |
| — | `class_name` | Constant: `"Authentication"` |
| — | `category_uid` | Constant: `3` |
| — | `category_name` | Constant: `"Identity & Access Management"` |
| — | `type_uid` | Computed: `class_uid * 100 + activity_id` |
| — | `severity_id` | `success` → 1 (Informational), `denied` → 2 (Low), `fraud` → 4 (High) |
| — | `metadata.product.name` | Constant: `"Cisco Duo"` |
| — | `metadata.product.vendor_name` | Constant: `"Cisco"` |
| — | `metadata.version` | Constant: `"1.7.0"` |

#### Activity/Audit Logs → OCSF Account Change (3001) — Field Mapping

| Duo Source Field | OCSF Field | Mapping Logic |
|------------------|------------|---------------|
| `ts` | `time` | ISO8601 timestamp |
| `activity_id` | `metadata.uid` | Unique activity event ID |
| `action.name` | `activity_name` | Activity description |
| `action.name` | `activity_id` | Map: `*_create` → 1, `*_update` → 3, `*_delete` → 4, other → 99 |
| `actor.name` | `actor.user.name` | Actor username |
| `actor.key` | `actor.user.uid` | Actor unique key |
| `actor.type` | `actor.user.type` | Actor type (user/admin/system) |
| `target.name` | `user.name` | Target object name |
| `target.key` | `user.uid` | Target object key |
| `target.type` | `user.type` | Target object type |
| `outcome.result` | `status_id` | `SUCCESS` → 1, `FAILURE` → 2 |
| `access_device.ip.address` | `src_endpoint.ip` | Source IP address |
| `access_device.location` | `src_endpoint.location` | GeoIP location |
| `application.name` | `service.name` | Related application |
| — | `class_uid` | Constant: `3001` |
| — | `class_name` | Constant: `"Account Change"` |
| — | `category_uid` | Constant: `3` |
| — | `category_name` | Constant: `"Identity & Access Management"` |
| — | `type_uid` | Computed: `class_uid * 100 + activity_id` |
| — | `severity_id` | 1 (Informational) for success, 2 (Low) for failure |
| — | `metadata.product.name` | Constant: `"Cisco Duo"` |
| — | `metadata.product.vendor_name` | Constant: `"Cisco"` |
| — | `metadata.version` | Constant: `"1.7.0"` |

#### User Enable/Disable Actions → OCSF Account Change (3001)

| Source | OCSF Field | Mapping Logic |
|--------|------------|---------------|
| Action trigger | `activity_id` | Constant: `3` (Update) |
| Action trigger | `activity_name` | `"Enable User"` or `"Disable User"` |
| API caller context | `actor.user.name` | Admin/system performing the action |
| Target user | `user.name` | User being enabled/disabled |
| Target user | `user.uid` | Duo user_id |
| API response status | `status_id` | 1 (Success) or 2 (Failure) |
| Previous status | `unmapped.prev_status` | Previous user status before change |
| New status | `unmapped.new_status` | New user status after change |

---

### 5. Technical Challenges

#### Challenge 1: HMAC-SHA1 Request Signing
**Description**: Every API request requires constructing a canonical string and computing an HMAC-SHA1 signature. The signature must match exactly — including parameter encoding, sorting, date format, and case.

**Proposed Solution**: Use the official `duo_client` Python library (`duo-client` on PyPI), which handles all signature computation internally. This eliminates the risk of signing errors and provides a battle-tested implementation.

#### Challenge 2: 2-Minute Log Availability Delay
**Description**: Duo intentionally delays log availability by 2 minutes. Querying for events more recent than 2 minutes returns empty results. This means the ingestion window must always end at `now - 2 minutes`.

**Proposed Solution**: Set `maxtime = current_time_ms - 120000` (2 minutes in milliseconds) for every log ingestion call. Store the last successfully processed `next_offset` or `maxtime` value to use as `mintime` in the next cycle, ensuring no data gaps across 10-minute intervals.

#### Challenge 3: Stateful Cursor/Offset Tracking
**Description**: Both authentication and activity log endpoints use cursor-based pagination (`next_offset`). Between ingestion cycles, the connector must remember where it left off to avoid re-fetching or missing data.

**Proposed Solution**: Persist the last `next_offset` (or `mintime` timestamp) in memory (for single-container lifecycle) or optionally in a local file/volume mount. On startup, if no prior state exists, begin ingestion from `now - 10 minutes` (one interval back). This keeps the design simple while ensuring data continuity within a container lifecycle.

#### Challenge 4: Directory-Synced Users Cannot Be Disabled via API
**Description**: Users managed by Active Directory or Entra ID sync cannot have their `disabled` status set via the Admin API. Attempting to do so will result in an error response.

**Proposed Solution**: Before executing a disable/enable action, check if the user has a `directory_key` field in their user object (returned by `GET /admin/v1/users`). If present, return a descriptive error to the caller indicating the user is managed by directory sync and cannot be modified via API.

#### Challenge 5: Pagination Exhaustion Within Ingestion Window
**Description**: If a large volume of events accumulates (e.g., thousands of auth events in 10 minutes), paginating through all results may take significant time, potentially overlapping with the next scheduled ingestion cycle.

**Proposed Solution**: Implement a mutex/lock on each ingestion job. If the previous cycle is still running when the next is triggered, skip the new cycle. Additionally, use `limit=1000` (maximum) to minimize the number of pagination calls required.

#### Challenge 6: OCSF v1.7 Custom Transformation (No Built-in Support)
**Description**: Duo's authentication log endpoint offers a `formatter=1` parameter that returns OCSF v1.2 formatted data. However, the project requires OCSF v1.7, which has different field structures and enum values.

**Proposed Solution**: Ignore the built-in formatter and implement custom transformation logic in the `src/transformers/` module. Map raw Duo JSON responses directly to OCSF 1.7 schema. This gives full control over field mapping and ensures compliance with the target schema version.

#### Challenge 7: Kafka Delivery Guarantees
**Description**: At-least-once delivery is required, meaning the connector must ensure every event is published to Kafka, retrying on transient failures.

**Proposed Solution**: Configure the Kafka producer with `acks=all` and implement exponential backoff retry (e.g., 3 retries with 1s/2s/4s delays). Only advance the ingestion offset after successful Kafka publish confirmation. Use JSON serialization for all messages.

---

### 6. Dependencies & Prerequisites

#### External Libraries Required

| Library | Version | Purpose |
|---------|---------|---------|
| `duo-client` | 5.3.0 | Official Duo Admin API client (handles HMAC-SHA1 signing) |
| `kafka-python` | 2.0.2 | Kafka producer for event publishing |
| `fastapi` | 0.109.0 | REST API framework for `/action/{actionName}` endpoint |
| `uvicorn` | 0.27.0 | ASGI server for FastAPI |
| `pydantic` | 2.5.3 | Data validation and settings management |
| `pydantic-settings` | 2.1.0 | Environment variable configuration loading |
| `apscheduler` | 3.10.4 | Job scheduling (10-minute ingestion intervals) |
| `httpx` | 0.26.0 | HTTP client (used by duo-client internally and for testing) |
| `pytest` | 7.4.4 | Unit and integration testing framework |
| `pytest-asyncio` | 0.23.3 | Async test support for FastAPI |
| `pytest-cov` | 4.1.0 | Test coverage reporting |
| `respx` | 0.20.2 | HTTP request mocking for integration tests |

#### Test Account / Credentials Needed

| Item | Detail |
|------|--------|
| **Duo Account** | Duo Premier, Advantage, or Essentials plan (or free 30-day Advantage trial) |
| **Admin API Application** | Created in Duo Admin Panel → Applications → Application Catalog → "Admin API" |
| **Integration Key** | Obtained from Admin API application settings |
| **Secret Key** | Obtained from Admin API application settings (treat as password) |
| **API Hostname** | Obtained from Admin API application settings (format: `api-XXXXXXXX.duosecurity.com`) |
| **Permissions** | Grant read log, Grant resource - Read, Grant resource - Write, Grant read information |

#### Infrastructure Requirements

| Component | Detail |
|-----------|--------|
| **Docker** | Docker Engine 20.10+ and Docker Compose v2+ |
| **Kafka** | Local Kafka instance (provided via docker-compose with Confluent images) |
| **Network** | Outbound HTTPS (TCP 443) to `api-XXXXXXXX.duosecurity.com` |
| **Python** | 3.11+ (provided by Docker base image) |
| **Kafka Topics** | `ocsf.cisco_duo.authentication`, `ocsf.cisco_duo.account_change` (auto-created or pre-provisioned) |

---

### 7. Success Criteria

- [ ] Container starts successfully with valid Duo credentials (ikey, skey, hostname)
- [ ] Container fails fast (exits with non-zero code) when credentials are invalid
- [ ] Container handles SIGTERM/SIGINT gracefully, completing in-flight operations before shutdown
- [ ] Authentication logs are ingested every 10 minutes via `GET /admin/v2/logs/authentication`
- [ ] Activity/audit logs are ingested every 10 minutes via `GET /admin/v2/logs/activity`
- [ ] Concurrent ingestion jobs are prevented via mutex; overlapping cycles are skipped
- [ ] All ingested events are correctly transformed to OCSF 1.7 format
- [ ] Authentication events are published to `ocsf.cisco_duo.authentication` Kafka topic as JSON
- [ ] Activity/audit events are published to `ocsf.cisco_duo.account_change` Kafka topic as JSON
- [ ] `POST /action/enable_user` successfully sets user status to `active` via Duo API
- [ ] `POST /action/disable_user` successfully sets user status to `disabled` via Duo API
- [ ] Action responses are transformed to OCSF Account Change (3001) and published to Kafka
- [ ] Directory-synced users return a descriptive error when enable/disable is attempted
- [ ] Kafka producer uses at-least-once delivery with exponential backoff retry
- [ ] Unit tests achieve ≥80% code coverage across all modules
- [ ] Integration tests validate end-to-end flow with mock Duo API (positive and negative cases)
- [ ] All pagination scenarios are handled (empty results, single page, multi-page)
- [ ] Log ingestion resumes correctly from last known offset after container restart

---

### Appendix A: Kafka Topic Configuration

| Topic Name | Serialization | Key | Partitions | Purpose |
|------------|---------------|-----|------------|---------|
| `ocsf.cisco_duo.authentication` | JSON | `txid` | 1 (default) | Authentication & MFA events |
| `ocsf.cisco_duo.account_change` | JSON | `activity_id` or `metadata.uid` | 1 (default) | Audit activity, admin logs, user enable/disable actions |

### Appendix B: Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DUO_INTEGRATION_KEY` | Yes | — | Duo Admin API integration key |
| `DUO_SECRET_KEY` | Yes | — | Duo Admin API secret key |
| `DUO_API_HOSTNAME` | Yes | — | Duo API hostname (e.g., `api-XXXXXXXX.duosecurity.com`) |
| `KAFKA_BOOTSTRAP_SERVERS` | Yes | `kafka:29092` | Kafka broker address |
| `INGESTION_INTERVAL_SECONDS` | No | `600` | Ingestion job interval (default: 10 minutes) |
| `API_SERVER_PORT` | No | `8080` | Port for the action API server |
| `LOG_LEVEL` | No | `INFO` | Logging level |

### Appendix C: Assumptions

1. **Kafka uses JSON serialization** as specified in the project requirements.
2. **One credential set per container instance** — no multi-tenant support needed.
3. **Duo Admin API rate limits** are not explicitly documented beyond the "no more than once per minute" log recommendation; we assume compliance with 10-minute intervals is sufficient.
4. **Administrator logs** (`/admin/v1/logs/administrator`) are included as a supplementary ingestion source alongside the primary v2 activity logs, as they provide additional admin-specific audit data. Both are mapped to OCSF Account Change (3001).
5. **The `duo_client` Python library** handles all HMAC-SHA1 signature computation, TLS, and request formatting — no custom signing code is needed.
6. **Ingestion state** (last offset/timestamp) is held in memory; it is reset on container restart. The first run after a restart fetches the last 10 minutes of data.
7. **OCSF class 3001** is officially named "Account Change" in OCSF 1.7.0. The project requirement references "Audit Activity (3001)" — this document maps audit/activity data to the Account Change class as per the official schema.

---

*Document prepared by Team 8 | Last updated: February 2026*
