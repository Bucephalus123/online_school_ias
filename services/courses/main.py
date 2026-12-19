import os
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from sqlalchemy import create_engine, text

app = FastAPI(title="Courses & Schedule Service", version="1.0.0")
DB_URL = f"postgresql+psycopg2://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@postgres:5432/{os.getenv('POSTGRES_DB')}"
engine = create_engine(DB_URL)
API_KEY = os.getenv("API_SECRET_KEY")

def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Invalid X-API-Key")

@app.get("/health")
def health():
    return {"status": "ok", "service": "courses-service"}

@app.get("/api/v1/courses", dependencies=[Depends(verify_api_key)])
def get_courses(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT course_id, title, category, price::float, duration_hours
            FROM svc_courses.courses ORDER BY course_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}

@app.get("/api/v1/study-groups", dependencies=[Depends(verify_api_key)])
def get_groups(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT group_id, course_id, teacher_id, group_name, start_date, end_date
            FROM svc_courses.study_groups ORDER BY group_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}

@app.get("/api/v1/lessons", dependencies=[Depends(verify_api_key)])
def get_lessons(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT lesson_id, group_id, topic, lesson_date
            FROM svc_courses.lessons ORDER BY lesson_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}