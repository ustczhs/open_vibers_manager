const LIFECYCLES = [
  { v: "active", l: "开发中" },
  { v: "paused", l: "暂停" },
  { v: "done", l: "已完成" },
  { v: "abandoned", l: "已放弃" },
];

const TIER_LABEL = { white: "白", gray: "灰", black: "黑" };

let activeTier = localStorage.getItem("activeTier") || "white";
const noteSaveTimers = new Map();
const noteLastSaved = new Map();
const refreshState = new Map();
const refreshDoneUntil = new Map();
let refreshAllActive = false;

function gitStatusPill(p) {
  if (!p.has_git) {
    return { cls: "git-none", label: "无 Git" };
  }
  if (p.git && p.git.uncommitted_count > 0) {
    return { cls: "git-dirty", label: `Git · 待提交 ${p.git.uncommitted_count}` };
  }
  if (p.git && p.git.ahead_count > 0) {
    return { cls: "git-ahead", label: `Git · 待推送 ${p.git.ahead_count}` };
  }
  if (p.git && p.git.has_upstream) {
    return { cls: "git-clean", label: "Git · 已同步" };
  }
  return { cls: "git-local", label: "Git · 仅本地" };
}

function formatNoteTime(iso) {
  if (!iso) return "尚未保存";
  try {
    return `更新于 ${new Date(iso).toLocaleString("zh-CN")}`;
  } catch {
    return "已保存";
  }
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || res.statusText);
  }
  return res.json();
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
}

function formatRefreshDone(r) {
  if (!r) return "已是最新";
  if (r.llm_error) return "刷新完成（LLM 异常）";
  if ((r.new_messages ?? 0) > 0 || r.summary_updated) return "已更新至最新";
  return "已是最新";
}

function getRefreshPill(projectId) {
  const state = refreshState.get(projectId);
  if (!state) return null;
  if (state.status === "refreshing") {
    return { cls: "refresh-active", label: state.step || "刷新中…" };
  }
  if (state.status === "done" && Date.now() < (refreshDoneUntil.get(projectId) || 0)) {
    return { cls: "refresh-done", label: state.message || "已是最新" };
  }
  if (state.status === "error" && Date.now() < (refreshDoneUntil.get(projectId) || 0)) {
    return { cls: "refresh-error", label: state.message || "刷新失败" };
  }
  return null;
}

function setRefreshStep(projectId, step) {
  const prev = refreshState.get(projectId);
  if (prev?.status === "refreshing") {
    refreshState.set(projectId, { ...prev, step });
    updateRefreshPillInDom(projectId);
  }
}

function updateRefreshPillInDom(projectId) {
  const card = document.querySelector(`.card[data-project-id="${projectId}"]`);
  if (!card) return;
  const pill = getRefreshPill(projectId);
  const existing = card.querySelector(".pill.refresh-active, .pill.refresh-done, .pill.refresh-error");
  if (existing) existing.remove();
  if (!pill) return;
  const headerLeft = card.querySelector(".card-header-left");
  if (headerLeft) headerLeft.appendChild(el("span", `pill ${pill.cls}`, pill.label));
}

