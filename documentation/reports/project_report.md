# Study Planner AI
## Project Proposal and Technical Report

**Prepared:** 9 December 2026  
**Project type:** Full-stack personalized exam study planner

## Executive summary

Study Planner AI helps students turn an exam date, subject list, chapter counts, and self-estimated mastery into a dated revision schedule. Students can review the schedule, save it to their account, and return to it from the dashboard. The application combines a React and TypeScript web client, a FastAPI service, Supabase authentication and PostgreSQL storage, and an optional Google Gemini API call. When the AI service is not configured or returns an invalid schedule, a deterministic scheduling algorithm still produces a usable plan.

This report reflects the current code in the repository. The frontend implements the exam planner and saved-plan dashboard. The backend also contains a separate assessment and learning-path prototype branded “EduPath AI”; that diagnostic workflow is not the primary UI flow described here. These two code paths should be kept distinct when presenting the project.

## 1. Project proposal

### 1.1 Problem

Students often have to plan revision across several subjects without a clear way to account for different chapter loads, their own confidence in each subject, and the time remaining before an exam. A generic timetable gives every subject equal attention even when some topics need more review. Manually balancing all these constraints takes time and can leave students unsure what to study next.

### 1.2 Proposed solution

Study Planner AI accepts an exam date and a list of subjects. For each subject, a student enters the number of chapters and an estimated mastery percentage. The application creates one scheduled study item per chapter, gives lower-mastery subjects earlier priority, and distributes sessions across morning, afternoon, and evening slots before the exam. Students can save plans to a private dashboard, view their schedule later, and delete plans they no longer need.

The public landing page explains the service, sign-up and login use Supabase Auth, and the authenticated workspace provides Dashboard, Planner, and About views. Google sign-in is also available when enabled in Supabase.

### 1.3 Objectives

1. Generate a practical schedule from an exam date, subject names, chapter counts, and mastery estimates.
2. Give earlier study slots to subjects with lower reported mastery.
3. Distribute all supplied chapters over the days leading up to the exam using morning, afternoon, and evening slots.
4. Let each student save, view, and delete their own plans.
5. Keep schedule generation available through a deterministic fallback when Gemini is unavailable.
6. Protect saved plans with authenticated access and Supabase row-level security.
7. Provide a responsive interface that supports account creation, login, logout, planning, and dashboard review.

### 1.4 AI tools used

**Google Gemini API.** The FastAPI planner can call Gemini using the configured model, defaulting to `gemini-2.0-flash`. The request contains the exam date, subject names, chapter counts, mastery percentages, and the chapter units produced by the baseline planner. The model is prompted to return a JSON schedule that includes every chapter once, stays before the exam date, uses an allowed time slot, and gives lower-mastery subjects earlier attention. The API key is read by the backend from environment configuration; it is not embedded in the browser bundle.

**Rule-based scheduling.** AI is optional. The backend first creates a valid baseline schedule by sorting subjects by mastery from low to high, creating chapter units, and distributing those units across the available daily slots. The frontend can also generate a local fallback schedule if the API request fails. Therefore, the application does not require an AI response to produce a schedule.

**Model scope.** Gemini is used at inference time through an API. This project does not train or fine-tune a machine-learning model. The application does not claim that Gemini predicts exam outcomes or measures mastery; mastery is supplied by the student.

### 1.5 Four-member work allocation

| Team role | Main responsibilities | Expected deliverables |
|---|---|---|
| UI/UX | Define user flows, page layout, visual hierarchy, responsive behavior, form states, and accessible labels. Review the landing page, authentication screens, planner, dashboard cards, and schedule table. | Wireframes or prototype, design decisions, interaction specifications, and reviewed visual updates. |
| Frontend | Build the React and TypeScript interface; implement routing, sign-up/login states, subject-row inputs, validation, schedule rendering, dashboard actions, and client-side Supabase integration. | Working responsive web interface connected to authentication, planner API, and saved-plan data. |
| Backend | Implement FastAPI endpoints, validate planner inputs and model output, build deterministic fallback schedules, integrate Gemini on the server, verify Supabase sessions, and persist user-owned records. | API routes, scheduling logic, environment configuration, and database integration. |
| Testing | Prepare test cases and sample data; verify authentication, input validation, schedule coverage and dates, API failures and fallback behavior, save/view/delete, row-level security, browser responsiveness, and deployment configuration. Record defects and re-test fixes. | Test plan, execution results, defect log, regression checks, and release-readiness summary. |

