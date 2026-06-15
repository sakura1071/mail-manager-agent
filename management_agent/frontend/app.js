const viewTitles = {
  mail: "163 邮箱",
  manual: "手动消息",
  preferences: "用户偏好",
  memory: "记忆系统",
  summary: "最新摘要",
  system: "系统状态",
};

const categoryLabels = {
  work: "工作邮件",
  job: "求职/招聘邮件",
  spam: "垃圾/营销邮件",
  security: "账号安全邮件",
  finance: "财务/账单邮件",
  notification: "通知邮件",
  personal: "个人邮件",
  other: "其他邮件",
};

const manualSample = [
  {
    message_id: "manual-001",
    sender: "pm@example.com",
    subject: "Proposal review",
    body: "Please review the customer proposal today and send risks.",
    received_at: "2026-06-14T09:00:00+08:00",
    channel: "email",
  },
];

const $ = (id) => document.getElementById(id);

document.addEventListener("DOMContentLoaded", () => {
  setupNavigation();
  setupDefaults();
  setupForms();
  refreshHealth();
});

function setupNavigation() {
  document.querySelectorAll(".nav-item").forEach((button) => {
    button.addEventListener("click", () => {
      const view = button.dataset.view;
      document.querySelectorAll(".nav-item").forEach((item) => item.classList.remove("active"));
      document.querySelectorAll(".view").forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
      $(`${view}View`).classList.add("active");
      $("viewTitle").textContent = viewTitles[view] || "Management Agent";
      $("viewMeta").textContent = "就绪";
      if (view === "preferences") {
        loadPreferences();
      }
      if (view === "summary") {
        loadLatestSummary();
      }
      if (view === "system") {
        refreshHealth();
      }
    });
  });
}

function setupDefaults() {
  const today = new Date();
  const yyyy = today.getFullYear();
  const mm = String(today.getMonth() + 1).padStart(2, "0");
  const dd = String(today.getDate()).padStart(2, "0");
  const todayText = `${yyyy}-${mm}-${dd}`;
  $("mailDateFrom").value = todayText;
  $("mailDateTo").value = todayText;
  $("manualReferenceDate").value = todayText;
  $("manualMessages").value = JSON.stringify(manualSample, null, 2);
}

function setupForms() {
  $("refreshHealth").addEventListener("click", refreshHealth);
  $("mailForm").addEventListener("submit", runMail);
  $("manualForm").addEventListener("submit", runManual);
  $("clearMailForm").addEventListener("click", () => {
    $("mailEmail").value = "";
    $("mailAuth").value = "";
  });
  $("resetManualSample").addEventListener("click", () => {
    $("manualMessages").value = JSON.stringify(manualSample, null, 2);
    $("manualPreferences").value = "{}";
  });
  $("loadPreferences").addEventListener("click", loadPreferences);
  $("savePreferences").addEventListener("click", savePreferences);
  $("clearMemory").addEventListener("click", clearMemory);
  $("loadLatestSummary").addEventListener("click", loadLatestSummary);
}

