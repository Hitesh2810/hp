# ⚡ HP — Human Productivity

\<div align="center">

\<img src="[https://readme-typing-svg.demolab.com?font=Fira+Code&weight=700&size=30&pause=1000&color=00D9FF&center=true&vCenter=true&width=850&lines=Welcome+to+HP.;Think+Smarter.+Work+Faster.;Your+Personal+AI+Assistant.;Intelligence+Meets+Productivity](https://readme-typing-svg.demolab.com?font=Fira+Code\&weight=700\&size=30\&pause=1000\&color=00D9FF\&center=true\&vCenter=true\&width=850\&lines=Welcome+to+HP.;Think+Smarter.+Work+Faster.;Your+Personal+AI+Assistant.;Intelligence+Meets+Productivity)." alt="HP animated introduction" />

### Your Personal AI-Powered Productivity Ecosystem

**One Platform. One Experience. Smarter Productivity.**

\<p>   \<img src="[https://img.shields.io/badge/AI-POWERED-00D9FF?style=for-the-badge&logo=openai&logoColor=white](https://img.shields.io/badge/AI-POWERED-00D9FF?style=for-the-badge\&logo=openai\&logoColor=white)" />   \<img src="[https://img.shields.io/badge/PLATFORM-WEB%20%26%20DESKTOP-7B61FF?style=for-the-badge&logo=electron&logoColor=white](https://img.shields.io/badge/PLATFORM-WEB%20%26%20DESKTOP-7B61FF?style=for-the-badge\&logo=electron\&logoColor=white)" />   \<img src="[https://img.shields.io/badge/STATUS-IN%20DEVELOPMENT-00C853?style=for-the-badge](https://img.shields.io/badge/STATUS-IN%20DEVELOPMENT-00C853?style=for-the-badge)" />   \<img src="[https://img.shields.io/badge/BUILT%20WITH-PASSION-FF4B91?style=for-the-badge&logo=heart&logoColor=white](https://img.shields.io/badge/BUILT%20WITH-PASSION-FF4B91?style=for-the-badge\&logo=heart\&logoColor=white)" /> \</p>

