# Deployment

This document describes how to configure, run, and verify the Cisco Duo connector locally using Docker Compose.

## 1. Prerequisites

### Docker and Docker Compose

- Install Docker Engine.
- Install Docker Compose (v2 plugin recommended).

### Python

- Python 3.12+ is required for local development and scripts.

### Duo Security Account

- A Duo Security plan that supports the Duo Admin API (Advantage plan or higher).

### Required Duo Admin API permissions

- Grant read information
- Grant read log
- Grant write resource

## 2. Environment Configuration

Create a `.env` file (not committed) based on `.env.example`.

| Variable | Description | Required | Default |
| --- | --- | --- | --- |
| `DUO_INTEGRATION_KEY` | Duo Admin API integration key (ikey) for the Admin API application | Yes | None |
| `DUO_SECRET_KEY` | Duo Admin API secret key (skey) for the Admin API application | Yes | None |
| `DUO_API_HOSTNAME` | Duo API hostname, for example `api-XXXX.duosecurity.com` | Yes | None |
| `CONNECTOR_API_KEY` | API key required in `X-API-Key` header for all `/action/*` endpoints | Yes | None |
| `KAFKA_BOOTSTRAP_SERVERS` | Kafka bootstrap servers for the connector process | No | `localhost:9092` |
| `INGESTION_INTERVAL_MINUTES` | Scheduler interval in minutes | No | `10` |
| `LOOKBACK_HOURS` | Initial lookback window (hours) when no prior state exists | No | `24` |
| `STATE_FILE_PATH` | Path to persisted ingestion state JSON file (container path) | No | `/data/state.json` |
| `LOG_LEVEL` | Log level | No | `INFO` |
| `API_PORT` | Connector API port | No | `8080` |
| `API_HOST` | Connector API bind host | No | `127.0.0.1` |
| `MAX_AUTH_FAILURES` | Maximum consecutive Duo `401` responses allowed before triggering shutdown logic | No | `3` |

Notes:

- When running via Docker Compose, `docker-compose.yml` sets `API_HOST=0.0.0.0` and `API_PORT=8080`.
- `GET /health` is unauthenticated; `/action/*` endpoints require `X-API-Key`.

## 3. Local Development Setup

1. Clone the repository.
2. Create your environment file:

```bash
cp .env.example .env
```

3. Edit `.env` and fill in real Duo credentials and a strong `CONNECTOR_API_KEY`.
4. Start services:

```bash
docker compose up --build -d
```

5. Verify the API is reachable:

```bash
curl -s http://localhost:8080/health
```

## 4. Docker Compose Deployment (Full Steps)

The following commands are the full run sequence used for this project (from `docs/RUNBOOK.md`).

### Step 1 — Setup

```bash
cd ~/Desktop/connector-Cisco-Duo-team-8
cp .env.example .env
# Edit .env with your real Duo credentials
```

### Step 2 — Start Containers

```bash
docker compose up --build -d
```

### Step 3 — Verify All Containers Running

```bash
docker compose ps
```

### Step 4 — Check Connector Startup Logs

```bash
docker compose logs --tail=50 connector
```

### Step 5 — Check Health Endpoint

```bash
curl -s http://localhost:8080/health
```

### Step 6 — List Kafka Topics

```bash
docker compose exec kafka kafka-topics \
  --bootstrap-server localhost:9092 \
  --list
```

### Step 7 — Check Authentication Topic

```bash
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic ocsf.cisco_duo.authentication \
  --from-beginning \
  --max-messages 5 \
  --timeout-ms 15000
```

### Step 8 — Check Account Change Topic

```bash
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic ocsf.cisco_duo.account_change \
  --from-beginning \
  --max-messages 5 \
  --timeout-ms 15000
```

### Step 9 — Get Duo User ID (for action testing)

```bash
python3 - <<EOF
import duo_client, os
from dotenv import load_dotenv

load_dotenv("/home/sarfaraz/Desktop/connector-Cisco-Duo-team-8/.env")

admin = duo_client.Admin(
    ikey=os.getenv("DUO_INTEGRATION_KEY"),
    skey=os.getenv("DUO_SECRET_KEY"),
    host=os.getenv("DUO_API_HOSTNAME"),
)

users = admin.get_users()
for u in users:
    print(u["user_id"], u["username"])
EOF
```

### Step 10 — Test Disable User Action