async function runMail(event) {
  event.preventDefault();
  const formats = [];
  if ($("mailTxt").checked) {
    formats.push("txt");
  }
  if ($("mailXls").checked) {
    formats.push("xls");
  }
  const payload = compactObject({
    email_address: $("mailEmail").value.trim(),
    auth_code: $("mailAuth").value.trim(),
    date_from: $("mailDateFrom").value,
    date_to: $("mailDateTo").value,
    mailbox: $("mailMailbox").value.trim(),
    limit: $("mailLimit").value ? Number($("mailLimit").value) : null,
    output_mode: $("mailOutputMode").value,
    api_endpoint: $("mailApiEndpoint").value.trim(),
    generate_mail_report: $("mailGenerateReport").checked,
    report_formats: formats,
    report_output_dir: $("mailReportDir").value.trim(),
    enable_llm: $("mailEnableLlm").checked,
    fallback_to_rules: $("mailFallback").checked,
  });

  await withStatus("mailStatus", "处理中", async () => {
    const result = await api("/run/163-mail", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderResult(result);
    $("viewMeta").textContent = "邮箱处理完成";
  });
}

async function runManual(event) {
  event.preventDefault();
  await withStatus("manualStatus", "处理中", async () => {
    const messages = parseJsonField("manualMessages", "消息 JSON");
    if (!Array.isArray(messages)) {
      throw new Error("消息 JSON 必须是数组");
    }
    const payload = compactObject({
      messages,
      output_mode: $("manualOutputMode").value,
      api_endpoint: $("manualApiEndpoint").value.trim(),
      preferences_update: parseJsonField("manualPreferences", "偏好更新 JSON"),
      reference_date: $("manualReferenceDate").value,
      enable_llm: $("manualEnableLlm").checked,
      fallback_to_rules: $("manualFallback").checked,
    });
    const result = await api("/run", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderResult(result);
    $("viewMeta").textContent = "消息处理完成";
  });
}

async function loadPreferences() {
  await withStatus("preferencesStatus", "读取中", async () => {
    const preferences = await api("/preferences");
    $("preferencesJson").value = JSON.stringify(preferences, null, 2);
  });
}

async function savePreferences() {
  await withStatus("preferencesStatus", "保存中", async () => {
    const preferences = parseJsonField("preferencesJson", "preferences JSON");
    const result = await api("/preferences", {
      method: "PUT",
      body: JSON.stringify({ preferences }),
    });
    $("preferencesJson").value = JSON.stringify(result, null, 2);
  });
}

async function clearMemory() {
  const payload = {
    clear_processed: $("clearProcessed").checked,
    clear_task_history: $("clearTasks").checked,
    clear_summaries: $("clearSummaries").checked,
    reset_preferences: $("resetPreferences").checked,
  };
  await withStatus("memoryStatus", "清除中", async () => {
    const result = await api("/memory/clear", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderResult({ memory_clear: result });
    $("viewMeta").textContent = "记忆已更新";
  });
}

async function loadLatestSummary() {
  await withStatus("summaryStatus", "读取中", async () => {
    const summary = await api("/summaries/latest");
    $("latestSummary").textContent = summary.markdown || JSON.stringify(summary, null, 2);
    renderResult({ summary });
  });
}

async function refreshHealth() {
  try {
    const result = await api("/health");
    $("healthBadge").textContent = "运行中";
    $("healthBadge").className = "status-badge ok";
    $("systemJson").textContent = JSON.stringify(result, null, 2);
    $("systemStats").innerHTML = renderStats([
      ["状态", result.status || "ok"],
      ["LangGraph", result.langgraph_available ? "可用" : "本地执行"],
      ["记忆文件", result.memory_path || "-"],
    ]);
  } catch (error) {
    $("healthBadge").textContent = "异常";
    $("healthBadge").className = "status-badge error";
    $("systemJson").textContent = error.message;
  }
}

async function withStatus(statusId, message, task) {
  const status = $(statusId);
  status.textContent = message;
  status.classList.remove("error");
  setButtonsDisabled(true);
  try {
    await task();
    status.textContent = "完成";
  } catch (error) {
    status.textContent = error.message;
    status.classList.add("error");
  } finally {
    setButtonsDisabled(false);
  }
}

function setButtonsDisabled(disabled) {
  document.querySelectorAll("button").forEach((button) => {
    button.disabled = disabled;
  });
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });
  const text = await response.text();
  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!response.ok) {
    const detail = data && typeof data === "object" ? data.detail : data;
    throw new Error(detail || `HTTP ${response.status}`);
  }
  return data;
}

function parseJsonField(id, label) {
  try {
    return JSON.parse($(id).value || "{}");
  } catch (error) {
    throw new Error(`${label} 格式错误：${error.message}`);
  }
}

function compactObject(value) {
  const output = {};
  Object.entries(value).forEach(([key, item]) => {
    if (item === "" || item === null || item === undefined) {
      return;
    }
    output[key] = item;
  });
  return output;
}

function renderResult(result) {
  $("resultPanel").classList.remove("hidden");
  $("rawResult").textContent = JSON.stringify(result, null, 2);

  const mailFetch = result.mail_fetch || {};
  const report = result.mail_report || null;
  const tasks = result.tasks || [];
  const todos = result.todos || [];
  const summary = result.summary || {};

  $("resultStats").innerHTML = renderStats([
    ["读取邮件", mailFetch.fetched_messages ?? result.messages_seen ?? "-"],
    ["新增消息", result.new_messages ?? "-"],
    ["待办", todos.length || summary.total_todos || 0],
    ["任务", tasks.length || summary.created_tasks || 0],
    ["有价值邮件", report ? report.valuable_messages : "-"],
  ]);

  renderErrors(result.errors || []);
  renderMailReport(report);
  renderTodos(todos);
  renderTasks(tasks);
}