async function refreshProject(projectId, refreshBtn) {
  if (refreshState.get(projectId)?.status === "refreshing") return;

  refreshState.set(projectId, { status: "refreshing", step: "扫描会话…" });
  updateRefreshPillInDom(projectId);
  if (refreshBtn) {
    refreshBtn.disabled = true;
    refreshBtn.textContent = "…";
  }
  const card = document.querySelector(`.card[data-project-id="${projectId}"]`);
  if (card) card.classList.add("refreshing");

  const stepTimer = setInterval(() => {
    const s = refreshState.get(projectId);
    if (s?.status !== "refreshing") return;
    const steps = ["扫描会话…", "读取 Git…", "生成摘要…", "合并进展…"];
    const idx = steps.indexOf(s.step);
    setRefreshStep(projectId, steps[(idx + 1) % steps.length]);
  }, 1200);

  try {
    setRefreshStep(projectId, "生成摘要…");
    const r = await api(`/api/projects/${projectId}/refresh`, { method: "POST" });
    refreshState.set(projectId, {
      status: "done",
      message: formatRefreshDone(r),
      result: r,
    });
    refreshDoneUntil.set(projectId, Date.now() + 6000);
  } catch (err) {
    refreshState.set(projectId, {
      status: "error",
      message: String(err.message || err).slice(0, 30),
    });
    refreshDoneUntil.set(projectId, Date.now() + 5000);
  } finally {
    clearInterval(stepTimer);
    if (refreshBtn) {
      refreshBtn.disabled = false;
      refreshBtn.textContent = "刷新";
    }
    await loadProjects();
  }
}

function setupNoteEditor(projectId, textarea, statusEl, initialNote) {
  const initial = initialNote?.content || "";
  textarea.value = initial;
  noteLastSaved.set(projectId, initial);
  statusEl.textContent = formatNoteTime(initialNote?.updated_at);

  const save = async () => {
    const content = textarea.value;
    if (noteLastSaved.get(projectId) === content) return;
    statusEl.textContent = "保存中…";
    try {
      const note = await api(`/api/projects/${projectId}/note`, {
        method: "PUT",
        body: JSON.stringify({ content }),
      });
      noteLastSaved.set(projectId, content);
      statusEl.textContent = formatNoteTime(note.updated_at);
    } catch {
      statusEl.textContent = "保存失败";
    }
  };

  textarea.addEventListener("input", () => {
    clearTimeout(noteSaveTimers.get(projectId));
    noteSaveTimers.set(projectId, setTimeout(save, 800));
  });
  textarea.addEventListener("blur", save);
}

const FAILURE_SUMMARY_MARKERS = ["摘要生成失败", "尚未配置 LLM", "摘要解析失败"];

function isFailureSummary(text) {
  return text && FAILURE_SUMMARY_MARKERS.some((m) => text.includes(m));
}

function recentImplementationItems(p) {
  if (p.summary?.recent_implementations?.length) {
    return p.summary.recent_implementations.slice(0, 3).map((t) => String(t));
  }
  const legacy = p.summary?.progress_summary;
  if (legacy && !isFailureSummary(legacy)) {
    return [legacy];
  }
  return [];
}

function buildCardActions(p) {
  const actions = el("div", "card-header-actions");

  const lifecycleSelect = document.createElement("select");
  lifecycleSelect.className = "compact-select";
  LIFECYCLES.forEach(({ v, l }) => {
    const o = document.createElement("option");
    o.value = v;
    o.textContent = l;
    if (p.lifecycle === v) o.selected = true;
    lifecycleSelect.appendChild(o);
  });
  lifecycleSelect.onchange = () =>
    api(`/api/projects/${p.id}`, {
      method: "PATCH",
      body: JSON.stringify({ lifecycle: lifecycleSelect.value }),
    }).then(loadProjects);
  actions.appendChild(lifecycleSelect);

  const focusBtn = el("button", "btn-sm", p.needs_focus ? "取消关注" : "需关注");
  focusBtn.onclick = () =>
    api(`/api/projects/${p.id}`, {
      method: "PATCH",
      body: JSON.stringify({ needs_focus: !p.needs_focus }),
    }).then(loadProjects);
  actions.appendChild(focusBtn);

  ["white", "gray", "black"].forEach((t) => {
    const b = el("button", "btn-sm", TIER_LABEL[t]);
    if (p.tier === t) b.disabled = true;
    b.onclick = () =>
      api(`/api/projects/${p.id}`, {
        method: "PATCH",
        body: JSON.stringify({ tier: t }),
      }).then(() => {
        activeTier = t;
        localStorage.setItem("activeTier", t);
        loadProjects();
      });
    actions.appendChild(b);
  });

  const refreshBtn = el("button", "btn-sm", "刷新");
  if (refreshState.get(p.id)?.status === "refreshing") {
    refreshBtn.disabled = true;
    refreshBtn.textContent = "…";
  }
  refreshBtn.onclick = () => refreshProject(p.id, refreshBtn);
  actions.appendChild(refreshBtn);

  const dirBtn = el("button", "btn-sm", "目录");
  dirBtn.onclick = () => api(`/api/projects/${p.id}/open-dir`, { method: "POST" });
  actions.appendChild(dirBtn);

  const termBtn = el("button", "btn-sm", "终端");
  termBtn.onclick = () => api(`/api/projects/${p.id}/open-terminal`, { method: "POST" });
  actions.appendChild(termBtn);

  return actions;
}

