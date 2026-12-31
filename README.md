# ⚡ HP — Human Productivity

<div align="center">

<img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=28&pause=1000&color=00D9FF&center=true&vCenter=true&width=800&lines=Welcome+to+HP.;Think+Smarter.+Work+Faster.;Your+Personal+Productivity+Ecosystem.;Intelligence+Meets+Productivity." alt="Animated HP Introduction" />

### Your Personal AI-Powered Productivity Ecosystem

**One Platform. One Experience. Limitless Possibilities.**

<p>
  <img src="https://img.shields.io/badge/AI-POWERED-00D9FF?style=for-the-badge&logo=openai&logoColor=white" />
  <img src="https://img.shields.io/badge/PLATFORM-WEB-7B61FF?style=for-the-badge&logo=googlechrome&logoColor=white" />
  <img src="https://img.shields.io/badge/STATUS-IN%20DEVELOPMENT-00C853?style=for-the-badge" />
  <img src="https://img.shields.io/badge/BUILT%20WITH-PASSION-FF4B91?style=for-the-badge&logo=heart&logoColor=white" />
</p>

<p>
  <a href="https://github.com/Hitesh2810/hp">Repository</a> •
  <a href="#-features">Features</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-installation">Installation</a> •
  <a href="#-developer">Developer</a>
</p>

</div>

---

## 🌌 01. About HP

**HP (Human Productivity)** is a modern productivity platform designed to bring intelligent workflows, AI capabilities, and connected services into one unified digital environment.

The goal is simple: reduce complexity, eliminate unnecessary application switching, and create a smarter way to manage everyday digital activities.

HP is being developed as a centralized ecosystem combining web technologies, backend services, authentication, and external integrations.

### 💫 Our Vision

> Technology should simplify human life, amplify creativity, and make productivity effortless.

We envision a future where intelligent technology works alongside people to help them achieve more with less effort.

---

## ✨ 02. Features & Capabilities

| Feature | Description |
|---|---|
| 🤖 AI Integration | Foundation for AI-powered productivity capabilities. |
| 🔐 Authentication | JWT-based authentication configuration. |
| 🌐 Google OAuth | Google account authorization integration. |
| 💬 WhatsApp Integration | WhatsApp Business Cloud API configuration. |
| ⚡ REST API | Backend communication through structured API endpoints. |
| 🔄 WebSocket | Real-time communication infrastructure. |
| 🗄️ Database | SQLAlchemy-compatible database configuration. |
| 🧩 Modular Design | Organized application architecture. |
| ⚙️ Environment Configuration | Centralized configuration through environment variables. |

---

## 🧠 03. Architecture

HP follows a modular application architecture designed to connect frontend interfaces with backend services and external integrations.

```mermaid
flowchart TB
    U(["👤 USER"])

    subgraph FRONTEND["🌐 PRESENTATION LAYER"]
        WEB["HP Web Application"]
        UI["User Interface"]
    end

    subgraph BACKEND["⚡ APPLICATION LAYER"]
        API["REST API"]
        AUTH["Authentication"]
        SERVICES["Application Services"]
        WS["WebSocket"]
    end

    subgraph DATA["🗄️ DATA LAYER"]
        DB[("Database")]
        CONFIG["Environment Configuration"]
    end

    subgraph INTEGRATIONS["🔗 EXTERNAL SERVICES"]
        AI["AI / OpenAI API"]
        GOOGLE["Google OAuth"]
        WA["WhatsApp Cloud API"]
    end

    U --> WEB
    WEB --> UI
    UI --> API
    API --> AUTH
    API --> SERVICES
    API <--> WS
    SERVICES --> DB
    SERVICES --> CONFIG
    SERVICES --> AI
    SERVICES --> GOOGLE
    SERVICES --> WA
    WS <--> WEB
```

*Architecture overview: integrations and capabilities depend on their respective implementation and configuration.*

---

## 🛠️ 04. Technology Stack

### Backend Technologies

<p>
  <img src="https://skillicons.dev/icons?i=python,fastapi,sqlite" alt="Backend Technologies"/>
</p>

- Python
- FastAPI
- SQLAlchemy
- SQLite-compatible database configuration
- JWT authentication
- REST API
- WebSocket communication

### Frontend Technologies

