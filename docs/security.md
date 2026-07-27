# Security

The repository uses GitHub Actions for:

- Ruff
- Bandit
- pip-audit
- Gitleaks
- Trivy

Secrets are stored as environment variables and are never committed into source control.
