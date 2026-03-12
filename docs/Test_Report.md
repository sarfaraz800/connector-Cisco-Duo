# Test Report

**Run timestamp:** 2026-03-12T14:46:36+05:30
**Exit status:** 0

## Test Coverage Target (from PRD)

### Overall line coverage

- Target: 80%
- Achieved: 85.35%
- Status: PASS

### OCSF Transformer

- Target: 90%
- Achieved: 95.12%
- Status: PASS

### Action Handler

- Target: 90%
- Achieved: 91.96%
- Status: PASS

### Duo API Client

- Target: 85%
- Achieved: 95.89%
- Status: PASS

### Other components

- Target: 75%
- Achieved: 81.55%
- Status: PASS

## Per-file coverage

| File | Coverage |
| --- | ---: |
| `src/__init__.py` | 100.00% |
| `src/api/__init__.py` | 100.00% |
| `src/api/routes.py` | 81.08% |
| `src/api/server.py` | 95.24% |
| `src/config.py` | 95.65% |
| `src/connectors/__init__.py` | 100.00% |
| `src/connectors/actions.py` | 100.00% |
| `src/connectors/cisco_duo/__init__.py` | 100.00% |
| `src/connectors/cisco_duo/actions/__init__.py` | 100.00% |
| `src/connectors/cisco_duo/actions/_common.py` | 94.44% |
| `src/connectors/cisco_duo/actions/disable_user.py` | 88.89% |
| `src/connectors/cisco_duo/actions/enable_user.py` | 88.89% |
| `src/connectors/cisco_duo/client.py` | 95.89% |
| `src/connectors/cisco_duo/ingestors/__init__.py` | 100.00% |
| `src/connectors/cisco_duo/ingestors/activity_logs.py` | 77.36% |
| `src/connectors/cisco_duo/ingestors/admin_logs.py` | 80.00% |
| `src/connectors/cisco_duo/ingestors/auth_logs.py` | 75.51% |
| `src/connectors/client.py` | 0.00% |
| `src/connectors/ingestors.py` | 0.00% |
| `src/core/__init__.py` | 100.00% |
| `src/core/credential_validator.py` | 100.00% |
| `src/core/dedup.py` | 94.12% |
| `src/core/scheduler.py` | 78.57% |
| `src/core/shutdown_handler.py` | 77.78% |
| `src/core/state_manager.py` | 86.54% |
| `src/core/validator.py` | 0.00% |
| `src/health.py` | 100.00% |
| `src/kafka/__init__.py` | 100.00% |
| `src/kafka/producer.py` | 73.91% |
| `src/logging_config.py` | 92.31% |
| `src/main.py` | 81.16% |
| `src/models/__init__.py` | 100.00% |
| `src/models/ocsf_account_change.py` | 100.00% |
| `src/models/ocsf_authentication.py` | 100.00% |
| `src/models/requests.py` | 100.00% |
| `src/transformers/__init__.py` | 100.00% |
| `src/transformers/connector_transformer.py` | 0.00% |
| `src/transformers/ocsf_account_change.py` | 91.11% |
| `src/transformers/ocsf_authentication.py` | 100.00% |
| `src/transformers/ocsf_base.py` | 100.00% |

## Failed Tests

- *(none)*
