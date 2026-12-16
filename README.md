# SignSafe

A local, Dockerized e-signature demo. A sender uploads a PDF or an image (PNG, JPG, WEBP), the signer confirms their email with a one-time code and draws a signature, and the signed file is sealed. A signed PDF ends with a QR page (images do not): anyone can scan it, open the public check page, and see whether the record is intact and whether their copy is **Valid** or **Tampered**.

Demo only, not legally binding. No hosting, no CI, every dependency is free.

## Run it

```bash
cp .env.example .env     # optional, defaults work
docker compose up --build
```

| Service | URL |
|---|---|
| Web app | http://localhost:3000 |
| API docs (Swagger) | http://localhost:8000/docs |
| Mailpit (OTP emails) | http://localhost:8025 |

Run the backend tests: `docker compose run --rm api pytest -v`

## 90-second demo script

1. Open `/new`, upload a PDF or a photo, enter two emails, create the link.
2. Open the signing link, continue, click **Send code**.
3. Open Mailpit (`:8025`), copy the code, enter it.
4. Draw a signature, click **Sign document**. Open the downloaded PDF: it looks and is named exactly like the original.
5. On the done page, show the audit trail and the **Chain intact** badge.
6. Open the downloaded PDF: the last page is the QR. Scan it (or open `/check/<id>`), drop the file on that page: **Valid**.
7. Change one byte of the PDF (for example, append a space in a text editor), verify again: **Tampered**.

## How it works

- **Signing link:** `secrets.token_urlsafe(32)`. Only its SHA-256 is stored. Expires in 48 hours, works once.
- **OTP:** 6 digits, stored as an HMAC in Redis for 5 minutes. Three wrong guesses lock the request for 15 minutes. OTP requests are rate limited per IP.
- **Session token:** after a correct OTP the API returns a 15-minute HMAC-signed token, sent as `X-Session-Token` on submit. The browser keeps it in memory only.
- **Audit chain:** `event_hash = SHA256(prev_hash | event_type | payload | timestamp)`. Editing any row breaks the chain from that event onward, and the API reports which event.
- **Images:** PNG, JPEG and WEBP stay in their own format with the same filename. No QR code or page is added and no pixel is re-encoded; the signature is stored in image metadata (PNG `tEXt`, JPEG comment, WEBP `SSIG` chunk). Check them by uploading to `/verify`. Apps that recompress images or strip metadata will make the copy show as Tampered.
- **QR page (PDF only):** one extra last page is appended with a QR code for `FRONTEND_URL/check/<document id>`. The QR holds only the document id, so it can be generated before sealing, and the seal covers the QR page too.
- **Public check page (`/check/<id>`):** shows whether the sealed record is intact (seal and audit chain), the masked signer, and the time. A scan alone cannot inspect the file in your hands, so the page also lets you select your copy; its SHA-256 is computed in the browser and compared with the sealed fingerprint (nothing is uploaded). On plain-http addresses, where Web Crypto is unavailable, it falls back to the server check.
- **Hidden signature:** nothing is drawn on the original pages. The signature image, signer and time are stored in the PDF's hidden document info (custom keys `/SignSafeSigner`, `/SignSafeSignedAt`, `/SignSafeSignature`), so the file looks identical to the original. The download keeps the original filename, with no "signed" label anywhere.
- **Seal:** the server hashes the final PDF and signs that hash with an Ed25519 key kept in a Docker volume.
- **Verify:** recompute the uploaded file's SHA-256, find the signed document with that hash, check the seal, re-walk the audit chain. Each check is reported separately.
- **Fail closed:** any exception while stamping or sealing rolls back and returns a generic error with no stack trace.

## API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/documents` | Upload PDF or image and emails, returns the signing link |
| GET | `/api/sign/{token}` | Validate link, return document info |
| GET | `/api/sign/{token}/pdf` | PDF preview |
| POST | `/api/sign/{token}/otp/request` | Email an OTP |
| POST | `/api/sign/{token}/otp/verify` | Check OTP, return session token |
| POST | `/api/sign/{token}/submit` | Submit signature PNG, stamp and seal |
| GET | `/api/documents/{id}/audit` | Audit timeline and chain status |
| GET | `/api/documents/{id}/download` | The PDF, same filename as uploaded |
| POST | `/api/verify` | Upload a PDF, Valid or Tampered |
| GET | `/api/check/{id}` | Public, read-only record status (what the QR opens) |
| GET | `/api/health` | Health check |

