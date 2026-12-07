# SET 472 Project 20 — Requirements Tracker

Status values: Not started, In progress, Implemented, Tested, Evidence collected.

Phase 1 reviewed the official team brief and planned the implementation. Statuses below describe implementation and evidence.

Phase 2 local verification passed the frontend type-check and build, API smoke test, and Firebase Auth and Firestore emulator integration test. The integration test verified student registration, invalid-token rejection, course reads, admin claim enforcement, and two-account history isolation. Cloud verification is pending.

Phase 3 passed the frontend build and local integration checks for PDF validation, admin upload and removal, a page-2 citation, course isolation, insufficient evidence, and saved history. The local test uses keyword retrieval and local PDF storage. Managed embeddings, Gemini generation, the Firestore vector index, and Cloud Storage require verification in the deployment project.

| Requirement | Status | Evidence to collect |
| --- | --- | --- |
| Live deployment (3 marks) | Not started | Public Cloud Run URL and end-to-end checks for registration, login, grounded answers, citations, student history and admin uploads |
| Integrated cloud services (2 marks) | In progress | The Google Cloud client integrations are implemented. Collect console and live request evidence for Cloud Run, Cloud Storage, Firestore, Firebase Authentication and managed Gemini |
| Security (2 marks) | In progress | Repeat the locally tested admin boundary and two-account history isolation on the deployed app. Verify HTTPS, encryption, least-privilege IAM and keyless credentials |
| Scalability (part of 2 combined marks) | Not started | Actual k6 results at multiple concurrency levels, instance count and concurrency graphs, CPU and memory where available, and managed AI limit observations |
| Monitoring (part of 2 combined marks) | Not started | Dashboard and delivered alert evidence, including request counts, errors, latency, instances and AI failures |
| Automation (1 mark) | Not started | Successful GitHub Actions test/build/deploy run and deployment revision. Record Terraform scope if used |
| Report (3 marks) | Not started | 8–12 pages with architecture/network, justified service and deployment models, actual evidence, calculator estimate, cost reduction, lessons and real contributions |
| Demo and Q&A (2 marks) | Not started | 10-minute rehearsal and 5-minute Q&A preparation. Each member answers at least one question |
| Source submission | Not started | Git repository link and README with deployment instructions |

## Course rules to verify

- Confirm Project 20 registration with the instructor.
- Use free tiers or student credits only. Configure a billing alert on day one and remove cloud resources after grading.
- Record individual contributions using each member's own verified work and commits.
