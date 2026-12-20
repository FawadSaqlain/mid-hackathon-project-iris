
# IRIS — Incident Response & Investigation System

<p align="center">
  <strong>An intelligent cybersecurity incident investigation and digital evidence management platform.</strong>
</p>

<p align="center">
  <a href="https://mid-hackathon-project-iris.vercel.app/">
    <img src="https://img.shields.io/badge/Live%20Demo-Visit%20IRIS-brightgreen?style=for-the-badge" alt="Live Demo">
  </a>
  <a href="https://github.com/FawadSaqlain/mid-hackathon-project-iris">
    <img src="https://img.shields.io/badge/GitHub-Repository-black?style=for-the-badge&logo=github" alt="GitHub Repository">
  </a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-Django-blue?style=flat-square&logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Database-PostgreSQL-336791?style=flat-square&logo=postgresql" alt="PostgreSQL">
  <img src="https://img.shields.io/badge/AI-RAG%20%7C%20LLM-purple?style=flat-square" alt="AI and RAG">
  <img src="https://img.shields.io/badge/Domain-Cybersecurity-red?style=flat-square" alt="Cybersecurity">
</p>

---

## 📑 Table of Contents

- [Project Overview](#-project-overview)
- [Project Screenshot](#-project-screenshot)
- [Live Demo](#-live-demo)
- [Demo Video](#-demo-video)
- [Key Features](#-key-features)
- [How IRIS Works](#-how-iris-works)
- [Technology Stack](#-technology-stack)
- [System Architecture](#-system-architecture)
- [AI Investigation Assistant](#-ai-investigation-assistant)
- [Security and Evidence Integrity](#-security-and-evidence-integrity)
- [Supported Evidence Formats](#-supported-evidence-formats)
- [Installation and Local Setup](#-installation-and-local-setup)
- [Environment Configuration](#-environment-configuration)
- [Database Setup](#-database-setup)
- [Running the Application](#-running-the-application)
- [Testing](#-testing)
- [Project Structure](#-project-structure)
- [Current Scope and Limitations](#-current-scope-and-limitations)
- [Future Improvements](#-future-improvements)
- [Hackathon and Acknowledgements](#-hackathon-and-acknowledgements)
- [Author](#-author)
- [License](#-license)

---

## 🚀 Project Overview

**IRIS (Incident Response & Investigation System)** is a cybersecurity-focused web application designed to support digital incident investigation, security log analysis, evidence management, and investigation reporting.

Security analysts often work with large amounts of logs, files, and digital evidence while trying to identify suspicious activities and understand the context of an incident.

IRIS brings important investigation workflows into one platform by combining deterministic security detection rules, structured investigation management, digital evidence integrity verification, and a Retrieval-Augmented Generation (RAG) powered AI investigation assistant.

The platform aims to make investigation workflows more organized, traceable, and accessible.

### 🎯 Project Objectives

- Simplify cybersecurity incident investigation workflows.
- Identify suspicious patterns in security logs using predefined detection rules.
- Organize incidents and their associated digital evidence.
- Preserve evidence integrity using SHA-256 hashing.
- Maintain evidence custody information.
- Allow investigators to ask questions about their investigation evidence using an AI assistant.
- Generate structured investigation reports.

---

## 📸 Project Screenshot

Here is a preview of the IRIS application:

<p align="center">
  <img
    src="https://github.com/user-attachments/assets/f87490aa-e599-4411-9c17-e3e8aa9275ba"
    alt="IRIS Application Front Page"
    width="936"
  >
</p>

---

## 🌐 Live Demo

Explore the deployed application:

**[🚀 Open IRIS Live Application](https://mid-hackathon-project-iris.vercel.app/)**

**[💻 View GitHub Repository](https://github.com/FawadSaqlain/mid-hackathon-project-iris)**

---

## 🎥 Demo Video

Watch the working demonstration of IRIS:

<p align="center">
  <a href="https://github.com/user-attachments/assets/99f059c7-efd8-42eb-bf6b-a972052e1fdd">
    <img
      src="https://github.com/user-attachments/assets/f87490aa-e599-4411-9c17-e3e8aa9275ba"
      alt="Watch IRIS Project Demo Video"
      width="750"
    >
  </a>
</p>

<p align="center">
  <a href="https://github.com/user-attachments/assets/99f059c7-efd8-42eb-bf6b-a972052e1fdd">
    ▶ Watch the IRIS Demo Video
  </a>
</p>

---

## ✨ Key Features

### 1. Security Log Analysis

IRIS analyzes supported security log data using predefined deterministic detection rules.

The detection engine includes five rule identifiers:

| Rule ID | Purpose |
|---|---|
| R01 | Rule-based security event detection |
| R02 | Rule-based security event detection |
| R03 | Rule-based security event detection |
| R04 | Rule-based security event detection |
| R05 | Rule-based security event detection |

### 2. Investigation Management

- Create and manage investigations.
- Organize investigation-related information.
- Associate evidence with investigations.
- Maintain user-level investigation ownership.
- Keep investigation records structured and accessible.

### 3. Digital Evidence Management

- Upload digital evidence files.
- Associate evidence with investigations.
- Store evidence in private object storage.
- Generate SHA-256 hashes for evidence integrity verification.
- Maintain evidence custody information.

### 4. AI-Powered Investigation Assistant

IRIS includes a Retrieval-Augmented Generation (RAG) assistant that helps investigators ask questions about their investigation evidence.

The assistant retrieves relevant investigation evidence and uses an LLM to generate investigation-aware responses.

### 5. Investigation Reports

Generate structured PDF investigation reports to support documentation and review.

### 6. Authentication and Access Control

- Supabase authentication integration.
- JWT-based identity validation.
- Django session management.
- User-specific investigation and evidence access.
- Server-side access enforcement.

---

## 🔄 How IRIS Works

The overall workflow follows these stages:

```mermaid
flowchart TD
    A["User Authentication"] --> B["Create Investigation"]
    B --> C["Upload Security Logs or Evidence"]
    C --> D["Evidence Storage"]
    D --> E["SHA-256 Integrity Hash"]
    E --> F["Security Log Analysis"]
    F --> G["Rule-Based Detection R01–R05"]
    G --> H["Investigation Results"]
    H --> I["RAG Investigation Assistant"]
    I --> J["Investigation Report"]
    J --> K["PDF Export"]
```

### Workflow Explanation

1. The user authenticates with the application.
2. An investigation is created.
3. Security logs and digital evidence are uploaded.
4. Evidence is stored in private object storage.
5. SHA-256 hashes are generated for integrity verification.
6. Supported log data is analyzed using predefined detection rules.
7. Investigation results are organized for review.
8. The RAG assistant retrieves relevant investigation evidence to answer questions.
9. A structured PDF report can be generated.

---

## 🛠 Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python |
| Backend Framework | Django |
| Database | PostgreSQL |
| Database and Storage Services | Supabase |
| Authentication | Supabase Auth, JWT |
| Evidence Storage | Supabase S3-compatible private storage |
| AI Integration | Groq API |
| LLM Integration | OpenAI-compatible Groq interface |
| Retrieval Architecture | Retrieval-Augmented Generation (RAG) |
| Embeddings | Local feature hashing; optional Hugging Face embeddings |
| Integrity Verification | SHA-256 |
| Reporting | PDF generation |
| Deployment | Vercel |

---

## 🏗 System Architecture

IRIS follows a modular architecture in which the Django backend coordinates authentication, investigation management, evidence processing, security analysis, and AI-assisted retrieval.

```mermaid
flowchart TB
    U["User / Investigator"]

    subgraph Frontend["Application Interface"]
        UI["IRIS Web Application"]
    end

    subgraph Backend["Django Backend"]
        AUTH["Authentication and Authorization"]
        INV["Investigation Management"]
        EVD["Evidence Management"]
        DET["Security Detection Engine"]
        RAG["RAG Investigation Module"]
        PDF["PDF Report Generator"]
    end

    subgraph Services["External and Storage Services"]
        SUPAUTH["Supabase Authentication"]
        DB[("Supabase PostgreSQL")]
        STORAGE["Private Object Storage"]
        GROQ["Groq LLM API"]
        HF["Optional Hugging Face Embeddings"]
    end

    U --> UI
    UI --> AUTH
    AUTH --> SUPAUTH
    AUTH --> INV
    INV --> DB
    INV --> EVD
    EVD --> STORAGE
    EVD --> DET
    DET --> DB
    INV --> RAG
    RAG --> DB
    RAG --> GROQ
    RAG -. Optional .-> HF
    INV --> PDF
```

### Main Components

- **Authentication:** Validates user identity and manages application sessions.
- **Investigation Module:** Handles investigation records and ownership.
- **Evidence Module:** Manages evidence metadata and private file storage.
- **Detection Engine:** Applies predefined security detection rules.
- **RAG Module:** Retrieves relevant evidence context and generates AI-assisted responses.
- **Reporting Module:** Produces structured PDF reports.

---

## 🤖 AI Investigation Assistant

One of the key components of IRIS is its RAG-based investigation assistant.

Instead of relying only on general LLM knowledge, the assistant uses retrieved investigation-related context to support its responses.

### RAG Workflow

```mermaid
flowchart TD
    A["Investigation Evidence"] --> B["Document Extraction"]
    B --> C["Text Processing"]
    C --> D["Chunking and Embeddings"]
    D --> E["Evidence Retrieval"]
    F["Investigator Question"] --> G["Query Processing"]
    G --> E
    E --> H["Relevant Context"]
    H --> I["Groq LLM"]
    I --> J["Investigation-Aware Response"]
```

### AI Configuration

- Primary model: `openai/gpt-oss-120b`
- Fallback model: `openai/gpt-oss-20b`
- LLM provider: Groq
- Retrieval architecture: RAG
- Default embedding approach: deterministic feature hashing
- Optional embedding model: `sentence-transformers/all-MiniLM-L6-v2` through Hugging Face hosted inference.

### Important RAG Details

The default local embedding approach uses deterministic feature hashing of words and adjacent word pairs. It is not a transformer-based semantic embedding model.

Hugging Face embeddings are an optional configuration and require a valid token and provider availability.

The RAG functionality is disabled by default unless explicitly enabled and correctly configured with the required API credentials.

### AI Safety Considerations

- The assistant is intended to support investigation, not replace human analysts.
- Retrieved evidence is treated as untrusted input.
- Instructions embedded in evidence should not override system or application instructions.
- The assistant is designed for read-only investigation assistance.
- Responses should be reviewed by an investigator before being used in formal decisions.

---

## 🔐 Security and Evidence Integrity

IRIS incorporates security-related controls to support trustworthy investigation workflows.

### SHA-256 Evidence Hashing

A SHA-256 hash is generated for evidence files to help verify file integrity.

A hash can be recalculated later and compared with the original hash to identify whether the file content has changed.

### Evidence Custody

Evidence custody information supports traceability of evidence handling during an investigation.

### Authentication and Authorization

- Supabase Auth provides identity authentication.
- JWT validation is used for identity verification.
- Django manages application sessions.
- Investigation and related records are restricted by ownership.
- Server-side checks enforce access restrictions.

### Private Evidence Storage

Uploaded evidence is stored using Supabase private S3-compatible object storage rather than relying on a local deployment filesystem.

---

## 📁 Supported Evidence Formats

The application supports evidence uploads in multiple formats. However, upload support and AI text extraction are different capabilities.

### Formats Supported by the RAG Text Extraction Pipeline

| Format | RAG Text Extraction |
|---|---|
| TXT | Supported |
| LOG | Supported |
| CSV | Supported |
| JSON | Supported |
| Text-based PDF | Supported |

### Other Evidence Formats

The application may retain other uploaded formats as evidence files and metadata, but they are not currently parsed by the RAG document loader.

Examples include:

- PNG
- JPG
- ZIP
- DOCX
- XLSX
- PCAP
- EVTX

> Uploading a file does not necessarily mean its contents are automatically analyzed by the AI assistant.

---

## 💻 Installation and Local Setup

Follow these steps to run IRIS locally.

### Prerequisites

Install the following:

- Python 3.11 or a compatible version supported by the project.
- Git.
- PostgreSQL or a configured Supabase PostgreSQL database.
- A Supabase project.
- Optional Groq API key for AI functionality.
- Optional Hugging Face token for hosted embeddings.

### 1. Clone the Repository

```bash
git clone https://github.com/FawadSaqlain/mid-hackathon-project-iris.git
```

### 2. Navigate to the Project

```bash
cd mid-hackathon-project-iris/iris_project
```

### 3. Create a Virtual Environment

**Windows PowerShell:**

```powershell
python -m venv .venv
```

Activate it:

```powershell
.venv\Scripts\Activate.ps1
```

**Linux / macOS:**

```bash
python -m venv .venv
source .venv/bin/activate
```

### 4. Install Dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the location expected by the Django settings.

Configure the required database, Supabase, authentication, and storage variables according to the project's settings and deployment guide.

Do not commit real credentials or API keys to GitHub.

### 6. Apply Database Migrations

```bash
python manage.py migrate
```

### 7. Create a Django Superuser (If Needed)

```bash
python manage.py createsuperuser
```

### 8. Start the Development Server

```bash
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

---

## ⚙ Environment Configuration

The application requires configuration for its database, authentication, and evidence storage services.

Depending on the enabled features, additional AI provider credentials may be required.

Typical configuration categories include:

| Configuration | Purpose |
|---|---|
| Django secret key | Application security |
| Django debug setting | Development/production behavior |
| Database URL | PostgreSQL connection |
| Supabase project URL | Supabase service connection |
| Supabase authentication configuration | User authentication and JWT validation |
| Supabase storage configuration | Private evidence storage |
| Groq API key | AI investigation assistant |
| RAG enabled setting | Enable or disable RAG |
| Hugging Face token | Optional hosted embeddings |

> **Important:** Use the exact environment variable names defined in `iris_project/iris_project/settings.py` and the project's deployment documentation. The table above describes configuration categories, not a guaranteed list of literal variable names.

### Security Recommendations

- Never commit `.env` files.
- Never expose service-role keys in frontend code.
- Keep API keys in server-side environment variables.
- Use production-safe Django settings.
- Use private storage for sensitive evidence.
- Apply appropriate database and storage permissions.

---

## 🗄 Database Setup

IRIS uses PostgreSQL for structured application data.

Supabase provides the configured PostgreSQL database and related services.

After configuring the database connection, apply migrations:

```bash
python manage.py migrate
```

To inspect migration status:

```bash
python manage.py showmigrations
```

---

## ▶ Running the Application

Start the Django development server:

```bash
python manage.py runserver
```

The application will normally be accessible at:

```text
http://127.0.0.1:8000/
```

For production deployment, configure the required environment variables and deployment settings according to the project's deployment guide.

**Live application:**

https://mid-hackathon-project-iris.vercel.app/

---

## 🧪 Testing

Run Django's test suite:

```bash
python manage.py test
```

Run Django system checks:

```bash
python manage.py check
```

Run deployment checks:

```bash
python manage.py check --deploy
```

> Test results and performance benchmarks should be reported only after executing the relevant tests in the target environment.

---

## 📂 Project Structure

The project is organized around Django application modules and supporting documentation.

```text
mid-hackathon-project-iris/
│
├── docs/
│
├── iris_project/
│   ├── manage.py
│   ├── iris_project/
│   │   └── settings.py
│   │
│   └── iris/
│       ├── authentication/
│       ├── rag/
│       ├── models.py
│       ├── views.py
│       └── tests.py
│
└── README.md
```

> This is a high-level overview. Refer to the repository for the complete and current file structure.

---

## ⚠ Current Scope and Limitations

IRIS is a developing cybersecurity investigation platform. Its current implementation has some important boundaries:

- Detection is based on predefined deterministic rules rather than a fully autonomous threat detection model.
- The RAG assistant depends on supported text extraction formats.
- Image, archive, packet capture, and event-log files are not automatically parsed by the current RAG document loader.
- Default local embeddings use feature hashing rather than transformer-based semantic embeddings.
- Optional hosted embeddings depend on external provider availability and valid credentials.
- AI-generated responses require human review.
- RAG is disabled by default and must be explicitly configured.
- Email confirmation, OTP-based authentication, and self-service password recovery are outside the current authentication scope.

These limitations define the current implementation and provide opportunities for future development.

---

## 🔮 Future Improvements

Potential future enhancements include:

- More advanced security detection rules.
- Integration with threat intelligence sources.
- Automated log correlation.
- Expanded PCAP and EVTX parsing.
- Improved document extraction for additional evidence formats.
- Advanced semantic search and embedding options.
- Investigation timelines and visual analytics.
- More comprehensive audit trails.
- Enhanced reporting and export functionality.
- Automated security testing and performance benchmarking.

---

## 🤝 Hackathon and Acknowledgements

IRIS was developed as part of the **Pak Angels, HEC-NCEAC and PEC Generative & Agentic AI Training Program — Mid-Term Hackathon**.

The project reflects practical exploration of Generative AI, Retrieval-Augmented Generation, cybersecurity, and digital investigation workflows.

Special thanks to the organizations and communities involved in supporting the learning and innovation ecosystem:

- **Pak Angels**
- **HEC-NCEAC**
- **Pakistan Engineering Council (PEC)**
- **ASPIRE Pakistan**
- **iCodeGuru**

Thank you to the mentors, organizers, trainers, and participants contributing to this learning experience.

---

## 👨‍💻 Author

**Muhammad Fawad Saqlain**

Software Engineering Graduate | Python | Django | AI & Generative AI | Cybersecurity

<p>
  <a href="https://github.com/FawadSaqlain">
    <img src="https://img.shields.io/badge/GitHub-FawadSaqlain-black?style=flat-square&logo=github" alt="GitHub">
  </a>
  <a href="https://www.linkedin.com/in/fawad-saqlain-software-engineer/">
    <img src="https://img.shields.io/badge/LinkedIn-Connect-blue?style=flat-square&logo=linkedin" alt="LinkedIn">
  </a>
  <a href="https://fawadsaqlain.github.io/portfolio/">
    <img src="https://img.shields.io/badge/Portfolio-Visit-green?style=flat-square" alt="Portfolio">
  </a>
</p>

---

## 📄 License

No open-source license has currently been specified for this repository.

Unless a license is added, all rights remain with the copyright holder. Please contact the author before redistributing or reusing the project.

---

<p align="center">
  <strong>IRIS — Bringing structure, integrity, and AI assistance to digital incident investigations.</strong>
</p>

<p align="center">
  Made with dedication for cybersecurity and Generative AI innovation.
</p>
