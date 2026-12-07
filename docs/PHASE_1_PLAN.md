# Phase 1 — ECU AI Course Assistant

Project 20 · SET 472 Cloud Computing · Three-person team

The project root is the inner `HAM` folder. It contains the official brief and the requirements tracker. Neither the inner folder nor its parent was recognized as a Git repository during inspection.

## Architecture

```mermaid
flowchart LR
    Browser[Student or administrator browser]
    GitHub[GitHub Actions]
    subgraph GCP[Google Cloud project]
        Auth[Firebase Authentication]
        Run[Cloud Run — React and FastAPI]
        Bucket[Private Cloud Storage — PDFs]
        DB[Firestore — metadata, vector index, history]
        AI[Managed Gemini — embeddings and generation]
        Ops[Cloud Logging and Monitoring]
        Registry[Artifact Registry]
    end
    Browser -->|Email and password over HTTPS| Auth
    Browser -->|HTTPS and Firebase ID token| Run
    Run -->|Firebase Admin SDK token verification| Auth
    Run -->|PDF storage| Bucket
    Run -->|Course-filtered search and per-user history| DB
    Run -->|Embeddings and retrieved excerpts| AI
    Run -->|Metrics and structured logs| Ops
    GitHub -->|Federated identity and image push| Registry
    GitHub -->|Deploy revision| Run
    Registry -->|Container image| Run
```

