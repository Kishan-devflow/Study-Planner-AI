import json
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException

from .config import settings
from .content import RESOURCES, SUBJECTS, TOPICS
from .schemas import CompleteTask, GeneratedPlan, ProfileIn, StartAssessment, SubmitAssessment

router = APIRouter(prefix="/api")
SUBJECT_SLUGS = {
    "Data Structures": "data-structures",
    "Python Programming": "python",
    "Java Programming": "java",
    "Database Management Systems": "dbms",
    "Computer Networks": "networks",
}


def _headers(token: str) -> dict[str, str]:
    return {
        "apikey": settings.supabase_anon_key,
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


async def current_user(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "A Supabase session is required.")
    token = authorization[7:].strip()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(
                f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
                headers=_headers(token),
            )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Could not verify the Supabase session.") from exc
    if response.status_code in (401, 403):
        raise HTTPException(401, "The Supabase session is invalid or expired.")
    if response.is_error:
        raise HTTPException(502, "Could not verify the Supabase session.")
    user = response.json()
    if not user.get("id"):
        raise HTTPException(401, "The Supabase session has no user identity.")
    return {**user, "access_token": token}


async def rest(
    user: dict[str, Any],
    table: str,
    *,
    method: str = "GET",
    params: dict[str, str] | None = None,
    payload: Any = None,
    prefer: str | None = None,
) -> Any:
    headers = _headers(user["access_token"])
    if prefer:
        headers["Prefer"] = prefer
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.request(
                method,
                f"{settings.supabase_url.rstrip('/')}/rest/v1/{table}",
                params=params,
                headers=headers,
                json=payload,
            )
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Could not reach the Supabase database.") from exc
    if response.is_error:
        raise HTTPException(502, "Supabase rejected the database request.")
    if not response.content:
        return []
    return response.json()


async def subject_row(user: dict[str, Any], slug: str) -> dict[str, Any] | None:
    name = next((name for name, value in SUBJECT_SLUGS.items() if value == slug), None)
    if not name:
        return None
    rows = await rest(
        user,
        "subjects",
        params={"select": "id,subject_name,description", "subject_name": f"eq.{name}"},
    )
    return rows[0] if rows else None


async def topic_rows(user: dict[str, Any], subject_id: str | None = None) -> list[dict[str, Any]]:
    params = {"select": "id,subject_id,topic_name,description"}
    if subject_id:
        params["subject_id"] = f"eq.{subject_id}"
    return await rest(user, "topics", params=params)


async def performance(user: dict[str, Any]) -> list[dict[str, Any]]:
    rows = await rest(
        user,
        "topic_performance",
        params={
            "select": "topic_id,total_attempts,correct_answers,accuracy_percentage,updated_at,topics(topic_name)",
            "user_id": f"eq.{user['id']}",
            "order": "accuracy_percentage.asc",
        },
    )
    return [
        {
            "topic": row["topics"]["topic_name"],
            "topic_id": row["topic_id"],
            "total_attempts": row["total_attempts"],
            "correct_answers": row["correct_answers"],
            "accuracy": float(row["accuracy_percentage"]),
            "updated_at": row["updated_at"],
        }
        for row in rows
    ]


async def profile_row(user: dict[str, Any]) -> dict[str, Any]:
    rows = await rest(
        user,
        "profiles",
        params={
            "select": "id,full_name,daily_study_minutes,learning_goals",
            "id": f"eq.{user['id']}",
        },
    )
    if not rows:
        raise HTTPException(409, "The Supabase profile was not created for this session.")
    return rows[0]


def classify(accuracy: float) -> str:
    return (
        "Critical weakness" if accuracy < 40 else
        "Needs improvement" if accuracy < 60 else
        "Developing" if accuracy < 80 else
        "Strong"
    )


def _topic_name(row: dict[str, Any]) -> str:
    topic = row.get("topics")
    return topic.get("topic_name", "") if isinstance(topic, dict) else ""


@router.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "storage": "supabase",
        "ai": "gemini" if settings.gemini_api_key else "rule-based fallback",
    }


