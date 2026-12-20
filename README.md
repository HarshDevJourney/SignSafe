<div align="center">

<img src="frontend/public/img/banner.svg" alt="SignSafe: sign it once, catch every change" width="100%">

<br>

**Upload a PDF or an image, sign it with an emailed one-time code, and let anyone check later whether a single byte was changed.**

<br>

[![Watch the demo](https://img.shields.io/badge/%E2%96%B6_Watch_the_demo-Google_Drive-1a73e8?style=for-the-badge&logo=googledrive&logoColor=white)](https://drive.google.com/drive/folders/1WTpw1wUb4by-TKDgiHhd_4LXbk31_3jF)
[![Quick start](https://img.shields.io/badge/Quick_start-docker_compose_up-2496ED?style=for-the-badge&logo=docker&logoColor=white)](#-quick-start)

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js_14-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis_7-DC382D?style=flat-square&logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)

</div>

---

## Why SignSafe

Signing a document is the easy part. The hard part is proving, weeks later and on someone else's computer, that the file is still exactly what was signed.

SignSafe does three things:

| | |
|---|---|
| **Sign** | A sender uploads a PDF or image. The signer proves they own the email with a 6-digit code, then draws or types a signature. |
| **Seal** | The server fingerprints the signed file (SHA-256), signs that fingerprint with an Ed25519 key, and records every step in a hash-chained audit trail. |
| **Verify** | Anyone can drop a file on the Verify page, or scan the QR code on the signed PDF, and see **Valid** or **Tampered** with the reason for each check. |

> It started as an idea inspired by e-signature products: what if the same trust you get from signing an ID could apply to any PDF or image?

---

## Demo

**[Watch the demo videos on Google Drive](https://drive.google.com/drive/folders/1WTpw1wUb4by-TKDgiHhd_4LXbk31_3jF)**

The recorded walkthrough follows this path:

1. Upload a document and create the signing link
2. Open the link, request the code, read it in the Mailpit inbox
3. Draw a signature and sign
4. Show the audit trail with the **Chain intact** badge
5. Verify the downloaded file: **Valid**
6. Change one byte, verify again: **Tampered**

---

## Features

- **Email OTP identity check.** 6-digit code, hashed in Redis, expires in 5 minutes, three wrong guesses lock the request for 15 minutes, and requests are rate limited per IP.
- **Single-use signing links.** A 256-bit random token. Only its hash is stored, so a leaked database cannot be used to sign anything. Links expire after 48 hours.
- **PDFs and images.** PNG, JPEG and WEBP stay in their own format with the same filename. PDFs get an extra last page with a QR code.
- **Invisible signature.** Nothing is drawn over the original pages. The signature, signer and time are stored inside the file's hidden metadata, so the download looks identical to the upload.
- **Tamper-evident audit trail.** Every event is chained to the previous one by hash. Editing any row breaks the chain and the API tells you which event.
- **Ed25519 server seal.** The final file hash is signed with a key that never leaves the server's Docker volume.
- **See exactly what changed.** When a tampered file still carries its hidden signature (or the QR page), Verify finds the sealed original and shows a git-style diff: removed lines in red, added lines in green, the changed words highlighted, page by page. Edited images get the changed areas boxed in red.
- **Public check page.** `/check/<id>` shows whether the record is intact. Your copy of the file is hashed in the browser and compared, so nothing is uploaded.
- **Fails closed.** Any error while stamping or sealing rolls back and returns a generic message, never a stack trace and never a half-signed file.
- **One command to run.** The whole stack is Dockerized, with a local email inbox so no real email account is needed.

---

## How it works

### The signing flow

```mermaid
sequenceDiagram
    autonumber
    actor S as Sender
    actor G as Signer
    participant W as Web (Next.js)
    participant A as API (FastAPI)
    participant R as Redis
    participant D as PostgreSQL
    participant M as Mailpit

    S->>W: Upload file and signer email
    W->>A: POST /api/documents
    A->>D: Store file, SHA-256, link hash
    A->>D: Audit event: document_uploaded
    A-->>S: One-time signing link

    G->>W: Open link
    W->>A: GET /api/sign/{token}
    A->>D: Audit event: link_opened

    G->>W: Send code
    A->>R: Store HMAC of 6-digit code (5 min)
    A->>M: Email the code
    G->>W: Enter code
    A->>R: Check code, count attempts
    A-->>G: Session token (15 min)

    G->>W: Draw signature and sign
    W->>A: POST /api/sign/{token}/submit
    Note over A: Embed signature, add QR page,<br/>hash the file, seal with Ed25519
    A->>D: Signed hash, seal, audit event: document_signed
    A-->>G: Signed file, same name as the original
```

### The audit chain

Every event stores the hash of the one before it. Change any past row and every hash after it stops matching.

```mermaid
flowchart LR
    G([GENESIS]) --> E1["<b>document_uploaded</b><br/>prev: GENESIS<br/>hash: a1f3"]
    E1 --> E2["<b>link_opened</b><br/>prev: a1f3<br/>hash: 7c2e"]
    E2 --> E3["<b>otp_verified</b><br/>prev: 7c2e<br/>hash: e90b"]
    E3 --> E4["<b>document_signed</b><br/>prev: e90b<br/>hash: 4d18"]
```

```text
event_hash = SHA256( prev_hash | event_type | payload | timestamp )
```

### What "Valid" actually means

Verification runs three separate checks and reports each one, so you can see *why* a file failed.

```mermaid
flowchart TD
    F[/"File to check"/] --> H["Compute SHA-256"]
    H --> Q1{"Matches a signed<br/>document on record?"}
    Q1 -- no --> T["Tampered"]
    Q1 -- yes --> Q2{"Ed25519 seal<br/>valid?"}
    Q2 -- no --> T
    Q2 -- yes --> Q3{"Audit chain<br/>intact?"}
    Q3 -- no --> T
    Q3 -- yes --> V["Valid"]

    classDef ok fill:#e6f7ef,stroke:#3fb27f,color:#14573a
    classDef bad fill:#fdecec,stroke:#ef5b5b,color:#7a1f1f
    class V ok
    class T bad
```

---

## Storage

SignSafe does not keep your document. Everything is in Postgres, with no object storage.

| What | Kept | Size |
|---|---|---|
| Original upload | Until it is signed, then deleted | 0 after signing |
| Signed file | `SIGNED_COPY_DAYS` days (default 7), so it can be downloaded | temporary |
| Hashes, seal, signature image, audit events | Forever | about 5 KB |
| Snapshot (text, or a thumbnail for images) | Forever | about 1 to 20 KB |

The snapshot is what powers "what changed". For a PDF it holds each page's text and one hash of what the page draws.
For an image it holds a 96-pixel grayscale thumbnail. Its size follows the amount of text, not the size of the file.
For 100,000 documents of 1 MB each this is roughly 1 to 2 GB, against about 200 GB if both files were kept.

Set `SNAPSHOT_TEXT=hashed` to keep no text at all: the snapshot then holds keyed hashes of each line, so SignSafe can
still say which lines were added and how many were removed, but it cannot show the removed text.
A background job (hourly, and at startup) deletes expired signed copies and upgrades documents signed on older versions.

## Architecture

```mermaid
flowchart LR
    U(["Browser"]) --> W["<b>Web</b><br/>Next.js 14<br/>:3000"]
    W -->|REST| A["<b>API</b><br/>FastAPI<br/>:8000"]
    A --> D[("<b>PostgreSQL</b><br/>documents, requests,<br/>audit events, signatures")]
    A --> R[("<b>Redis</b><br/>OTP hashes, attempts,<br/>rate limits")]
    A --> M["<b>Mailpit</b><br/>local inbox<br/>:8025"]
    A --> K[/"Ed25519 key<br/>(Docker volume)"/]
```

Four containers plus a key volume, started with one command. PDFs and images are stored in PostgreSQL, so there is no file storage service to set up.

### Tech stack

| Layer | Tools |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2, Pydantic |
| Documents | pypdf, reportlab (QR page), Pillow (images) |
| Crypto | `hashlib` SHA-256, `cryptography` Ed25519, HMAC |
| Data | PostgreSQL 16, Redis 7 |
| Frontend | Next.js 14, React 18, TypeScript, Tailwind CSS, `signature_pad` |
| Dev and test | Docker Compose, Mailpit, pytest, httpx |

---

## 🚀 Quick start

You only need [Docker](https://docs.docker.com/get-docker/).

```bash
git clone https://github.com/HarshDevJourney/signsafe.git
cd signsafe
cp .env.example .env        # optional, the defaults work
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Mailpit (OTP emails) | http://localhost:8025 |

Run the backend tests:

```bash
docker compose run --rm api pytest -v
```

<details>
<summary><b>Scan the QR code with your phone</b></summary>

<br>

The QR encodes `FRONTEND_URL`, which defaults to `http://localhost:3000` and only works on your own computer. To scan from a phone on the same Wi-Fi, set it to your computer's LAN address in `.env`:

```env
FRONTEND_URL=http://192.168.1.20:3000
NEXT_PUBLIC_API_URL=http://192.168.1.20:8000/api
```

Then run `docker compose up --build` again. Documents signed before the change keep the old address in their QR.

</details>

<details>
<summary><b>Configuration switches</b></summary>

<br>

| Variable | Values | Effect |
|---|---|---|
| `EMAIL_BACKEND` | `smtp` (default), `console` | `smtp` sends to Mailpit. `console` prints the code in the API logs. |
| `OTP_STORE` | `redis` (default), `memory` | Where OTP hashes live. |
| `SESSION_SECRET` | any string | Signs OTP hashes and session tokens. Change it beyond a demo. |
| `FRONTEND_URL` | URL | Encoded into the QR code. |

</details>

---

## Security design

| Concern | How it is handled |
|---|---|
| Stolen database | Signing links are stored as SHA-256 hashes, OTPs as HMACs. Neither can be replayed. |
| Guessing the OTP | 3 attempts, then a 15-minute lock. 5 requests per IP per route every 10 minutes. Constant-time comparison. |
| Reusing a link | Single use, 48-hour expiry. A signed link says "Already signed". |
| Skipping the OTP | Submit needs a 15-minute HMAC-signed session token, kept in browser memory only. |
| Editing the file | The file hash no longer matches the sealed hash. |
| Editing the history | The audit chain breaks at the edited event. |
| Forging a seal | Only the server holds the Ed25519 private key. |
| Bad uploads | Type is checked on content, not extension. 10 MB limit. |
| Errors | Domain exceptions map to clean HTTP responses. Unexpected errors return a generic message. |

---

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/documents` | Upload a file and emails, get the signing link |
| `GET` | `/api/sign/{token}` | Validate the link, return document info |
| `GET` | `/api/sign/{token}/pdf` | Preview the document |
| `POST` | `/api/sign/{token}/otp/request` | Email a one-time code |
| `POST` | `/api/sign/{token}/otp/verify` | Check the code, return a session token |
| `POST` | `/api/sign/{token}/submit` | Submit the signature, stamp and seal |
| `GET` | `/api/documents/{id}/audit` | Audit timeline and chain status |
| `GET` | `/api/documents/{id}/download` | Download the signed file |
| `POST` | `/api/verify` | Upload a file, get Valid or Tampered |
| `GET` | `/api/check/{id}` | Public, read-only record status (what the QR opens) |
| `GET` | `/api/health` | Health check |

Interactive docs are at `/docs` while the stack is running.

---

## Object-oriented design

The backend is layered so each class has one job and every external dependency can be swapped.

```mermaid
classDiagram
    direction LR
    class BaseRepository {
        <<abstract>>
        +add()
        +get()
        +commit()
    }
    BaseRepository <|-- DocumentRepository
    BaseRepository <|-- SigningRequestRepository
    BaseRepository <|-- AuditEventRepository
    BaseRepository <|-- SignatureRepository

    class OtpStore {
        <<abstract>>
        +set_code()
        +get_code()
        +incr_attempts()
    }
    OtpStore <|-- RedisOtpStore
    OtpStore <|-- InMemoryOtpStore

    class EmailSender {
        <<abstract>>
        +send()
    }
    EmailSender <|-- SmtpEmailSender
    EmailSender <|-- ConsoleEmailSender

    OtpService o-- OtpStore
    OtpService o-- EmailSender
    SigningService o-- OtpService
    SigningService o-- AuditService
    SigningService o-- PdfService
    SigningService o-- CryptoService
    SigningService o-- TokenService
    SigningService o-- DocumentRepository
```

| Concept | Where it shows up |
|---|---|
| Abstraction | `BaseRepository`, `OtpStore`, `EmailSender` |
| Inheritance | Four repositories, two OTP stores, two email senders |
| Polymorphism | `OtpService` calls `sender.send()` without knowing if it is SMTP or console |
| Encapsulation | `SigningRequest.is_expired()` and `AuditEvent.compute_hash()` live on the entities |
| Dependency injection | Collaborators arrive through constructors, wired in `app/deps.py`. Tests inject fakes |
| Repository pattern | Queries hidden behind repository classes |
| Strategy pattern | Swap `OtpStore` and `EmailSender` with an environment variable |
| Facade pattern | `SigningService` is the single entry point routers use |
| Single responsibility | Separate services for tokens, OTP, audit, PDF, images and crypto |

Layering rule: routers call `SigningService` only, services call repositories and other services, entities call nothing.

---

## Tests

The pytest suite uses an in-memory SQLite database plus fake OTP and email classes (injected through the dependency layer), so it is fast and needs no running services. It covers:

- Full flow produces a valid chain and verifies
- Flipping one byte returns **Tampered**
- Editing an audit row breaks the chain at that exact event
- Three wrong OTPs lock the request
- Expired, reused and unknown links are rejected
- Submitting without an OTP session is rejected
- Non-PDF, unsupported image and oversized uploads are rejected
- Signed PDFs keep their name and pages and gain one QR page
- Images stay images, with no QR page
- The public check page reports an intact or altered record without leaking the signer's email

---

## Project structure

```text
signsafe/
├── backend/
│   ├── app/
│   │   ├── main.py  config.py  db.py  deps.py  models.py  schemas.py  exceptions.py
│   │   ├── repositories/    # data access
│   │   ├── stores/          # OTP storage (Redis, in-memory)
│   │   ├── senders/         # email (SMTP, console)
│   │   ├── services/        # signing, otp, audit, pdf, images, crypto, tokens
│   │   └── routers/         # documents, signing, verify
│   └── tests/
├── frontend/
│   └── src/
│       ├── app/             # pages: /, /new, /sign/[token], /done/[id], /verify, /check/[id]
│       ├── components/      # OtpInput, SignaturePad, AuditTimeline, VerifyResult, ...
│       └── lib/             # typed API client
├── docs/banner.svg
├── docker-compose.yml
└── .env.example
```

---

## Known limits

SignSafe is a learning project, so some things are left out on purpose:

- **Not legally binding.** There is no certificate authority or trusted timestamp.
- **No user accounts.** Document IDs are unguessable UUIDs, but the audit and download endpoints have no login. A real product would add owner authentication.
- **Tables are created on startup** instead of through Alembic migrations.
- **Metadata can be stripped.** The hidden signature lives in file metadata. Removing it changes the file's hash, so verification reports Tampered.
- **Images are checked by exact bytes.** Apps that recompress an image or strip its metadata will make the copy show as Tampered.
- **The QR page is visible by design**, so a signed PDF can be recognised from its last page.

## Ideas for next

- Multiple signers in a set order
- Click-to-place signature position
- Sender accounts with JWT login
- Certificate of completion PDF
- Risk scoring on each signing attempt

---

<div align="center">

Built by **[Harsh Goel](https://github.com/HarshDevJourney)** · NSUT

Demo project, not legally binding. All dependencies are free and open source.

</div>