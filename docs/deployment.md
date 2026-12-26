# Streamlit Community Cloud deployment

## Publish the prepared branch

The web entry point is `streamlit_app.py`; use the branch that contains the `codeforge/` package. Dependencies are locked through `requirements.txt`. In Community Cloud select **New app**, deploy from GitHub, choose `royalmaddy07/CodeForge-AI`, the deployment branch, and `streamlit_app.py`. In **Advanced settings** select Python **3.14** and configure secrets before deploying.

## Application settings

The application requires no account or sign-in. Recruiters can explore the included notes or upload their own PDFs. Configure the server-side API key and usage limits:

```toml
GOOGLE_API_KEY = "your-google-api-key"
TUTOR_MODE = "gemini"
GEMINI_MODEL = "gemini-2.5-flash"
CODEFORGE_PUBLIC_ACCESS = "true"
CODEFORGE_GUEST_DAILY_LIMIT = "50"
CODEFORGE_QUESTIONS_PER_DAY = "100"
CODEFORGE_GLOBAL_QUESTIONS_PER_DAY = "500"
CODEFORGE_UPLOADS_PER_DAY = "10"
```

Paste these into Community Cloud's **Secrets** field, never into a tracked file. Leave `TUTOR_DATA_DIR` unset; the app uses its writable `runtime/` directory. A local ignored `.streamlit/secrets.toml` may be used during development. Environment variables take precedence over Streamlit secrets.

## Verify after deployment

1. Open the `.streamlit.app` URL and confirm the sample notes and question input appear without a sign-in form.
2. Select **[>] Upload your own documents**. Upload a PDF, DOCX, text file, image, or video and select **[>] Index document**.
3. Ask a question and open **[+] SOURCES** to verify page/section/image/video-time citations. Images, scans, and videos need Gemini mode and a valid server API key.
4. Ask a follow-up and use **[+] New conversation** to open a fresh document workspace.
5. Open a separate browser session: reusing another session's conversation ID must still show a separate workspace.

## Storage and quotas

Community Cloud local disk is ephemeral. Conversations, indexes, and quota counters can be lost when the app restarts, rebuilds or moves. Do not promise durable storage on this host. Keep original PDFs and expect to re-upload after redeployment. For lasting storage and abuse counters across rebuilds, migrate to managed storage or a host with a persistent disk. Current SQLite/Chroma storage is designed for a single application instance.

Question limits are 10 per minute, configurable daily per-browser-session and global limits. Uploads are capped at two per minute, configurable daily per-browser-session and 50 globally per day. The sample workspace allows five questions per browser session and a shared daily allowance controlled by `CODEFORGE_GUEST_DAILY_LIMIT`. Reservations count attempts, including failures, and reset at UTC minute/day boundaries. These limits bound application actions, not exact tokens or provider billing. Set a provider-side billing/quota limit too.

Streamlit accepts uploads up to 50 MB; ingestion enforces 10 MB for documents/images and 50 MB for videos. Videos are capped at three minutes and processed in 30-second windows. PDFs are capped at 200 pages with 20 visual/scanned pages per upload. Word files require `.docx`; legacy `.doc` must be converted. `imageio-ffmpeg` supplies the FFmpeg executable on supported Windows/Linux hosts; no apt package is needed on Community Cloud. Media extraction uses the existing `GOOGLE_API_KEY` and `GEMINI_MODEL`. Pin and install both `requirements-runtime.txt` dependencies and the updated lock through `requirements.txt` when deploying. Community Cloud watches the top-level `requirements.txt`; list newly added hosted dependencies there too, so updates to an included lock file do not leave the existing environment unchanged. Confirm the deployment logs show the new packages being installed. Synthetic live checks are available through `python scripts/multimodal_smoke.py`.

Upload workspaces use a random browser-session identifier. Conversation IDs reopen history only within that session; a new browser connection cannot restore earlier workspaces. Documents and conversations remain stored on the server until removed by the operator. Previously authenticated workspaces are not automatically migrated; re-upload documents. The old `CODEFORGE_REQUIRE_AUTH` and `CODEFORGE_USERS` settings no longer control application access and can be removed from deployment secrets. Set `CODEFORGE_PUBLIC_ACCESS=false` to start directly in the upload workspace.

## GitHub Actions and updates

The workflow in `.github/workflows/ci.yml` checks dependencies, runs tests and evaluation, and builds the container on pushes. Wait for the workflow to pass before using the app. Community Cloud follows the selected repository branch; pushing subsequent changes to that branch updates the app.

## Optional Docker deployment

`docker compose up --build -d` starts a local service with a persistent named volume. Copy `.env.example` to `.env` and add the API key first. The compose file deliberately binds only to localhost. A server deployment needs HTTPS and a reverse proxy. `docker compose down` retains the volume; `down -v` deletes stored data.

Official references: [Community Cloud deployment](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy), [Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management), [Cloud limitations](https://docs.streamlit.io/deploy/streamlit-community-cloud/status).