<p>
  <img src="https://skillicons.dev/icons?i=javascript,typescript,react,nextjs,html,css" alt="Frontend Technologies"/>
</p>

- JavaScript
- TypeScript
- React
- Next.js
- HTML5
- CSS3

### AI & Integrations

<p>
  <img src="https://skillicons.dev/icons?i=openai,google" alt="AI and Integrations"/>
</p>

- OpenAI API
- Google OAuth 2.0
- WhatsApp Business Cloud API

### Development Tools

<p>
  <img src="https://skillicons.dev/icons?i=git,github,vscode,docker,linux" alt="Development Tools"/>
</p>

- Git
- GitHub
- Visual Studio Code
- Docker
- Linux

---

## 🏗️ 05. Project Organization

The repository contains the web application and supporting backend components.

```text
HP/
│
├── apps/
│   ├── desktop/       Electron desktop shell
│   └── web/           React / Next.js frontend
│
├── backend/           FastAPI API and Google integrations
├── local-agent/       Authenticated Windows tools
├── .env.example
├── README.md
```

The desktop shell starts the API and local agent. The web frontend is started separately in development.

---

## 🚀 06. Installation & Setup

Follow these instructions to set up HP locally.

### Prerequisites

Make sure you have:

- Python 3.10+
- Node.js and npm
- Git
- A code editor such as Visual Studio Code

### Step 1 — Clone the Repository

```bash
git clone https://github.com/Hitesh2810/hp.git
```

Navigate into the project:

```bash
cd hp
```

### Step 2 — Configure Environment Variables

Create a local environment file using the example template.

**Windows PowerShell**

```powershell
Copy-Item .env.example .env
```

**Linux / macOS**

```bash
cp .env.example .env
```

Configure the required variables in your local `.env` file.

```env
# ==========================
# WEB CONFIGURATION
# ==========================

NEXT_PUBLIC_HP_API_URL=http://127.0.0.1:8000
NEXT_PUBLIC_HP_WS_URL=ws://127.0.0.1:8000

# ==========================
# BACKEND CONFIGURATION
# ==========================

HP_DATABASE_URL=sqlite+aiosqlite:///./hp.db
HP_JWT_SECRET=generate-a-unique-random-value-at-least-32-characters
HP_OPENAI_API_KEY=your-openai-api-key
HP_OPENAI_MODEL=gpt-4o-mini

# ==========================
# GOOGLE OAUTH
# ==========================

GOOGLE_CLIENT_ID=your-google-client-id
GOOGLE_CLIENT_SECRET=your-google-client-secret

GOOGLE_REDIRECT_URI=http://127.0.0.1:8000/api/v1/oauth/google/callback

# ==========================
# APPLICATION CONFIGURATION
# ==========================

HP_WEB_APP_URL=http://localhost:3000
HP_TOKEN_ENCRYPTION_KEY=generate-a-fernet-key-see-below

# ==========================
# WHATSAPP BUSINESS API
# ==========================

WHATSAPP_TOKEN=your-whatsapp-token
WHATSAPP_PHONE_NUMBER_ID=your-phone-number-id
WHATSAPP_VERIFY_TOKEN=your-verification-token
```

**Security Notice:** Never upload your real `.env` file, API keys, OAuth credentials, or encryption keys to GitHub.

Generate unique local secrets rather than using the placeholders above. After installing the backend dependencies, create a JWT secret with `python -c "import secrets; print(secrets.token_urlsafe(48))"` and a token-encryption key with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Keep both private and back up the encryption key securely; existing encrypted OAuth tokens cannot be decrypted if it is lost.

### Step 3 — Backend Setup

Open a terminal and navigate to the backend directory.

```bash
cd backend
```

Create a Python virtual environment:

```bash
python -m venv ..\.venv
```

Activate it.

**Windows PowerShell:**

```powershell
..\.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
source ../.venv/bin/activate
```

Install backend and Windows-agent dependencies into the same Python environment:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r ..\local-agent\requirements.txt
```

Start the backend from `backend` using its actual application entry point:

```powershell
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Step 4 — Frontend Setup

Open another terminal:

```bash
cd apps/web
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Open the application in your browser:

```text
http://localhost:3000
```

### Windows local assistant

The local Windows agent is an authenticated, loopback-only service. The Electron shell starts the API and agent on `127.0.0.1` (ports `8000` and `8765`) and generates a shared in-memory token; it does not require saving that token in `.env`. In development, install the Python dependencies into an environment and point Electron at that interpreter:

```powershell
# From the repository root; skip if you already created and populated a Python environment.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r local-agent\requirements.txt

