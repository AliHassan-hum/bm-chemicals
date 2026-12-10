# BM Chemicals: Full-Stack E-Commerce Platform

A full-stack web platform for selling washing powders, detergents and cleaning chemicals online, with a built-in **"Qurandazi" lucky-draw** system: every online order automatically earns a token, packet tokens bought in shops can be claimed on the site, and the winner is picked by a LangGraph workflow that needs **admin approval** before it is announced.

- **Live site:** https://bm-chemical-frontend.vercel.app
- **API docs (Swagger):** https://bm-chemical-backend.vercel.app/docs

## Features

**Customers**
- Sign up and log in (JWT), browse the catalog with category filters
- Checkout creates a real order (stock is deducted) and an automatic lucky-draw token
- "My Orders" page with live status and a printable invoice
- Forgot / reset password through an emailed one-time link
- Token Entry page to claim a token printed on a physical packet
- AI shopping assistant (chat widget) that answers from the live product list and the site's real rules

**Admin**
- Add and delete products with image upload and categories
- Update order status (cancelling an order restores its stock)
- Generate batches of packet token codes (1 to 200 at a time)
- Run lucky draws, review the selected candidate, then approve or reject; full draw history

**Security**
- Passwords hashed with bcrypt, JWT access tokens that expire after 30 minutes
- Role-based access enforced on the backend (`customer` / `admin`); public signup can only create customers
- Password-reset tokens are random, expire in 30 minutes and work once; responses never reveal whether an email exists
- Draw winners are picked with a cryptographically secure random source
- Secrets live in environment variables, not in the code

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | Next.js (App Router), React, Tailwind CSS v4 |
| UI design | Google Stitch design system, Inter font |
| Backend | FastAPI, Pydantic, SQLAlchemy |
| Database | PostgreSQL on Neon (SQLite fallback for local development) |
| Auth | JWT (python-jose), bcrypt |
| Draw engine | LangGraph |
| AI assistant | Google Gemini API (free tier, native REST API) |
| Images | Cloudinary |
| Email | Gmail SMTP (App Password) |
| Hosting | Vercel (frontend and backend as separate projects) |

## Architecture

```mermaid
flowchart LR
    U["Browser"] --> F["Next.js frontend on Vercel"]
    F -->|"REST and JWT"| B["FastAPI backend on Vercel"]
    B --> D[("Neon PostgreSQL")]
    B --> C["Cloudinary image storage"]
    B --> M["Gmail SMTP for reset emails"]
    B --> L["LangGraph draw engine"]
    L --> D
```

### How a lucky draw works

Vercel functions are stateless, so the pause between "pick a candidate" and "admin approves" is stored in PostgreSQL (`draws` table) instead of in memory. LangGraph runs two small graphs: one that audits the pool and selects a candidate, and one that finalizes the result after the admin decides.

```mermaid
sequenceDiagram
    participant A as Admin
    participant API as FastAPI
    participant G as LangGraph
    participant DB as PostgreSQL
    A->>API: POST /qurandazi/start-draw
    API->>DB: build the eligible token pool
    API->>G: selection graph (audit pool, pick candidate)
    G-->>API: candidate token
    API->>DB: save draw as PENDING_ADMIN_APPROVAL
    API-->>A: candidate and owner details
    A->>API: POST /qurandazi/admin-decision
    API->>G: decision graph (finalize winner)
    API->>DB: save WINNER_ANNOUNCED or DRAW_REJECTED_BY_ADMIN
```

The eligible pool contains online tokens from non-cancelled orders plus claimed packet tokens, and excludes tokens that already won.

## Screenshots

| Home | Catalog |
|---|---|
| ![Home](docs/screenshots/home.png) | ![Catalog](docs/screenshots/catalog.png) |

| Checkout | My Orders and invoice |
|---|---|
| ![Checkout](docs/screenshots/checkout.png) | ![My Orders](docs/screenshots/my-orders.png) |

| Admin dashboard | Lucky draw panel |
|---|---|
| ![Admin dashboard](docs/screenshots/admin-dashboard.png) | ![Lucky draw](docs/screenshots/lucky-draw.png) |

| Token entry | API docs |
|---|---|
| ![Token entry](docs/screenshots/token-entry.png) | ![API docs](docs/screenshots/api-docs.png) |

## API overview

