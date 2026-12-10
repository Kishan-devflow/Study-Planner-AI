# Study Planner AI

A full-stack exam planner with Supabase email/password authentication, a React/Vite workspace, and a FastAPI schedule-generation API. Students enter an exam date plus subject names, chapter counts, and current mastery; lower-mastery subjects are prioritized in the generated schedule. Plans can be saved to a user-owned Supabase table and revisited or deleted from the dashboard.

## Set up Supabase

1. In the Supabase dashboard, enable Email authentication. Configure email confirmation according to how you want new accounts to sign in.
2. In the root `.env`, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` for the same project. Set `VITE_API_URL=http://127.0.0.1:8000` for local development.
3. Open Supabase **SQL Editor**, paste and run [`database/study_planner.sql`](database/study_planner.sql). It creates the private per-user `study_plans` table and row-level security policies. It is safe to rerun.
4. Optional: set `GEMINI_API_KEY` and `GEMINI_MODEL` in `backend/.env` to enable Gemini schedule generation. Without a Gemini key, the API makes a deterministic schedule that still distributes chapters and prioritizes lower mastery.

## Run locally

Use Node.js 20+ and Python 3.11+.

```powershell
# Terminal 1
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2, from the project root
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5180
```

Open the local URL printed by Vite. Sign up with an email and password, confirm the email if that option is enabled in Supabase, then log in. The Planner generates the schedule; **Save plan** stores it in Supabase. Dashboard supports viewing and deleting saved plans. Logout ends the Supabase session.

## Deploy to Vercel

Keep the Vercel project root set to the repository root. `vercel.json` installs the frontend dependencies and runs its production build. Configure `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`, and `VITE_API_URL` in the Vercel project settings; `VITE_API_URL` must point to a deployed backend, not `localhost`.

## Project structure

- `frontend/` React, TypeScript, Vite, responsive landing page and authenticated workspace.
- `backend/app/planner_api.py` authenticated plan generation and Supabase persistence endpoints.
- `database/study_planner.sql` saved-plan table and per-user row-level security policies.
- `backend/app/config.py` shared Supabase and optional Gemini configuration.
- `documentation/` setup guides, project proposal, and presentation outline.
- `documentation/reports/` project report source and exported DOCX/PDF deliverables.