The table allocates responsibilities by role; it does not assign individual names. The repository documents a prior API workflow check for the diagnostic prototype, but it does not contain a complete test report for the current Study Planner UI. The testing role should record the planner-specific results before submission or release.

## 2. Technical report

### 2.1 Architecture

The application has three main layers:

1. **Frontend:** React, TypeScript, and Vite render the landing page, authentication views, planner form, schedule table, dashboard, and About page. Supabase JS manages browser authentication and the dashboard’s saved-plan operations. The frontend sends generation requests to the FastAPI service and includes the signed-in access token.
2. **Backend:** FastAPI validates request fields, verifies the Supabase bearer token, constructs a baseline schedule, optionally requests a Gemini schedule, validates the response, and writes or reads plans through the Supabase REST API using the user’s token.
3. **Data and identity:** Supabase Auth identifies each student. PostgreSQL stores saved plans in `public.study_plans`; JSONB fields hold the subject list and generated schedule. Row-level security policies restrict reading, inserting, and deleting plans to the authenticated owner.

**Request flow:** Student enters plan details → React calls FastAPI → FastAPI builds a deterministic schedule → optional Gemini generation → backend validates the schedule → React displays it → student saves it to Supabase → dashboard loads the student’s saved plans.

The frontend also has a local schedule fallback if the API request is unavailable. This fallback can display a generated schedule, but saving and account-specific dashboard access still require valid Supabase configuration. For a public Vercel deployment, the frontend needs its Supabase environment variables and a reachable hosted FastAPI URL; a browser-side `localhost` API URL only works on the developer’s machine.

### 2.2 Technology stack

| Layer | Technologies and purpose |
|---|---|
| Client | React, TypeScript, Vite, React Router, Lucide icons, Tailwind CSS integration; builds the responsive single-page application. |
| API | Python, FastAPI, Pydantic, HTTPX; validates requests, communicates with Supabase and optionally Gemini. |
| Authentication and database | Supabase Auth and PostgreSQL; protects accounts and stores user-owned study plans with row-level security. |
| Generative AI | Google Gemini API; optionally proposes a structured schedule from the validated student inputs. |
| Deployment | Vercel for the frontend; FastAPI must be deployed to a separate reachable service and configured with environment variables. |

### 2.3 Dataset and input data

The main planner does not depend on a historical training dataset. Its schedule is based on inputs entered by the student:

| Data | Source | Use |
|---|---|---|
| Exam date | Student | Defines the final date; scheduled sessions must occur before it. |
| Subject name | Student | Labels the subject for each session. |
| Chapter count | Student | Determines the number of chapter units scheduled for that subject. |
| Mastery percentage | Student estimate, 0–100 | Orders subjects so lower-mastery subjects receive earlier attention. |
| Time-slot labels | Application constants | Uses Morning, Afternoon, and Evening for readable schedule entries. |
| Saved plan | Student’s generated inputs and schedule | Stored in Supabase for dashboard display and later retrieval. |

The repository also contains a separate assessment prototype with five catalog subjects, eight Data Structures topics, and 40 authored multiple-choice questions. Those questions support diagnostic scoring and an assessment-based learning-path API in the backend; they are not the data source for the current exam-date/chapter scheduler. No external benchmark dataset or training/validation/test split is supplied. Student mastery percentages are self-reports, not observed quiz scores.

### 2.4 Scheduling method and model details

**Input validation.** The backend requires an exam date in the future, between one and twenty uniquely named subjects, chapter counts from 1 to 200, and mastery values from 0 to 100. Subject names are trimmed and case-insensitive duplicates are rejected.

**Baseline algorithm.** Subjects are sorted by mastery ascending, then by name. The planner expands each subject into chapter units (`Chapter 1`, `Chapter 2`, and so on). It creates three time slots for each day before the exam and maps chapter units across those slots. The baseline is deterministic for the same inputs and current date.

