const API_KEY = "super-secret-ias-key-2026";
const HEADERS = { "Content-Type": "application/json", "X-API-Key": API_KEY };

function highlightCard(courseId) {
    document.querySelectorAll('.course-card').forEach(function(card) {
        card.classList.toggle('selected', card.dataset.id == courseId);
    });
}

async function loadCourses() {
    const res = await fetch("http://localhost:8002/api/v1/courses", { headers: HEADERS });
    const data = await res.json();
    const select = document.getElementById("courseSelect");
    const grid = document.getElementById("coursesGrid");

    data.items.forEach(function(c, idx) {
        const opt = document.createElement("option");
        opt.value = c.course_id;
        opt.textContent = c.title;
        select.appendChild(opt);

        const card = document.createElement("div");
        card.className = "course-card" + (idx === 0 ? " selected" : "");
        card.dataset.id = c.course_id;

        const top = document.createElement("div");
        const badge = document.createElement("span");
        badge.className = "badge";
        badge.textContent = c.category;

        const title = document.createElement("div");
        title.className = "course-title";
        title.textContent = c.title;

        top.appendChild(badge);
        top.appendChild(title);

        const meta = document.createElement("div");
        meta.className = "course-meta";

        const hours = document.createElement("span");
        hours.textContent = "⏱ " + c.duration_hours + " ак. часов";

        const price = document.createElement("span");
        price.className = "course-price";
        price.textContent = c.price.toLocaleString('ru-RU') + " ₽ / курс";

        meta.appendChild(hours);
        meta.appendChild(price);

        card.appendChild(top);
        card.appendChild(meta);

        card.onclick = function() {
            select.value = c.course_id;
            highlightCard(c.course_id);
        };
        grid.appendChild(card);
    });
}

async function bookTrial() {
    const fullName = document.getElementById("fullName").value.trim();
    const email = document.getElementById("email").value.trim();
    const courseId = parseInt(document.getElementById("courseSelect").value);
    const msg = document.getElementById("statusMsg");
    const btn = document.getElementById("submitBtn");

    if (!fullName || !email) {
        msg.className = "alert error";
        msg.textContent = "⚠️ Пожалуйста, укажите ФИО и email ученика.";
        msg.style.display = "block";
        return;
    }

    btn.disabled = true;
    btn.textContent = "Оформляем запись...";

    try {
        const userRes = await fetch("http://localhost:8001/api/v1/trial-requests", {
            method: "POST",
            headers: HEADERS,
            body: JSON.stringify({ full_name: fullName, email: email })
        });
        const userData = await userRes.json();

        const grpRes = await fetch("http://localhost:8002/api/v1/study-groups", { headers: HEADERS });
        const grpData = await grpRes.json();
        const group = grpData.items.find(function(g) { return g.course_id === courseId; }) || grpData.items[0];

        await fetch("http://localhost:8003/api/v1/enrollments", {
            method: "POST",
            headers: HEADERS,
            body: JSON.stringify({ student_id: userData.user_id, group_id: group.group_id })
        });

        msg.className = "alert success";
        msg.textContent = "✅ Заявка принята! Профиль ID #" + userData.user_id + " зачислен в поток «" + group.group_name + "».";
        msg.style.display = "block";

        await loadSchedule(group.group_id, fullName, group.group_name);
    } catch (e) {
        msg.className = "alert error";
        msg.textContent = "❌ Ошибка соединения с микросервисами. Проверьте Docker.";
        msg.style.display = "block";
    } finally {
        btn.disabled = false;
        btn.textContent = "Записаться на бесплатный урок";
    }
}

async function loadSchedule(groupId, studentName, groupName) {
    const res = await fetch("http://localhost:8002/api/v1/schedule/" + groupId, { headers: HEADERS });
    const data = await res.json();

    document.getElementById("studentInfo").textContent = "👤 Ученик: " + studentName;
    document.getElementById("groupInfo").textContent = "Учебный поток: " + groupName;
    document.getElementById("cabinetHeader").style.display = "flex";
    document.getElementById("emptyState").style.display = "none";

    const tbody = document.getElementById("scheduleBody");
    tbody.innerHTML = "";
    data.items.forEach(function(lesson) {
        const dt = new Date(lesson.lesson_date);
        const formatted = dt.toLocaleDateString('ru-RU', { day: '2-digit', month: 'long', year: 'numeric' }) +
                          " в " + dt.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });

        const tr = document.createElement("tr");

        const tdDate = document.createElement("td");
        tdDate.textContent = formatted;

        const tdTopic = document.createElement("td");
        tdTopic.style.fontWeight = "600";
        tdTopic.textContent = lesson.topic;

        const tdStatus = document.createElement("td");
        const tag = document.createElement("span");
        tag.className = "status-tag";
        tag.textContent = "Запланировано";
        tdStatus.appendChild(tag);

        tr.appendChild(tdDate);
        tr.appendChild(tdTopic);
        tr.appendChild(tdStatus);
        tbody.appendChild(tr);
    });
    document.getElementById("scheduleTable").style.display = "table";
}

document.getElementById("courseSelect").addEventListener("change", function(e) {
    highlightCard(e.target.value);
});
document.getElementById("submitBtn").addEventListener("click", bookTrial);

loadCourses();
