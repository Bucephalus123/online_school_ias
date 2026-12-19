import os
from fastapi import FastAPI, Depends, HTTPException, Header, Query
from sqlalchemy import create_engine, text

app = FastAPI(title="Users & Billing Service", version="1.0.0")
DB_URL = f"postgresql+psycopg2://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@postgres:5432/{os.getenv('POSTGRES_DB')}"
engine = create_engine(DB_URL)
API_KEY = os.getenv("API_SECRET_KEY")

def verify_api_key(x_api_key: str = Header(...)):
    if x_api_key != API_KEY:
        raise HTTPException(status_code=403, detail="Invalid X-API-Key")

@app.get("/health")
def health():
    return {"status": "ok", "service": "users-billing-service"}

@app.get("/api/v1/users", dependencies=[Depends(verify_api_key)])
def get_users(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT u.user_id, u.full_name, u.email, u.registered_at, u.is_active, r.role_name
            FROM svc_users.users u JOIN svc_users.roles r ON u.role_id = r.role_id
            ORDER BY u.user_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}

@app.get("/api/v1/payments", dependencies=[Depends(verify_api_key)])
def get_payments(page: int = Query(1, ge=1), limit: int = Query(100, ge=1, le=500)):
    offset = (page - 1) * limit
    with engine.connect() as conn:
        rows = conn.execute(text("""
            SELECT payment_id, enrollment_id, amount::float, paid_at, payment_status
            FROM svc_users.payments
            ORDER BY payment_id LIMIT :limit OFFSET :offset
        """), {"limit": limit, "offset": offset}).mappings().all()
    return {"page": page, "limit": limit, "items": [dict(r) for r in rows]}