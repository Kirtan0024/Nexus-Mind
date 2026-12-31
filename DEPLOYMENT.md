# Deploying NexusMind 24/7 Online (Permanent `https://` Link)

This guide deploys **NexusMind v1.2.0** to **Render** with a **PostgreSQL database** so anyone on any network (Wi-Fi, 4G, 5G, worldwide) can sign up and use NexusMind **24/7**, even when your laptop is turned off.

---

## Step 1: Rotate Your API Key First (Important!)

Before deploying publicly, go to **https://aistudio.google.com/apikey**:
1. Delete any API key that was ever pasted in chat.
2. Click **Create API key** to generate a fresh private key.
3. Keep it handy for **Step 3** (you will paste it directly into Render's dashboard — **never** commit it to GitHub).

---

## Step 2: Push NexusMind to GitHub (Safely)

Open PowerShell inside `c:\Users\Kirtan\Desktop\NexusMind`:

```powershell
git init
git branch -M main
git add .
git status
```

> **CRITICAL CHECK:** Before committing, verify in `git status` that **`.env`**, **`data/nexusmind.db`**, and **`data/uploads/`** are **NOT** listed (they are already ignored by `.gitignore`).

Then commit and push to a new GitHub repository (`https://github.com/new`, name it `NexusMind`):

```powershell
git commit -m "Release NexusMind v1.2.0 with auth and cloud deploy config"
git remote add origin https://github.com/<your-username>/NexusMind.git
git push -u origin main
```

---

## Step 3: Deploy on Render (Free Permanent `https://` Link)

1. Sign up / log in at **https://render.com** using your GitHub account.
2. Click **New +** → **Blueprint**.
3. Select your **`NexusMind`** GitHub repository.
4. Render automatically reads **`render.yaml`** and sets up:
   - **`nexusmind`** (FastAPI web service with automatic `https://` SSL certificate)
   - **`nexusmind-db`** (managed PostgreSQL database — `DATABASE_URL` is auto-linked!)
5. When Render prompts you for **`AI_API_KEY`**, paste your **fresh Gemini API key**.
6. Click **Apply** and wait ~2–3 minutes for the first build to complete.
7. Once status shows **Live**, Render gives you your permanent public link:
   ```text
   https://nexusmind.onrender.com
   ```
   *(If `nexusmind` is taken globally, Render generates a unique URL like `https://nexusmind-xxxx.onrender.com` — you can also attach your own custom domain later!)*

---

## Step 4: Verify Your Live Site

1. Open `https://<your-render-url>/api/health` and confirm:
   - `"status": "ok"`
   - `"version": "1.2.0"`
   - `"database": "connected"`
   - `"ai_configured": true`
2. Open `https://<your-render-url>` on your phone (using **mobile data**, not Wi-Fi!).
3. Click **Create Account**, sign in, and test:
   - English, हिन्दी, and ગુજરાતી chat
   - Photo upload & explanation
   - Microphone voice input & Listen voice output *(works automatically over HTTPS!)*
4. Share the link with your friends! Every friend creates their own account and gets a completely private chat history.

---

## Important Free-Tier Notes (Good to Know)

- **Cold start sleep:** On Render's free web plan, the app sleeps after ~15 minutes with zero visitors; the next visitor wakes it up in ~30–50 seconds. Upgrading to Render Starter (\$7/mo) eliminates sleep completely.
- **Database persistence:** All **users, sessions, conversations, and text messages** are saved permanently in **PostgreSQL**.
- **Uploaded photo/video files:** On Render's free plan, local disk (`data/uploads/`) resets when the server restarts or redeploys (chat text and user accounts remain intact). For permanent media storage in production, add a persistent disk or cloud object storage (Cloudinary / AWS S3 / Cloudflare R2).
- **Render free Postgres expiry:** Render's free PostgreSQL database expires after 30 days unless upgraded. For a longer-running free Postgres option, you can paste a free **Neon** (`https://neon.tech`) or **Supabase** PostgreSQL `DATABASE_URL` into Render's Environment tab — NexusMind automatically converts `postgres://` and `postgresql://` URLs to `postgresql+psycopg://`!

---

## Alternative: Railway Deployment

`Procfile` is already included, so you can also deploy on **https://railway.app**:
1. Create a new project from your GitHub `NexusMind` repo.
2. Add a **PostgreSQL** service and link `DATABASE_URL`.
3. Add environment variables: `ENVIRONMENT=production`, `AI_PROVIDER=gemini`, `AI_MODEL=gemini-3.5-flash-lite`, `AI_API_KEY=<your-fresh-key>`.
4. Railway starts NexusMind automatically using `Procfile` and gives you a public `https://` URL.
