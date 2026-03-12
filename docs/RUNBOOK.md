# Cisco Duo Connector — Runbook

## Prerequisites
- Docker and Docker Compose installed
- Valid Duo Admin API credentials (Advantage plan or higher)
- Project cloned and `.env` file configured

---

## Step 1 — Setup
```bash
cd ~/Desktop/connector-Cisco-Duo-team-8
cp .env.example .env
# Edit .env with your real Duo credentials
```

## Step 2 — Start Containers
```bash
docker compose up --build -d
```

## Step 3 — Verify All Containers Running
```bash
docker compose ps
```
✅ Expected: connector, kafka, zookeeper all showing `Up` 

## Step 4 — Check Connector Startup Logs
```bash
docker compose logs --tail=50 connector
```
✅ Expected: `Scheduler started` and `Uvicorn running on http://0.0.0.0:8080` 

## Step 5 — Check Health Endpoint
```bash
curl -s http://localhost:8080/health
```
✅ Expected: HTTP 200

## Step 6 — List Kafka Topics
```bash
docker compose exec kafka kafka-topics \
  --bootstrap-server localhost:9092 \
  --list
```
✅ Expected: `ocsf.cisco_duo.authentication` and `ocsf.cisco_duo.account_change` 

## Step 7 — Check Authentication Topic
```bash
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic ocsf.cisco_duo.authentication \
  --from-beginning \
  --max-messages 5 \
  --timeout-ms 15000
```

## Step 8 — Check Account Change Topic
```bash
docker compose exec kafka kafka-console-consumer \
  --bootstrap-server localhost:9092 \
  --topic ocsf.cisco_duo.account_change \
  --from-beginning \
  --max-messages 5 \
  --timeout-ms 15000
```

## Step 9 — Get Duo User ID (for action testing)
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
    print(u['user_id'], u['username'])
EOF
```

## Step 10 — Test Disable User Action
```bash
curl -s -X POST http://localhost:8080/action/disable_user \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-CONNECTOR_API_KEY-here" \
  -d '{"user_id": "your-duo-user-id"}'
```

## Step 11 — Test Enable User Action
```bash
curl -s -X POST http://localhost:8080/action/enable_user \
  -H "Content-Type: application/json" \
  -H "X-API-Key: your-CONNECTOR_API_KEY-here" \
  -d '{"user_id": "your-duo-user-id"}'
```

## Step 12 — Graceful Shutdown
```bash
docker compose down
```

## Step 13 — Verify State Persistence After Restart
```bash
docker compose up -d
docker compose logs --tail=20 connector
```
✅ Expected: state file loaded, `mintime` set from last run (not from lookback)

---

## Troubleshooting

| Error | Cause | Fix |
|-------|-------|-----|
| `403 Access forbidden` | Duo plan too low or permissions not set | Upgrade to Duo Advantage or recreate Admin API app |
| `ModuleNotFoundError: kafka.vendor.six.moves` | kafka-python incompatible with Python 3.12 | Use kafka-python-ng instead |
| `LEADER_NOT_AVAILABLE` | Kafka topic leader not ready | Delete and recreate topics manually |
| `permission denied /var/run/docker.sock` | User not in docker group | Run `sudo usermod -aG docker $USER` then re-login |
| Connector exits with code 1 | Credential validation failed | Check .env values and Duo Admin API permissions |
