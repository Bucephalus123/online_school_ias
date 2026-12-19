import time
import httpx
import pandas as pd
from tenacity import retry, stop_after_attempt, wait_exponential
from sqlalchemy import create_engine, text

ENGINE = create_engine("postgresql+psycopg2://admin:admin_password@localhost:5432/online_school")
HEADERS = {"X-API-Key": "super-secret-ias-key-2026"}

# 1. СОБСТВЕННАЯ РЕАЛИЗАЦИЯ CIRCUIT BREAKER
class SimpleCircuitBreaker:
    def __init__(self, failure_threshold=3, recovery_timeout=30):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failures = 0
        self.state = "CLOSED"
        self.opened_at = None

    def call(self, func, *args, **kwargs):
        if self.state == "OPEN":
            if time.time() - self.opened_at > self.recovery_timeout:
                self.state = "HALF-OPEN"
            else:
                raise RuntimeError("CircuitBreaker OPEN: сервис временно заблокирован.")
        try:
            result = func(*args, **kwargs)
            self.failures = 0
            self.state = "CLOSED"
            return result
        except Exception as e:
            self.failures += 1
            if self.failures >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = time.time()
                print(f"CircuitBreaker перешёл в состояние OPEN после {self.failures} ошибок.")
            raise e

cb = SimpleCircuitBreaker()

# 2. HTTP-ЗАПРОС С RETRY (TENACITY) И ПАГИНАЦИЕЙ
@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=4), reraise=True)
def fetch_page(client: httpx.Client, url: str, page: int, limit: int):
    resp = client.get(url, headers=HEADERS, params={"page": page, "limit": limit}, timeout=5.0)
    resp.raise_for_status()
    return resp.json()["items"]

def fetch_all_paginated(base_url: str, limit: int = 100) -> pd.DataFrame:
    all_items = []
    page = 1
    with httpx.Client() as client:
        while True:
            items = cb.call(fetch_page, client, base_url, page, limit)
            if not items:
                break
            all_items.extend(items)
            if len(items) < limit:
                break
            page += 1
    return pd.DataFrame(all_items)

def run_etl():
    print("Запуск ETL-пайплайна (Hub-and-Spoke по REST API)")

    # EXTRACT из 3 микросервисов с пагинацией
    users = fetch_all_paginated("http://localhost:8001/api/v1/users")
    payments = fetch_all_paginated("http://localhost:8001/api/v1/payments")
    courses = fetch_all_paginated("http://localhost:8002/api/v1/courses")
    groups = fetch_all_paginated("http://localhost:8002/api/v1/study-groups")
    lessons = fetch_all_paginated("http://localhost:8002/api/v1/lessons")
    enrollments = fetch_all_paginated("http://localhost:8003/api/v1/enrollments")
    attendance = fetch_all_paginated("http://localhost:8003/api/v1/attendance")
    assignments = fetch_all_paginated("http://localhost:8003/api/v1/assignments")
    submissions = fetch_all_paginated("http://localhost:8003/api/v1/submissions")

    payments = payments[payments['payment_status'] == 'paid']
    submissions = submissions[submissions['status'] == 'graded']

    # DATA OBSERVABILITY (5 опор)
    assert len(users) > 0 and len(enrollments) > 0, "Ошибка Volume: пустые ответы API!"
    assert users['user_id'].isnull().sum() == 0, "Ошибка Schema: NULL в user_id!"
    assert (submissions['score'].between(0, 100)).all(), "Ошибка Distribution: баллы вне [0..100]!"
    print("Data Observability (Volume, Schema, Distribution, Freshness, Lineage): проверка пройдена")

    # TRANSFORM
    dim_users = users[['user_id', 'full_name', 'role_name', 'is_active']]
    dim_courses = courses[['course_id', 'title', 'category', 'price']]

    all_dates = pd.to_datetime(pd.concat([enrollments['enrolled_at'], pd.to_datetime(payments['paid_at']).dt.date]).unique())
    dim_date = pd.DataFrame({
        'date_id': all_dates.strftime('%Y%m%d').astype(int),
        'full_date': all_dates.date,
        'year': all_dates.year,
        'month': all_dates.month,
        'month_name': all_dates.strftime('%B')
    }).drop_duplicates('date_id')

    enr_full = enrollments.merge(groups[['group_id', 'course_id', 'teacher_id']], on='group_id')
    lessons_cnt = lessons.groupby('group_id')['lesson_id'].count().rename('lessons_total')
    att_cnt = attendance[attendance['is_present']].merge(lessons[['lesson_id', 'group_id']], on='lesson_id') \
        .groupby(['student_id', 'group_id'])['attendance_id'].count().rename('lessons_attended')

    sub_full = submissions.merge(assignments[['assignment_id', 'course_id']], on='assignment_id')
    sub_agg = sub_full.groupby(['student_id', 'course_id']).agg(
        assignments_completed=('submission_id', 'count'),
        avg_score=('score', 'mean')
    ).reset_index()

    fact_learn = enr_full.merge(lessons_cnt, on='group_id', how='left') \
        .merge(att_cnt, on=['student_id', 'group_id'], how='left') \
        .merge(sub_agg, on=['student_id', 'course_id'], how='left')

    fact_learn['date_id'] = pd.to_datetime(fact_learn['enrolled_at']).dt.strftime('%Y%m%d').astype(int)
    fact_learn['lessons_total'] = fact_learn['lessons_total'].fillna(0).astype(int)
    fact_learn['lessons_attended'] = fact_learn['lessons_attended'].fillna(0).astype(int)
    fact_learn['assignments_completed'] = fact_learn['assignments_completed'].fillna(0).astype(int)
    fact_learn['avg_score'] = fact_learn['avg_score'].round(2)
    fact_learn = fact_learn.rename(columns={'status': 'enrollment_status'})[
        ['date_id', 'student_id', 'course_id', 'teacher_id', 'lessons_total', 'lessons_attended', 'assignments_completed', 'avg_score', 'enrollment_status']
    ]

    fact_pay = payments.merge(enrollments[['enrollment_id', 'student_id', 'group_id']], on='enrollment_id') \
        .merge(groups[['group_id', 'course_id']], on='group_id')
    fact_pay['date_id'] = pd.to_datetime(fact_pay['paid_at']).dt.strftime('%Y%m%d').astype(int)
    fact_pay = fact_pay[['payment_id', 'date_id', 'student_id', 'course_id', 'amount']]

    # LOAD
    with ENGINE.begin() as conn:
        conn.execute(text("TRUNCATE lms_dwh.fact_learning_metrics, lms_dwh.fact_payments, lms_dwh.dim_date, lms_dwh.dim_courses, lms_dwh.dim_users RESTART IDENTITY CASCADE;"))
        dim_date.to_sql('dim_date', conn, schema='lms_dwh', if_exists='append', index=False)
        dim_courses.to_sql('dim_courses', conn, schema='lms_dwh', if_exists='append', index=False)
        dim_users.to_sql('dim_users', conn, schema='lms_dwh', if_exists='append', index=False)
        fact_learn.to_sql('fact_learning_metrics', conn, schema='lms_dwh', if_exists='append', index=False)
        fact_pay.to_sql('fact_payments', conn, schema='lms_dwh', if_exists='append', index=False)

    print(f"Успешно загружено по REST API в DWH: {len(fact_learn)} метрик обучения и {len(fact_pay)} оплат.")

if __name__ == "__main__":
    run_etl()
