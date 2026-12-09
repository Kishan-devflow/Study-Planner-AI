# EduPath AI — Technical Report

## Introduction and problem definition
EduPath AI explores personalized study planning for learners whose topic knowledge and available study time differ. The project makes the next study step more explicit by turning diagnostic answers into topic-level accuracy and a prioritized roadmap.

## Existing and proposed systems
A uniform plan does not account for student knowledge gaps. The proposed workflow collects answers, scores them on the server, aggregates topic performance, and generates a plan that can be followed and tracked.

## Architecture
The Vite React client calls a FastAPI REST API. The local demo API persists profiles, assessment answers, computed results, plans, tasks, and study sessions in SQLite. The supplied PostgreSQL schema describes Supabase Auth and RLS production tables. Gemini is an optional server-side integration; deterministic fallback planning works without it.

## Technology stack
Frontend: React, TypeScript, Vite, Tailwind, React Router, Recharts, Lucide. Backend: Python, FastAPI, Pydantic, httpx. Demo database: SQLite. Deployment database/auth target: Supabase PostgreSQL/Auth with row-level policies.

## Database design
The schema models profiles, subjects, prerequisite-aware topics, questions, assessments, answers, topic performance, learning paths, tasks, resources, and study sessions. Supabase RLS policies are provided: private reads are owner-scoped, catalog reads are authenticated, and catalog writes require the database-backed admin role. This schema is a deployment starting point and is not wired to the current SQLite API.

## AI implementation and algorithms
Per-question correctness is computed by the API. Topic accuracy is `correct answers / attempted questions × 100`. Initial categories are 0–39 critical weakness, 40–59 needs improvement, 60–79 developing, and 80–100 strong. Planning orders below-80% topics by accuracy and constrains task duration to the profile's daily minutes. Gemini output is requested as JSON and checked for a task list, known topic names, and bounded durations. Invalid output, request errors, or timeouts use the deterministic plan.

## Screenshots
Capture current application screenshots after starting the frontend and backend and insert them here before final submission. No screenshots are embedded because no running deployment was supplied for this report.

## Testing results
`npm run build` completed successfully. An API workflow check passed health and topic-catalog requests, an 8-topic assessment, server-side scoring, duplicate-submission rejection, fallback path generation, task completion, and analytics aggregation. These checks used temporary SQLite data which was removed after the run. Browser-driven visual checks, Gemini response mocking, and Supabase RLS verification have not been run. Supabase policies should be tested with student and admin JWTs after deployment.

## Limitations
The local demo uses one demo profile and SQLite; it does not provide production authentication or multi-user isolation. The initial question bank has 40 Data Structures demo questions. Other subject catalog entries are visible but do not yet have assessment question banks. Resource curation should be reviewed before institutional use. Supabase schema is provided, but the current API persistence adapter uses SQLite; production Supabase wiring and auth token verification remain deployment work.

## Future enhancements
Connect the API to Supabase with verified JWT claims, build the admin authoring interface, add question banks across subjects, add spaced repetition based on measured review outcomes, and run automated accessibility, security, and responsive-device reviews.

## Conclusion
This local demo demonstrates a learning loop from diagnostic answers to a measured roadmap and tracked study sessions. Its recommendations use actual submitted assessment performance, and its non-AI fallback remains available without external API credentials. It is not yet a complete multi-user production application: authentication, admin tools, Supabase API wiring, and question banks for the other catalog subjects are outstanding.

## References
- Supabase documentation: https://supabase.com/docs
- FastAPI documentation: https://fastapi.tiangolo.com/
- React documentation: https://react.dev/
- Google Gemini API documentation: https://ai.google.dev/gemini-api/docs
- Python documentation: https://docs.python.org/3/
