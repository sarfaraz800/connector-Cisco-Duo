---
trigger: always_on
---

# AI Guardrails for Sacumen Connector Development

| Field | Details |
|---|---|
| **Author** | Senior AI Engineer, Sacumen |
| **Purpose** | AI-Augmented Development Security Framework |
| **Last Updated** | January 2026 |
| **Scope** | Connector Development, API Integration, SDK Management |

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [OWASP Top 10 Guardrails](#2-owasp-top-10-guardrails)
3. [OWASP Top 10 for LLM Applications](#3-owasp-top-10-for-llm-applications)
4. [Confidential SDK Handling](#4-confidential-sdk-handling)
5. [API Security Standards](#5-api-security-standards)
6. [Windsurf Configuration](#6-windsurf-configuration)
7. [Red Team Attack Vectors](#7-red-team-attack-vectors)
8. [Quick Reference](#8-quick-reference)
9. [Resources](#9-resources)

---

## 1. Executive Summary

Based on analysis of 4 months of connector projects (CrowdStrike, CyberArk, Forcepoint DLP, Radiant Logic), these guardrails establish strict security protocols for AI-assisted development.

### Key Findings from Project Analysis

- **Authentication Patterns:** OAuth2 with token refresh (30-min expiry, 5-min buffer).
- **Common Vulnerabilities:** Hardcoded credentials, disabled SSL verification, missing input validation.
- **Infrastructure Patterns:** Docker with localhost binding, multi-database architectures.
- **SDK Challenges:** Confidential SDKs requiring signature extraction approach.

### Core Principles

1. **Zero Trust:** Never trust, always verify.
2. **Defense in Depth:** Multiple security layers.
3. **Least Privilege:** Minimal access rights.
4. **Secure by Default:** Security baked into templates.
5. **Audit Everything:** Comprehensive logging.

---

## 2. OWASP Top 10 Guardrails

### A01: Broken Access Control

| AI MUST | AI MUST FLAG |
|---|---|
| Enforce authentication on ALL endpoints | Endpoints without authentication decorators |
| Implement RBAC for connector operations | Missing authorization checks |
| Validate permissions before data access | Overly permissive access controls |
| Use least privilege for service accounts | |
| Log all access attempts | |

### A02: Cryptographic Failures

| AI MUST | AI MUST FLAG |
|---|---|
| Use TLS 1.3 for external communications | Hardcoded credentials (immediate block) |
| Encrypt secrets at rest (AES-256) | `verify=False` in requests |
| Never store plaintext credentials | Weak encryption algorithms |
| Use environment variables or secret managers | |
| Validate SSL/TLS in HTTP clients | |

### A03: Injection

| AI MUST | AI MUST FLAG |
|---|---|
| Use parameterized queries (never string concatenation) | Dynamic SQL/NoSQL construction |
| Validate ALL inputs with Pydantic | String concatenation in queries |
| Escape special characters | Missing input validation |
| Use ORM frameworks | |

### A04: Insecure Design

| AI MUST | AI MUST INCLUDE |
|---|---|
| Implement rate limiting on endpoints | Retry logic with backoff |
| Use circuit breakers for external APIs | Timeout configurations |
| Design for failure (graceful degradation) | Rate limiting decorators |
| Implement exponential backoff | |

### A05: Security Misconfiguration

| AI MUST | AI MUST FLAG |
|---|---|
| Set `debug=False` for production | Debug mode enabled |
| Bind services to `127.0.0.1` by default | Services bound to `0.0.0.0` without justification |
| Include security headers (HSTS, CSP) | Missing security headers |
| Remove default credentials | |

### A06: Vulnerable Components

| AI MUST | AI MUST FLAG |
|---|---|
| Pin dependency versions (no wildcards) | Known vulnerable packages |
| Use latest stable versions | Unpinned dependencies |
| Maintain SBOM | Outdated critical packages |

### A07: Authentication Failures

| AI MUST | AI MUST FLAG |
|---|---|
| Implement OAuth2/OIDC | Weak authentication mechanisms |
| Include token refresh before expiry | Missing token refresh logic |
| Use secure token storage | Insecure token storage (`localStorage`) |
| Implement session timeout | |

### A08: Data Integrity Failures

| AI MUST | AI MUST FLAG |
|---|---|
| Validate data integrity in critical operations | Missing integrity checks |
| Implement checksum verification | Unverified downloads |
| Verify SDK signatures | Unsigned artifacts |

### A09: Logging Failures

| AI MUST | AI MUST NEVER |
|---|---|
| Implement structured logging (JSON) | Log credentials or tokens |
| Log authentication attempts | Log PII without redaction |
| Redact sensitive data (passwords, tokens, PII) | Expose stack traces to users |

### A10: SSRF

| AI MUST | AI MUST FLAG |
|---|---|
| Validate URLs against whitelist | User-controlled URLs without validation |
| Disable automatic redirects by default | Missing domain whitelisting |
| Block private IP ranges | Enabled redirects without validation |

---

## 3. OWASP Top 10 for LLM Applications

> Critical for Windsurf AI IDE usage and connector development with AI assistance.

### LLM01: Prompt Injection

**Sacumen Context:** AI assistants generating connector code could be manipulated to include backdoors or expose credentials.

**Mitigation Strategy:**
- Separate system prompts from user inputs.
- Validate all inputs before passing to AI.
- Never auto-execute AI-generated commands without review.

```python
# Structured prompt template example
PROMPT_TEMPLATE = """
Task: {task}
Context: {context}
Constraints:
- No external network calls
- No credential exposure
- Follow security guidelines

Generate code for: {user_request}
"""
```

### LLM02: Insecure Output Handling

**Risk:** Neglecting to validate LLM outputs may lead to code execution exploits.

**Windsurf Hooks:**

```json
{
  "hooks": {
    "post_write_code": [
      {
        "command": "python scripts/validate_ai_output.py",
        "show_output": true
      }
    ]
  }
}
```

### LLM06: Sensitive Information Disclosure

**Risk:** LLM outputs may inadvertently expose sensitive information including credentials.

**Windsurf Ignore (`.windsurfignore`):**

```
# Credentials
.env
.env.*
**/secrets/**

# Confidential SDKs
**/confidential_sdk/**

# API keys
**/*key*.json
```

### LLM08: Excessive Agency

**Risk:** Granting LLMs unchecked autonomy to take action.

**Windsurf Settings:**

```json
{
  "cascade.autoExecute": "never",
  "cascade.commandApproval": "always",
  "cascade.restrictedPaths": [
    "/production/**",
    "/.git/**",
    "/secrets/**"
  ]
}
```

---

## 4. Confidential SDK Handling

**Problem:** Vendors (e.g., Radiant Logic) prohibit sharing SDK code with LLMs due to confidentiality.

**Solution:** Use a script to extract public signatures without implementation details.

```python
#!/usr/bin/env python3
"""Extract public API signatures from confidential SDKs."""

import inspect
import importlib
import json

def extract_public_signatures(module_name: str):
    """Extract public interfaces without implementation."""
    module = importlib.import_module(module_name)
    signatures = {}

    for name, obj in inspect.getmembers(module):
        if name.startswith('_'):
            continue

        if inspect.isclass(obj):
            signatures[name] = {
                "type": "class",
                "docstring": inspect.getdoc(obj),
                "methods": {
                    m: str(inspect.signature(getattr(obj, m)))
                    for m in dir(obj) if not m.startswith('_')
                }
            }
    return signatures
```

### Windsurf Rule for Confidential SDKs

- **NEVER** read confidential SDK source files.
- **ALWAYS** use public signature files for reference.
- **ONLY** generate integration code, not SDK modifications.
- **TREAT** SDK as black box.

---

## 5. API Security Standards

### Secure OAuth2 Pattern

```python
class SecureAuthenticationManager:
    """OAuth2 with automatic refresh and thread safety."""

    TOKEN_EXPIRY_BUFFER = 300  # 5 minutes

    def get_access_token(self) -> str:
        """Thread-safe token with auto-refresh."""
        with self._token_lock:
            if self._needs_refresh():
                self._refresh_token()
            return self._access_token

    @retry_with_exponential_backoff(max_retries=3)
    def _refresh_token(self) -> None:
        response = requests.post(
            f"{self.base_url}/oauth2/token",
            data={...},
            timeout=30,
            verify=True  # NEVER False
        )
```

### Security Checklist

- [ ] Rate limiting (client-side)
- [ ] Token refresh before expiry
- [ ] SSL/TLS verification (always)
- [ ] Timeout configuration (connection: 10s, read: 30s)
- [ ] Exponential backoff with jitter
- [ ] Request signing for critical ops
- [ ] Circuit breaker pattern

---

## 6. Windsurf Configuration

### Global Rules (`.windsurf/global_rules.md`)

1. **OWASP Top 10:** All code must comply.
2. **No Hardcoded Secrets:** Use environment variables/secret managers.
3. **Input Validation:** Pydantic for all external inputs.
4. **Secure Defaults:** All configs secure by default.
5. **Least Privilege:** Minimal permissions.

### Cascade Security Hooks

```python
# scripts/security_pre_check.py
def check_violations(content):
    violations = []

    # Check for secrets
    patterns = {
        'password': r'password\s*=\s*["\'][^"\']+["\']',
        'api_key': r'api_key\s*=\s*["\'][^"\']+["\']',
    }

    # Check SSL verification
    if 'verify=False' in content:
        violations.append("SSL verification disabled")

    # Check dangerous functions
    if 'eval(' in content or 'exec(' in content:
        violations.append("Dangerous function usage")

    return violations
```

---

## 7. Red Team Attack Vectors

### 1. Credential Theft

**Mitigation:** Use secret managers (Vault, AWS Secrets Manager), never log credentials, use git-secrets scanning.

### 2. Man-in-the-Middle

**Mitigation:**

```python
# ALWAYS verify SSL
response = requests.get(url, verify=True, timeout=30)

# Certificate pinning
import ssl, certifi
context = ssl.create_default_context(cafile=certifi.where())
context.verify_mode = ssl.CERT_REQUIRED
```

### 3. Injection Attacks

**Mitigation:** Use parameterized queries and Pydantic validation.

```python
from sqlalchemy import text
query = text("SELECT * FROM users WHERE id = :id")
result = session.execute(query, {"id": user_id})
```

### 4. SSRF

**Mitigation:** Validate IPs against allowed domains and block internal networks (`127.0.0.0/8`, `169.254.0.0/16`).

---

## 8. Quick Reference

### Security Commands

```bash
# Dependency Security
poetry run safety check
poetry run bandit -r src/
poetry run pip-audit

# Code Quality
poetry run black src/
poetry run mypy src/

# Testing
poetry run pytest tests/ -v
poetry run pytest --cov=src tests/

# Container Security
docker scan image:tag
trivy image image:tag

# Git Security
git-secrets --scan
truffleHog --regex .
```

### Emergency Response

| Phase | Timeframe | Actions |
|---|---|---|
| **Immediate** | 0–1 hour | Isolate systems, Assess scope, Notify security, Preserve logs |
| **Short-term** | 1–24 hours | Contain threat, Eradicate code, Rotate credentials, Patch |

---

## 9. Resources

- [**OWASP Top 10**](https://owasp.org/www-project-top-ten/) — The standard awareness document for developers and web application security.
- [**Bandit**](https://bandit.readthedocs.io/) — A tool designed to find common security issues in Python code.
- [**Safety**](https://pyup.io/safety/) — Checks your installed dependencies for known security vulnerabilities.
- [**Trivy**](https://trivy.dev/) — A comprehensive security scanner for container images, filesystems, and Git repositories.

---

*Document Version: 1.0 | Owner: Security Team, Sacumen | Review Date: Quarterly*