[Repository](https://github.com/Hitesh2810/hp) • [Features](#-features) • [Architecture](#-architecture) • [Setup](#-quick-setup) • [Developer](#-developer)

\</div>

---

## 🌌 About HP

**HP (Human Productivity)** is an AI-powered personal productivity assistant designed to bring everyday digital activities, intelligent assistance, and application automation into one unified ecosystem.

It combines a modern web interface, desktop application, backend services, and a secure Windows local agent to make digital workflows simpler and more efficient.

### 💫 Our Vision

> Technology should simplify human life, amplify creativity, and make productivity effortless.

---

## ✨ Features

| Feature                    | Capabilities                                                          |
| -------------------------- | --------------------------------------------------------------------- |
| 🤖 AI Assistant            | AI-powered interactions and productivity workflows                    |
| 🖥️ Desktop Integration    | Electron-based desktop application                                    |
| ⚙️ Windows Automation      | Launch applications and manage supported system functions             |
| 🌐 Browser Automation      | Search the web using Edge or Chrome                                   |
| 📁 File Management         | Search, count, create, move, and manage files through supported tools |
| 📊 System Monitoring       | View CPU, RAM, and system information                                 |
| 🔊 System Controls         | Volume, mute, and supported power actions                             |
| 📧 Gmail Integration       | Search emails and create drafts                                       |
| 📅 Google Calendar         | Read, create, update, and delete events with confirmation             |
| 🔐 Secure Pairing          | Authenticated Windows agent with device pairing                       |
| 🚨 Emergency Stop          | Pause and resume local automation                                     |
| 🔄 Real-Time Communication | REST API and WebSocket infrastructure                                 |

### 🪟 Windows Assistant

Examples of supported requests:

```text
Open Notepad
Open Microsoft Word
Open Excel
Open WhatsApp
Open Chrome and search for Facebook
Search the web for Windows 11 settings
Set volume to 30%
Show my CPU and RAM usage
Find my PDF documents
Count all images in my Pictures folder
```

Sensitive or disruptive operations require confirmation. File deletion uses the Windows Recycle Bin.

---

## 🧠 Architecture

HP follows a modular architecture connecting the frontend, backend, desktop application, local agent, and external services.

```mermaid
flowchart TB
    USER(["👤 User"])

    subgraph CLIENT["🌐 CLIENT LAYER"]
        WEB["React Web Application"]
        DESKTOP["Electron Desktop App"]
    end

    subgraph CORE["⚡ APPLICATION LAYER"]
        API["FastAPI Backend"]
        AUTH["Authentication & Pairing"]
        AI["AI Services"]
        WS["WebSocket"]
    end

    subgraph LOCAL["🖥️ LOCAL AUTOMATION"]
        AGENT["Windows Local Agent"]
        SYSTEM["System Controls"]
        FILES["File Operations"]
        BROWSER["Browser Automation"]
    end

    subgraph INTEGRATIONS["🔗 INTEGRATIONS"]
        GOOGLE["Google OAuth"]
        GMAIL["Gmail"]
        CALENDAR["Google Calendar"]
    end

    USER --> WEB
    USER --> DESKTOP
    WEB <--> API
    DESKTOP --> API
    API --> AUTH
    API --> AI
    API <--> WS
    API <--> AGENT
    AGENT --> SYSTEM
    AGENT --> FILES
    AGENT --> BROWSER
    API --> GOOGLE
    GOOGLE --> GMAIL
    GOOGLE --> CALENDAR
```

---

## 🛠️ Technology Stack

### Backend

\<p>
&#x20; \<img src="[https://skillicons.dev/icons?i=python,fastapi,sqlite](https://skillicons.dev/icons?i=python,fastapi,sqlite)" alt="Backend stack" />
\</p>

- Python
- FastAPI
- SQLAlchemy
- SQLite-compatible database configuration
- JWT Authentication
- REST API
- WebSocket

### Frontend & Desktop

\<p>
&#x20; \<img src="[https://skillicons.dev/icons?i=javascript,typescript,react,nextjs,html,css,electron](https://skillicons.dev/icons?i=javascript,typescript,react,nextjs,html,css,electron)" alt="Frontend and desktop stack" />
\</p>

- JavaScript
- TypeScript
- React
- Next.js
- HTML5 & CSS3
- Electron

### AI & Integrations

\<p>
&#x20; \<img src="[https://skillicons.dev/icons?i=openai,google](https://skillicons.dev/icons?i=openai,google)" alt="AI and integration stack" />
\</p>

- OpenAI API
- Google OAuth 2.0
- Gmail API
- Google Calendar API
- WhatsApp Business Cloud API integration configuration

### Development Tools

\<p>
&#x20; \<img src="[https://skillicons.dev/icons?i=git,github,vscode,docker,linux](https://skillicons.dev/icons?i=git,github,vscode,docker,linux)" alt="Development tools" />
\</p>

- Git & GitHub
- Visual Studio Code
- Docker
- Linux

---

## 🏗️ Project Structure

```text
HP/
│
├── apps/
│   ├── desktop/          # Electron desktop application
│   └── web/              # Web frontend
│
├── backend/              # FastAPI backend and integrations
│
├── local-agent/          # Authenticated Windows local agent
│
├── .env.example          # Environment template
├── README.md
└── ...
```

---

## 🚀 Quick Setup

### Requirements

- Python
- Node.js and npm
- Git

### Run locally

```bash
# Clone the repository
git clone https://github.com/Hitesh2810/hp.git
cd hp

# Configure environment
Copy-Item .env.example .env

# Install frontend dependencies and start the web app
cd apps/web
npm install
npm run dev
```

Configure the required backend and integration variables in `.env`. For the desktop application and Windows agent, install the Python requirements and launch the Electron app using the project's desktop configuration.

**Windows agent:** Pair your PC from **Settings → Windows local agent → Pair this Windows PC** after launching the application.

**Important:** Use either Electron-managed services or manually started backend/agent services. Do not run both modes on the same ports.

For Google services, configure the OAuth client and matching callback URI:

```text
http://127.0.0.1:8000/api/v1/oauth/google/callback
```

Never commit `.env`, API keys, OAuth secrets, or encryption keys.

---

## 🔌 API & Integrations

| Integration         | Purpose                             |
| ------------------- | ----------------------------------- |
| OpenAI API          | AI-related capabilities             |
| Google OAuth 2.0    | Secure Google account authorization |
| Gmail API           | Email search and draft creation     |
| Google Calendar API | Calendar management                 |
| WhatsApp Cloud API  | WhatsApp Business integration       |
| REST API            | Backend communication               |
| WebSocket           | Real-time communication             |

When the backend is running, API documentation is available at:

- **Swagger:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`

---

## 🔐 Security & Privacy

Security is an important part of HP's architecture.

- Authenticated communication between backend and local agent.
- Explicit Windows device pairing.
- JWT-based authentication configuration.
- Google OAuth 2.0 authorization.
- Encrypted OAuth token storage configuration.
- Environment-based secret management.
- Confirmation for sensitive operations.
- Emergency stop for local automation.
- Windows permissions and UAC remain in effect.

**Never expose credentials or private environment files in a public repository.**

---

## 🧪 Testing

The project includes backend, frontend, and local-agent tests.

Frontend checks:

```bash
npx tsc --noEmit
npm run lint
npm run build
```

Python tests:

```bash
python -m pytest
```

Run tests from the appropriate project directory and use a separate temporary database for backend tests.

---

## 🗺️ Development Roadmap

- [x] Web application foundation
- [x] FastAPI backend foundation
- [x] Electron desktop integration
- [x] Windows local-agent architecture
- [x] Device pairing and automation controls
- [x] Google OAuth integration foundation
- [x] Gmail and Calendar workflows
- [x] Supported Windows application and file operations
- [ ] Expanded AI assistant capabilities
- [ ] Advanced workflow automation
- [ ] More third-party integrations
- [ ] Enhanced analytics and personalization
- [ ] Production deployment

---

## 📸 Application Preview

\<div align="center">

### HP — Human Productivity

*Application screenshots and feature demonstrations will be showcased here as development progresses.*

| Dashboard   | AI Assistant |
| ----------- | ------------ |
| Coming soon | Coming soon  |

| Windows Integration | Connected Services |
| ------------------- | ------------------ |
| Coming soon         | Coming soon        |

\</div>

---

## 🌟 Why HP?

HP aims to bring multiple digital workflows together in one place.

- **Simplicity:** Reduce unnecessary application switching.
- **Intelligence:** Bring AI into everyday productivity.
- **Automation:** Simplify repetitive digital activities.
- **Connectivity:** Integrate useful external services.
- **Security:** Keep user control and permissions central.
- **Scalability:** Build a foundation for future capabilities.

---

## 👨‍💻 Developer

\<div align="center">

\<img src="[https://github.com/Hitesh2810.png](https://github.com/Hitesh2810.png)" width="140" alt="Developer GitHub avatar" />

### Hitesh Kumar S.

**Software Developer | AI & ML Enthusiast | Full-Stack Developer**

\<a href="[https://github.com/Hitesh2810](https://github.com/Hitesh2810)">
&#x20; \<img src="[https://img.shields.io/badge/GitHub-Hitesh2810-181717?style=for-the-badge&logo=github](https://img.shields.io/badge/GitHub-Hitesh2810-181717?style=for-the-badge\&logo=github)" alt="GitHub profile" />
\</a>

\<a href="[https://github.com/Hitesh2810/hp](https://github.com/Hitesh2810/hp)">
&#x20; \<img src="[https://img.shields.io/badge/Explore-HP%20Repository-00D9FF?style=for-the-badge&logo=github&logoColor=white](https://img.shields.io/badge/Explore-HP%20Repository-00D9FF?style=for-the-badge\&logo=github\&logoColor=white)" alt="Explore repository" />
\</a>

\</div>

---

## 🤝 Contributions

Contributions, ideas, and feedback are welcome.

1. Fork the repository.
2. Create a feature branch.
3. Commit your changes.
4. Open a pull request.

```bash
git checkout -b feature/your-feature
git add .
git commit -m "Add: your feature"
git push origin feature/your-feature
```

---

## ⭐ Support HP

If you find this project interesting, consider giving the repository a ⭐ on GitHub.

\<div align="center">

### ⚡ HP — Human Productivity

**Think Smarter. Work Faster. Achieve More.**

*Building a smarter way to work, one feature at a time.*

\</div>
