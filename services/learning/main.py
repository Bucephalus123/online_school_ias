import os
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from sqlalchemy import create_engine, text

app = FastAPI(title="Learning Process Service", version="1.0.0")
DB_URL = f"postgresql+psycopg2://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@postgres:5432/{os.getenv('POSTGRES_DB')}"
engine = create_engine(DB_URL)
API_KEY = os.getenv("API_SECRET_KEY")

def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Invalid X-API-Key")

@app.get("/health")
def health():
    return {"status": "ok", "service": "learning-service"}

@app.get("/api/v1/enrollments", dependencies=[Depends(verify_api_key)])
def get_enrollments(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT enrollment_id, student_id, group_id, enrolled_at, status
            FROM svc_learning.enrollments ORDER BY enrollment_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}

@app.get("/api/v1/attendance", dependencies=[Depends(verify_api_key)])
def get_attendance(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT attendance_id, lesson_id, student_id, is_present
            FROM svc_learning.attendance ORDER BY attendance_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}

@app.get("/api/v1/assignments", dependencies=[Depends(verify_api_key)])
def get_assignments(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT assignment_id, course_id, title, max_score, deadline_days
            FROM svc_learning.assignments ORDER BY assignment_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}

@app.get("/api/v1/submissions", dependencies=[Depends(verify_api_key)])
def get_submissions(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT submission_id, assignment_id, student_id, submitted_at, score, status
            FROM svc_learning.submissions ORDER BY submission_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}