# 🤖 AI Inventory Management System

> A full-stack AI-powered inventory management system with demand forecasting, real-time analytics, automated alerts, and role-based access control.

![Tech Stack](https://img.shields.io/badge/Frontend-React.js-61DAFB?style=flat&logo=react)
![Tech Stack](https://img.shields.io/badge/Backend-FastAPI-009688?style=flat&logo=fastapi)
![Tech Stack](https://img.shields.io/badge/ML-ARIMA-orange?style=flat)
![Tech Stack](https://img.shields.io/badge/Auth-JWT-black?style=flat)
![Deploy](https://img.shields.io/badge/Deployed-Vercel-black?style=flat&logo=vercel)

---

## 🌐 Live Demo

🔗 **Frontend:** [https://frontend-lac-ten-4hwsmurefq.vercel.app](https://frontend-lac-ten-4hwsmurefq.vercel.app)  
🔗 **Backend API:** [https://ai-invenventory-management-system.onrender.com/docs](https://ai-invenventory-management-system.onrender.com/docs)

> The backend runs on Render's free plan, so the first request after a quiet period can take up to a minute while the server wakes up.

### 👤 Guest Login

Try the live demo with this read-only account:

| Email | Password | Role |
|-------|----------|------|
| `Welcome_guest@outlook.in` | `123456` | Viewer (view only) |

> This account exists on the live demo only. If you run the project locally, create your own account. See [First Login](#-first-login).

---

## ✨ Features

### 🔐 Authentication & Security
- JWT-based login with **Remember Me (7 days)**
- **OTP-based forgot password** via Gmail SMTP
- Admin notification on every password reset request
- Role-based access: `Admin` `Manager` `Staff` `Viewer`
- bcrypt password hashing

### 📦 Inventory Management
- Add, edit, soft-delete products
- SKU-based duplicate detection
- Bulk CSV upload with row-wise error reporting
- Stock history with full audit trail (before/after values)
- Reorder point & reorder quantity per product

### 📊 AI Demand Forecasting
- **ARIMA model** with automatic order selection (AIC), trend detection, and seasonal ARIMA once there are 24+ months of data
- Picks the right model for the amount of history: Moving Average (1–2 months) → Exponential Smoothing (3–5 months) → ARIMA (6+ months)
- Monthly series built correctly: months with no sales count as 0, the unfinished current month is left out, cancelled orders are ignored, and one-off spikes are capped
- Real month labels, actual-vs-forecast chart and 95% confidence intervals, overall and per product
- **Sales history import**: upload past sales (`date, sku, quantity`) so forecasts work from day one, without touching stock or orders
- Days-of-stock-left and reorder-point prediction; new products fall back to their category average

### 📈 Analytics Dashboard
- KPI cards: inventory value, SKUs, orders, out-of-stock count
- Bar chart, Pie chart, Line chart (Recharts)
- Top selling products, turnover rate, stock status table
- AI-generated insights (danger / warning / info)

### 🔔 Smart Notifications
- Priority-based alerts: Critical → Warning → Info
- Out-of-stock, low stock, dead stock detection
- Lightweight navbar badge (polling every 30s)

### 🤖 AI Assistant
- Natural language inventory queries
- Rule-based engine: stock levels, value, trends
- Inventory snapshot sidebar
- Quick-ask prompts

### 👥 User Management
- Create / update / deactivate users
- Inline role change from table
- Last login tracking

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React.js, TailwindCSS, Recharts, Framer Motion |
| Backend | FastAPI, SQLAlchemy, SQLite |
| Auth | JWT (PyJWT), bcrypt |
| ML | ARIMA (statsmodels), pandas, numpy |
| Email | Gmail SMTP (smtplib) |
| Deploy | Vercel (frontend), Render (backend) |

---

## 📁 Project Structure

```
AI-Invenventory-Management-System/
├── frontend/
│   ├── src/
│   │   ├── components/     # Layout, Header, Sidebar, ProtectedRoute
│   │   ├── context/        # AuthContext
│   │   ├── pages/          # Dashboard, Inventory, Orders, Analytics...
│   │   ├── services/       # productAPI.js (axios)
│   │   └── hooks/
│   └── ...
│
├── backend/
│   └── app/
│       ├── routes/         # auth, product, orders, suppliers, analytics...
│       ├── ml/             # forecast_model.py (ARIMA)
│       ├── models.py       # SQLAlchemy models
│       ├── schemas.py      # Pydantic schemas
│       ├── database.py     # DB config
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
DATABASE_URL=sqlite:///./inventory.db   # local SQLite file (created automatically)
JWT_SECRET=any-long-random-string       # signs login tokens
APP_NAME=AI Inventory System
SENDER_EMAIL=your-gmail@gmail.com       # only needed for "Forgot password" emails
SENDER_PASSWORD=your-16-digit-app-password
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
```

> `SENDER_PASSWORD` is a [Gmail App Password](https://myaccount.google.com/apppasswords), not your normal Gmail password. Without these two values the app still works; only the forgot-password OTP email won't send.

```bash
# 5. Run migration (first time only)
python migrate.py

# 6. Start the server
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
- **Self sign-up:** anyone can click **Create an account** on the login page. Self-registered accounts are always **viewers** (read-only), and must confirm their email with a 6-digit code before they can sign in. This needs `SENDER_EMAIL` / `SENDER_PASSWORD` set. Until then the code is only printed in the backend log (`[VERIFY CODE FALLBACK]`). An optional [Cloudflare Turnstile](https://dash.cloudflare.com/?to=/:account/turnstile) CAPTCHA is turned on by setting `TURNSTILE_SECRET_KEY` (backend) and `VITE_TURNSTILE_SITE_KEY` (frontend).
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
| `did not find executable at ...python.exe` | The `venv` folder came from another computer. Delete it and create a fresh one (Backend Setup, step 2). |
| Website loads but login fails / no data | Check `VITE_API_URL` in `frontend/.env` points to your backend, and the backend terminal is running. Restart `npm run dev` after changing `.env`. |
| `Port 8001` or `5173` already in use | Another copy is still running. Close it, or use it. |
| Forecast shows "Forecast model failed" with `DLL load failed ... Application Control policy` | Windows Smart App Control / company policy is blocking `statsmodels`. The rest of the app works; ARIMA forecasts need that policy relaxed. If ARIMA can't load, forecasts automatically fall back to Exponential Smoothing and the chart says so. |
| Forgot-password OTP email doesn't arrive | Set `SENDER_EMAIL` and `SENDER_PASSWORD` (Gmail App Password) in `backend/.env`. |

---

## 📸 Screenshots

| Dashboard | Analytics |
|-----------|-----------|
| ![dashboard](screenshots/dashboard.png) | ![analytics](screenshots/analytics.png) |

| Inventory | AI Assistant |
|-----------|-------------|
| ![inventory](screenshots/inventory.png) | ![ai](screenshots/ai.png) |

---

## 🌍 Deployment

### Frontend → Vercel
```bash
cd frontend
npm run build
# Push to GitHub → Vercel auto-deploys
```

### Backend → Render
1. New Web Service → Connect GitHub repo
2. Root directory: `backend`
3. Build command: `pip install -r requirements.txt`
4. Start command: `uvicorn app.main:app --host 0.0.0.0 --port 10000`
5. Add environment variables from `.env`

---

## 👨‍💻 Author

**Aditya Sharma**  
🔗 [LinkedIn](https://www.linkedin.com/in/adityasharma200118/)  
🐙 [GitHub](https://github.com/adityasharma18)