**Gemini generation.** If a Gemini key is present, the backend sends the baseline chapter units and student inputs to the configured Gemini model with an instruction to return JSON. It then checks that the response has the expected number of rows, contains the exact expected subject/chapter pairs, uses ISO dates from today up to but not including the exam date, and uses one of the allowed time slots. If the call fails or the response is invalid, the endpoint returns the baseline schedule and marks `ai_generated` false.

**What “personalized” means in this version.** Prioritization uses student-entered mastery estimates and chapter counts. The scheduler does not infer ability from behavior, adapt after a completed study session, or personalize chapter content beyond numbering chapters. A richer recommendation engine would need progress data and chapter/topic metadata.

### 2.5 Database and security

The deployed study planner uses a `study_plans` table with a UUID identifier, the authenticated `user_id`, an exam date, JSONB subject and schedule arrays, an `ai_generated` flag, and a creation timestamp. An index supports loading a user’s plans in creation order. Row-level security policies enforce owner-only read, insert, and delete access. Supabase Auth handles passwords and sessions; backend routes validate access tokens before using the Supabase REST API.

The project also contains a larger proposed assessment schema for profiles, subjects, topics, questions, assessments, topic performance, learning paths, tasks, resources, and study sessions. That schema belongs to the separate diagnostic-learning-path prototype and should not be described as the active storage model for the Study Planner dashboard. Secret API keys belong in server environment settings; only the Supabase project URL and publishable key belong in the Vite client environment.

### 2.6 Testing and evaluation plan

Testing should cover the implemented user journey and its main failure conditions:

1. **Form and API validation:** reject past dates, empty or duplicate subject names, chapter counts outside 1–200, mastery outside 0–100, and more than 20 subjects.
2. **Schedule correctness:** confirm that each chapter appears exactly once, every scheduled date is before the exam, all time slots are allowed, and lower-mastery subjects appear earlier in the baseline ordering.
3. **AI and fallback:** check a valid Gemini response, malformed or incomplete JSON, timeout, missing API key, and API outage. Confirm that fallback plans remain displayable and are marked as not AI-generated.
4. **Persistence and access control:** sign in as two users; confirm that a user can save, view, and delete their own plan but cannot read or delete another user’s plan.
5. **User interface and deployment:** test signup/login/logout, dashboard empty and populated states, modal viewing, mobile layouts, refresh/navigation behavior, Vercel build settings, and the hosted API URL.

Evaluation measures should include schedule validity, chapter coverage, input validation, successful persistence, owner isolation, API fallback rate, and usability feedback. No quantitative model-accuracy result is appropriate because no model is trained and there is no labeled outcome dataset.

### 2.7 Limitations and future work

Current limitations include self-reported mastery, generic chapter labels, no availability or daily study-hours input in the main scheduler, and no completed study-session feedback loop. Gemini output is checked for structural and schedule constraints, but a valid structure does not prove that the schedule is educationally optimal. The dashboard’s security depends on correctly configured Supabase authentication and row-level security. The repository contains an assessment prototype with separate branding and endpoints, which could confuse a review unless the boundary is explained or the product scope is unified.

Future work could add daily time availability, chapter names and prerequisites, study-session completion, progress-based rescheduling, a larger reviewed question bank, accessible interaction testing, and automated API and browser tests. The team should also decide whether to integrate the diagnostic assessment prototype into Study Planner AI or keep it out of the deployed application.

## Conclusion

Study Planner AI is a full-stack exam schedule generator that combines a validated rule-based schedule with optional Gemini assistance and owner-scoped plan storage. Its key technical distinction is that AI is an optional schedule-generation layer rather than a trained predictive model. The four-role team plan assigns design, frontend, backend, and verification work while leaving member names open for the group to fill in.

## References

- Project source: `frontend/src/App.tsx`, `frontend/src/api.ts`, `frontend/src/supabase.ts`, `backend/app/planner_api.py`, `backend/app/supabase_api.py`, `backend/app/content.py`, and `database/study_planner.sql`.
- [React documentation](https://react.dev/)
- [Vite documentation](https://vite.dev/guide/)
- [FastAPI documentation](https://fastapi.tiangolo.com/)
- [Supabase documentation](https://supabase.com/docs)
- [Gemini API documentation](https://ai.google.dev/gemini-api/docs)