function renderProjectCard(p) {
  const card = el("div", "card");
  card.dataset.projectId = String(p.id);
  if (p.needs_focus) card.classList.add("focus");
  if (p.git && (p.git.needs_commit_reminder || p.git.needs_push_reminder)) {
    card.classList.add("reminder");
  }
  if (refreshState.get(p.id)?.status === "refreshing") card.classList.add("refreshing");

  const body = el("div", "card-body");
  const main = el("div", "card-main");

  const header = el("div", "card-header");
  const headerLeft = el("div", "card-header-left");
  headerLeft.appendChild(el("span", "card-title", p.name));
  const gitPill = gitStatusPill(p);
  headerLeft.appendChild(el("span", `pill ${gitPill.cls}`, gitPill.label));
  headerLeft.appendChild(
    el(
      "span",
      `pill ${p.is_session_active ? "active" : "idle"}`,
      p.is_session_active ? "活跃会话" : "无活跃"
    )
  );
  const refreshPill = getRefreshPill(p.id);
  if (refreshPill) {
    headerLeft.appendChild(el("span", `pill ${refreshPill.cls}`, refreshPill.label));
  }
  header.appendChild(headerLeft);
  header.appendChild(buildCardActions(p));
  main.appendChild(header);

  if (p.has_git && p.git) {
    const meta = el("div", "meta");
    let line = `分支: ${p.git.branch || "?"}`;
    if (p.git.last_commit_msg) {
      line += ` | 最近提交: ${p.git.last_commit_msg}`;
    }
    meta.textContent = line;
    main.appendChild(meta);
  } else if (p.has_git) {
    const meta = el("div", "meta");
    meta.appendChild(el("span", "muted", "Git 信息待刷新"));
    main.appendChild(meta);
  }

  const block = el("div", "summary-block");
  const implItems = recentImplementationItems(p);
  if (implItems.length) {
    block.appendChild(el("strong", null, "最近进展"));
    const ol = el("ol", "progress-list");
    implItems.forEach((text) => ol.appendChild(el("li", null, text)));
    block.appendChild(ol);
  } else {
    block.appendChild(el("div", "muted", "暂无 LLM 摘要 — 请配置 LLM 后点「刷新」"));
  }
  if (p.summary?.in_progress?.length) {
    block.appendChild(el("strong", null, "进行中"));
    const ul = el("ul");
    p.summary.in_progress.slice(0, 3).forEach((t) => ul.appendChild(el("li", null, t)));
    block.appendChild(ul);
  }
  main.appendChild(block);

  const notePanel = el("div", "card-note");
  const noteLabel = document.createElement("label");
  noteLabel.textContent = "想法 / Todo";
  notePanel.appendChild(noteLabel);
  const textarea = document.createElement("textarea");
  textarea.className = "project-note";
  textarea.placeholder = "记录本工程的待办、想法、备注…";
  textarea.dataset.projectId = String(p.id);
  const statusEl = el("div", "note-status");
  setupNoteEditor(p.id, textarea, statusEl, p.note);
  notePanel.appendChild(textarea);
  notePanel.appendChild(statusEl);

  body.appendChild(main);
  body.appendChild(notePanel);
  card.appendChild(body);
  return card;
}

