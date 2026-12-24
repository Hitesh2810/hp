# HP - Your Personal AI Companion

HP is a monorepo for a premium, voice-enabled personal AI operating system for web and Windows.

## Repository layout

- `apps/web` - Next.js 16, React, Tailwind, Framer Motion, React Three Fiber dashboard
- `apps/desktop` - Electron desktop shell with tray and secure preload IPC
- `apps/vscode-extension` - VS Code pairing and change-review commands
- `backend` - FastAPI API, SQLite development database, agent and integration foundations
- `local-agent` - Windows-only local agent API boundary
- `docs` - integration and security setup documentation

## Development

```powershell
Copy-Item .env.example .env
npm install
npm run dev:web
```

In another terminal:

```powershell
cd backend
py -m pip install -r requirements.txt
py -m pip install "sqlalchemy[asyncio]" pytest
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://localhost:3000`.

## Production database

Set `HP_DATABASE_URL` to a PostgreSQL async SQLAlchemy URL, for example:

```text
postgresql+asyncpg://user:password@localhost:5432/hp
```

Install `asyncpg` and run migrations before production use.

## Security setup

- Never commit `.env`.
- The frontend only receives integration status and public dashboard data.
- OAuth secrets remain server-side.
- Sending messages, email, calendar changes, code edits, terminal commands, and file deletion require Level 2/3 confirmation in the implementation policy.
- The Windows local agent is not exposed to the web app until paired and authenticated.
- The Apps screen shows read and write/edit capabilities separately; integrations stay unconfigured until a verified OAuth/API connection is implemented.
- Voice replies use the device's browser/Windows speech synthesis. The Voice screen includes a test-audio button and a replay button on each reply. Microphone recognition depends on browser support and permission; review transcripts before sending.
- Sensitive confirmations cannot be disabled in the UI.

## Google setup

Create a Google Cloud **Web application** OAuth client and enable the Google Calendar API and Gmail API. For local development, add `http://127.0.0.1:8000/api/v1/oauth/google/callback` as an authorized redirect URI and add your Google account as a test user if the consent screen is in testing mode. Configure `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI` in the root `.env`. Generate unique secrets for `HP_JWT_SECRET` and `HP_TOKEN_ENCRYPTION_KEY` (for the latter, run `py -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` from `backend`). Restart the API after changing `.env`; Google tokens are encrypted at rest and remain server-side.

Google Calendar uses the `calendar.events` scope to read and create events on the primary calendar. Gmail requests `gmail.readonly` to show the five newest inbox messages without changing them, and `gmail.send` to send one plain-text email. Connect each service from Apps and grant the requested Google permissions. HP can read the inbox on request and prepare a Meet or email from chat/voice, ask for missing details, and show a review; it only creates/sends after you explicitly confirm. Meet requests default to 30 minutes, and emails go to one recipient with no attachments. Revoking Google authorization for either service can disconnect the other; use Apps to reconnect afterward if needed.

The Calendar and Gmail integrations are local-device-only until HP has authenticated user sessions. Keep the API bound to loopback; do not expose it publicly. For deployment, use an HTTPS callback URI and implement user authentication before making Google integration endpoints remotely accessible.

## WhatsApp Business setup

Create a Meta app, enable the WhatsApp Cloud API, configure a phone number, webhook callback, verify token, and permissions. Set `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, and `WHATSAPP_VERIFY_TOKEN`. Personal WhatsApp is not represented as connected without a verified supported provider.

## Electron

```powershell
cd apps/desktop
npm install
npm start
```

The desktop package verifies the Electron runtime during installation and before launch. On Windows, if Electron's bundled ZIP extraction leaves an incomplete runtime, the package re-extracts the verified release archive with PowerShell. The web application must be running first unless `HP_WEB_URL` points to a deployed web URL.

## Tests

```powershell
cd backend
py -m pytest tests
```

```powershell
cd apps/web
npm run build
npm run lint
```
