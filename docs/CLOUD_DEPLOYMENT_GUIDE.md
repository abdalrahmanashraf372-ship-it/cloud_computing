# Deploy the ECU Course Assistant to Google Cloud

This manual deployment serves the React frontend and FastAPI API from one Cloud Run HTTPS URL. The checked-in app currently runs locally. Step 7 supplies the container and frontend-serving files required for a first deployment. Run the commands in PowerShell from the inner `HAM` project folder unless a step says otherwise.

## 1. Prepare your accounts and budget

1. Install the Google Cloud CLI, Docker with Linux containers, and Node.js 24 with npm. From the project folder run `gcloud version`, `docker info`, and `npm.cmd --version`.
2. Select a dedicated Google Cloud project in the console. Confirm that its linked billing account has active student credits and that your team has permission to deploy a public Cloud Run service.
3. Estimate usage in the Google Cloud Pricing Calculator. Include Cloud Run requests and compute, PDF storage and operations, Firestore document and vector-index operations, Artifact Registry image storage, logging and alerting, plus Gemini input/output and embeddings. Record the dated estimate and credit balance. If a SKU is unavailable in the calculator, add its published price separately.
4. Create a project-scoped budget and email notifications under **Billing → Budgets & alerts**. A budget alert sends notifications and usage can continue after a threshold. Obtain the team’s cost approval before enabling services or running paid calls.

