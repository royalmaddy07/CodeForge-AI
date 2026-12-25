# Streamlit Community Cloud deployment

## Publish the prepared branch

The web entry point is `streamlit_app.py`; use the branch that contains the `codeforge/` package. Dependencies are locked through `requirements.txt`. In Community Cloud select **New app**, deploy from GitHub, choose `royalmaddy07/CodeForge-AI`, the deployment branch, and `streamlit_app.py`. In **Advanced settings** select Python **3.14** and configure secrets before deploying.

## Access credentials

Create an application user locally:

```powershell
python scripts/create_user.py owner
```

The prompt does not echo the password. It prints a JSON mapping containing only a salted scrypt hash. Keep your password in a password manager. Use the entire JSON object as the single-quoted TOML string `CODEFORGE_USERS` below. Additional users can be included in the same JSON object; use a separate password for each.

```toml
GOOGLE_API_KEY = "your-google-api-key"
TUTOR_MODE = "gemini"
GEMINI_MODEL = "gemini-2.5-flash"
CODEFORGE_REQUIRE_AUTH = "true"
CODEFORGE_USERS = '{"owner":"paste-generated-scrypt-hash-here"}'
CODEFORGE_QUESTIONS_PER_DAY = "100"
CODEFORGE_GLOBAL_QUESTIONS_PER_DAY = "500"
CODEFORGE_UPLOADS_PER_DAY = "10"
```

Paste these into Community Cloud's **Secrets** field, never into a tracked file. Leave `TUTOR_DATA_DIR` unset; the app uses its writable `runtime/` directory. A local ignored `.streamlit/secrets.toml` may be used during development. Environment variables take precedence over Streamlit secrets.

## Verify after deployment

1. Open the `.streamlit.app` URL and confirm the sign-in form appears before any document controls.
2. Sign in with an application username/password. Upload a text-based PDF and select **[>] Index document**.
3. Ask a question and open **[+] SOURCES** to verify page citations.
4. Ask a follow-up, sign out, and confirm the workspace is no longer accessible without signing in.
5. Test a second configured user: reusing another user's conversation ID must still show a separate workspace.

## Storage and quotas

Community Cloud local disk is ephemeral. Conversations, indexes, and quota counters can be lost when the app restarts, rebuilds or moves. Do not promise durable storage on this host. Keep original PDFs and expect to re-upload after redeployment. For lasting storage and abuse counters across rebuilds, migrate to managed storage or a host with a persistent disk. Current SQLite/Chroma storage is designed for a single application instance.

Question limits are 10 per minute, configurable daily per-user and global limits. Uploads are capped at two per minute, configurable daily per-user and 50 globally per day. Reservations count attempts, including failures, and reset at UTC minute/day boundaries. Login attempts have separate per-username and global caps. These limits bound application actions, not exact tokens or provider billing. Set a provider-side billing/quota limit too. Administrators control the static user list; there is no public signup or password-reset service.

Legacy workspaces created before user-scoped identifiers were added are not automatically migrated. Re-upload notes into a newly authenticated workspace. Never disable authentication for an internet-accessible deployment. `CODEFORGE_REQUIRE_AUTH=false` is available for isolated local development and screenshot capture only.

## GitHub Actions and updates

The workflow in `.github/workflows/ci.yml` checks dependencies, runs tests and evaluation, and builds the container on pushes. Wait for the workflow to pass before using the app. Community Cloud follows the selected repository branch; pushing subsequent changes to that branch updates the app.

## Optional Docker deployment

`docker compose up --build -d` starts a local authenticated service with a persistent named volume. Copy `.env.example` to `.env`, add the API key and generated users JSON first. The compose file deliberately binds only to localhost. A server deployment needs HTTPS and a reverse proxy. `docker compose down` retains the volume; `down -v` deletes stored data.

Official references: [Community Cloud deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management), [Cloud limitations](https://docs.streamlit.io/deploy/streamlit-community-cloud/status).
