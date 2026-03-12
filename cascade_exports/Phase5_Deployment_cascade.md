# Deployment Documentation Cascade Export

## User Prompt

Update docs/Deployment.md with complete deployment documentation.

If docs/Deployment.md does not exist, create it.

Write the following sections in clean markdown:

1. Prerequisites
   - Docker and Docker Compose installation requirements
   - Python version requirement (3.12+)
   - Duo Security account requirements (Advantage plan or higher)
   - Required Duo Admin API permissions (Grant read information, Grant read log, Grant write resource)

2. Environment Configuration
   - List every environment variable with description, required/optional, and default value
   - Table format:
     | Variable | Description | Required | Default |
   - Include: DUO_INTEGRATION_KEY, DUO_SECRET_KEY, DUO_API_HOSTNAME, CONNECTOR_API_KEY, KAFKA_BOOTSTRAP_SERVERS, INGESTION_INTERVAL_MINUTES, LOOKBACK_HOURS, STATE_FILE_PATH, LOG_LEVEL, API_PORT, API_HOST, MAX_AUTH_FAILURES

3. Local Development Setup
   - Clone the repo
   - Create .env from .env.example
   - Fill in real credentials
   - Run with docker compose up --build -d
   - Verify with health check

4. Docker Compose Deployment (Full Steps)
   - Step by step from zero to running
   - Include all commands from docs/RUNBOOK.md

5. Verifying the Deployment
   - Health check command and expected response
   - Kafka topic verification commands
   - How to confirm events are flowing

6. Action API Usage
   - How to call disable_user and enable_user
   - Request format with headers and body
   - Expected success and error responses
   - How to get a Duo user_id

7. Troubleshooting
   - Table format with common errors, causes, and fixes
   - Include all issues encountered during development:
     | Error | Cause | Fix |
   - Cover: 403 Duo API, kafka-python Python 3.12 incompatibility, LEADER_NOT_AVAILABLE, permission denied /data, Connection reset by peer (Kaspersky), NoBrokersAvailable race condition, PermissionError docker.sock

8. Known Limitations
   - Status change activity_id 5/6 pending exact Duo action.name values
   - In-memory dedup cache clears on restart
   - Duo Free plan does not support Admin API

9. Security Notes
   - Never commit .env
   - Rotate CONNECTOR_API_KEY regularly
   - Kaspersky or endpoint security tools may block Docker bridge networking

Rules:
- Base all content on what was actually built and documented in this project
- Do not invent features or configurations that were not implemented
- Do not use bullet points inside table cells
- Keep language clear and concise
- After writing, show me the first 30 lines to confirm the format looks correct

## Assistant Response

I updated `docs/Deployment.md` based on the repos actual implementation and the existing `docs/RUNBOOK.md`, `.env.example`, `src/config.py`, and the FastAPI/action handler code.

I rewrote the file to include all required sections:

- Prerequisites (Docker/Compose, Python 3.12+, Duo plan + required Admin API permissions)
- Environment configuration table including the requested variables and defaults
- Local development setup steps
- Docker Compose deployment steps including the exact commands from `docs/RUNBOOK.md`
- Verification steps (health and Kafka topic consumption)
- Action API usage for `disable_user` and `enable_user` including required `X-API-Key` header and request body
- Troubleshooting table covering the issues encountered during development
- Known limitations and security notes

First 30 lines preview (for format confirmation):

```markdown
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
```
