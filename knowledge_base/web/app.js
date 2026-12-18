const state = { status: null, features: [], commits: [], history: [] };

const statusLabels = {
  done: "已完成",
  partial: "部分完成",
  planned: "未开发 / 计划中",
  blocked: "阻塞",
  deferred: "后续阶段",
};

const kindLabels = {
  feature: "功能",
  text: "文档 / 代码",
  requirement: "需求",
  acceptance: "验收项",
  api_endpoint: "OpenAPI 接口",
  api_route: "后端路由",
  client_api: "前端调用",
  test: "测试",
  source: "文件",
  commit: "提交",
  database_table: "数据表",
  page: "页面",
};

const escapeHtml = (value = "") => String(value)
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;")
  .replaceAll("'", "&#039;");

async function api(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
  return payload;
}

function showView(name) {
  document.querySelectorAll(".tab").forEach((tab) => tab.classList.toggle("active", tab.dataset.view === name));
  document.querySelectorAll(".view").forEach((view) => view.classList.toggle("active", view.id === `${name}View`));
}

function empty(container) {
  container.replaceChildren(document.getElementById("emptyTemplate").content.cloneNode(true));
}

function metric(label, value, tone = "") {
  return `<div class="metric ${tone}"><span>${escapeHtml(label)}</span><strong>${Number(value || 0).toLocaleString("zh-CN")}</strong></div>`;
}

function renderMetrics() {
  const { counts, feature_status: statuses } = state.status;
  document.getElementById("metrics").innerHTML = [
    metric("已完成", statuses.done, "done"),
    metric("部分完成", statuses.partial, "partial"),
    metric("未开发", statuses.planned, "planned"),
    metric("事实源", counts.sources),
    metric("Git 提交", counts.commits),
    metric("关系", counts.edges),
  ].join("");
  const meta = state.status.metadata;
  document.getElementById("versionSummary").textContent = `${meta.latest_branch} · ${meta.latest_head_commit.slice(0, 12)} · ${counts.nodes} 节点`;
}

function renderFeatures() {
  const status = document.getElementById("statusFilter").value;
  const area = document.getElementById("areaFilter").value;
  const items = state.features.filter((item) => (!status || item.status === status) && (!area || item.area === area));
  const grid = document.getElementById("featureGrid");
  if (!items.length) return empty(grid);
  grid.innerHTML = items.map((item) => `
    <button class="feature-card" data-feature="${escapeHtml(item.feature_id)}">
      <span class="feature-top">
        <span class="feature-id">${escapeHtml(item.feature_id)}</span>
        <span class="status ${escapeHtml(item.status)}">${escapeHtml(statusLabels[item.status] || item.status)}</span>
      </span>
      <h3>${escapeHtml(item.title)}</h3>
      <p>${escapeHtml(item.summary)}</p>
      <span class="feature-meta"><span>${escapeHtml(item.area)} · ${escapeHtml(item.priority)}</span><span>${escapeHtml(item.target_phase || "待排期")}</span></span>
    </button>`).join("");
  grid.querySelectorAll("[data-feature]").forEach((button) => button.addEventListener("click", () => openFeature(button.dataset.feature)));
}

function tagList(items) {
  if (!items?.length) return '<span class="result-snippet">无</span>';
  return `<div class="tag-list">${items.map((item) => `<span class="tag">${escapeHtml(item)}</span>`).join("")}</div>`;
}