function sortProjectsForTier(projects, tier) {
  const list = [...projects];
  if (tier === "white") {
    list.sort((a, b) => {
      if (a.needs_focus !== b.needs_focus) {
        return (b.needs_focus ? 1 : 0) - (a.needs_focus ? 1 : 0);
      }
      const ta = a.last_active_at ? Date.parse(a.last_active_at) : 0;
      const tb = b.last_active_at ? Date.parse(b.last_active_at) : 0;
      if (tb !== ta) return tb - ta;
      return a.name.localeCompare(b.name);
    });
  }
  return list;
}

function updateTierTabs() {
  document.querySelectorAll(".tier-tab").forEach((tab) => {
    tab.classList.toggle("active", tab.dataset.tier === activeTier);
  });
}

async function loadProjects() {
  if (document.querySelector(".project-note:focus")) return;

  const projects = await api("/api/projects");
  const byTier = { white: [], gray: [], black: [] };
  projects.forEach((p) => byTier[p.tier]?.push(p));

  ["white", "gray", "black"].forEach((tier) => {
    document.getElementById(`count-${tier}`).textContent = byTier[tier].length;
  });

  updateTierTabs();

  const list = sortProjectsForTier(byTier[activeTier] || [], activeTier);
  const container = document.getElementById("cards-list");
  const empty = document.getElementById("empty-list");
  container.innerHTML = "";
  if (!list.length) {
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");
  list.forEach((p) => container.appendChild(renderProjectCard(p)));
}

document.querySelectorAll(".tier-tab").forEach((tab) => {
  tab.onclick = () => {
    activeTier = tab.dataset.tier;
    localStorage.setItem("activeTier", activeTier);
    loadProjects();
  };
});

function llmSettingsFromForm() {
  return {
    llm_provider: document.getElementById("llm-provider").value,
    llm_base_url: document.getElementById("llm-base-url").value,
    llm_api_key: document.getElementById("llm-api-key").value,
    llm_model: document.getElementById("llm-model").value,
  };
}

function showLlmTestResult(r) {
  const elResult = document.getElementById("llm-test-result");
  elResult.className = r.ok ? "ok" : "err";
  if (r.ok) {
    elResult.textContent = `连接成功 · ${r.model} · ${r.reply}`;
  } else {
    elResult.textContent = r.error + (r.url ? `\nURL: ${r.url}` : "");
  }
}

async function loadSettings() {
  const s = await api("/api/settings");
  document.getElementById("scheduler-enabled").checked = s.scheduler_enabled;
  document.getElementById("cron-hour").value = s.cron_hour;
  document.getElementById("cron-minute").value = s.cron_minute;
  document.getElementById("active-window").value = s.active_window_minutes;
  document.getElementById("terminal-cmd").value = s.terminal_command;
  document.getElementById("llm-provider").value = s.llm_provider;
  document.getElementById("llm-base-url").value = s.llm_base_url;
  document.getElementById("llm-api-key").value = s.llm_api_key;
  document.getElementById("llm-model").value = s.llm_model;

  const list = document.getElementById("scan-roots-list");
  list.innerHTML = "";
  s.scan_roots.forEach((root) => {
    const li = el("li");
    li.appendChild(el("span", null, root));
    const del = el("button", null, "删除");
    del.onclick = async () => {
      await api(`/api/scan-roots?path=${encodeURIComponent(root)}`, {
        method: "DELETE",
      });
      loadSettings();
    };
    li.appendChild(del);
    list.appendChild(li);
  });
}

function showView(name) {
  document.getElementById("dashboard-view").classList.toggle("hidden", name !== "dashboard");
  document.getElementById("settings-view").classList.toggle("hidden", name !== "settings");
  document.getElementById("btn-dashboard").classList.toggle("active", name === "dashboard");
  document.getElementById("btn-settings").classList.toggle("active", name === "settings");
}

document.getElementById("btn-dashboard").onclick = () => {
  showView("dashboard");
  loadProjects();
};

document.getElementById("btn-settings").onclick = () => {
  showView("settings");
  loadSettings();
};

document.getElementById("btn-scan").onclick = async () => {
  const r = await api("/api/scan", { method: "POST" });
  alert(`扫描完成，发现 ${r.discovered} 个工程`);
  loadProjects();
};

document.getElementById("btn-refresh-all").onclick = async () => {
  if (refreshAllActive) return;
  const btn = document.getElementById("btn-refresh-all");
  refreshAllActive = true;
  btn.disabled = true;
  btn.textContent = "全部刷新中…";
  try {
    const projects = await api("/api/projects");
    const white = projects.filter((p) => p.tier === "white");
    for (const p of white) {
      refreshState.set(p.id, { status: "refreshing", step: "批量刷新…" });
    }
    await loadProjects();
    await api("/api/refresh", { method: "POST" });
    const now = Date.now() + 6000;
    white.forEach((p) => {
      refreshState.set(p.id, { status: "done", message: "已是最新" });
      refreshDoneUntil.set(p.id, now);
    });
  } catch (err) {
    alert(String(err.message || err));
  } finally {
    refreshAllActive = false;
    btn.disabled = false;
    btn.textContent = "全部刷新";
    await loadProjects();
  }
};

async function addScanRoot(path) {
  const resolved = path.trim();
  if (!resolved) return false;
  await api("/api/scan-roots", {
    method: "POST",
    body: JSON.stringify({ path: resolved }),
  });
  document.getElementById("scan-root-input").value = "";
  loadSettings();
  return true;
}

document.getElementById("btn-pick-root").onclick = async () => {
  const btn = document.getElementById("btn-pick-root");
  btn.disabled = true;
  btn.textContent = "请选择…";
  try {
    const pick = await api("/api/scan-roots/pick", { method: "POST" });
    if (!pick.ok || !pick.path) return;
    document.getElementById("scan-root-input").value = pick.path;
    await addScanRoot(pick.path);
  } catch (err) {
    alert(String(err.message || err));
  } finally {
    btn.disabled = false;
    btn.textContent = "选择目录";
  }
};

document.getElementById("btn-add-root").onclick = async () => {
  const path = document.getElementById("scan-root-input").value.trim();
  if (!path) {
    alert("请先输入路径，或点击「选择目录」");
    return;
  }
  try {
    await addScanRoot(path);
  } catch (err) {
    alert(String(err.message || err));
  }
};

document.getElementById("scan-root-input").addEventListener("keydown", async (e) => {
  if (e.key !== "Enter") return;
  e.preventDefault();
  document.getElementById("btn-add-root").click();
});

document.getElementById("btn-save-settings").onclick = async () => {
  await api("/api/settings", {
    method: "PUT",
    body: JSON.stringify({
      scheduler_enabled: document.getElementById("scheduler-enabled").checked,
      cron_hour: Number(document.getElementById("cron-hour").value),
      cron_minute: Number(document.getElementById("cron-minute").value),
      active_window_minutes: Number(document.getElementById("active-window").value),
      terminal_command: document.getElementById("terminal-cmd").value,
      ...llmSettingsFromForm(),
    }),
  });
  alert("设置已保存到本地数据库");
};

document.getElementById("btn-test-llm").onclick = async () => {
  const elResult = document.getElementById("llm-test-result");
  elResult.className = "muted";
  elResult.textContent = "测试中…";
  try {
    const r = await api("/api/settings/test-llm", {
      method: "POST",
      body: JSON.stringify(llmSettingsFromForm()),
    });
    showLlmTestResult(r);
  } catch (err) {
    elResult.className = "err";
    elResult.textContent = String(err.message || err);
  }
};

loadProjects();
setInterval(loadProjects, 30000);
