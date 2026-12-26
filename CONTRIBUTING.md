# Contributing

Follow the [local setup](README.md#run-locally). Use a separate empty workspace. From the checkout with the virtual environment active, run these checks with Python and Node.js 22.

```sh
python -m pip install -r requirements.txt pytest
python -m pytest -q
node tests/ui.cjs
```

Use invented fixtures. Never include real bank responses, identifiers, screenshots of personal workspaces, secrets, exports or deployment configuration. Test a repeat import and the failure path when changing reconciliation. Include a dated [changelog](docs/CHANGELOG.md) entry and update setup instructions when behavior changes. See [Security](SECURITY.md) for sensitive reports.