function relationGraph(item) {
  const relations = item.relations.slice(0, 20);
  const inbound = relations.filter((relation) => relation.target_id === `feature:${item.feature_id}`).slice(0, 8);
  const outbound = relations.filter((relation) => relation.source_id === `feature:${item.feature_id}`).slice(0, 8);
  const height = Math.max(360, Math.max(inbound.length, outbound.length) * 48 + 70);
  const centerY = height / 2;
  const positionY = (index, length) => length <= 1 ? centerY : 42 + index * ((height - 84) / (length - 1));
  const node = (id, label, x, y, center = false) => {
    const safeLabel = label.length > 20 ? `${label.slice(0, 19)}…` : label;
    return `<g class="node ${center ? "center" : ""}" data-node="${escapeHtml(id)}" transform="translate(${x},${y - 18})"><rect width="190" height="36" rx="9"></rect><text x="95" y="22" text-anchor="middle">${escapeHtml(safeLabel)}</text></g>`;
  };
  let lines = '<defs><marker id="arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto"><path d="M0,0 L0,6 L7,3 z" fill="#7c8e86"></path></marker></defs>';
  let nodes = node(`feature:${item.feature_id}`, item.title, 330, centerY, true);
  inbound.forEach((relation, index) => {
    const y = positionY(index, inbound.length);
    lines += `<line x1="210" y1="${y}" x2="330" y2="${centerY}" marker-end="url(#arrow)"></line><text class="edge-label" x="270" y="${(y + centerY) / 2 - 5}" text-anchor="middle">${escapeHtml(relation.edge_type)}</text>`;
    nodes += node(relation.source_id, relation.source_label || relation.source_id, 20, y);
  });
  outbound.forEach((relation, index) => {
    const y = positionY(index, outbound.length);
    lines += `<line x1="520" y1="${centerY}" x2="640" y2="${y}" marker-end="url(#arrow)"></line><text class="edge-label" x="580" y="${(y + centerY) / 2 - 5}" text-anchor="middle">${escapeHtml(relation.edge_type)}</text>`;
    nodes += node(relation.target_id, relation.target_label || relation.target_id, 640, y);
  });
  return `<div class="graph-wrap"><svg class="graph" viewBox="0 0 850 ${height}" role="img" aria-label="${escapeHtml(item.title)} 的一跳关系图">${lines}${nodes}</svg></div>`;
}

async function openFeature(id) {
  const item = await api(`/api/feature?id=${encodeURIComponent(id)}`);
  const commit = item.completion_commit ? `${item.completion_commit.slice(0, 12)} · ${item.commit?.subject || ""}` : "尚未完成";
  document.getElementById("detailContent").innerHTML = `
    <p class="eyebrow">${escapeHtml(item.feature_id)}</p>
    <h2 class="detail-title">${escapeHtml(item.title)}</h2>
    <p class="detail-summary">${escapeHtml(item.summary)}</p>
    <div class="detail-grid">
      <div class="detail-fact"><span>状态</span><strong>${escapeHtml(statusLabels[item.status] || item.status)}</strong></div>
      <div class="detail-fact"><span>目标阶段</span><strong>${escapeHtml(item.target_phase || "待排期")}</strong></div>
      <div class="detail-fact"><span>领域 / 优先级</span><strong>${escapeHtml(item.area)} / ${escapeHtml(item.priority)}</strong></div>
      <div class="detail-fact"><span>完成 commit</span><strong>${escapeHtml(commit)}</strong></div>
      <div class="detail-fact"><span>完成分支</span><strong>${escapeHtml(item.completion_branch || "-")}</strong></div>
      <div class="detail-fact"><span>关系数量</span><strong>${item.relations.length}</strong></div>
    </div>
    <section class="detail-section"><h3>一跳关系图</h3>${relationGraph(item)}</section>
    <section class="detail-section"><h3>需求 / 验收编号</h3>${tagList(item.requirements)}</section>
    <section class="detail-section"><h3>实现文件</h3>${tagList(item.source_paths)}</section>
    <section class="detail-section"><h3>自动化测试</h3>${tagList(item.test_paths)}</section>
    <section class="detail-section"><h3>验收凭证</h3>${tagList(item.evidence_paths)}</section>
    <section class="detail-section"><h3>依赖与风险</h3>${tagList([...item.dependencies.map((value) => `依赖：${value}`), ...item.risks.map((value) => `风险：${value}`)])}</section>
    <section class="detail-section"><h3>关系明细</h3><div class="relation-list">${item.relations.map((relation) => `<div class="relation-row"><span>${escapeHtml(relation.source_label || relation.source_id)}</span><strong>${escapeHtml(relation.edge_type)} →</strong><span>${escapeHtml(relation.target_label || relation.target_id)}</span></div>`).join("")}</div></section>`;
  bindGraphNodes();
  document.getElementById("detailDialog").showModal();
}