```bash
curl -s -X POST http://localhost:8080/action/disable_user \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-CONNECTOR_API_KEY-here" \
  -d '{"user_id": "your-duo-user-id"}'
```

### Step 11 — Test Enable User Action

```bash
curl -s -X POST http://localhost:8080/action/enable_user \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-CONNECTOR_API_KEY-here" \
  -d '{"user_id": "your-duo-user-id"}'
```

### Step 12 — Graceful Shutdown

```bash
docker compose down
```

### Step 13 — Verify State Persistence After Restart

```bash
docker compose up -d
docker compose logs --tail=20 connector
```

## 5. Verifying the Deployment

### Health check

Command:

```bash
curl -s http://localhost:8080/health
```

Expected:

- HTTP 200
- JSON response with `status` and the current component health fields

### Kafka topic verification

List topics:

```bash
docker compose exec kafka kafka-topics \
  --bootstrap-server localhost:9092 \
  --list
```

Consume a few messages:

```bash
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic ocsf.cisco_duo.authentication \
  --from-beginning \
  --max-messages 5 \
  --timeout-ms 15000
```

```bash
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic ocsf.cisco_duo.account_change \
  --from-beginning \
  --max-messages 5 \
  --timeout-ms 15000
```

How to confirm events are flowing:

- Messages appear in the topics above.
- Connector logs show ingestion job activity and Kafka publish attempts.

## 6. Action API Usage

### Authentication

All action endpoints require the header:

```text
X-API-Key: <CONNECTOR_API_KEY>
```

### Disable user

Endpoint:

```text
POST /action/disable_user
```

Request:

```bash
curl -s -X POST http://localhost:8080/action/disable_user \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <CONNECTOR_API_KEY>" \
  -d '{"user_id":"<duo_user_id>"}'
```

Response (success):

- HTTP 200
- JSON with `status=success`, `message`, and `data` containing `user_id`, `username`, `status=disabled`

### Enable user

Endpoint:

```text
POST /action/enable_user
```

Request:

```bash
curl -s -X POST http://localhost:8080/action/enable_user \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <CONNECTOR_API_KEY>" \
  -d '{"user_id":"<duo_user_id>"}'
```

Response (success):

- HTTP 200
- JSON with `status=success`, `message`, and `data` containing `user_id`, `username`, `status=active`

### Getting a Duo `user_id`

The runbook includes a Python snippet using `duo_client.Admin.get_users()` to print `(user_id, username)` pairs.

### Common error responses

| HTTP Status | Meaning |
| --- | --- |
| 400 | Missing required field `user_id` or `username`, or unsupported action name |
| 401 | Missing/invalid `X-API-Key`, or unauthorized from Duo API |
| 404 | User not found |
| 409 | User is managed by directory sync and cannot be modified via API |
| 500 | Internal error or unexpected Duo response |

## 7. Troubleshooting

| Error | Cause | Fix |
| --- | --- | --- |
| `403 Access forbidden` | Duo plan too low or permissions not set | Upgrade to Duo Advantage or recreate Admin API app with required permissions |
| `ModuleNotFoundError: kafka.vendor.six.moves` | `kafka-python` incompatible with Python 3.12 | Use `kafka-python-ng` |
| `LEADER_NOT_AVAILABLE` | Kafka topic leader not ready during startup | Delete and recreate topics manually, then restart services |
| `permission denied /data` | Container user cannot write state file to mounted volume | Rebuild image after ensuring `/data` exists and is owned by the non-root container user |
| `Connection reset by peer` calling `localhost:8080` | Host endpoint security intercepting Docker bridge traffic | Stop or reconfigure the endpoint security product; Kaspersky Endpoint Security was confirmed to cause this in development |
| `NoBrokersAvailable` | Connector started before Kafka was ready | Ensure Kafka healthcheck is healthy before connector starts; restart via Docker Compose |
| `permission denied /var/run/docker.sock` | Current user not allowed to access Docker daemon | Add user to the `docker` group and re-login |

## 8. Known Limitations

- Status change activity_id `5/6` mapping is pending exact Duo `action.name` values.
- The in-memory dedup cache is reset on connector restart.
- Duo Free plan does not support the Admin API required by this connector.

## 9. Security Notes

- Never commit `.env`.
- Rotate `CONNECTOR_API_KEY` regularly.
- Endpoint security tools on the host may block Docker bridge networking; validate host security posture if API connectivity fails.
