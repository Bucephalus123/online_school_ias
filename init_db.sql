-- 1. СХЕМА СЕРВИСА ПОЛЬЗОВАТЕЛЕЙ И БИЛЛИНГА (users-billing-service)
CREATE SCHEMA IF NOT EXISTS svc_users;

CREATE TABLE svc_users.roles (
    role_id SERIAL PRIMARY KEY,
    role_name VARCHAR(50) UNIQUE NOT NULL
);

CREATE TABLE svc_users.users (
    user_id SERIAL PRIMARY KEY,
    role_id INT NOT NULL REFERENCES svc_users.roles(role_id),
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) UNIQUE NOT NULL,
    registered_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE svc_users.payments (
    payment_id SERIAL PRIMARY KEY,
    enrollment_id INT NOT NULL, -- логическая ссылка без FK между сервисами!
    amount NUMERIC(10, 2) NOT NULL CHECK (amount >= 0),
    paid_at TIMESTAMP NOT NULL,
    payment_status VARCHAR(20) NOT NULL CHECK (payment_status IN ('paid', 'pending', 'refunded'))
);

-- 2. СХЕМА СЕРВИСА КУРСОВ И РАСПИСАНИЯ (courses-service)
CREATE SCHEMA IF NOT EXISTS svc_courses;

CREATE TABLE svc_courses.courses (
    course_id SERIAL PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(100) NOT NULL,
    price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
    duration_hours INT NOT NULL CHECK (duration_hours > 0)
);

CREATE TABLE svc_courses.study_groups (
    group_id SERIAL PRIMARY KEY,
    course_id INT NOT NULL REFERENCES svc_courses.courses(course_id),
    teacher_id INT NOT NULL, -- ссылка на user_id из svc_users
    group_name VARCHAR(100) NOT NULL,
    start_date DATE NOT NULL,
    end_date DATE NOT NULL
);

CREATE TABLE svc_courses.lessons (
    lesson_id SERIAL PRIMARY KEY,
    group_id INT NOT NULL REFERENCES svc_courses.study_groups(group_id),
    topic VARCHAR(200) NOT NULL,
    lesson_date TIMESTAMP NOT NULL
);

-- 3. СХЕМА СЕРВИСА ОБУЧЕНИЯ (learning-service)
CREATE SCHEMA IF NOT EXISTS svc_learning;

CREATE TABLE svc_learning.enrollments (
    enrollment_id SERIAL PRIMARY KEY,
    student_id INT NOT NULL,
    group_id INT NOT NULL,
    enrolled_at DATE NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('active', 'completed', 'dropped'))
);

CREATE TABLE svc_learning.attendance (
    attendance_id SERIAL PRIMARY KEY,
    lesson_id INT NOT NULL,
    student_id INT NOT NULL,
    is_present BOOLEAN NOT NULL
);

CREATE TABLE svc_learning.assignments (
    assignment_id SERIAL PRIMARY KEY,
    course_id INT NOT NULL,
    title VARCHAR(200) NOT NULL,
    max_score INT NOT NULL DEFAULT 100,
    deadline_days INT NOT NULL
);

CREATE TABLE svc_learning.submissions (
    submission_id SERIAL PRIMARY KEY,
    assignment_id INT NOT NULL REFERENCES svc_learning.assignments(assignment_id),
    student_id INT NOT NULL,
    submitted_at TIMESTAMP NOT NULL,
    score INT CHECK (score >= 0 AND score <= 100),
    status VARCHAR(20) NOT NULL CHECK (status IN ('submitted', 'graded', 'rejected'))
);

-- 4. АНАЛИТИЧЕСКАЯ СХЕМА (ЗВЁЗДНАЯ СХЕМА DWH)
CREATE SCHEMA IF NOT EXISTS lms_dwh;

CREATE TABLE lms_dwh.dim_date (
    date_id INT PRIMARY KEY,
    full_date DATE NOT NULL,
    year INT NOT NULL,
    month INT NOT NULL,
    month_name VARCHAR(20) NOT NULL
);

CREATE TABLE lms_dwh.dim_courses (
    course_id INT PRIMARY KEY,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(100) NOT NULL,
    price NUMERIC(10, 2) NOT NULL
);

CREATE TABLE lms_dwh.dim_users (
    user_id INT PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    role_name VARCHAR(50) NOT NULL,
    is_active BOOLEAN NOT NULL
);

CREATE TABLE lms_dwh.fact_learning_metrics (
    fact_id SERIAL PRIMARY KEY,
    date_id INT REFERENCES lms_dwh.dim_date(date_id),
    student_id INT REFERENCES lms_dwh.dim_users(user_id),
    course_id INT REFERENCES lms_dwh.dim_courses(course_id),
    teacher_id INT REFERENCES lms_dwh.dim_users(user_id),
    lessons_total INT NOT NULL,
    lessons_attended INT NOT NULL,
    assignments_completed INT NOT NULL,
    avg_score NUMERIC(5, 2),
    enrollment_status VARCHAR(20) NOT NULL
);

CREATE TABLE lms_dwh.fact_payments (
    payment_id INT PRIMARY KEY,
    date_id INT REFERENCES lms_dwh.dim_date(date_id),
    student_id INT REFERENCES lms_dwh.dim_users(user_id),
    course_id INT REFERENCES lms_dwh.dim_courses(course_id),
    amount NUMERIC(10, 2) NOT NULL
);

-- 5. БЕЗОПАСНОСТЬ: РОЛЬ ДЛЯ GRAFANA + RLS
CREATE ROLE grafana_reader WITH LOGIN PASSWORD 'reader_pass';
GRANT USAGE ON SCHEMA lms_dwh TO grafana_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA lms_dwh TO grafana_reader;

ALTER TABLE lms_dwh.dim_users ENABLE ROW LEVEL SECURITY;
CREATE POLICY active_users_only ON lms_dwh.dim_users
    FOR SELECT TO grafana_reader USING (is_active = TRUE);