# Start the web app in one terminal.
Set-Location apps\web
npm install
npm run dev
```

In another terminal, launch the desktop shell (it starts the API and local agent). Keep the web app running:

```powershell
Set-Location D:\hk\apps\desktop
$env:HP_PYTHON_EXECUTABLE = "D:\hk\.venv\Scripts\python.exe"
npm install
npm start
```

If the repository is in a different folder, adjust the two absolute paths. On first launch, open **Settings → Windows local agent → Pair this Windows PC** and approve the pairing prompt. The UI then shows pairing, system status, authorized folders, and recent audit entries. Use **Emergency stop automation** to stop local-agent requests; use **Resume automation** to re-enable them. Unpairing requires confirmation. The optional Electron tray menu reports service status; the app does not register itself to start with Windows.

For a manual agent/API run instead of Electron, use the same unpredictable token value in both terminals. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"`, then paste that value in place of `<same-token>` below:

```powershell
# Terminal 1
$env:HP_LOCAL_AGENT_TOKEN = "<same-token>"
Set-Location D:\hk\local-agent
python -m uvicorn main:app --host 127.0.0.1 --port 8765

# Terminal 2
$env:HP_LOCAL_AGENT_TOKEN = "<same-token>"
Set-Location D:\hk\backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run the web app as shown above. Pair from its Settings page. Do not start Electron at the same time as manually launched services on those ports. `GET http://127.0.0.1:8765/health` reports service health, not authorization; local tools require both a valid token and an explicitly paired device. Windows ACLs and UAC remain in force. To limit file scope, set `HP_AUTHORIZED_DIRS` to one or more approved folder paths separated by semicolons before starting the agent; otherwise mounted drives are considered and normal Windows access checks apply. Destructive or disruptive operations require confirmation; file deletion uses the Recycle Bin.

### Connect Google services

Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `HP_JWT_SECRET` (a unique value of at least 32 characters), and `HP_TOKEN_ENCRYPTION_KEY` in the local `.env`. Configure the same redirect URI in the Google OAuth client, start HP, and connect Gmail or Google Calendar from **Apps**. Gmail draft creation requires the `gmail.compose` scope; if Gmail was authorized before that scope was added, disconnect and authorize it again. Google actions are available only after a successful OAuth connection. Sending email, event changes, and deletion require explicit confirmation.

---

## 🧪 Windows testing guide and current limits

### Automated checks

From the repository root:

```powershell
Set-Location apps\web
npx tsc --noEmit
npm run lint
npm run build

Set-Location D:\hk\backend
$env:HP_DATABASE_URL = "sqlite+aiosqlite:///C:/Users/$env:USERNAME/AppData/Local/Temp/hp-tests.db"
$env:HP_JWT_SECRET = "development-only-change-me"
..\.venv\Scripts\python.exe -m pytest tests -q

Set-Location D:\hk
.\.venv\Scripts\python.exe -m pytest local-agent\tests\test_agent.py -q
```

Use a temporary database path for tests; do not point test commands at an existing user database.

### Real-world smoke test

1. Start HP using the steps above, pair the device, and confirm the dashboard reports the agent as **Paired**.
2. In chat, try **“Open Notepad”**, **“Set volume to 30%”**, **“Show my CPU and RAM usage”**, **“Count all images in my Pictures folder”**, and **“Find my PDF documents”**. These commands invoke registered tools; results may be partial when Windows denies access to a folder.
3. In Settings, use file search and folder creation on a test folder; verify the resulting path before using move or delete operations. Confirm the prompt before any state-changing operation.
4. Try **“Search the web for Windows 11 accessibility settings”** or **“Open Chrome and search for Facebook”**. Browser automation uses Edge by default, or Chrome when requested; it opens a separate browser session rather than reusing an existing profile.
5. Connect Google services in Apps, then verify inbox search/drafting and calendar read/create/update/delete. Check that drafts remain unsent and consequential actions wait for confirmation.
6. Test sleep, shutdown, and restart only when ready to interrupt the machine; each requires confirmation. Test **Emergency stop automation**, verify local tools report that automation is stopped, then resume.