function bindGraphNodes() {
  document.querySelectorAll(".graph [data-node]").forEach((node) => node.addEventListener("click", async () => {
    const id = node.dataset.node;
    if (id.startsWith("feature:")) return openFeature(id.slice(8));
    const item = await api(`/api/node?id=${encodeURIComponent(id)}`);
    openNode(item);
  }));
}

function openNode(item) {
  document.getElementById("detailContent").innerHTML = `
    <p class="eyebrow">${escapeHtml(kindLabels[item.node_type] || item.node_type)}</p>
    <h2 class="detail-title">${escapeHtml(item.label)}</h2>
    <div class="detail-grid">
      <div class="detail-fact"><span>节点 ID</span><strong>${escapeHtml(item.node_id)}</strong></div>
      <div class="detail-fact"><span>来源文件</span><strong>${escapeHtml(item.source_path || "-")}</strong></div>
      <div class="detail-fact"><span>关系数量</span><strong>${item.relations.length}</strong></div>
    </div>
    <section class="detail-section"><h3>元数据</h3>${tagList(Object.entries(item.metadata).map(([key, value]) => `${key}: ${typeof value === "object" ? JSON.stringify(value) : value}`))}</section>
    <section class="detail-section"><h3>关系明细</h3><div class="relation-list">${item.relations.map((relation) => `<div class="relation-row"><span>${escapeHtml(relation.source_label || relation.source_id)}</span><strong>${escapeHtml(relation.edge_type)} →</strong><span>${escapeHtml(relation.target_label || relation.target_id)}</span></div>`).join("")}</div></section>`;
}

async function runSearch(query) {
  const value = query.trim();
  if (!value) return;
  showView("search");
  const payload = await api(`/api/search?q=${encodeURIComponent(value)}&limit=60`);
  const list = document.getElementById("searchResults");
  document.getElementById("searchSummary").textContent = `“${value}” · ${payload.items.length} 条结果`;
  if (!payload.items.length) return empty(list);
  list.innerHTML = payload.items.map((item) => `
    <button class="result-item" data-item="${escapeHtml(item.item_id)}" data-kind="${escapeHtml(item.kind)}">
      <span class="result-head"><span class="result-kind">${escapeHtml(kindLabels[item.kind] || item.kind)}</span>${item.status ? `<span class="status ${escapeHtml(item.status)}">${escapeHtml(statusLabels[item.status] || item.status)}</span>` : ""}</span>
      <div class="result-title">${escapeHtml(item.title)}</div>
      <div class="result-snippet">${escapeHtml(item.snippet || item.path || "")}</div>
      ${item.commit ? `<div class="result-snippet">版本：${escapeHtml(item.commit.slice(0, 12))}</div>` : ""}
    </button>`).join("");
  list.querySelectorAll("[data-item]").forEach((button) => button.addEventListener("click", async () => {
    if (button.dataset.kind === "feature") return openFeature(button.dataset.item.slice(8));
    if (!button.dataset.item.startsWith("chunk:")) return openNode(await api(`/api/node?id=${encodeURIComponent(button.dataset.item)}`));
  }));
}

function renderCommits() {
  const query = document.getElementById("commitSearch").value.trim().toLowerCase();
  const items = state.commits.filter((item) => !query || item.commit_sha.startsWith(query) || item.subject.toLowerCase().includes(query));
  const list = document.getElementById("commitList");
  if (!items.length) return empty(list);
  list.innerHTML = items.map((item) => `<button class="commit-item" data-commit="${item.commit_sha}"><span class="commit-head"><span class="commit-sha">${item.commit_sha.slice(0, 12)}</span><span class="commit-meta">${new Date(item.committed_at).toLocaleString("zh-CN")}</span></span><div class="commit-title">${escapeHtml(item.subject)}</div></button>`).join("");
  list.querySelectorAll("[data-commit]").forEach((button) => button.addEventListener("click", () => openCommit(button.dataset.commit)));
}

