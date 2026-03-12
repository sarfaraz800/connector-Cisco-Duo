# Cisco Duo Connector (Team 8)

## Overview

This project implements a standalone Cisco Duo connector that:

- Ingests Duo logs on a schedule
- Transforms events into OCSF 1.7
- Publishes events to Kafka
- Exposes action endpoints to enable/disable Duo users

## Requirements

- Python 3.11+

## Configuration

Copy `.env.example` to `.env` and set the required Duo credentials:

- `DUO_INTEGRATION_KEY`
- `DUO_SECRET_KEY`
- `DUO_API_HOSTNAME`

Do not commit `.env`.

## Development

Install dependencies:

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