The present implementation is incremental, not unrestricted OS control. Text chat can resolve installed Start-menu applications, lock, volume/mute, metrics, file count/search/folder, browser searches, and confirmation-required power requests. File move/rename/delete and broader window controls are available only where exposed as explicit UI/API tools, not as arbitrary natural-language shell execution. Browser form submission/downloads have confirmation gates. Gmail attachment downloading, fully autonomous multi-step planning/history, full UI Automation coverage, wake-word/always-listening voice, and complete task-progress reporting are not implemented. Browser speech APIs, microphone availability, OAuth configuration, and Windows device capabilities can affect real-world behavior. Check the UI status/error message when a requested capability is unavailable; no action bypasses Windows security or UAC.

---

## 🔌 07. API & Integrations

HP is designed to communicate with external services through modular backend integrations.

| Service | Purpose |
|---|---|
| OpenAI API | AI-related application capabilities |
| Google OAuth 2.0 | Google account authorization |
| WhatsApp Cloud API | WhatsApp Business integration |
| REST API | Application data communication |
| WebSocket | Real-time communication |

### API Documentation

When the FastAPI backend is running, interactive API documentation can be accessed at:

```text
http://127.0.0.1:8000/docs
```

Alternative documentation:

```text
http://127.0.0.1:8000/redoc
```

---

## 🔐 08. Security & Privacy

Security is a fundamental consideration in the HP development process.

Key security considerations include:

- Environment-based credential management.
- JWT authentication configuration.
- OAuth 2.0 authorization.
- Backend endpoint protection.
- Token encryption configuration.
- Secure handling of API credentials.
- Separation of configuration and application source code.

**Never expose sensitive credentials in public repositories.**

---

## 🗺️ 09. Development Roadmap

The following roadmap represents planned development milestones.

- [x] Initial repository structure
- [x] Backend and frontend foundations
- [x] Environment configuration
- [x] Google OAuth integration foundations
- [x] REST API architecture
- [ ] Complete AI assistant experience
- [ ] Advanced productivity dashboard
- [ ] Expanded automation capabilities
- [ ] Additional third-party integrations
- [ ] Advanced analytics and insights
- [ ] Comprehensive testing
- [ ] Production deployment
- [ ] Enhanced personalization

---

## 📸 10. Application Preview

The application screenshot gallery will be updated as development progresses.

**Planned showcase:**

| Dashboard | AI Assistant |
|---|---|
| Application dashboard preview | AI assistant preview |

| Integrations | Settings |
|---|---|
| Integration management preview | Configuration preview |

*Actual application screenshots will be added here.*

---

## 🌟 11. Why HP?

Traditional productivity workflows often require switching between different platforms, managing disconnected information, and repeating manual tasks.

HP aims to bring these experiences closer together.

**Our principles:**

- Simplicity — Keep workflows easy to understand.
- Intelligence — Integrate AI where it adds practical value.
- Connectivity — Bring different services together.
- Security — Protect application data and credentials.
- Scalability — Build a modular foundation for future growth.

---

## 🔮 12. Future Possibilities

HP is designed with room to evolve.

Future development possibilities include:

- Intelligent personal assistance.
- Workflow automation.
- Context-aware productivity.
- Unified communication.
- Personalized dashboards.
- Smart notifications.
- AI-powered insights.
- Cross-platform experiences.

These are development goals, not claims of currently available functionality.

---

## 👨‍💻 13. Developer

<div align="center">

<img src="https://github.com/Hitesh2810.png" width="140" alt="Hitesh Kumar GitHub Avatar"/>

### Hitesh Kumar S.

**Software Developer | AI & ML Enthusiast | Full-Stack Developer**

<p>
  <a href="https://github.com/Hitesh2810">
    <img src="https://img.shields.io/badge/GitHub-Hitesh2810-181717?style=for-the-badge&logo=github" />
  </a>
</p>

</div>

---

## 🤝 14. Contributions

Contributions, suggestions, and feedback are welcome.

To contribute:

1. Fork this repository.
2. Create a feature branch.
3. Make your changes.
4. Commit your changes.
5. Submit a pull request.

```bash
git checkout -b feature/your-feature
git add .
git commit -m "Add: your feature"
git push origin feature/your-feature
```

---

## ⭐ 15. Support HP