async function openCommit(sha) {
  const item = await api(`/api/commit?sha=${encodeURIComponent(sha)}`);
  document.getElementById("detailContent").innerHTML = `
    <p class="eyebrow">GIT COMMIT</p><h2 class="detail-title">${escapeHtml(item.subject)}</h2>
    <div class="detail-grid">
      <div class="detail-fact"><span>Commit</span><strong>${escapeHtml(item.commit_sha)}</strong></div>
      <div class="detail-fact"><span>提交时间</span><strong>${escapeHtml(new Date(item.committed_at).toLocaleString("zh-CN"))}</strong></div>
      <div class="detail-fact"><span>关联分支</span><strong>${escapeHtml(item.branches.join(", ") || "历史提交")}</strong></div>
      <div class="detail-fact"><span>变更文件</span><strong>${item.files.length}</strong></div>
      <div class="detail-fact"><span>关联功能</span><strong>${item.features.length}</strong></div>
    </div>
    <section class="detail-section"><h3>在此版本完成的功能</h3>${tagList(item.features.map((feature) => `${feature.feature_id} · ${feature.title}`))}</section>
    <section class="detail-section"><h3>变更文件</h3><div class="file-list">${item.files.map((file) => `<div class="file-row"><span class="file-change">${escapeHtml(file.change_type)}</span><span>${escapeHtml(file.path)}</span></div>`).join("")}</div></section>`;
  document.getElementById("detailDialog").showModal();
}

function renderHistory() {
  const list = document.getElementById("historyList");
  if (!state.history.length) return empty(list);
  list.innerHTML = state.history.map((item) => {
    const parts = Object.entries(item.stats || {}).flatMap(([group, values]) => Object.entries(values).filter(([, count]) => count).map(([operation, count]) => `${group}.${operation} ${count}`));
    return `<div class="history-item"><div><strong>${escapeHtml(item.status)}</strong><div class="result-snippet">${new Date(item.started_at).toLocaleString("zh-CN")}</div></div><div><div class="commit-sha">${escapeHtml(item.head_commit.slice(0, 12))}</div><div class="history-stats">${escapeHtml(item.branch)}<br>${escapeHtml(parts.join(" · ") || "无内容变化")}</div></div><span class="status ${item.status === "success" ? "done" : "blocked"}">${item.status === "success" ? "成功" : "失败"}</span></div>`;
  }).join("");
}

function bindEvents() {
  document.querySelectorAll(".tab").forEach((tab) => tab.addEventListener("click", () => showView(tab.dataset.view)));
  document.getElementById("statusFilter").addEventListener("change", renderFeatures);
  document.getElementById("areaFilter").addEventListener("change", renderFeatures);
  document.getElementById("commitSearch").addEventListener("input", renderCommits);
  document.getElementById("searchForm").addEventListener("submit", (event) => { event.preventDefault(); runSearch(document.getElementById("searchInput").value); });
  document.querySelectorAll("[data-query]").forEach((button) => button.addEventListener("click", () => { document.getElementById("searchInput").value = button.dataset.query; runSearch(button.dataset.query); }));
  document.getElementById("dialogClose").addEventListener("click", () => document.getElementById("detailDialog").close());
  document.getElementById("detailDialog").addEventListener("click", (event) => { if (event.target === event.currentTarget) event.currentTarget.close(); });
}

async function bootstrap() {
  bindEvents();
  try {
    const [status, features, commits, history] = await Promise.all([
      api("/api/status"), api("/api/features"), api("/api/commits?limit=120"), api("/api/history?limit=30"),
    ]);
    state.status = status;
    state.features = features.items;
    state.commits = commits.items;
    state.history = history.items;
    const areaFilter = document.getElementById("areaFilter");
    status.areas.forEach((area) => areaFilter.insertAdjacentHTML("beforeend", `<option value="${escapeHtml(area)}">${escapeHtml(area)}</option>`));
    renderMetrics(); renderFeatures(); renderCommits(); renderHistory();
  } catch (error) {
    document.querySelector("main").insertAdjacentHTML("afterbegin", `<div class="error-banner">知识库加载失败：${escapeHtml(error.message)}</div>`);
  }
}

bootstrap();