- Use React, Vite, TypeScript and Tailwind for the UI. FastAPI serves the built frontend and REST API from one Cloud Run HTTPS origin. Local development uses the Vite proxy and Firebase emulators.
- Firebase email/password handles registration, login and logout. FastAPI verifies ID tokens and derives the history owner from the verified UID. A trusted operator sets the admin custom claim. The API checks it before accepting any document change or returning aggregate usage statistics.
- Keep PDFs in a private bucket with public access prevention. Keep course metadata, PDF processing status, text vectors and private history in Firestore. The browser accesses these through FastAPI. Apply Google-managed encryption at rest and HTTPS in transit. Separate deployment and runtime identities. Give the runtime access to its PDF bucket, database and AI invocation. Use Secret Manager if the app needs an actual secret. Google API calls use Application Default Credentials from the service identity.
- Use managed Firestore vector search for retrieval and Gemini for embeddings and generation. That reuses the database and avoids a separate vector service. Start with `gemini-embedding-001` at 768 dimensions and `gemini-3.1-flash-lite`, configured independently by model and endpoint. Verify access and quotas in the approved project before deploying. [Firestore vector search](https://docs.cloud.google.com/firestore/native/docs/vector-search) · [Embedding API](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/embeddings/get-text-embeddings) · [Flash-Lite model](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/gemini/3-1-flash-lite)
- Propose `us-central1` for Cloud Run, the private bucket, Firestore and Artifact Registry to retain Cloud Storage free-tier eligibility. Start with the documented global AI endpoint and use approved demonstration material because global routing provides no country-specific processing guarantee. Belgium is a regional alternative if ECU prefers European storage and credits cover the bucket. [Google Cloud free tier](https://docs.cloud.google.com/free/docs/free-cloud-features) · [Cloud Run pricing and regions](https://cloud.google.com/run/pricing) · [Firestore regions](https://docs.cloud.google.com/firestore/native/docs/locations) · [Cloud Storage regions](https://docs.cloud.google.com/storage/docs/locations)
- The infrastructure uses a **public-cloud deployment model** on Google Cloud. Cloud Run is serverless **PaaS** because the team deploys and configures a container while Google operates the hosts and scaling. Students consume the assistant as an application service through their browsers.

## PDF question flow

1. An admin uploads a size- and page-limited PDF. Validate the content and extract the text page by page. Reject malformed, encrypted and textless documents with a clear error. Start with text-based PDFs and use an approved sample for the live demonstration.
2. Store the original in Cloud Storage. Chunk within page boundaries, embed the text, and store course ID, document ID, filename and page number with each chunk. Track pending, ready and failed ingestion. Only ready documents are eligible for retrieval. Design cleanup and retry so partial uploads cannot appear in chat and document removal withdraws the chunks.
3. Embed the student's question, restrict search to the selected course, and apply a relevance threshold calibrated against answerable and unanswerable examples. Pass a bounded set of snippets to Gemini. Require citations to snippet IDs, validate IDs on the server and return a clear insufficient-evidence response when support is missing. Treat text from PDFs as untrusted data.
4. Save course, verified user ID, question, answer, server timestamp and validated PDF/page references. Read history only from the verified user's collection. Handle indexing and AI timeouts, quota failures and malformed responses with actionable messages and structured logs that exclude user text and tokens.

## Planned repository

```text
HAM/
  README.md
  .gitignore
  .env.example
  firebase.json
  firestore.rules
  Dockerfile
  frontend/
    src/{auth,components,pages,api}/
    tests/
  backend/
    app/{auth,ai,ingestion,retrieval,db,routers}/
    tests/
  infra/
    terraform/
  monitoring/
  scripts/
    load/
  .github/workflows/
    ci-cd.yml
  docs/
    PHASE_1_PLAN.md
    REQUIREMENTS_TRACKER.md
    REPORT_TEMPLATE.md
    DEMO_SCRIPT.md
    POSSIBLE_QA.md
    evidence/
  team-handoff/
    member-2/
    member-3/
  TEAM_CONTRIBUTIONS.md
```

## Build and verification sequence

| Phase | Outcome | Verification |
| --- | --- | --- |
| 2 · Local application | Eight requested UI views, auth, API and Firestore data structure | Use emulator accounts for register/login/logout, protected routes, admin boundaries and independent users |
| 3 · PDF and chat | Admin inventory and upload, page-aware RAG, citations and history | Exercise valid, invalid and textless PDFs, grounded questions, unanswered questions, and failed dependencies. Verify real vector indexing and Gemini in the approved project when available |
| 4 · Cloud deployment | Public URL, IAM, encryption, Cloud Run scaling, dashboard and alert | Verify the real app with two users and an admin. Chart requests, 5xx, latency, instance count, concurrency, CPU/memory and AI failures. Use a controlled test revision and labeled log event to validate a real alert incident and receipt |
| 5 · Automation and team work | Main-branch test/build/deploy via GitHub Actions and Workload Identity Federation. Use Terraform for practical infrastructure and monitoring resources | Record a successful workflow and revision. Run k6 at multiple concurrency levels. First exercise a lightweight backend path to observe scaling, then run a small authenticated RAG workload to measure AI latency and quota effects. Keep request, success/failure, mean and p95 measurements and matching Cloud Run graphs |
| 6 · Submission | 8–12 page report, 10-minute public demo, 5-minute Q&A, source repository link | Fill the tracker with deployment, load, alert, calculator and contribution evidence. Every member answers at least one question |

## Cost and technical risks

| Risk or cost | Plan |
| --- | --- |
| Gemini tokens and repeated embeddings | Bound input context and output, embed documents only during ingestion and rate limit question traffic per UID across instances. For an illustrative 1,000 monthly questions at 3,000 input and 500 billable output tokens each, estimate 3 million input and 0.5 million output tokens plus document and query embeddings. |
| Storage, indexes and telemetry | Estimate PDF GB-months and operations, Firestore document and vector-index reads, writes and storage, image retention, logs, alerting and egress. Submit a dated calculator estimate and record any SKUs estimated from list pricing. |
| Autoscaling and downstream quotas | Start with zero minimum instances, a small maximum instance count, and bounded concurrency. Tune from k6 and Cloud Monitoring. Expect cold starts at zero and track AI 429s separately from infrastructure errors. |
| Retrieval and ingestion quality | Use course-filtered queries, a small validation set and a managed index readiness check. Verify citation page numbers against the actual PDF. Account for vector index build time and avoid repeatedly rebuilding unchanged PDFs. |
| Billing control | Verify student credits and eligible location before provisioning. Configure the project billing alert on day one, monitor usage during the test window and delete resources after grading. Alert-only budgets provide notifications. |

[Google Cloud Pricing Calculator](https://cloud.google.com/products/calculator) · [Managed model pricing](https://cloud.google.com/model-garden/pricing) · [Firestore pricing](https://cloud.google.com/firestore/pricing) · [Artifact Registry pricing](https://cloud.google.com/artifact-registry/pricing) · [Billing alerts](https://docs.cloud.google.com/billing/docs/how-to/budgets)

## Prerequisites

Phase 1 needs no account sign-in or provisioning. Use PowerShell to check the tools from the project root.

```powershell
Set-Location -LiteralPath 'C:\Users\dell\OneDrive\Desktop\HAM\HAM'
git --version
node --version
npm.cmd --version
python --version
java -version
```

Git, Node 24 and Python 3.12 were detected. `npm.cmd` was unresolved on PATH and is needed for Phase 2. Verify a complete Node installation and use the Firebase CLI with a supported Java runtime for the Firestore emulator. Use an emulator demo project ID for local development. Later phases require a GitHub repository, a Google account with project and billing permissions or an authorized project owner, active student credits, an approved project ID, a notification email, Google Cloud CLI access, and an ECU-authorized course PDF. Docker, Terraform and k6 can be set up in the phases that use them.
