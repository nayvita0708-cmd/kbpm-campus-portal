function toggleAssistant() {
  const box = document.getElementById("assistantBox");
  box.style.display = box.style.display === "flex" ? "none" : "flex";
}

function sendAssistantMessage() {
  const input = document.getElementById("assistantQuery");
  const msgContainer = document.getElementById("assistantMessages");
  const text = input.value.trim();
  if (!text) return;

  msgContainer.innerHTML += `<div class="user-msg">${text}</div>`;
  input.value = "";

  const q = text.toLowerCase();
  let reply = "You can browse <a href='/circulars'>Circulars</a>, download <a href='/materials'>BCA Notes</a>, or raise a query in the <a href='/helpdesk'>Student Helpdesk</a>.";

  if (q.includes("exam") || q.includes("timetable") || q.includes("viva")) {
    reply = "Latest BCA Internal & Practical Exam schedules are posted under <a href='/circulars?category=Examination'>Examination Circulars</a>.";
  } else if (q.includes("note") || q.includes("syllabus") || q.includes("paper") || q.includes("material")) {
    reply = "All BCA syllabi, Python/DBMS/Web notes, and lab manuals are available in the <a href='/materials'>Notes & Materials Vault</a>.";
  } else if (q.includes("ticket") || q.includes("status") || q.includes("track")) {
    reply = "Track your submitted helpdesk ticket status (e.g., #TK1001) on the <a href='/tickets'>My Tickets Page</a>.";
  } else if (q.includes("query") || q.includes("complaint") || q.includes("help")) {
    reply = "Submit your academic query or grievance on the <a href='/helpdesk'>Student Helpdesk</a>. You will receive a unique ticket ID immediately.";
  } else if (q.includes("login") || q.includes("faculty") || q.includes("hod") || q.includes("admin")) {
    reply = "Faculty and HOD administrators can sign in via the <a href='/login'>Staff & Student Login</a> page.";
  }

  setTimeout(() => {
    msgContainer.innerHTML += `<div class="bot-msg">${reply}</div>`;
    msgContainer.scrollTop = msgContainer.scrollHeight;
  }, 250);
}