## OOP and design patterns (backend)

```mermaid
classDiagram
    class BaseRepository~T~ { <<abstract>> +add() +get() +commit() }
    BaseRepository <|-- DocumentRepository
    BaseRepository <|-- SigningRequestRepository
    BaseRepository <|-- AuditEventRepository
    BaseRepository <|-- SignatureRepository
    class OtpStore { <<abstract>> +set_code() +get_code() +incr_attempts() +hit() }
    OtpStore <|-- RedisOtpStore
    OtpStore <|-- InMemoryOtpStore
    class EmailSender { <<abstract>> +send() }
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

| Concept | Where |
|---|---|
| Abstraction | `BaseRepository`, `OtpStore`, `EmailSender` |
| Inheritance | Four repositories extend `BaseRepository`; two stores; two senders |
| Polymorphism | `OtpService` calls `sender.send()` without knowing SMTP vs console. Switch with `EMAIL_BACKEND` |
| Encapsulation | `SigningRequest.is_expired()`, `AuditEvent.compute_hash()` live on the entities |
| Dependency injection | Services receive collaborators via constructors, wired in `app/deps.py`. Tests inject a fake store and sender |
| Repository | Queries hidden behind repository classes |
| Strategy | Swappable `OtpStore` and `EmailSender` |
| Facade | `SigningService` is the single entry point routers use |
| Aggregate root | `Document` owns requests, audit events and signature |
| Single responsibility | Separate services for tokens, OTP, audit, PDF, crypto |

Layering rule: routers call `SigningService` only; services call repositories and other services; entities call nothing. Services raise domain exceptions (`LinkExpiredError`, `OtpLockedError`, ...) and one handler in `main.py` turns them into HTTP responses.

## Project layout

```
backend/app/
  main.py  config.py  db.py  deps.py  models.py  schemas.py  exceptions.py
  repositories/   stores/   senders/   services/   routers/
backend/tests/
frontend/src/
  app/ (pages)   components/   lib/ (api.ts, types.ts)
docker-compose.yml  .env.example
```

## Manual frontend checklist

- [ ] Happy path: upload, OTP, sign, download, verify = Valid
- [ ] Wrong OTP shows attempts left; third wrong shows the lock message
- [ ] Reuse the signing link after signing: "Already signed"
- [ ] Edit the downloaded PDF, verify = Tampered
- [ ] Upload a non-PDF or a file over 10 MB: clear error
- [ ] Signature pad works on a phone; "Type instead" works; Sign stays disabled until there is a signature
- [ ] Light and dark mode

## Scanning with a phone

The QR encodes `FRONTEND_URL`, which defaults to `http://localhost:3000` and only works on your own computer. To scan from a phone on the same Wi-Fi, set it to your computer's LAN address in `.env` (for example `FRONTEND_URL=http://192.168.1.20:3000` and `NEXT_PUBLIC_API_URL=http://192.168.1.20:8000/api`), then `docker compose up --build` again. Documents signed before the change keep the old address in their QR.

## Known limits (it is a demo)

- Tables are created on startup (`create_all`) instead of Alembic migrations.
- Document IDs are unguessable UUIDs but the audit and download endpoints have no login. A real product would add owner authentication.
- The QR page is visible by design, so a file can now be recognised as SignSafe-signed from its last page. The filename and the original pages stay unchanged.
- The PDF preview uses the browser's built-in viewer rather than pdf.js.
- The hidden signature lives in PDF metadata. Anyone who inspects the document properties (or strips them) can see or remove it. Removing it changes the file's hash, so verification reports Tampered.
- No legal-grade guarantees (no certificate authority, no trusted timestamp).

## Resume bullets

- Built SignSafe, a full-stack e-signature platform (FastAPI, Next.js, PostgreSQL, Redis) with email OTP identity checks, rate limiting and lockout, run with one `docker compose up`.
- Designed a SHA-256 hash-chained audit trail and an Ed25519 server seal so any edit to a PDF or log entry is detected and reported per check.
- Applied repository, strategy and facade patterns with constructor dependency injection, enabling in-memory fakes for fast pytest coverage of expiry, lockout, tamper and chain-break scenarios.
