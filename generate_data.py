import os
import random
from datetime import datetime, timedelta
import psycopg2
from faker import Faker
from jsonschema import validate
from dotenv import load_dotenv

load_dotenv()  # Подгружает переменные из файла .env в корне проекта

fake = Faker('ru_RU')

DB_CONFIG = {
    "dbname": os.getenv("POSTGRES_DB"),
    "user": os.getenv("POSTGRES_USER"),
    "password": os.getenv("POSTGRES_PASSWORD"),
    "host": "localhost",
    "port": "5432"
}

PAYMENT_SCHEMA = {
    "type": "object",
    "properties": {
        "enrollment_id": {"type": "integer", "minimum": 1},
        "amount": {"type": "number", "minimum": 0},
        "paid_at": {"type": "string"},
        "payment_status": {"type": "string", "enum": ["paid", "pending", "refunded"]}
    },
    "required": ["enrollment_id", "amount", "paid_at", "payment_status"]
}

def clean_full_name() -> str:
    if random.choice([True, False]):
        return f"{fake.last_name_male()} {fake.first_name_male()} {fake.middle_name_male()}"
    return f"{fake.last_name_female()} {fake.first_name_female()} {fake.middle_name_female()}"

def main():
    conn = psycopg2.connect(**DB_CONFIG)
    cur = conn.cursor()

    # Очищаем старые данные во всех 3 схемах микросервисов
    cur.execute("""
        TRUNCATE svc_learning.submissions, svc_learning.assignments,
                 svc_learning.attendance, svc_learning.enrollments,
                 svc_courses.lessons, svc_courses.study_groups, svc_courses.courses,
                 svc_users.payments, svc_users.users, svc_users.roles
        RESTART IDENTITY CASCADE;
    """)

    # 1. Роли (svc_users)
    for role in ['student', 'teacher', 'admin']:
        cur.execute("INSERT INTO svc_users.roles (role_name) VALUES (%s) ON CONFLICT DO NOTHING;", (role,))

    # 2. Пользователи: 120 учеников, 10 преподавателей (svc_users)
    students, teachers = [], []
    for _ in range(120):
        cur.execute(
            "INSERT INTO svc_users.users (role_id, full_name, email, registered_at, is_active) VALUES (1, %s, %s, %s, %s) RETURNING user_id;",
            (
                clean_full_name(),
                fake.unique.email(),
                fake.date_time_between(start_date='-180d', end_date='-10d'),
                random.choices([True, False], [0.9, 0.1])[0]
            )
        )
        students.append(cur.fetchone()[0])

    for _ in range(10):
        cur.execute(
            "INSERT INTO svc_users.users (role_id, full_name, email, is_active) VALUES (2, %s, %s, TRUE) RETURNING user_id;",
            (clean_full_name(), fake.unique.email())
        )
        teachers.append(cur.fetchone()[0])

    # 3. Школьные (5–11 классы) и вузовские курсы (svc_courses)
    courses_data = [
        ("Математика (5–9 классы)", "Школьная программа", 12000, 64),
        ("Подготовка к ЕГЭ по профильной математике", "Подготовка к ЕГЭ", 24000, 96),
        ("Информатика и программирование (ОГЭ/ЕГЭ)", "Подготовка к ЕГЭ", 22000, 90),
        ("Русский язык (5–11 классы)", "Школьная программа", 11000, 60),
        ("Физика: углублённый курс (9–11 классы)", "Школьная программа", 18000, 72),
        ("Высшая математика для первокурсников", "Вузовская программа", 26000, 80),
    ]
    course_ids = []
    for title, cat, price, hours in courses_data:
        cur.execute(
            "INSERT INTO svc_courses.courses (title, category, price, duration_hours) VALUES (%s, %s, %s, %s) RETURNING course_id;",
            (title, cat, price, hours)
        )
        course_ids.append((cur.fetchone()[0], price))

    # 4. Учебные группы: 12 групп (svc_courses)
    groups = []
    for i in range(12):
        c_id, price = random.choice(course_ids)
        t_id = random.choice(teachers)
        start = datetime.now().date() - timedelta(days=random.randint(30, 120))
        cur.execute(
            "INSERT INTO svc_courses.study_groups (course_id, teacher_id, group_name, start_date, end_date) VALUES (%s, %s, %s, %s, %s) RETURNING group_id;",
            (c_id, t_id, f"Группа-{100+i}", start, start + timedelta(days=90))
        )
        groups.append((cur.fetchone()[0], c_id, price))

    # 5. Записи на курсы (svc_learning) и оплаты (svc_users)
    enrollments = []
    for _ in range(200):
        st_id = random.choice(students)
        gr_id, c_id, price = random.choice(groups)
        enr_date = datetime.now().date() - timedelta(days=random.randint(5, 90))
        status = random.choices(['active', 'completed', 'dropped'], [0.65, 0.20, 0.15])[0]
        cur.execute(
            "INSERT INTO svc_learning.enrollments (student_id, group_id, enrolled_at, status) VALUES (%s, %s, %s, %s) RETURNING enrollment_id;",
            (st_id, gr_id, enr_date, status)
        )
        enr_id = cur.fetchone()[0]
        enrollments.append((enr_id, st_id, gr_id, c_id))

        payment_event = {
            "enrollment_id": enr_id,
            "amount": float(price),
            "paid_at": datetime.combine(enr_date, datetime.min.time()).isoformat(),
            "payment_status": random.choices(['paid', 'pending', 'refunded'], [0.88, 0.07, 0.05])[0]
        }
        validate(instance=payment_event, schema=PAYMENT_SCHEMA)
        cur.execute(
            "INSERT INTO svc_users.payments (enrollment_id, amount, paid_at, payment_status) VALUES (%s, %s, %s, %s);",
            (payment_event["enrollment_id"], payment_event["amount"], payment_event["paid_at"], payment_event["payment_status"])
        )

    # 6. Занятия (svc_courses) и посещаемость (svc_learning)
    for gr_id, _, _ in groups:
        for l_num in range(1, 6):
            if l_num <= 3:
                # Прошедшие занятия (для расчёта посещаемости)
                l_date = datetime.now() - timedelta(days=(4 - l_num) * 7)
            else:
                # Предстоящие занятия (для расписания в личном кабинете)
                l_date = datetime.now() + timedelta(days=(l_num - 3) * 4)
            l_date = l_date.replace(hour=random.choice([17, 18]), minute=0, second=0, microsecond=0)

            cur.execute(
                "INSERT INTO svc_courses.lessons (group_id, topic, lesson_date) VALUES (%s, %s, %s) RETURNING lesson_id;",
                (gr_id, f"Тема {l_num}. Разбор задач", l_date)
            )
            lesson_id = cur.fetchone()[0]
            if l_num <= 3:
                group_students = [e[1] for e in enrollments if e[2] == gr_id]
                for st_id in set(group_students):
                    cur.execute(
                        "INSERT INTO svc_learning.attendance (lesson_id, student_id, is_present) VALUES (%s, %s, %s);",
                        (lesson_id, st_id, random.choices([True, False], [0.80, 0.20])[0])
                    )

    # 7. Домашние задания и сданные работы (svc_learning)
    assignments = []
    for c_id, _ in course_ids:
        for a_num in range(1, 4):
            cur.execute(
                "INSERT INTO svc_learning.assignments (course_id, title, max_score, deadline_days) VALUES (%s, %s, 100, 7) RETURNING assignment_id;",
                (c_id, f"Домашняя работа №{a_num}")
            )
            assignments.append((cur.fetchone()[0], c_id))

    for _, st_id, _, c_id in enrollments:
        course_asg = [a[0] for a in assignments if a[1] == c_id]
        for a_id in course_asg:
            if random.random() < 0.8:
                score = random.randint(55, 100)
                cur.execute(
                    "INSERT INTO svc_learning.submissions (assignment_id, student_id, submitted_at, score, status) VALUES (%s, %s, %s, %s, 'graded');",
                    (a_id, st_id, datetime.now() - timedelta(days=random.randint(1, 45)), score)
                )

    conn.commit()
    cur.close()
    conn.close()
    print("Успешно создано 1500 записей.")

if __name__ == "__main__":
    main()