[Google Cloud Pricing Calculator](https://cloud.google.com/products/calculator) · [Model pricing](https://cloud.google.com/model-garden/pricing) · [Cloud Billing budgets](https://docs.cloud.google.com/billing/docs/how-to/budgets)

## 2. Sign in and set deployment values

```powershell
gcloud auth login
$ProjectId = 'YOUR_PROJECT_ID'
$Region = 'us-central1'
$Service = 'ecu-course-assistant'
$Repository = 'course-assistant'
$Bucket = "${ProjectId}-course-pdfs"
$Runtime = "course-assistant-runtime@${ProjectId}.iam.gserviceaccount.com"
$Deployer = "user:$(gcloud auth list --filter=status:ACTIVE --format='value(account)')"

gcloud projects describe $ProjectId --format='value(projectId,lifecycleState)'
gcloud billing projects describe $ProjectId
```

Use the actual project ID and check for `billingEnabled: true`. Bucket names are globally unique. Add a short suffix to `$Bucket` if the name is unavailable. Keep the same values throughout. If your account lacks a permission, ask the project administrator to perform that step or grant the required role for the relevant resource.

## 3. Enable APIs and configure Firebase sign-in

```powershell
gcloud services enable run.googleapis.com artifactregistry.googleapis.com firestore.googleapis.com storage.googleapis.com aiplatform.googleapis.com identitytoolkit.googleapis.com logging.googleapis.com monitoring.googleapis.com --project=$ProjectId
```

1. In the Firebase console, add Firebase to the existing Google Cloud project. Check that the Firebase project ID equals `$ProjectId`.
2. Open **Authentication → Sign-in method** and enable **Email/Password**.
3. Under **Project settings → Your apps**, register a Web app. Copy its browser `apiKey` and `authDomain` for the Docker build. Firebase supplies these browser settings to the client. Keep service-account keys, passwords, and access tokens out of the repository and image.

[Add Firebase to an existing project](https://firebase.google.com/docs/projects/use-firebase-with-existing-cloud-project) · [Enable email and password sign-in](https://firebase.google.com/docs/auth/web/password-auth)

## 4. Create and secure Firestore

Check the default database first. The app uses `(default)`. If that database exists, verify its type and location and investigate any differences before proceeding.

```powershell
gcloud firestore databases list --project=$ProjectId
# Create only if the default database is absent.
gcloud firestore databases create --project=$ProjectId --database='(default)' --location=$Region --type=firestore-native --edition=standard

npx.cmd firebase-tools login
npx.cmd firebase-tools deploy --only firestore:rules --project $ProjectId
```

The repository’s rules deny direct browser access to Firestore. The FastAPI server uses Google IAM and verifies each Firebase user separately. Create the flat vector index on `chunks.embedding` with collection scope and 768 dimensions. The flags file below preserves JSON quoting in PowerShell.

```powershell
$IndexFlags = New-TemporaryFile
@'
--database: "(default)"
--collection-group: chunks
--query-scope: COLLECTION
--field-config: 'field-path=embedding,vector-config={"dimension":"768","flat":"{}"}'
'@ | Set-Content -LiteralPath $IndexFlags.FullName -Encoding ascii
gcloud firestore indexes composite create --project=$ProjectId --flags-file=$($IndexFlags.FullName)
Remove-Item -LiteralPath $IndexFlags.FullName
gcloud firestore indexes composite list --project=$ProjectId --database='(default)'
```

Wait for the index to be ready. In **Firestore → Data**, add collection `courses` and document ID `set-472`. Set string fields `code` to `SET 472`, `title` to `Cloud Computing`, and `description` to `Cloud services, deployment models, scalability and operations.` The repository's `app.seed` command is reserved for the local emulator.

[Firestore databases](https://docs.cloud.google.com/firestore/native/docs/manage-databases) · [Vector index setup](https://docs.cloud.google.com/firestore/native/docs/vector-search) · [gcloud flags files](https://docs.cloud.google.com/sdk/gcloud/reference/topic/flags-file)

## 5. Create the private PDF bucket and runtime identity

```powershell
gcloud storage buckets create "gs://$Bucket" --project=$ProjectId --location=$Region --default-storage-class=STANDARD --uniform-bucket-level-access --public-access-prevention
gcloud iam service-accounts create course-assistant-runtime --project=$ProjectId --display-name='Course Assistant runtime'

gcloud projects add-iam-policy-binding $ProjectId --member="serviceAccount:$Runtime" --role=roles/datastore.user
gcloud projects add-iam-policy-binding $ProjectId --member="serviceAccount:$Runtime" --role=roles/aiplatform.user
gcloud storage buckets add-iam-policy-binding "gs://$Bucket" --member="serviceAccount:$Runtime" --role=roles/storage.objectUser
gcloud iam service-accounts add-iam-policy-binding $Runtime --project=$ProjectId --member=$Deployer --role=roles/iam.serviceAccountUser
```

The runtime identity uses Firestore and Gemini and manages PDF objects in this bucket. The app uses Cloud Run’s attached identity through Application Default Credentials. The deployer needs permission to deploy Cloud Run revisions and push images to the registry. The runtime identity needs neither deployment permissions nor Firebase account-administration permissions. Keep the bucket private. Cloud Run terminates HTTPS, and Firestore and Cloud Storage use Google-managed encryption at rest by default.

[Cloud Run service identity](https://docs.cloud.google.com/run/docs/securing/service-identity) · [Create a private Cloud Storage bucket](https://docs.cloud.google.com/storage/docs/creating-buckets)

## 6. Configure Artifact Registry

```powershell
gcloud artifacts repositories create $Repository --project=$ProjectId --location=$Region --repository-format=docker
$RegistryHost = "$Region-docker.pkg.dev"
gcloud auth configure-docker $RegistryHost
$Tag = Get-Date -Format 'yyyyMMdd-HHmmss'
$Image = "$RegistryHost/$ProjectId/$Repository/${Service}:$Tag"
```

Use a unique tag on each build. If the repository already exists, reuse it. Run Docker locally in Linux container mode. [Authenticate Docker to Artifact Registry](https://docs.cloud.google.com/artifact-registry/docs/docker/authentication)

## 7. Package the web app and API into one container

Create `backend/app/cloud.py` with the following code. It serves the Vite build and supports direct links such as `/history` while preserving API 404 responses.

```python
from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .main import app

frontend = Path("/app/frontend")
app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="frontend-assets")


@app.get("/{route:path}", include_in_schema=False)
def spa(route: str):
    if route == "api" or route.startswith("api/"):
        raise HTTPException(404, "API route not found.")
    return FileResponse(frontend / "index.html", headers={"Cache-Control": "no-cache"})
```

Create `Dockerfile` at the project root.

```dockerfile
FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src ./src
ARG VITE_FIREBASE_PROJECT_ID
ARG VITE_FIREBASE_API_KEY
ARG VITE_FIREBASE_AUTH_DOMAIN
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app ./app
COPY --from=web /web/dist ./frontend
RUN useradd --system --no-create-home appuser
USER appuser
CMD ["sh", "-c", "exec python -m uvicorn app.cloud:app --host 0.0.0.0 --port ${PORT:-8080}"]
```

Create `.dockerignore` at the project root to keep the build context limited to the required source.

```text
**
!frontend/
!frontend/package.json
!frontend/package-lock.json
!frontend/index.html
!frontend/tsconfig.json
!frontend/vite.config.ts
!frontend/src/
!frontend/src/**
!backend/
!backend/app/
!backend/app/**
!backend/requirements.txt
backend/app/**/__pycache__/
```

Use the web app values from step 3. Vite embeds these values at build time.

```powershell
$FirebaseApiKey = 'YOUR_FIREBASE_WEB_API_KEY'
$FirebaseAuthDomain = 'YOUR_FIREBASE_AUTH_DOMAIN'

docker build --platform linux/amd64 --tag $Image `
  --build-arg "VITE_FIREBASE_PROJECT_ID=$ProjectId" `
  --build-arg "VITE_FIREBASE_API_KEY=$FirebaseApiKey" `
  --build-arg "VITE_FIREBASE_AUTH_DOMAIN=$FirebaseAuthDomain" .
docker push $Image
```

## 8. Deploy to Cloud Run and verify the public URL

Use zero minimum instances and a small maximum for the initial deployment. The PDF upload request performs ingestion synchronously, so allow time for embedding. Use a short sample PDF in the demo.

```powershell
gcloud run deploy $Service --project=$ProjectId --region=$Region --image=$Image `
  --service-account=$Runtime --no-invoker-iam-check --ingress=all `
  --cpu=1 --memory=1Gi --min=0 --max=3 --concurrency=8 --timeout=480s `
  --set-env-vars="GOOGLE_CLOUD_PROJECT=$ProjectId,PDF_BUCKET=$Bucket,EMBEDDING_MODEL=gemini-embedding-001,EMBEDDING_LOCATION=global,GEMINI_MODEL=gemini-3.1-flash-lite,GEMINI_LOCATION=global"

$Url = gcloud run services describe $Service --project=$ProjectId --region=$Region --format='value(status.url)'
$Url
Invoke-RestMethod "$Url/api/health"
curl.exe -s -o NUL -w '%{http_code}' "$Url/api/history"
```

Expect health status `ok` and HTTP `401` for anonymous history. Public Cloud Run access lets students open the sign-in page. FastAPI still checks Firebase tokens and the admin claim. In Firebase **Authentication → Settings → Authorized domains**, add the hostname from `([uri]$Url).Host`. If organization policy prevents public access, ask the project administrator for an approved project or access configuration.

[Deploy a Cloud Run container](https://docs.cloud.google.com/run/docs/deploying) · [Cloud Run public access](https://docs.cloud.google.com/run/docs/authenticating/public)

## 9. Bootstrap the administrator and test the app

1. Register a dedicated project administrator account using the deployed app. Find that account in **Firebase → Authentication → Users** and copy its UID.
2. From an operator account with `firebaseauth.users.update` permission, set the claim on the newly created account. This sets the entire custom-claims object, so use the new dedicated account. Leave ordinary test accounts unchanged.

```powershell
$AdminUid = 'YOUR_NEW_ADMIN_USER_UID'
$Headers = @{
  Authorization = "Bearer $(gcloud auth print-access-token)"
  'x-goog-user-project' = $ProjectId
}
$Body = @{ localId = $AdminUid; customAttributes = '{"admin":true}' } | ConvertTo-Json -Compress
Invoke-RestMethod -Method Post -Uri "https://identitytoolkit.googleapis.com/v1/projects/$ProjectId/accounts:update" -Headers $Headers -ContentType 'application/json' -Body $Body | Out-Null
Remove-Variable Headers, Body
```

3. Sign out and sign back in. Open **Administration → SET 472** and upload a short authorized searchable PDF.
4. Register two test students. As the first, ask a question whose answer appears on a known page. Verify the answer, PDF filename, page number, and saved history. Ask an unrelated question and verify that it yields an insufficient-evidence response. As the second student, verify that the first student's history is inaccessible and that **Administration** is restricted.
5. Inspect the private object, Firestore document and chunks in the consoles. Save the public URL, deployed revision, screenshots of the successful flow, and sanitized IAM evidence. Keep actual user questions, tokens, passwords, and private document contents out of screenshots.

[Set custom claims](https://firebase.google.com/docs/auth/admin/custom-claims) · [Identity Toolkit account update](https://docs.cloud.google.com/identity-platform/docs/reference/rest/v1/projects.accounts/update)

## 10. Configure monitoring and record deployment evidence

1. In **Monitoring → Dashboards**, create an ECU Course Assistant dashboard. Filter Cloud Run revision charts to the service. Add request count, 5xx counts, p95 latency, instance count, concurrent requests, and CPU and memory utilization.
2. In **Logging → Logs Explorer**, filter to the service and look for `ai_embedding_failed` and `ai_generation_failed`. After estimate approval, create a logs-based counter with those messages and add it to the dashboard.
3. In **Monitoring → Uptime checks**, create an HTTPS check for the Cloud Run host and `/api/health`. Test the configuration, enable its alert, and select a verified email notification channel.
4. To demonstrate delivery without breaking the app, create a temporary uptime check with identical settings and a deliberately missing path such as `/api/alert-demo-missing`. Use the same alert and notification settings on this temporary check. Wait for a real incident and email, capture both, and remove the temporary policy and check. Keep the healthy check active.
5. Record the deployment and alert results in the requirements tracker. Run the separate load test only after agreeing on the request budget. Preserve actual request, latency and instance scaling data for the report.

[Cloud Run monitoring metrics](https://docs.cloud.google.com/run/docs/monitoring) · [Public uptime checks and alerts](https://docs.cloud.google.com/monitoring/uptime-checks)

## Troubleshooting and cleanup

| Symptom | Check |
| --- | --- |
| Firebase setup screen | Rebuild with all three Firebase web values and push a new image tag. |
| Cloud Run startup failure | Check revision logs, container architecture, and the `PORT` binding. |
| Firebase registration fails | Verify the Firebase project, enabled provider, web API key and authorized domain. |
| PDF upload or answer returns 503 | Check logs for service identity permissions, model availability or quota, bucket name, and Firestore index readiness. |
| Course list is empty | Verify the exact `courses/set-472` document and three string fields. |
| Retrieval answers are weak | Check that the PDF text is searchable, then calibrate the cosine distance threshold using known answerable and unanswerable questions. |

After grading and after saving approved evidence, remove the uptime check and alert, Cloud Run service, registry images and repository, PDF bucket objects and bucket, Firestore data or dedicated database, Firebase test users, and dedicated service account. Confirm project ownership and data retention before removing shared resources. Review billing again for lingering resources or retained storage.
