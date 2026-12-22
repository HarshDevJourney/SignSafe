<div align="center">

<img src="frontend/public/img/banner.svg" alt="SignSafe: sign it once, catch every change" width="100%">

<br>

**Upload a PDF or image, sign it with an emailed one-time code, and let anyone check later if it was changed, and exactly what changed.**

<br>

[![Watch the demo](https://img.shields.io/badge/%E2%96%B6_Watch_the_demo-Google_Drive-1a73e8?style=for-the-badge&logo=googledrive&logoColor=white)](https://drive.google.com/drive/folders/1WTpw1wUb4by-TKDgiHhd_4LXbk31_3jF)
[![Quick start](https://img.shields.io/badge/Quick_start-docker_compose_up-2496ED?style=for-the-badge&logo=docker&logoColor=white)](#-quick-start)

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js_14-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL_16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis_7-DC382D?style=flat-square&logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?style=flat-square&logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/tests-63_passing-0A9EDC?style=flat-square&logo=pytest&logoColor=white)

</div>

---

## What is SignSafe?

Signing a document is easy. Proving **weeks later, on someone else's computer**, that the file is still exactly what was signed is the hard part. SignSafe does that.

```mermaid
flowchart LR
    A["1. Sender<br/>uploads a file"] --> B["2. Signer proves<br/>their email<br/>with a code"]
    B --> C["3. Signer<br/>draws a<br/>signature"]
    C --> D["4. Server<br/>seals the file"]
    D --> E["5. Anyone can<br/>check it later"]
```

When someone checks a file, SignSafe answers two questions:

| Question | Answer |
|---|---|
| **Was it changed?** | **Valid** or **Tampered**, with the reason |
| **What was changed?** | Red and green lines for PDFs. Red boxes for images. |

**Four words used below**

| Word | Meaning |
|---|---|
| **Hash** | A short fingerprint of a file. Change one byte and the fingerprint changes completely. |
| **Seal** | The server signs the fingerprint with a secret key (Ed25519). Nobody else can fake it. |
| **Snapshot** | A tiny summary of the signed file (its text, or a small thumbnail), used to show what changed. |
| **Audit trail** | A list of everything that happened to a document. Each entry is locked to the one before it. |

---

## Demo

**[Watch the demo videos on Google Drive](https://drive.google.com/drive/folders/1WTpw1wUb4by-TKDgiHhd_4LXbk31_3jF)**

1. Upload a document and create the signing link
2. Open the link, request the code, read it in the Mailpit inbox
3. Draw a signature and sign
4. Open the audit trail and see the **Chain intact** badge
5. Verify the downloaded file: **Valid**
6. Change the file and verify again: **Tampered**, with the changes shown

---

## Features

- **Email code check.** 6-digit code, valid for 5 minutes. Three wrong guesses lock it for 15 minutes.
- **One-time signing links.** Work once, expire after 48 hours. Only the link's hash is stored.
- **PDFs and images.** PNG, JPEG and WEBP keep their format. PDFs get one extra last page with a QR code.
- **Invisible signature.** Nothing is drawn over your pages. The signature is hidden inside the file.
- **Tamper detection.** Any change to the file is caught.
- **See what changed.** Red and green lines for PDFs, red boxes for images.
- **Merkle tree for long PDFs and images.** Finds the changed pages and image tiles, and still shows every change in a very long file. See [Merkle tree](#-merkle-tree).
- **Tamper-proof history.** Editing a past event breaks the chain.
- **Tiny storage.** The original is deleted after signing. Only a small summary is kept. See [Storage](#-storage).
- **Public check page.** `/check/<id>` shows if a record is intact. Your file is hashed in your browser, so nothing is uploaded.
- **One command to run.** Everything runs in Docker, with a local inbox for emails.

---

## How it works

### 1. Signing

```mermaid
sequenceDiagram
    autonumber
    actor S as Sender
    actor G as Signer
    participant A as API
    participant D as Postgres
    participant M as Email inbox

    S->>A: Upload file and signer email
    A->>D: Save the file (temporary) and its hash
    A-->>S: One-time signing link

    G->>A: Open link and ask for a code
    A->>M: Email a 6-digit code
    G->>A: Enter the code
    G->>A: Draw the signature and sign

    Note over A: Hide the signature in the file<br/>Add a QR page (PDF only)<br/>Hash it and seal it<br/>Build the snapshot
    A->>D: Save hashes, seal and snapshot
    A->>D: Delete the original upload
    A-->>G: Signed file (download for 7 days)
```

### 2. Checking a file

```mermaid
flowchart TD
    F[/"File to check"/] --> H["Compute its hash"]
    H --> Q1{"Matches a signed<br/>document on record?"}
    Q1 -- yes --> Q2{"Seal valid and<br/>history intact?"}
    Q2 -- yes --> V["Valid"]
    Q2 -- no --> T["Tampered"]
    Q1 -- no --> L["Find the source document<br/>(hidden signature<br/>or QR page ID)"]
    L --> Q4{"Found it?"}
    Q4 -- yes --> D["Tampered<br/>and show what changed"]
    Q4 -- no --> N["Tampered<br/>no matching record"]

    classDef ok fill:#e6f7ef,stroke:#3fb27f,color:#14573a
    classDef bad fill:#fdecec,stroke:#ef5b5b,color:#7a1f1f
    class V ok
    class T,D,N bad
```

### 3. Showing what changed

The checked file is compared with the snapshot saved at signing time. Long PDFs and images use a [Merkle tree](#-merkle-tree) to find the changed parts first.

```mermaid
flowchart LR
    S[("Snapshot<br/>saved at signing")] --> C{"Compare"}
    U[/"File being checked"/] --> C
    C -->|PDF| P["Line by line<br/>red and green"]
    C -->|Image| I["Small grid<br/>red boxes on changed areas"]
```

Example of a tampered contract:

```diff
  Service agreement
- Total fee: $4,000
+ Total fee: $40,000
- Payment due: within 30 days
+ Payment due: within 3 days
+ The signer waives all rights to dispute.
```

Inside a changed line, the exact words that changed are highlighted too (`4,000` becomes `40,000`).

### 4. The audit trail

Each event stores the hash of the one before it. Change any old event and every hash after it stops matching.

The `document_signed` event also records the **hash of the snapshot** (and the Merkle root, for long PDFs). If anyone edits the stored snapshot later, it no longer matches the audit trail and the check shows a warning.

```mermaid
flowchart LR
    G([START]) --> E1["document_uploaded"]
    E1 --> E2["link_opened"]
    E2 --> E3["otp_verified"]
    E3 --> E4["document_signed"]
    E4 --> E5["tamper_detected<br/>(only if someone checks<br/>an altered copy)"]
```

---

## 🌳 Merkle tree

### What it is

A Merkle tree is a way to fingerprint a **long list** with **one hash**.

1. Hash every item (every page of a PDF, or every tile of an image).
2. Join neighbouring hashes in pairs and hash each pair.
3. Repeat until one hash is left. That is the **root**.

Change one item and its hash changes, so the hash above it changes, and so on up to the root. The other branches stay the same.

```mermaid
flowchart TD
    R["<b>Root</b><br/>one hash for the whole document"]
    R --> A["Pages 1-2"]
    R --> B["Pages 3-4"]
    A --> P1["Page 1"]
    A --> P2["Page 2"]
    B --> P3["Page 3"]
    B --> P4["Page 4<br/>EDITED"]

    classDef bad fill:#fdecec,stroke:#ef5b5b,color:#7a1f1f
    class R,B,P4 bad
```

Only the red path changed. Page 1, page 2 and page 3 are never looked at again.

### When we use it

| File | What we store | Why |
|---|---|---|
| **Short PDF** (under 20 pages) | One plain hash per page | Few pages, so a tree adds nothing |
| **Long PDF** (20 pages or more) | A Merkle tree over the pages, plus its root | Skip every untouched page |
| **Image** (always) | A Merkle tree over a grid of tiles, plus its root | Find which tiles changed |

The limit is `MERKLE_MIN_PAGES` (default `20`).

### Long PDFs

```mermaid
flowchart TD
    U[/"File being checked"/] --> T["Build its Merkle tree<br/>page hash = the page's lines<br/>+ what the page draws"]
    T --> Q{"Same root as<br/>the saved one?"}
    Q -- yes --> N["No content change<br/>(only hidden data differs)"]
    Q -- no --> W["Walk down the tree,<br/>only into branches that differ"]
    W --> C["Changed pages found"]
    C --> L["Compare only those pages<br/>line by line"]
    L --> S["Red and green view"]
```

Pages that match are shown as one line ("Pages 1 to 14: identical") and their text is never sent to the browser. If a page is added or removed, the pages are lined up by their hashes first.

**Why bother?** We measured a 300-page PDF with one page edited, page 251:

| | Simple hashes | Merkle tree |
|---|---|---|
| Change found and counted | Yes (+1, -40) | Yes (+1, -40) |
| Changed lines actually shown | **0** (the page list was cut off at 6,000 rows) | **All 41** |
| Rows sent to the browser | 6,000 | 41 |
| Time to check | about 1.6 seconds | about 1.6 seconds |

So the tree does **not** make the check faster, because reading the uploaded PDF takes most of the time. What it fixes is that a change deep in a long document is shown in full instead of being cut off.

### Images

```mermaid
flowchart LR
    I[/"Image"/] --> TH["96-pixel grayscale<br/>thumbnail"]
    TH --> TI["Split into 8x8 tiles<br/>and hash each tile"]
    TI --> MT["Merkle tree<br/>over the tiles"]
    MT --> D["Tiles that differ"]
    D --> CK["Check brightness change<br/>inside those tiles only"]
    CK --> B["Red boxes"]
```

The tree points at the tiles that differ. A second check then keeps only pixels that changed clearly. This stops a harmless re-save (lossy compression noise) from showing as an edit.

### Keeping the snapshot honest

The Merkle root is saved inside the snapshot. For long PDFs and images, each check rebuilds the tree from the saved snapshot and compares it with that root. The snapshot hash is also in the audit trail, for every document. If either does not match, the result carries a warning: *the stored summary failed its own integrity check*.

### Cost

The tree is rebuilt from data we already store, so the only extra storage is **one 32-byte root per long PDF or image** (written as 64 characters). Storage in [the maths below](#the-maths) does not change.

### What is built, and what is not

- **Built:** the tree, finding changed pages and tiles, the saved root, the audit record, the integrity warning.
- **In the code, not yet in the app:** proofs (`MerkleTree.proof` and `MerkleTree.verify`). They can show that one page belongs to a document without revealing the rest. They are tested, but no page or API uses them yet.

---

## 💾 Storage

**SignSafe does not keep your documents.** The original is deleted the moment signing finishes. The signed copy is deleted after 7 days. Only a small snapshot stays. Everything lives in Postgres, so there is no S3 or object storage to pay for.

### How we keep storage small

```mermaid
flowchart LR
    U[/"Upload<br/>~1 MB"/] --> S{"Signing"}
    S --> X["Original<br/>DELETED<br/>right away"]
    S --> F["Signed file<br/>kept 7 days<br/>~1 MB"]
    S --> K["Kept forever<br/>~20 KB<br/>hashes, seal, signature,<br/>audit trail, snapshot"]

    classDef gone fill:#fdecec,stroke:#ef5b5b,color:#7a1f1f
    classDef temp fill:#fff4e0,stroke:#e0a030,color:#6b4500
    classDef keep fill:#e6f7ef,stroke:#3fb27f,color:#14573a
    class X gone
    class F temp
    class K keep
```

Four tricks do the work:

| # | Trick | Saves |
|---|---|---|
| 1 | **Delete the original after signing.** Nothing needs it later. | 1 MB per document |
| 2 | **Delete the signed copy after 7 days** (`SIGNED_COPY_DAYS`). Any copy the user saved still verifies. | 1 MB per document, after a week |
| 3 | **Keep a snapshot, not the file.** Text for PDFs, a tiny thumbnail for images. | File size no longer matters |
| 4 | **Keep hashes, not content.** A hash is 32 bytes, however big the file is. | Proof without storing the file |

### What the snapshot holds

| File type | Snapshot | Why it is small |
|---|---|---|
| **PDF** | Text of each page, plus one hash of what each page draws. Long PDFs also keep the [Merkle root](#-merkle-tree). | Text is tiny once compressed |
| **Image** | A 96-pixel-wide grayscale thumbnail, plus the Merkle root of its tiles | A 10 MB photo and a 100 KB photo give the same small thumbnail |

The snapshot grows with the **amount of text**, not with the **size of the file**.

### What is kept, and for how long

| What | How long | Size |
|---|---|---|
| Original upload | Until signed, then deleted | 0 |
| Signed file | 7 days, then deleted | ~1 MB, temporary |
| Hashes, seal, signature image, audit trail | Forever | a few KB |
| Snapshot | Forever | 1 to 20 KB |

### The maths

**Example: 50,000 users, each signs 2 documents of 1 MB.**

```text
Total documents
  50,000 users x 2 documents = 100,000 documents


A) Keeping both files (the usual way)
  per document   = 1 MB original + 1 MB signed = 2 MB
  100,000 x 2 MB = 200,000 MB
                 = about 200 GB


B) SignSafe
  Kept forever:
    per document   = about 20 KB
    100,000 x 20 KB = 2,000,000 KB
                    = about 2 GB

  Kept 7 days (signed copies):
    signings per day = 100,000 / 365      = about 274
    copies alive     = 274 x 7 days       = about 1,918
    space            = 1,918 x 1 MB       = about 2 GB

  Total at any time = 2 GB + 2 GB = about 4 GB


Result
  200 GB  ->  4 GB     (about 50 times smaller)
```

| Setup | Storage for 100,000 documents | Smaller by |
|---|---|---|
| Keep original + signed file | ~200 GB | 1x |
| **SignSafe (default, 7-day copy)** | **~4 GB** | **~50x** |
| **SignSafe (`SIGNED_COPY_DAYS=0`)** | **~2 GB** | **~100x** |

Notes:
- **20 KB** is a round figure. Tests measured 11 to 20 KB per document. A 10-page contract was about 6 KB. A very long text document costs more. An image costs less.
- The 7-day part depends on how many people sign in the same week. If all 100,000 signed in one week, it would briefly reach 100 GB, then drop back.
- The forever part grows linearly: **every 1 million documents adds about 20 GB.**

### Keep no text at all

Set `SNAPSHOT_TEXT=hashed`. The snapshot then stores only secret-keyed hashes of each line.

| Mode | Added lines | Removed lines |
|---|---|---|
| `plain` (default) | Shown in green | Shown in red, with their text |
| `hashed` | Shown in green | Counted, but text not shown ("Removed line (text not stored)") |

Use `hashed` if the server should hold no copy of your document's words.

### Cleanup job

A background job runs at startup and then every hour. It deletes expired signed copies.

---

## Architecture

```mermaid
flowchart LR
    U(["Browser"]) --> W["<b>Web</b><br/>Next.js<br/>:3000"]
    W -->|REST| A["<b>API</b><br/>FastAPI<br/>:8000"]
    A --> D[("<b>PostgreSQL</b><br/>hashes, snapshots,<br/>audit trail,<br/>7-day signed copies")]
    A --> R[("<b>Redis</b><br/>codes and<br/>rate limits")]
    A --> M["<b>Mailpit</b><br/>local inbox<br/>:8025"]
    A --> K[/"Ed25519 key<br/>(Docker volume)"/]
```

| Layer | Tools |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy 2, Pydantic |
| Documents | pypdf, reportlab (QR page), Pillow (images) |
| Security | SHA-256, Ed25519 (`cryptography`), HMAC |
| Data | PostgreSQL 16, Redis 7 |
| Frontend | Next.js 14, React 18, TypeScript, Tailwind CSS |
| Dev and test | Docker Compose, Mailpit, pytest |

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
| Mailpit (code emails) | http://localhost:8025 |

Run the tests:

```bash
docker compose run --rm api pytest -v
```

<details>
<summary><b>Scan the QR code with your phone</b></summary>

<br>

The QR contains `FRONTEND_URL`, which is `http://localhost:3000` by default and works only on your own computer. To scan from a phone on the same Wi-Fi, put your computer's address in `.env`:

```env
FRONTEND_URL=http://192.168.1.20:3000
NEXT_PUBLIC_API_URL=http://192.168.1.20:8000/api
```

Then run `docker compose up --build` again. The address is written into each QR at signing time, so set it before you sign.

</details>

<details>
<summary><b>Settings</b></summary>

<br>

| Variable | Values | What it does |
|---|---|---|
| `EMAIL_BACKEND` | `smtp` (default), `console` | `smtp` sends to Mailpit. `console` prints the code in the API logs. |
| `OTP_STORE` | `redis` (default), `memory` | Where code hashes live. |
| `SESSION_SECRET` | any text | Protects codes and sessions. Change it outside a demo. |
| `FRONTEND_URL` | URL | The address inside the QR code. |
| `SIGNED_COPY_DAYS` | `7` (default), `0` or more | Days the signed file can be downloaded. `0` keeps no copy. |
| `SNAPSHOT_TEXT` | `plain` (default), `hashed` | `hashed` keeps no text at all. |
| `MERKLE_MIN_PAGES` | `20` (default) | PDFs with at least this many pages use a Merkle tree. Shorter ones use plain hashes. |

Changing `SESSION_SECRET` later makes old `hashed` snapshots stop matching, so keep it stable.

</details>

---

## Security

| Risk | How it is handled |
|---|---|
| Stolen database | Links and codes are stored only as hashes. Originals are deleted after signing. Signed copies are deleted after 7 days. With `SNAPSHOT_TEXT=hashed`, no document text is kept. |
| Guessing the code | 3 attempts, then a 15-minute lock. Requests are rate limited. |
| Reusing a link | One use only, expires after 48 hours. |
| Skipping the code check | Signing needs a 15-minute session token that exists only after the code is verified. |
| Editing the file | The file hash no longer matches the sealed hash. |
| Editing the history | The audit chain breaks at the edited event. |
| Faking the seal | Only the server holds the private key. |
| Bad uploads | File type is checked by content, not name. 10 MB limit. |
| Errors | Users see a plain message, never a stack trace. A failed signing changes nothing. |

---

## API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/documents` | Upload a file and emails, get the signing link |
| `GET` | `/api/sign/{token}` | Check the link, get document info |
| `GET` | `/api/sign/{token}/pdf` | Preview the document |
| `POST` | `/api/sign/{token}/otp/request` | Email a one-time code |
| `POST` | `/api/sign/{token}/otp/verify` | Check the code, get a session token |
| `POST` | `/api/sign/{token}/submit` | Submit the signature, stamp and seal |
| `GET` | `/api/documents/{id}/audit` | Audit trail, chain status, download availability |
| `GET` | `/api/documents/{id}/download` | Download the signed file. `410` after the copy expires. |
| `POST` | `/api/verify` | Upload a file, get Valid or Tampered, plus `diff` when the original is found |
| `GET` | `/api/check/{id}` | Public record status (what the QR opens) |
| `GET` | `/api/health` | Health check |

---

## Code design

Small layers, each with one job. Anything external (Redis, email) can be swapped.

```mermaid
flowchart LR
    R["Routers<br/>receive requests"] --> SV["Services<br/>signing, otp, audit, pdf,<br/>images, crypto, tokens,<br/>snapshot, diff, maintenance"]
    SV --> RP["Repositories<br/>only code that<br/>touches the database"]
    SV --> ST["Stores and senders<br/>Redis or memory<br/>SMTP or console"]
```

Dependencies are passed in, not created inside, so tests use fakes and need no running services.

---

## Tests

63 tests, all passing. They use an in-memory database, so they need no Docker.

| Area | Checked |
|---|---|
| **Signing** | Full flow gives a valid chain. Links expire, cannot be reused, and need a verified code. Three wrong codes lock the request. |
| **Files** | Wrong types and oversized uploads are rejected. PDFs gain one QR page. Images stay images. |
| **Tamper detection** | One changed byte gives Tampered. Editing an audit row breaks the chain at that event. |
| **What changed** | Added and removed lines, changed words, removed pages, edited images, files with the hidden signature stripped. |
| **Merkle tree** | Same root for the same list and a different root for any edit. Finds exactly the edited leaves in lists of up to 100 items. Proofs verify and forged ones fail. A long PDF compares only its changed page. Removed pages still line up. An edited snapshot is detected. Images find only the touched tiles, and a lossy JPEG re-save (quality 92) shows no change. |
| **Storage** | Original deleted after signing. Snapshot stays small. Changes still shown after the signed copy expires. `hashed` mode keeps no text. |

---

## Project structure

```text
signsafe/
├── backend/
│   ├── app/
│   │   ├── main.py  config.py  db.py  deps.py  models.py  schemas.py  exceptions.py
│   │   ├── repositories/    # database access
│   │   ├── stores/          # code storage (Redis, in-memory)
│   │   ├── senders/         # email (SMTP, console)
│   │   ├── services/        # signing, otp, audit, pdf, images, crypto, tokens,
│   │   │                    # snapshot, merkle, diff, maintenance
│   │   └── routers/         # documents, signing, verify
│   └── tests/
├── frontend/
│   └── src/
│       ├── app/             # pages: /, /new, /sign/[token], /done/[id], /verify, /check/[id]
│       ├── components/      # SignaturePad, AuditTimeline, VerifyResult, DiffView, ...
│       └── lib/             # API client and types
├── docker-compose.yml
└── .env.example
```

---


## Ideas for next

- A page or API that uses Merkle proofs, to prove one clause without showing the rest
- A daily published root hash, so past records cannot be quietly rewritten
- Multiple signers in a set order
- Click-to-place signature position
- Sender accounts with login
- Certificate of completion PDF

---

<div align="center">

Built by **[Harsh Goel](https://github.com/HarshDevJourney)** · NSUT

Demo project, not legally binding. All dependencies are free and open source.

</div>