# EduPath AI — Project Proposal

## Project title
EduPath AI: Personalized Learning Path Generator

## Problem statement
Students with different levels of prior knowledge are often offered the same study sequence. Learners can have difficulty locating knowledge gaps and choosing a useful next activity.

## Objectives
- Measure topic-level knowledge through diagnostic questions.
- Calculate accuracy from submitted answers and identify strengths and gaps.
- Prioritize weak topics and prerequisite revision in a study plan.
- Recommend curated, topic-relevant learning references.
- Track assessments, study tasks, and progress over time.

## Proposed solution
EduPath AI combines a topic-tagged question bank, transparent rule-based performance analysis, and an optional Gemini planning service. The API computes all scores from submitted answers. Generated plans use verified topic accuracy and the student's available study time. If Gemini is not configured or unavailable, the system produces an evidence-based fallback plan.

## AI tools used
Google Gemini API is an optional server-side planner. It receives the verified topic-performance summary and planning constraints, not credentials or client-asserted scores. A rule-based classifier remains available for performance status and plan prioritization.

## Technology stack
React, TypeScript, Vite, Tailwind CSS, React Router, Lucide, Recharts; Python, FastAPI, Pydantic; SQLite for a self-contained demo; Supabase PostgreSQL/Auth/RLS schema for deployment.

## Expected outcomes
Students can take a Data Structures diagnostic, see their computed topic results, generate an assessment-grounded study path, complete sessions, and inspect analytics. The demo is suitable for local presentation; public deployment requires configured Supabase authentication, environment secrets, and hosted services.