function renderStats(items) {
  return items
    .map(
      ([label, value]) => `
        <div class="stat">
          <div class="value">${escapeHtml(String(value))}</div>
          <div class="label">${escapeHtml(label)}</div>
        </div>
      `
    )
    .join("");
}

function renderErrors(errors) {
  if (!errors.length) {
    $("errorList").classList.add("hidden");
    $("errorList").innerHTML = "";
    return;
  }
  $("errorList").classList.remove("hidden");
  $("errorList").innerHTML = errors.map((error) => `<div>${escapeHtml(String(error))}</div>`).join("");
}

function renderMailReport(report) {
  const block = $("mailReportBlock");
  if (!report) {
    block.classList.add("hidden");
    return;
  }
  block.classList.remove("hidden");
  $("reportOverview").textContent = report.overview || "";

  const exportPaths = report.export_paths || {};
  $("downloadLinks").innerHTML = Object.entries(exportPaths)
    .map(([format, path]) => {
      const href = `/files/download?path=${encodeURIComponent(path)}`;
      return `<a class="download-link" href="${href}" target="_blank" rel="noopener">下载 ${escapeHtml(format)}</a>`;
    })
    .join("");

  renderCategoryCounts(report.category_counts || {});
  renderValuableSummaries(report.valuable_summaries || []);
}

function renderCategoryCounts(counts) {
  const entries = Object.entries(counts).filter(([, count]) => Number(count) > 0);
  const max = entries.reduce((current, [, count]) => Math.max(current, Number(count)), 1);
  $("categoryCounts").innerHTML = entries
    .map(([category, count]) => {
      const width = Math.max(6, Math.round((Number(count) / max) * 100));
      return `
        <div class="category-row">
          <div>${escapeHtml(categoryLabels[category] || category)}</div>
          <div class="bar"><span style="width:${width}%"></span></div>
          <div>${escapeHtml(String(count))}</div>
        </div>
      `;
    })
    .join("");
}

function renderValuableSummaries(items) {
  $("valuableSummaries").innerHTML = items.length
    ? items
        .map(
          (item) => `
            <div class="summary-item">
              <div class="summary-head">
                <div class="summary-title">${escapeHtml(item.subject || "(无主题)")}</div>
                <div class="summary-meta">${escapeHtml(item.category_label || item.category || "")}</div>
              </div>
              <div class="summary-meta">${escapeHtml(item.sender || "")} ${escapeHtml(item.received_at || "")}</div>
              <div>${escapeHtml(item.summary || "")}</div>
            </div>
          `
        )
        .join("")
    : `<div class="summary-item">暂无有价值邮件</div>`;
}

function renderTodos(todos) {
  const block = $("todosBlock");
  if (!todos.length) {
    block.classList.add("hidden");
    $("todosTable").innerHTML = "";
    return;
  }
  block.classList.remove("hidden");
  $("todosTable").innerHTML = todos
    .map(
      (todo) => `
        <tr>
          <td>${priorityBadge(todo.priority)}</td>
          <td>${escapeHtml(todo.title || "")}<div class="summary-meta">${escapeHtml(todo.detail || "")}</div></td>
          <td>${escapeHtml(todo.due_date || "-")}</td>
          <td>${escapeHtml(todo.sender || todo.source || "")}</td>
        </tr>
      `
    )
    .join("");
}

function renderTasks(tasks) {
  const block = $("tasksBlock");
  if (!tasks.length) {
    block.classList.add("hidden");
    $("tasksTable").innerHTML = "";
    return;
  }
  block.classList.remove("hidden");
  $("tasksTable").innerHTML = tasks
    .map(
      (task) => `
        <tr>
          <td>${escapeHtml(task.status || "")}</td>
          <td>${escapeHtml(task.title || "")}<div class="summary-meta">${escapeHtml(task.detail || "")}</div></td>
          <td>${escapeHtml(task.owner || "")}</td>
          <td>${escapeHtml(task.created_at || "")}</td>
        </tr>
      `
    )
    .join("");
}

function priorityBadge(priority) {
  const normalized = String(priority || "low").toLowerCase();
  const text = normalized === "high" ? "高" : normalized === "medium" ? "中" : "低";
  return `<span class="badge priority-${escapeHtml(normalized)}">${text}</span>`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