@router.get("/subjects")
async def subjects(user: dict[str, Any] = Depends(current_user)) -> list[dict[str, Any]]:
    rows = await rest(
        user,
        "subjects",
        params={"select": "subject_name,description", "order": "subject_name.asc"},
    )
    return [
        {
            "id": SUBJECT_SLUGS.get(row["subject_name"], row["subject_name"]),
            "name": row["subject_name"],
            "description": row.get("description") or "",
        }
        for row in rows
    ]


@router.get("/subjects/{subject_id}/topics")
async def get_topics(
    subject_id: str,
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, Any]]:
    subject = await subject_row(user, subject_id)
    if not subject:
        raise HTTPException(404, "Subject not found")
    rows = await topic_rows(user, subject["id"])
    question_rows = await rest(
        user,
        "questions",
        params={"select": "topic_id", "subject_id": f"eq.{subject['id']}"},
    )
    counts: dict[str, int] = {}
    for row in question_rows:
        counts[row["topic_id"]] = counts.get(row["topic_id"], 0) + 1
    return [
        {"name": row["topic_name"], "question_count": counts.get(row["id"], 0)}
        for row in rows
    ]


@router.post("/profile")
async def save_profile(
    profile: ProfileIn,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    rows = await rest(
        user,
        "profiles",
        method="PATCH",
        params={"id": f"eq.{user['id']}", "select": "id,full_name,daily_study_minutes,learning_goals"},
        payload={
            "full_name": profile.name,
            "education_level": profile.education_level,
            "course": profile.course,
            "daily_study_minutes": profile.daily_study_minutes,
            "learning_goals": profile.learning_goals,
        },
        prefer="return=representation",
    )
    if not rows:
        raise HTTPException(409, "The Supabase profile could not be updated.")
    row = rows[0]
    return {
        "id": row["id"],
        "name": row["full_name"],
        "daily_study_minutes": row["daily_study_minutes"],
        "learning_goals": row["learning_goals"],
    }


@router.post("/assessments/start")
async def start_assessment(
    request: StartAssessment,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    subject = await subject_row(user, request.subject_id)
    if not subject:
        raise HTTPException(404, "Subject not found")
    if request.subject_id != "data-structures":
        return {
            "assessment_id": str(uuid.uuid4()),
            "questions": [],
            "message": "Demo question bank currently available for Data Structures.",
        }

    rows = await rest(
        user,
        "questions",
        params={
            "select": "id,question_text,option_a,option_b,option_c,option_d,difficulty_level,topic_id,topics!inner(topic_name)",
            "subject_id": f"eq.{subject['id']}",
        },
    )
    if request.difficulty != "mixed":
        rows = [row for row in rows if row["difficulty_level"] == request.difficulty]
    topic_order = {name: index for index, name in enumerate(TOPICS)}
    rows.sort(key=lambda row: (topic_order.get(_topic_name(row), len(TOPICS)), row["id"]))
    if request.difficulty == "mixed":
        grouped = {
            name: [row for row in rows if _topic_name(row) == name]
            for name in TOPICS
        }
        rows = [
            row
            for round_index in range(max((len(group) for group in grouped.values()), default=0))
            for group in grouped.values()
            for row in group[round_index:round_index + 1]
        ]
    questions = rows[:request.limit]
    assessment_id = str(uuid.uuid4())
    await rest(
        user,
        "assessments",
        method="POST",
        payload={
            "id": assessment_id,
            "user_id": user["id"],
            "subject_id": subject["id"],
            "total_questions": len(questions),
            "correct_answers": 0,
            "score_percentage": 0,
        },
        prefer="return=minimal",
    )
    if questions:
        await rest(
            user,
            "assessment_questions",
            method="POST",
            payload=[
                {"assessment_id": assessment_id, "question_id": row["id"]}
                for row in questions
            ],
            prefer="return=minimal",
        )
    return {
        "assessment_id": assessment_id,
        "subject_id": request.subject_id,
        "questions": [
            {
                "id": row["id"],
                "topic": _topic_name(row),
                "difficulty": row["difficulty_level"],
                "text": row["question_text"],
                "options": {
                    "A": row["option_a"],
                    "B": row["option_b"],
                    "C": row["option_c"],
                    "D": row["option_d"],
                },
            }
            for row in questions
        ],
    }


@router.post("/assessments/submit")
async def submit_assessment(
    request: SubmitAssessment,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    assessments = await rest(
        user,
        "assessments",
        params={
            "select": "id,total_questions,completed_at",
            "id": f"eq.{request.assessment_id}",
            "user_id": f"eq.{user['id']}",
        },
    )
    if not assessments:
        raise HTTPException(404, "Assessment not found")
    assessment = assessments[0]
    if assessment["completed_at"]:
        raise HTTPException(409, "Assessment was already submitted")
    answers = {answer.question_id: answer.selected_answer for answer in request.answers}
    if (
        len(answers) != len(request.answers)
        or len(answers) != assessment["total_questions"]
    ):
        raise HTTPException(422, "Submit one answer for every question in this assessment")
    assigned = await rest(
        user,
        "assessment_questions",
        params={"select": "question_id", "assessment_id": f"eq.{assessment['id']}"},
    )
    allowed = {row["question_id"] for row in assigned}
    if not allowed or set(answers) != allowed:
        raise HTTPException(422, "Submit one answer for every question in this assessment")
    question_filter = "in.(" + ",".join(allowed) + ")"
    questions = await rest(
        user,
        "questions",
        params={
            "select": "id,correct_answer,topic_id,topics!inner(topic_name)",
            "id": question_filter,
        },
    )
    question_map = {row["id"]: row for row in questions}
    if set(question_map) != allowed:
        raise HTTPException(409, "The assessment question bank has changed.")

    topic_stats: dict[str, dict[str, Any]] = {}
    correct = 0
    answer_rows = []
    for question_id, selected in answers.items():
        question = question_map[question_id]
        is_correct = selected == question["correct_answer"]
        correct += int(is_correct)
        topic_id = question["topic_id"]
        stats = topic_stats.setdefault(
            topic_id,
            {"topic": _topic_name(question), "total": 0, "correct": 0},
        )
        stats["total"] += 1
        stats["correct"] += int(is_correct)
        answer_rows.append(
            {
                "assessment_id": assessment["id"],
                "question_id": question_id,
                "selected_answer": selected,
                "is_correct": is_correct,
            }
        )

    await rest(user, "assessment_answers", method="POST", payload=answer_rows, prefer="return=minimal")
    for topic_id, stats in topic_stats.items():
        current = await rest(
            user,
            "topic_performance",
            params={
                "select": "total_attempts,correct_answers",
                "user_id": f"eq.{user['id']}",
                "topic_id": f"eq.{topic_id}",
            },
        )
        previous = current[0] if current else {"total_attempts": 0, "correct_answers": 0}
        total = previous["total_attempts"] + stats["total"]
        good = previous["correct_answers"] + stats["correct"]
        await rest(
            user,
            "topic_performance",
            method="POST",
            params={"on_conflict": "user_id,topic_id"},
            payload={
                "user_id": user["id"],
                "topic_id": topic_id,
                "total_attempts": total,
                "correct_answers": good,
                "accuracy_percentage": round(100 * good / total, 1),
            },
            prefer="resolution=merge-duplicates,return=minimal",
        )

    score = round(100 * correct / len(answers), 1)
    completed_at = datetime.now(timezone.utc).isoformat()
    await rest(
        user,
        "assessments",
        method="PATCH",
        params={
            "id": f"eq.{assessment['id']}",
            "user_id": f"eq.{user['id']}",
        },
        payload={
            "correct_answers": correct,
            "score_percentage": score,
            "completed_at": completed_at,
        },
        prefer="return=minimal",
    )
    return {
        "assessment_id": assessment["id"],
        "score_percentage": score,
        "correct_answers": correct,
        "total_questions": len(answers),
        "topic_results": [
            {
                "topic": stats["topic"],
                "correct": stats["correct"],
                "total": stats["total"],
                "accuracy": round(100 * stats["correct"] / stats["total"], 1),
                "status": classify(100 * stats["correct"] / stats["total"]),
            }
            for stats in topic_stats.values()
        ],
    }


@router.get("/assessments/history")
async def assessment_history(
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, Any]]:
    return await rest(
        user,
        "assessments",
        params={
            "select": "id,subject_id,total_questions,correct_answers,score_percentage,completed_at",
            "user_id": f"eq.{user['id']}",
            "completed_at": "not.is.null",
            "order": "completed_at.desc",
        },
    )


@router.post("/ai/analyze-performance")
async def analyze_performance(
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    rows = await performance(user)
    if not rows:
        return {"topics": [], "message": "Take an assessment to get recommendations from your actual results."}
    topics_with_status = [{**row, "status": classify(row["accuracy"])} for row in rows]
    return {
        "topics": topics_with_status,
        "weak_topics": [row["topic"] for row in rows if row["accuracy"] < 60],
        "strong_topics": [row["topic"] for row in rows if row["accuracy"] >= 80],
    }


@router.post("/ai/generate-learning-path")
async def generate_learning_path(
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    profile = await profile_row(user)
    results = await performance(user)
    if not results:
        raise HTTPException(400, "Complete a diagnostic assessment before generating a learning path.")
    daily_minutes = int(profile["daily_study_minutes"])
    days = max(3, min(14, (daily_minutes * 10) // 30))
    weak = sorted(results, key=lambda row: row["accuracy"])
    priorities = [row for row in weak if row["accuracy"] < 80] or weak[:1]
    context = {
        "daily_minutes": daily_minutes,
        "goals": profile.get("learning_goals") or [],
        "performance": results,
        "days": days,
    }
    plan = None
    used_gemini = False
    if settings.gemini_api_key:
        prompt = (
            "Create a JSON object only with title and tasks array. Each task has day (integer), "
            "topic, title, description, estimated_minutes (integer), objective. Use only the "
            "supplied student performance facts, never invent scores. Focus weakest topics first; "
            "keep durations within daily_minutes. Facts: " + json.dumps(context)
        )
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                response = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent",
                    params={"key": settings.gemini_api_key},
                    json={
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {"responseMimeType": "application/json"},
                    },
                )
            response.raise_for_status()
            raw = response.json()["candidates"][0]["content"]["parts"][0]["text"]
            plan = GeneratedPlan.model_validate_json(raw).model_dump()
            for task in plan["tasks"]:
                if task["topic"] not in TOPICS:
                    raise ValueError("Unknown topic")
                task["estimated_minutes"] = max(
                    5, min(int(task["estimated_minutes"]), daily_minutes)
                )
            used_gemini = True
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            plan = None
    if plan is None:
        tasks = []
        for day in range(1, days + 1):
            topic = priorities[(day - 1) % len(priorities)]
            resources = RESOURCES.get(topic["topic"], [])
            title = (
                f"Build confidence in {topic['topic']}"
                if topic["accuracy"] < 60 else f"Practice {topic['topic']}"
            )
            description = (
                "Review the core ideas, then solve focused practice problems. "
                f"Current verified accuracy: {topic['accuracy']}% "
                f"({topic['total_attempts']} questions)."
            )
            if resources:
                description += f" Start with: {resources[0][0]}"
            tasks.append(
                {
                    "day": day,
                    "topic": topic["topic"],
                    "title": title,
                    "description": description,
                    "estimated_minutes": min(daily_minutes, 25),
                    "objective": f"Improve accuracy in {topic['topic']} and explain its key operations.",
                }
            )
        plan = {"title": "Your Data Structures learning path", "tasks": tasks}

    subject = await subject_row(user, "data-structures")
    if not subject:
        raise HTTPException(404, "Data Structures subject is missing from Supabase.")
    topic_map = {row["topic_name"]: row["id"] for row in await topic_rows(user, subject["id"])}
    path_id = str(uuid.uuid4())
    await rest(
        user,
        "learning_paths",
        method="POST",
        payload={
            "id": path_id,
            "user_id": user["id"],
            "subject_id": subject["id"],
            "title": plan["title"],
            "ai_analysis": {
                "performance": results,
                "ai_generated": used_gemini,
                "plan": plan,
            },
            "status": "active",
        },
        prefer="return=minimal",
    )
    task_rows = []
    for task in plan["tasks"]:
        if task["topic"] not in topic_map:
            raise HTTPException(422, "The generated plan contains an unknown topic.")
        day = max(1, min(int(task["day"]), 60))
        task_rows.append(
            {
                "learning_path_id": path_id,
                "topic_id": topic_map[task["topic"]],
                "task_title": str(task["title"])[:180],
                "task_description": str(task["description"])[:1000],
                "estimated_minutes": max(
                    1, min(int(task["estimated_minutes"]), daily_minutes)
                ),
                "scheduled_date": (date.today() + timedelta(days=day - 1)).isoformat(),
                "status": "pending",
            }
        )
    await rest(user, "learning_tasks", method="POST", payload=task_rows, prefer="return=minimal")
    return {
        "id": path_id,
        "title": plan["title"],
        "ai_generated": used_gemini,
        "tasks": plan["tasks"],
        "weak_topics": [row["topic"] for row in priorities],
        "strong_topics": [row["topic"] for row in weak if row["accuracy"] >= 80],
    }


@router.get("/learning-paths")
async def learning_paths(
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, Any]]:
    return await rest(
        user,
        "learning_paths",
        params={
            "select": "id,subject_id,title,status,created_at",
            "user_id": f"eq.{user['id']}",
            "order": "created_at.desc",
        },
    )


@router.get("/learning-paths/{path_id}")
async def learning_path_detail(
    path_id: str,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    paths = await rest(
        user,
        "learning_paths",
        params={
            "select": "*",
            "id": f"eq.{path_id}",
            "user_id": f"eq.{user['id']}",
        },
    )
    if not paths:
        raise HTTPException(404, "Learning path not found")
    path = paths[0]
    tasks = await rest(
        user,
        "learning_tasks",
        params={
            "select": "*,topics(topic_name)",
            "learning_path_id": f"eq.{path_id}",
            "order": "scheduled_date.asc",
        },
    )
    mapped_tasks = [
        {
            **task,
            "topic_name": _topic_name(task),
            "topic": _topic_name(task),
            "title": task["task_title"],
            "description": task.get("task_description") or "",
        }
        for task in tasks
    ]
    return {
        **path,
        "analysis": path.get("ai_analysis") or {},
        "tasks": mapped_tasks,
    }


@router.get("/tasks/today")
async def today_tasks(
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, Any]]:
    paths = await rest(
        user,
        "learning_paths",
        params={"select": "id", "user_id": f"eq.{user['id']}"},
    )
    path_ids = [row["id"] for row in paths]
    if not path_ids:
        return []
    rows = await rest(
        user,
        "learning_tasks",
        params={
            "select": "*,topics(topic_name)",
            "learning_path_id": "in.(" + ",".join(path_ids) + ")",
            "status": "eq.pending",
            "scheduled_date": f"lte.{date.today().isoformat()}",
            "order": "scheduled_date.asc",
            "limit": "6",
        },
    )
    return [{**row, "topic_name": _topic_name(row)} for row in rows]


@router.patch("/tasks/{task_id}/complete")
async def complete_task(
    task_id: str,
    request: CompleteTask,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    rows = await rest(
        user,
        "learning_tasks",
        params={
            "select": "id,learning_path_id,status,learning_paths!inner(user_id)",
            "id": f"eq.{task_id}",
            "learning_paths.user_id": f"eq.{user['id']}",
        },
    )
    if not rows:
        raise HTTPException(404, "Task not found")
    task = rows[0]
    if task["status"] == "completed":
        return {"status": "completed", "message": "Task already completed"}
    completed_at = datetime.now(timezone.utc).isoformat()
    await rest(
        user,
        "learning_tasks",
        method="PATCH",
        params={"id": f"eq.{task_id}"},
        payload={"status": "completed", "completed_at": completed_at},
        prefer="return=minimal",
    )
    await rest(
        user,
        "study_sessions",
        method="POST",
        payload={
            "user_id": user["id"],
            "task_id": task_id,
            "duration_minutes": request.duration_minutes,
            "completed_at": completed_at,
        },
        prefer="return=minimal",
    )
    return {"status": "completed", "completed_at": completed_at}


@router.get("/resources")
async def resources(
    user: dict[str, Any] = Depends(current_user),
) -> list[dict[str, Any]]:
    rows = await rest(
        user,
        "learning_resources",
        params={"select": "title,resource_url,resource_type,description,difficulty_level,topics(topic_name)"},
    )
    return [
        {
            "topic": _topic_name(row),
            "title": row["title"],
            "url": row["resource_url"],
            "type": row["resource_type"],
            "description": row.get("description") or "",
            "difficulty": row.get("difficulty_level") or "Beginner",
        }
        for row in rows
    ]


@router.get("/analytics/overview")
async def overview(
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    profile = await profile_row(user)
    topic_performance = await performance(user)
    assessments = await rest(
        user,
        "assessments",
        params={
            "select": "id,score_percentage,completed_at",
            "user_id": f"eq.{user['id']}",
            "completed_at": "not.is.null",
            "order": "completed_at.asc",
        },
    )
    paths = await rest(
        user,
        "learning_paths",
        params={"select": "id", "user_id": f"eq.{user['id']}"},
    )
    path_ids = [row["id"] for row in paths]
    tasks = (
        await rest(
            user,
            "learning_tasks",
            params={
                "select": "id,status",
                "learning_path_id": "in.(" + ",".join(path_ids) + ")",
            },
        )
        if path_ids
        else []
    )
    sessions = await rest(
        user,
        "study_sessions",
        params={
            "select": "completed_at",
            "user_id": f"eq.{user['id']}",
        },
    )
    today = date.today()
    activity: dict[str, int] = {}
    active_dates: set[str] = set()
    for session in sessions:
        session_date = datetime.fromisoformat(
            session["completed_at"].replace("Z", "+00:00")
        ).date()
        date_key = session_date.isoformat()
        active_dates.add(date_key)
        activity[date_key] = activity.get(date_key, 0) + 1
    weekly = [
        {
            "date": (today - timedelta(days=offset)).isoformat(),
            "day": (today - timedelta(days=offset)).strftime("%a"),
            "sessions": activity.get((today - timedelta(days=offset)).isoformat(), 0),
        }
        for offset in range(6, -1, -1)
    ]
    cursor = today if today.isoformat() in active_dates else today - timedelta(days=1)
    streak = 0
    while cursor.isoformat() in active_dates:
        streak += 1
        cursor -= timedelta(days=1)
    completed = sum(task["status"] == "completed" for task in tasks)
    return {
        "profile": {
            "name": profile["full_name"],
            "daily_study_minutes": profile["daily_study_minutes"],
        },
        "subjects_enrolled": 1 if topic_performance else 0,
        "completed_topics": sum(row["accuracy"] >= 80 for row in topic_performance),
        "pending_topics": sum(row["accuracy"] < 80 for row in topic_performance),
        "overall_progress": round(
            sum(row["accuracy"] for row in topic_performance) / len(topic_performance)
        ) if topic_performance else 0,
        "topic_performance": topic_performance,
        "assessment_history": assessments,
        "tasks_completed": completed,
        "tasks_pending": len(tasks) - completed,
        "learning_streak": streak,
        "weekly_activity": weekly,
        "total_topics": len(topic_performance),
    }


@router.get("/analytics/subject/{subject_id}")
async def subject_analytics(
    subject_id: str,
    user: dict[str, Any] = Depends(current_user),
) -> dict[str, Any]:
    if subject_id != "data-structures":
        raise HTTPException(404, "No assessment history for this subject")
    summary = await overview(user)
    return {
        "subject_id": subject_id,
        "topic_performance": summary["topic_performance"],
        "assessment_history": summary["assessment_history"],
    }
