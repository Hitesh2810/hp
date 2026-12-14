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

Create a Google Cloud OAuth desktop/web client and enable Gmail and Google Calendar APIs. Add the client ID and secret plus an HTTPS production redirect. A connection is only reported as connected after Google's OAuth token and account API response are verified.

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
