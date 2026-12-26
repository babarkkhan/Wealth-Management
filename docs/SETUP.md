# Operating Maal

The [quick start](../README.md#run-locally) runs a single-owner server on loopback. Use the Python executable from that virtual environment for all commands below. Keep at least 512 MiB free for writes. Stop Maal before moving the workspace, restoring files or upgrading. One process may write to a workspace at a time.

- To change the port, run `python run.py --port 8877` and open the exact address printed.
- To replace a forgotten local password, run `python run.py --reset-password` from a trusted interactive terminal as the same OS user. Restarting ends existing sessions.
- To isolate a workspace, set `MAAL_HOME` to an absolute directory outside the Git checkout before starting. Use a separate empty directory for tests. Always run with the same setting to reopen it.
- On Windows the default is `%USERPROFILE%\.maal`. On macOS and Linux it is `$HOME/.maal`. Use a private OS account, owner-only file permissions and disk encryption. Do not share or sync a live folder.

## Backups

1. Stop the process with Ctrl+C. Back up the workspace files, including all `.enc` files and `login.hash` if present, into protected storage. Keep the matching `master.key` in a separate secure backup. Do not commit any of these files.
2. The password controls login. **Anyone with both the key and encrypted files can read them.** Changing your password cannot recover a lost key. `maal.enc` holds the ledger. `simplefin.enc` can restore bank access. Protect optional integration files just as carefully.
3. To restore, copy the files and matching key into a private, empty directory, set `MAAL_HOME` to it, and start Maal. Preserve the original until you have checked balances and transaction counts. For a restore drill, isolate the copy from the network to avoid extra provider requests. Never run two copies of the same feed concurrently.

## Remote access

The local URL works only on the same computer. For phone access, use a server you control with a dedicated HTTPS origin. This advanced mode requires an **existing trusted authentication proxy**. Do not forward the local login port to a network or expose it with a tunnel.

1. On the same host, configure TLS and an identity-aware reverse proxy such as Nginx with [OAuth2 Proxy](https://oauth2-proxy.github.io/oauth2-proxy/next/configuration/integrations/nginx/). Configure the identity provider, callback and owner allowlist in the proxy. Require a verified email. Serve sign-out at `/oauth2/sign_out`.
2. Set the following environment variables for the Maal process through your service's secret manager. Use a fresh random secret, for example the output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` on the server. Keep that output private.

| Setting | Required value |
| --- | --- |
| `MAAL_WEB_ORIGIN` | Exact HTTPS origin, for example `https://finance.example.com` without a trailing slash |
| `MAAL_WEB_OWNER` | The single verified email address allowed to use the workspace |
| `MAAL_WEB_SECRET` | Random ASCII secret shared only between the proxy and Maal, at least 32 characters |
| `MAAL_HOME` | Private persistent directory owned by the service user |

3. Run `python run.py --proxy` with that environment. Keep the backend bound to loopback. Route authenticated requests to `http://127.0.0.1:8767`. Set the upstream Host to the public hostname including any non-default port. Preserve the browser's Origin. **Overwrite** any client-supplied `X-Auth-Request-Email` with the verified email and `X-Maal-Proxy-Key` with the server-side secret. Never log these headers, request bodies or cookies. Keep all application routes protected.
4. Before adding records, check that signed-out and wrong-account visitors cannot access `/api/state`, confirm that the owner can sign in, and test sign-out. Use the HTTPS URL on your phone. Choose Install Maal or the browser's Add to Home Screen option where available. The server must remain reachable.

## Optional services

- [SimpleFIN Bridge](SIMPLEFIN.md) retrieves account information. The bank feed and its connectivity provider process the accounts you authorize.
- Under Investments, supply only **paper** keys for [Alpaca](https://app.alpaca.markets/) if you want IEX prices for visible symbols. Prices may differ from other feeds. See [investment imports](INVESTMENTS.md).
- OpenAI review can send cleaned merchant or security labels, direction, category evidence and counts. Labels may still be identifying. Review the disclosure before enabling automatic categorization. It uses your project's billing. `MAAL_AI_MODEL` can override the default model.
- Optional metals updates request commodity prices from Gold API. Leave external features disconnected if you want to work from manual records only.