Full interactive documentation is available at `/docs` on the backend.

| Area | Endpoints |
|---|---|
| Auth | `POST /register`, `POST /login`, `POST /forgot-password`, `POST /reset-password` |
| Products | `GET /products/`, `POST /products/` (admin), `PUT /products/{id}` (admin), `DELETE /products/{id}` (admin) |
| Orders | `POST /orders/`, `GET /orders/my-orders`, `GET /orders/all` (admin), `PATCH /orders/{id}/status` (admin) |
| Tokens | `POST /tokens/submit` (claim a packet token), `GET /tokens/my-tokens` |
| AI assistant | `POST /chat` (public, rate limited) |
| Lucky draw (admin) | `GET /qurandazi/pool`, `POST /qurandazi/generate-tokens`, `POST /qurandazi/start-draw`, `POST /qurandazi/admin-decision`, `GET /qurandazi/draws` |

## Project structure

```
bm-chemicals/
├── bm-chemical-backend/
│   ├── main.py             # FastAPI app: auth, products, orders, tokens
│   ├── api/qurandazi.py    # Lucky-draw admin API
│   ├── auditor_agent.py    # LangGraph draw engine
│   ├── models.py  schemas.py  database.py  deps.py  email_utils.py
│   └── requirements.txt
└── bm-chemical-frontend/
    └── src/
        ├── app/            # Pages: home, login, signup, checkout, dashboard, ...
        └── components/     # Navbar, Footer, DrawPanel
```

## Run it locally

**Backend** (Python 3.11+)

```bash
cd bm-chemical-backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env            # Windows: copy .env.example .env, then fill in the values
uvicorn main:app --reload
```

The API runs at http://127.0.0.1:8000 (docs at `/docs`). Without `DATABASE_URL` it falls back to a local SQLite file.

**Frontend** (Node 20+)

```bash
cd bm-chemical-frontend
npm install
npm run dev
```

The pages currently call the deployed backend (`https://bm-chemical-backend.vercel.app`). To use your local backend, change that URL in the page files (see the roadmap below).

**Create an admin.** Public signup always creates customers. Sign up normally, then promote the account in your database:

```sql
UPDATE users SET role = 'admin' WHERE email = 'you@example.com';
```

## Environment variables (backend)

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (for example from Neon). Optional locally |
| `SECRET_KEY` | JWT signing key. **Required in production.** Generate one with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `ALGORITHM` | Optional, defaults to `HS256` |
| `SMTP_HOST`, `SMTP_PORT` | Mail server, default `smtp.gmail.com` and `587` |
| `SMTP_USER`, `SMTP_PASSWORD`, `FROM_EMAIL` | Sender account and its Gmail App Password |
| `FRONTEND_URL` | Base URL used in password-reset links |
| `LLM_API_KEY` | Enables the AI assistant. Free key from [Google AI Studio](https://aistudio.google.com/apikey). Optional; without it the chat shows that the assistant is unavailable |
| `CHAT_MODEL` | Optional: Gemini model name. If empty, an available flash model is picked automatically |
| `CHAT_PER_IP_PER_HOUR`, `CHAT_DAILY_LIMIT` | Optional: questions per IP per hour (20) and site-wide questions per day (300) |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | Image storage. Optional; without them images go to a temporary folder |

## Deployment

Both services are deployed on Vercel from this one repository, each as its own Vercel project (the backend uses `@vercel/python` via `vercel.json`). The database is hosted on Neon and product images on Cloudinary, because the Vercel filesystem is temporary. Set the environment variables above in each project's settings; pushing to `main` deploys automatically.

## Known limitations and roadmap

- The API base URL is repeated across the frontend pages; move it to a single `NEXT_PUBLIC_API_BASE_URL` variable
- Checkout is single-product "Buy Now"; a multi-item cart and a payment gateway are not built yet
- `POST /tokens/submit` and `POST /forgot-password` are public and have no rate limiting
- CORS currently allows all origins, and the JWT is kept in `localStorage` (httpOnly cookies would be safer)
- The "Clients" tab is a UI placeholder
- No automated test suite yet
- Planned: pagination and search, product editing, order notification emails

## Author

Built by **Ali Hassan** ([@AliHassan-hum](https://github.com/AliHassan-hum)), BS Artificial Intelligence student, as a full-stack portfolio project.
