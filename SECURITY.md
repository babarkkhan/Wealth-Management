# Security

Use a private OS account and follow the [setup and backup guide](docs/SETUP.md). Keep the server on loopback. The optional HTTPS mode depends on a correctly configured identity proxy. The app has one owner and has not undergone an independent security audit.

Treat workspace files, encryption keys, exports, tokens, logs and provider responses as sensitive. Amount masking leaves descriptions and account labels visible. Use a fresh workspace with fictional examples for screenshots.

For a suspected vulnerability, use GitHub's private vulnerability reporting option if available. Otherwise request a private contact channel without posting details. Never include credentials or financial data. If a connector secret was exposed, revoke it at the provider and issue a replacement.
