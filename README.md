# Информационно-аналитическая система (ИАС) для онлайн-школы

Курсовой проект по дисциплине «Принципы построения, проектирования и эксплуатации информационно-аналитических систем» (Вариант 2 — Сервисно-ориентированная архитектура / Hub-and-Spoke).

Система реализует полный цикл обработки данных онлайн-школы: от операционных микросервисов на FastAPI до отказоустойчивого HTTP-ETL пайплайна, звёздной схемы хранилища (DWH) и аналитических дашбордов в Grafana.

---

## Структура проекта

```text
online_school_ias/
├── .env                        # Переменные окружения (пароли БД, X-API-Key)
├── docker-compose.yml          # Оркестрация контейнеров (PostgreSQL, 3 сервиса FastAPI, Grafana)
├── init_db.sql                 # DDL-скрипт: схемы микросервисов, DWH (Звезда) и политики RLS
├── requirements.txt            # Зависимости Python для локального запуска скриптов
├── generate_data.py            # Генератор тестовых данных (>1500 записей) с валидацией JSON Schema
├── README.md                   # Инструкция по развёртыванию и работе с проектом
├── services/                   # Слой операционных микросервисов (FastAPI + OpenAPI 3.0)
│   ├── users_billing/          # Сервис пользователей, ролей и оплат (порт 8001)
│   │   ├── Dockerfile
│   │   └── main.py
│   ├── courses/                # Сервис курсов, учебных групп и расписания (порт 8002)
│   │   ├── Dockerfile
│   │   └── main.py
│   └── learning/               # Сервис записей на курсы, посещаемости и ДЗ (порт 8003)
│       ├── Dockerfile
│       └── main.py
├── etl/                        # Слой интеграции и загрузки в DWH
│   └── etl_pipeline.py         # ETL (пагинация, Retry через tenacity, Circuit Breaker, Data Observability)
└── grafana/                    # Экспортированные конфигурации дашбордов
    └── dashboards/
        ├── upravlencheskaya_analitika.json    # Дашборд 1: для руководителя
        └── operatsionnyy_kontrol.json         # Дашборд 2: для администратора
```

---

## Инструкция по запуску

### Предварительные требования
* Установленный и запущенный **Docker Desktop** (проверить в терминале: `docker --version`).
* Установленный **Python 3.10+** (проверить в терминале: `python --version`).
* Свободные локальные порты: `5432` (PostgreSQL), `8001–8003` (FastAPI), `3000` (Grafana).
  *(Примечание: если на ПК установлена локальная служба PostgreSQL, её нужно предварительно остановить, чтобы не было конфликта на порту 5432).*

---

### Шаг 1. Клонирование репозитория и установка зависимостей Python
Открой терминал (`cmd` или PowerShell), перейди в папку с проектом и установи библиотеки для запуска генератора данных и ETL:

```bash
git clone <ССЫЛКА_НА_РЕПОЗИТОРИЙ>
cd online_school_ias
pip install -r requirements.txt
```

---

### Шаг 2. Запуск инфраструктуры в Docker Compose
Подними базу данных PostgreSQL, 3 микросервиса на FastAPI и Grafana одной командой:

```bash
docker-compose up -d --build
```

Проверь, что все 5 контейнеров запустились (`Up`):
```bash
docker-compose ps
```

**Проверка работы микросервисов (Swagger / OpenAPI):**
Открой в браузере документацию любого сервиса:
* `http://localhost:8001/docs` — `users-billing-service`
* `http://localhost:8002/docs` — `courses-service`
* `http://localhost:8003/docs` — `learning-service`

*(Для тестового запроса через Swagger нажми **Try it out** и в поле `x-api-key` укажи ключ из файла `.env`: `super-secret-ias-key-2026`).*

---

### Шаг 3. Генерация тестовых данных и запуск ETL
1. Наполни операционные схемы БД (`svc_users`, `svc_courses`, `svc_learning`) тестовыми данными:
   ```bash
   python generate_data.py
   ```
   *Ожидаемый результат:* `Успешно создано 1500 записей.`

2. Запусти ETL-пайплайн (выгрузит данные из 3 микросервисов по HTTP с пагинацией, проверит качество и заполнит звёздную схему `lms_dwh`):
   ```bash
   python etl/etl_pipeline.py
   ```
   *Ожидаемый результат:* `Успешно загружено по REST API в DWH: 200 метрик обучения и 174 оплат.`

---

### Шаг 4. Настройка Grafana и импорт дашбордов
1. Открой Grafana в браузере: **`http://localhost:3000`**
2. Введи логин и пароль:
   * **Username:** `admin`
   * **Password:** `admin_password`
3. **Подключи источник данных PostgreSQL:**
   * В левом меню перейди в **Connections → Data sources → Add data source → PostgreSQL**.
   * Заполни поля:
     * **Name:** `PostgreSQL`
     * **Host URL:** `postgres:5432` *(именно `postgres`, так как связь идёт внутри сети Docker)*
     * **Database name:** `online_school`
     * **Username:** `grafana_reader` *(ограниченная роль с правами только SELECT и политикой RLS)*
     * **Password:** `reader_pass`
     * **TLS/SSL Mode:** `disable`
   * Нажми **Save & test** (должна появиться зелёная плашка `Database Connection OK`).
4. **Импортируй готовые дашборды:**
   * В левом меню перейди в **Dashboards → кнопка New (справа) → Import**.
   * Нажми **Upload dashboard JSON file** и выбери первый файл из папки `grafana/dashboards/`.
   * В выпадающем списке источника данных выбери созданный **`PostgreSQL`** и нажми **Import**.
   * Повтори то же самое для второго JSON-файла дашборда.

---

## Демонстрация отказоустойчивости (Circuit Breaker) для защиты

Чтобы продемонстрировать комиссии работу предохранителя (`SimpleCircuitBreaker`) и повторных попыток (`tenacity`) при отказе одного из микросервисов:

1. Останови один из сервисов (например, `courses-service`):
   ```bash
   docker-compose stop courses-service
   ```
2. Запусти ETL-скрипт:
   ```bash
   python etl/etl_pipeline.py
   ```
   *В консоли отобразятся 3 попытки повторного подключения (`Retry`) и переход предохранителя в состояние `OPEN`.*
3. Верни сервис в работу:
   ```bash
   docker-compose start courses-service
   ```

---

## Остановка и повторный запуск стенда

* **Остановить контейнеры с сохранением всех данных и дашбордов:**
  ```bash
  docker-compose stop
  ```
* **Снова запустить остановленные контейнеры (перед защитой):**
  ```bash
  docker-compose start
  ```
* **Полный сброс и пересоздание БД с нуля (если нужно заново прогнать `init_db.sql`):**
  ```bash
  docker-compose down -v
  docker-compose up -d --build
  ```
