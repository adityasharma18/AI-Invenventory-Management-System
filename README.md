<div align="center">

# 🤖 AI Inventory Management System

**A full-stack, AI-powered inventory platform with ARIMA demand forecasting, real-time analytics, smart alerts and role-based access control.**

<a href="https://frontend-lac-ten-4hwsmurefq.vercel.app" target="_blank">
  <img src="https://img.shields.io/badge/%F0%9F%9A%80_Try_the_Live_Demo-Click_Here-4F46E5?style=for-the-badge" alt="Try the Live Demo" height="45">
</a>

<p>
  <a href="https://frontend-lac-ten-4hwsmurefq.vercel.app"><b>🌐 Open the App</b></a> ·
  <a href="https://ai-invenventory-management-system.onrender.com/docs"><b>📘 API Docs</b></a> ·
  <a href="#-guest-login"><b>👤 Guest Login</b></a> ·
  <a href="#-getting-started"><b>🚀 Run Locally</b></a>
</p>

![React](https://img.shields.io/badge/Frontend-React_19-61DAFB?style=flat&logo=react)
![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat&logo=fastapi)
![PostgreSQL](https://img.shields.io/badge/Database-PostgreSQL_(Neon)-4169E1?style=flat&logo=postgresql&logoColor=white)
![ARIMA](https://img.shields.io/badge/ML-ARIMA-orange?style=flat)
![JWT](https://img.shields.io/badge/Auth-JWT-black?style=flat)
![Vercel](https://img.shields.io/badge/Frontend-Vercel-black?style=flat&logo=vercel)
![Render](https://img.shields.io/badge/Backend-Render-46E3B7?style=flat&logo=render&logoColor=black)

</div>

---

## 🌐 Live Demo

| | Link |
|---|---|
| 🖥️ **Web App** | **[👉 Click here to open the live app](https://frontend-lac-ten-4hwsmurefq.vercel.app)** |
| 📘 **API Docs (Swagger)** | [ai-invenventory-management-system.onrender.com/docs](https://ai-invenventory-management-system.onrender.com/docs) |

> ⏳ **First visit may take up to a minute.** The backend runs on Render's free plan and goes to sleep when idle. The login page shows *"Waking up the server…"* and retries automatically, so just wait a moment.

### 👤 Guest Login

Use this read-only account to explore the live app:

| Email | Password | Role |
|-------|----------|------|
| `Welcome_guest@outlook.in` | `123456` | Viewer (view only) |

Or click **"New here? Create an account"** on the login page to sign up with your own email (viewer access, email verification required).

> These accounts exist on the live demo only. If you run the project locally, create your own account. See [First Login](#-first-login).

---

## ✨ Features

### 🔐 Authentication & Security
- JWT login with **Remember Me (7 days)**
- **Self sign-up** with **email verification** (6-digit code, 15-minute expiry, limited attempts) and optional **Cloudflare Turnstile CAPTCHA**
- **OTP-based forgot password**: single-use codes, attempt limits, admin notified of every reset
- Role-based access (`Admin` `Manager` `Staff` `Viewer`) **enforced by the backend** on every request
- bcrypt password hashing; deactivated users are locked out immediately
- Friendly login errors and auto-retry while the free-tier server wakes up

### 📦 Inventory Management
- Add, edit and soft-delete products, with SKU-based duplicate detection
- **Bulk CSV upload** that accepts common column names (`product_name`, `qty`, `mrp`…), prices like `₹1,299`, and Excel CSV exports, with a row-by-row error report
- Stock history with a full audit trail (before/after values)
- Reorder point and reorder quantity per product
- Orders and suppliers management

### 📊 AI Demand Forecasting
- **ARIMA model** with automatic order selection (AIC), trend detection, and seasonal ARIMA once there are 24+ months of data
- Picks the right model for the amount of history: Moving Average (1–2 months) → Exponential Smoothing (3–5 months) → ARIMA (6+ months)
- Monthly series built correctly: months with no sales count as 0, the unfinished current month is left out, cancelled orders are ignored, and one-off spikes are capped
- Real month labels, **actual-vs-forecast chart** and 95% confidence intervals, overall and per product
- **Sales history import**: upload past sales (`date, sku, quantity`) so forecasts work from day one, without touching stock or orders
- Days-of-stock-left and reorder-point prediction; new products fall back to their category average

### 📈 Analytics Dashboard
- KPI cards: inventory value, SKUs, orders, out-of-stock count
- Bar, pie and line charts (Recharts)
- Top-selling products, turnover rate, stock status table
- AI-generated insights (danger / warning / info)

### 🔔 Smart Notifications
- Priority-based alerts: Critical → Warning → Info
- Out-of-stock, low-stock and dead-stock detection
- Lightweight navbar badge (polling every 30s)

### 🤖 AI Assistant
- Natural-language inventory questions
- Rule-based engine: stock levels, value, trends
- Inventory snapshot sidebar and quick-ask prompts

### 👥 User Management
- Create, update and deactivate users
- Inline role change from the table
- Last login tracking

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 19, Vite, TailwindCSS, Recharts, Framer Motion, Axios |
| Backend | FastAPI, SQLAlchemy 2, Pydantic |
| Database | PostgreSQL on **Neon** (live), SQLite (local development) |
| Auth & Security | JWT (PyJWT), bcrypt, email verification, Cloudflare Turnstile |
| ML | ARIMA & seasonal ARIMA (statsmodels), exponential smoothing, pandas, numpy |
| Email | Gmail SMTP (smtplib) |
| Hosting | Vercel (frontend), Render (backend), Neon (database) |

---

## 📸 Screenshots

| Dashboard | Analytics |
|-----------|-----------|
| ![dashboard](screenshots/dashboard.png) | ![analytics](screenshots/analytics.png) |

| Inventory | AI Assistant |
|-----------|-------------|
| ![inventory](screenshots/inventory.png) | ![ai](screenshots/ai.png) |

<div align="center">

**Like what you see? [👉 Try it live](https://frontend-lac-ten-4hwsmurefq.vercel.app)**

</div>

---

## 📈 Getting Real Forecasts

The forecast needs sales history. On a fresh install it shows *"No sales data yet"*. Two ways to give it data:

1. **Record orders** as they happen (Orders page). Each finished month becomes one data point.
2. **Import past sales** (admin or manager): **Forecast → Sales History → Template**, fill in your past sales, then **Upload CSV**.

```csv
date,sku,quantity
2026-01-15,SKU001,12
2026-02-03,SKU001,9
2026-02-20,SKU001,6
```

- Dates can be `YYYY-MM-DD`, `DD/MM/YYYY`, `YYYY-MM` or `Jan 2026`. Daily rows are added up per month.
- Uploading a month again replaces it, so re-uploading the same file is safe.
- Only finished months can be imported; this month's sales are recorded as orders.
- **6+ months** of history per product switches the forecast to ARIMA.

---

## 📁 Project Structure

```
AI-Invenventory-Management-System/
├── frontend/
│   ├── src/
│   │   ├── components/     # Layout, Header, Sidebar, ProtectedRoute, Turnstile
│   │   ├── context/        # AuthContext
│   │   ├── pages/          # Dashboard, Inventory, Orders, Forecast, Analytics...
│   │   ├── services/       # productAPI.js (axios + auth interceptors)
│   │   └── hooks/
│   └── ...
│
├── backend/
│   └── app/
│       ├── routes/         # auth, product, orders, forecast, suppliers, analytics, captcha...
│       ├── ml/             # forecast_model.py (ARIMA / smoothing / moving average)
│       ├── models.py       # SQLAlchemy models
│       ├── schemas.py      # Pydantic schemas
│       ├── database.py     # DB config + automatic table setup
│       └── main.py         # FastAPI app
└── README.md
```

---

## 🚀 Getting Started

### Prerequisites
- Python 3.10 – 3.13
- Node.js 18+
- Git

The app runs as two servers: the **backend** (FastAPI, port `8001`) and the **frontend** (React + Vite, port `5173`). Use one terminal for each.

---

### Backend Setup

```bash
# 1. Clone the repo
git clone https://github.com/adityasharma18/AI-Invenventory-Management-System.git
cd AI-Invenventory-Management-System/backend

# 2. Create a virtual environment
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your .env from the template
cp .env.example .env        # Windows: copy .env.example .env
```

Fill in `backend/.env`:
```env
DATABASE_URL=sqlite:///./inventory.db   # local SQLite file, or a PostgreSQL URL (e.g. Neon)
JWT_SECRET=any-long-random-string       # signs login tokens
APP_NAME=AI Inventory System
SENDER_EMAIL=your-gmail@gmail.com       # for sign-up codes and forgot-password emails
SENDER_PASSWORD=your-16-digit-app-password
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
TURNSTILE_SECRET_KEY=                   # optional: turns on the sign-up CAPTCHA
```

> `SENDER_PASSWORD` is a [Gmail App Password](https://myaccount.google.com/apppasswords), not your normal Gmail password. Without it the app still works, but sign-up and reset codes are only printed in the backend terminal instead of being emailed.

```bash
# 5. Start the server (tables are created automatically on first start)
python -m uvicorn app.main:app --reload --port 8001
```

API docs: `http://127.0.0.1:8001/docs`

---

### Frontend Setup

In a second terminal:

```bash
cd AI-Invenventory-Management-System/frontend

# 1. Install dependencies
npm install

# 2. Create your .env from the template
cp .env.example .env        # Windows: copy .env.example .env
```

`frontend/.env` tells the website where the backend is:
```env
VITE_API_URL=http://127.0.0.1:8001
VITE_TURNSTILE_SITE_KEY=                # optional: must match TURNSTILE_SECRET_KEY
```

```bash
# 3. Start the dev server
npm run dev
```

App: `http://localhost:5173`

---

### Running it again later

Once set up, starting the app only takes two commands:

```bash
# Terminal 1 — backend
cd backend
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
python -m uvicorn app.main:app --reload --port 8001

# Terminal 2 — frontend
cd frontend
npm run dev
```

Stop either server with `Ctrl + C`.

---

## 🔑 First Login

There is no built-in default account. With the backend running and an **empty database**, create your first user. The first account is always made an **admin**, and it's the only one that can be created without logging in:

**Windows (PowerShell)**
```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8001/auth/create-user -ContentType "application/json" -Body '{"email":"you@example.com","password":"choose-a-password","role":"admin"}'
```

**macOS / Linux**
```bash
curl -X POST http://127.0.0.1:8001/auth/create-user \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"choose-a-password","role":"admin"}'
```

Then log in at `http://localhost:5173`.

After that, new accounts can be created in two ways:
- **Self sign-up:** anyone can click **Create an account** on the login page. Self-registered accounts are always **viewers** (read-only) and must confirm their email with a 6-digit code before they can sign in. Until `SENDER_EMAIL` / `SENDER_PASSWORD` are set, the code is only printed in the backend log (`[VERIFY CODE FALLBACK]`). The optional [Cloudflare Turnstile](https://dash.cloudflare.com/?to=/:account/turnstile) CAPTCHA is turned on by setting **both** `TURNSTILE_SECRET_KEY` (backend) and `VITE_TURNSTILE_SITE_KEY` (frontend).
- **By an admin:** from the **Users** page, with any role. An admin can also upgrade a viewer's role there.

### Roles & permissions

Every API request needs a login token, and the backend checks the user's role:

| Role | Can do |
|------|--------|
| `viewer` | View dashboard, analytics, forecasts, AI assistant (read-only) |
| `staff` | Viewer + manage orders, edit/delete inventory |
| `manager` | Staff + add products, bulk upload, import sales history, manage suppliers |
| `admin` | Everything, including creating and managing users |

> Testing the API in `/docs`: log in with `POST /auth/login`, copy the `token`, click **Authorize** 🔒 at the top and paste it.

---

## 🧰 Troubleshooting

| Problem | Fix |
|---------|-----|
| Live site says *"Waking up the server…"* | Normal on Render's free plan after it's been idle. Wait up to a minute; it retries by itself. |
| `did not find executable at ...python.exe` | The `venv` folder came from another computer. Delete it and create a fresh one (Backend Setup, step 2). |
| Website loads but login fails / no data | Check `VITE_API_URL` in `frontend/.env` points to your backend, and the backend terminal is running. Restart `npm run dev` after changing `.env`. |
| `Port 8001` or `5173` already in use | Another copy is still running. Close it, or use it. |
| Forecast says *"No sales data yet"* | Add orders, or import past sales. See [Getting Real Forecasts](#-getting-real-forecasts). |
| Forecast note says *"ARIMA unavailable"* | `statsmodels` couldn't load (e.g. Windows Smart App Control blocking its DLL). Forecasts still work with Exponential Smoothing; allow the DLL or run on another machine for ARIMA. |
| Sign-up says *"Please complete the CAPTCHA check"* but no CAPTCHA is shown | Only one of the two Turnstile keys is set. Set both, or neither. |
| Sign-up / reset code email doesn't arrive | Set `SENDER_EMAIL` and `SENDER_PASSWORD` (Gmail App Password). Until then the code is in the backend log. |

---

## 🌍 Deployment

### Database → Neon (PostgreSQL)
1. Create a project at [neon.tech](https://neon.tech) and copy its connection string.
2. Use it as `DATABASE_URL` on the backend. Tables are created automatically on first start.

### Backend → Render
1. New **Web Service** → connect the GitHub repo → runtime **Python**
2. Root directory: `backend`
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
5. Environment variables: `DATABASE_URL`, `JWT_SECRET`, `SENDER_EMAIL`, `SENDER_PASSWORD`, and optionally `TURNSTILE_SECRET_KEY`
6. Add your frontend URL to `allow_origins` in `backend/app/main.py` (CORS)

### Frontend → Vercel
1. Import the repo, root directory: `frontend`
2. Environment variables: `VITE_API_URL` = your Render URL, and optionally `VITE_TURNSTILE_SITE_KEY`
3. Every push to `main` redeploys automatically (Render and Vercel both)

---

## 👨‍💻 Author

**Aditya Sharma**  
🔗 [LinkedIn](https://www.linkedin.com/in/adityasharma200118/)  
🐙 [GitHub](https://github.com/adityasharma18)

<div align="center">

⭐ If you found this project useful, consider giving it a star!

**[🚀 Try the Live Demo](https://frontend-lac-ten-4hwsmurefq.vercel.app)**

</div>
