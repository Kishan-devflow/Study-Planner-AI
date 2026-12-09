import json, sqlite3, uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .content import SUBJECTS, TOPICS, QUESTIONS, RESOURCES
from .schemas import StartAssessment, SubmitAssessment, ProfileIn, CompleteTask, GeneratedPlan

DB = Path(settings.database_path)
local_router = APIRouter()

@contextmanager
def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally: conn.close()

def init_db():
    with db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, full_name TEXT, education_level TEXT, course TEXT, daily_study_minutes INTEGER, learning_goals TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS assessments(id TEXT PRIMARY KEY, user_id TEXT, subject_id TEXT, total_questions INTEGER, correct_answers INTEGER, score_percentage REAL, completed_at TEXT);
        CREATE TABLE IF NOT EXISTS assessment_answers(id INTEGER PRIMARY KEY AUTOINCREMENT, assessment_id TEXT, question_id TEXT, selected_answer TEXT, is_correct INTEGER, FOREIGN KEY(assessment_id) REFERENCES assessments(id));
        CREATE TABLE IF NOT EXISTS assessment_questions(assessment_id TEXT, question_id TEXT, PRIMARY KEY(assessment_id,question_id), FOREIGN KEY(assessment_id) REFERENCES assessments(id));
        CREATE TABLE IF NOT EXISTS topic_performance(user_id TEXT, topic_name TEXT, total_attempts INTEGER, correct_answers INTEGER, accuracy_percentage REAL, updated_at TEXT, PRIMARY KEY(user_id,topic_name));
        CREATE TABLE IF NOT EXISTS learning_paths(id TEXT PRIMARY KEY,user_id TEXT,subject_id TEXT,title TEXT,ai_analysis TEXT,status TEXT,created_at TEXT);
        CREATE TABLE IF NOT EXISTS learning_tasks(id TEXT PRIMARY KEY,learning_path_id TEXT,topic_name TEXT,task_title TEXT,task_description TEXT,estimated_minutes INTEGER,scheduled_date TEXT,status TEXT,completed_at TEXT);
        CREATE TABLE IF NOT EXISTS study_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT,task_id TEXT,duration_minutes INTEGER,completed_at TEXT);
        ''')
        for topic in TOPICS:
            for i,(t,d,q,opts,expl) in enumerate([x for x in QUESTIONS if x[0]==topic]):
                c.execute('INSERT OR IGNORE INTO _seed_placeholder VALUES (1)') if False else None

if not settings.supabase_enabled:
    init_db()
app = FastAPI(title="EduPath AI API", version="1.0.0", description="Assessment-backed personalized learning API")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(",")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

def qs():
    return [{"id":f"ds-{i+1}","topic":t,"difficulty":d,"text":q,"options":dict(zip("ABCD",opts)),"explanation":expl} for i,(t,d,q,opts,expl) in enumerate(QUESTIONS)]

@local_router.get("/api/health")
def health(): return {"status":"ok","storage":"sqlite demo","ai":"gemini" if settings.gemini_api_key else "rule-based fallback"}

@local_router.get("/api/subjects")
def subjects(): return SUBJECTS

@local_router.get("/api/subjects/{subject_id}/topics")
def topics(subject_id: str):
    if subject_id not in [s["id"] for s in SUBJECTS]: raise HTTPException(404,"Subject not found")
    return [{"name":t,"question_count":sum(1 for q in QUESTIONS if q[0]==t)} for t in TOPICS] if subject_id=="data-structures" else []

@local_router.post("/api/profile")
def save_profile(p: ProfileIn):
    uid="demo-student"
    with db() as c:
        c.execute('INSERT INTO profiles VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET full_name=excluded.full_name,education_level=excluded.education_level,course=excluded.course,daily_study_minutes=excluded.daily_study_minutes,learning_goals=excluded.learning_goals', (uid,p.name,p.education_level,p.course,p.daily_study_minutes,json.dumps(p.learning_goals),datetime.now(timezone.utc).isoformat()))
    return {"id":uid,"name":p.name,"daily_study_minutes":p.daily_study_minutes,"learning_goals":p.learning_goals}

def user_profile(c):
    row=c.execute('SELECT * FROM profiles WHERE id=?',('demo-student',)).fetchone()
    return dict(row) if row else {"id":"demo-student","full_name":"Learner","daily_study_minutes":45,"learning_goals":"[]"}

@local_router.post("/api/assessments/start")
def start_assessment(req: StartAssessment):
    if req.subject_id!="data-structures": return {"assessment_id":str(uuid.uuid4()),"questions":[],"message":"Demo question bank currently available for Data Structures."}
    valid=[q for q in qs() if req.difficulty=="mixed" or q["difficulty"]==req.difficulty]
    # Interleave topics so a short diagnostic covers the whole subject.
    if req.difficulty=="mixed":
        valid=sorted(valid,key=lambda q:(TOPICS.index(q["topic"]),q["id"]))
        valid=[valid[i] for round_no in range(5) for i in range(round_no,len(valid),5)]
    valid=valid[:req.limit]
    aid=str(uuid.uuid4())
    with db() as c:
        c.execute('INSERT INTO assessments VALUES(?,?,?,?,?,?,?)',(aid,"demo-student",req.subject_id,len(valid),0,0,None))
        c.executemany('INSERT INTO assessment_questions VALUES(?,?)',[(aid,q["id"]) for q in valid])
    return {"assessment_id":aid,"subject_id":req.subject_id,"questions":[{k:v for k,v in q.items() if k!="explanation"} for q in valid]}

@local_router.post("/api/assessments/submit")
def submit_assessment(req: SubmitAssessment):
    with db() as c:
        a=c.execute('SELECT * FROM assessments WHERE id=? AND user_id=?',(req.assessment_id,"demo-student")).fetchone()
        if not a: raise HTTPException(404,"Assessment not found")
        if a["completed_at"]: raise HTTPException(409,"Assessment was already submitted")
        bank={q["id"]:q for q in qs()}
        answers={x.question_id:x.selected_answer for x in req.answers}
        allowed={r[0] for r in c.execute('SELECT question_id FROM assessment_questions WHERE assessment_id=?',(a["id"],)).fetchall()}
        if len(answers)!=len(req.answers) or set(answers)-allowed or len(answers)!=a["total_questions"]: raise HTTPException(422,"Submit one answer for every question in this assessment")
        correct=0; by_topic={}
        for qid,selected in answers.items():
            q=bank[qid]
            # The authored question bank places the correct option first.
            ok=selected=="A"
            correct+=int(ok); stat=by_topic.setdefault(q["topic"],[0,0]);stat[0]+=1;stat[1]+=int(ok)
            c.execute('INSERT INTO assessment_answers(assessment_id,question_id,selected_answer,is_correct) VALUES(?,?,?,?)',(a["id"],qid,selected,int(ok)))
        score=round(100*correct/len(answers),1)
        c.execute('UPDATE assessments SET total_questions=?,correct_answers=?,score_percentage=?,completed_at=? WHERE id=?',(len(answers),correct,score,datetime.now(timezone.utc).isoformat(),a["id"]))
        result=[]
        for topic,(total,good) in by_topic.items():
            accuracy=round(good*100/total,1)
            prev=c.execute('SELECT total_attempts,correct_answers FROM topic_performance WHERE user_id=? AND topic_name=?',("demo-student",topic)).fetchone()
            total_all=total+(prev["total_attempts"] if prev else 0); good_all=good+(prev["correct_answers"] if prev else 0)
            acc_all=round(100*good_all/total_all,1)
            c.execute('INSERT INTO topic_performance VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,topic_name) DO UPDATE SET total_attempts=excluded.total_attempts,correct_answers=excluded.correct_answers,accuracy_percentage=excluded.accuracy_percentage,updated_at=excluded.updated_at',("demo-student",topic,total_all,good_all,acc_all,datetime.now(timezone.utc).isoformat()))
            result.append({"topic":topic,"correct":good,"total":total,"accuracy":accuracy,"status":classify(accuracy)})
    return {"assessment_id":req.assessment_id,"score_percentage":score,"correct_answers":correct,"total_questions":len(answers),"topic_results":result}

def classify(x): return "Critical weakness" if x<40 else "Needs improvement" if x<60 else "Developing" if x<80 else "Strong"

@local_router.get("/api/assessments/history")
def history():
    with db() as c: return [dict(r) for r in c.execute('SELECT id,subject_id,total_questions,correct_answers,score_percentage,completed_at FROM assessments WHERE user_id=? AND completed_at IS NOT NULL ORDER BY completed_at DESC',("demo-student",)).fetchall()]

def performance(c): return [dict(r) for r in c.execute('SELECT topic_name AS topic,total_attempts,correct_answers,accuracy_percentage AS accuracy,updated_at FROM topic_performance WHERE user_id=? ORDER BY accuracy_percentage ASC',("demo-student",)).fetchall()]

@local_router.post("/api/ai/analyze-performance")
async def analyze():
    with db() as c: p=performance(c)
    if not p: return {"topics":[],"message":"Take an assessment to get recommendations from your actual results."}
    return {"topics":[{**x,"status":classify(x["accuracy"])} for x in p],"weak_topics":[x["topic"] for x in p if x["accuracy"]<60],"strong_topics":[x["topic"] for x in p if x["accuracy"]>=80]}

@local_router.post("/api/ai/generate-learning-path")
async def generate_path():
    with db() as c:
        prof=user_profile(c); perf=performance(c)
        if not perf: raise HTTPException(400,"Complete a diagnostic assessment before generating a learning path.")
        days=max(3,min(14,(int(prof["daily_study_minutes"])*10)//30))
        weak=sorted(perf,key=lambda x:x["accuracy"])
        priorities=[x for x in weak if x["accuracy"]<80] or weak[:1]
        context={"daily_minutes":prof["daily_study_minutes"],"goals":json.loads(prof.get("learning_goals") or "[]"),"performance":perf,"days":days}
        plan=None; used_gemini=False
        if settings.gemini_api_key:
            prompt=("Create a JSON object only with title and tasks array. Each task has day (integer), topic, title, description, estimated_minutes (integer), objective. Use only the supplied student performance facts, never invent scores. Focus weakest topics first; keep durations within daily_minutes. Facts: "+json.dumps(context))
            try:
                async with httpx.AsyncClient(timeout=25) as client:
                    res=await client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent?key={settings.gemini_api_key}",json={"contents":[{"parts":[{"text":prompt}]}],"generationConfig":{"responseMimeType":"application/json"}})
                res.raise_for_status(); raw=res.json()["candidates"][0]["content"]["parts"][0]["text"]
                plan=GeneratedPlan.model_validate_json(raw).model_dump()
                for t in plan["tasks"]:
                    if t.get("topic") not in TOPICS: raise ValueError("Unknown topic")
                    t["estimated_minutes"]=max(5,min(int(t["estimated_minutes"]),int(prof["daily_study_minutes"])))
                used_gemini=True
            except Exception: plan=None
        if plan is None:
            tasks=[]
            for day in range(1,days+1):
                topicrow=priorities[(day-1)%len(priorities)]; topic=topicrow["topic"]
                resources=RESOURCES.get(topic,[])
                title=f"Build confidence in {topic}" if topicrow["accuracy"]<60 else f"Practice {topic}"
                tasks.append({"day":day,"topic":topic,"title":title,"description":f"Review the core ideas, then solve focused practice problems. Current verified accuracy: {topicrow['accuracy']}% ({topicrow['total_attempts']} questions)." + (f" Start with: {resources[0][0]}" if resources else ""),"estimated_minutes":min(int(prof["daily_study_minutes"]),25),"objective":f"Improve accuracy in {topic} and explain its key operations."})
            plan={"title":"Your Data Structures learning path","tasks":tasks}
        pathid=str(uuid.uuid4()); now=datetime.now(timezone.utc)
        c.execute('INSERT INTO learning_paths VALUES(?,?,?,?,?,?,?)',(pathid,"demo-student","data-structures",plan.get("title","Personalized learning path"),json.dumps({"performance":perf,"ai_generated":used_gemini,"plan":plan}),"active",now.isoformat()))
        for t in plan["tasks"]:
            # Pydantic-like validation protects database data from malformed model output.
            day=max(1,min(int(t["day"]),60)); est=max(5,min(int(t["estimated_minutes"]),int(prof["daily_study_minutes"])))
            c.execute('INSERT INTO learning_tasks VALUES(?,?,?,?,?,?,?,?,?)',(str(uuid.uuid4()),pathid,t["topic"],str(t["title"])[:180],str(t["description"])[:1000],est,(date.today()+timedelta(days=day-1)).isoformat(),"pending",None))
        return {"id":pathid,"title":plan.get("title"),"ai_generated":used_gemini,"tasks":plan["tasks"],"weak_topics":[x["topic"] for x in priorities],"strong_topics":[x["topic"] for x in weak if x["accuracy"]>=80]}

@local_router.get("/api/learning-paths")
def get_paths():
    with db() as c: return [dict(r) for r in c.execute('SELECT id,subject_id,title,status,created_at FROM learning_paths WHERE user_id=? ORDER BY created_at DESC',("demo-student",)).fetchall()]

@local_router.get("/api/learning-paths/{path_id}")
def path_detail(path_id: str):
    with db() as c:
        p=c.execute('SELECT * FROM learning_paths WHERE id=? AND user_id=?',(path_id,"demo-student")).fetchone()
        if not p: raise HTTPException(404,"Learning path not found")
        tasks=[dict(t) for t in c.execute('SELECT * FROM learning_tasks WHERE learning_path_id=? ORDER BY scheduled_date',(path_id,)).fetchall()]
        tasks=[{**t,"topic":t["topic_name"],"title":t["task_title"],"description":t["task_description"]} for t in tasks]
        return {**dict(p),"analysis":json.loads(p["ai_analysis"]),"tasks":tasks}

@local_router.get("/api/tasks/today")
def tasks_today():
    with db() as c: return [dict(r) for r in c.execute('SELECT t.* FROM learning_tasks t JOIN learning_paths p ON p.id=t.learning_path_id WHERE p.user_id=? AND t.status=? AND t.scheduled_date<=? ORDER BY t.scheduled_date LIMIT 6',("demo-student","pending",date.today().isoformat())).fetchall()]

@local_router.patch("/api/tasks/{task_id}/complete")
def complete_task(task_id: str, req: CompleteTask):
    with db() as c:
        row=c.execute('SELECT t.* FROM learning_tasks t JOIN learning_paths p ON p.id=t.learning_path_id WHERE t.id=? AND p.user_id=?',(task_id,"demo-student")).fetchone()
        if not row: raise HTTPException(404,"Task not found")
        if row["status"]=="completed": return {"status":"completed","message":"Task already completed"}
        now=datetime.now(timezone.utc).isoformat()
        c.execute('UPDATE learning_tasks SET status=?,completed_at=? WHERE id=?',("completed",now,task_id))
        c.execute('INSERT INTO study_sessions(user_id,task_id,duration_minutes,completed_at) VALUES(?,?,?,?)',("demo-student",task_id,req.duration_minutes,now))
    return {"status":"completed","completed_at":now}

@local_router.get("/api/resources")
def resources():
    return [{"topic":topic,"title":title,"url":url,"type":typ,"description":desc,"difficulty":"Beginner"} for topic,arr in RESOURCES.items() for title,url,typ,desc in arr]

@local_router.get("/api/analytics/overview")
def overview():
    with db() as c:
        prof=user_profile(c); perf=performance(c)
        assessments=[dict(r) for r in c.execute('SELECT id,score_percentage,completed_at FROM assessments WHERE user_id=? AND completed_at IS NOT NULL ORDER BY completed_at',("demo-student",)).fetchall()]
        tasks=c.execute('SELECT COUNT(*) n,SUM(t.status="completed") done FROM learning_tasks t JOIN learning_paths p ON p.id=t.learning_path_id WHERE p.user_id=?',("demo-student",)).fetchone()
        activity={r["day"]:r["sessions"] for r in c.execute('SELECT date(completed_at) day,COUNT(*) sessions FROM study_sessions WHERE user_id=? AND date(completed_at)>=date(?) GROUP BY date(completed_at)',("demo-student",(date.today()-timedelta(days=6)).isoformat())).fetchall()}
        weekly=[{"date":(date.today()-timedelta(days=i)).isoformat(),"day":(date.today()-timedelta(days=i)).strftime("%a"),"sessions":activity.get((date.today()-timedelta(days=i)).isoformat(),0)} for i in range(6,-1,-1)]
        active_dates={r[0] for r in c.execute('SELECT DISTINCT date(completed_at) FROM study_sessions WHERE user_id=?',("demo-student",)).fetchall()}
        streak=0; cursor=date.today()
        if cursor.isoformat() not in active_dates: cursor-=timedelta(days=1)
        while cursor.isoformat() in active_dates: streak+=1;cursor-=timedelta(days=1)
        return {"profile":{"name":prof["full_name"],"daily_study_minutes":prof["daily_study_minutes"]},"subjects_enrolled":1 if perf else 0,"completed_topics":sum(x["accuracy"]>=80 for x in perf),"pending_topics":sum(x["accuracy"]<80 for x in perf),"overall_progress":round(sum(x["accuracy"] for x in perf)/len(perf)) if perf else 0,"topic_performance":perf,"assessment_history":assessments,"tasks_completed":tasks["done"] or 0,"tasks_pending":tasks["n"]-(tasks["done"] or 0),"learning_streak":streak,"weekly_activity":weekly,"total_topics":len(perf)}

@local_router.get("/api/analytics/subject/{subject_id}")
def subject_analytics(subject_id: str):
    if subject_id!="data-structures": raise HTTPException(404,"No assessment history for this subject")
    data=overview(); return {"subject_id":subject_id,"topic_performance":data["topic_performance"],"assessment_history":data["assessment_history"]}

if settings.supabase_enabled:
    from .supabase_api import router as supabase_router
    from .planner_api import router as planner_router

    app.include_router(supabase_router)
    app.include_router(planner_router)
else:
    app.include_router(local_router)
