import { renderCampaign, renderProcess } from "./details.js";

const view = document.querySelector("#main-view");
const shell = document.querySelector("#app-shell");
const menu = document.querySelector("#mobile-menu");
const breadcrumbs = document.querySelector("#breadcrumbs");
const workspaceLink = link("", "#/");
workspaceLink.setAttribute("aria-label", "Espace de travail");
workspaceLink.append(document.querySelector(".brand-mark").cloneNode(), node("span", "", "Espace de travail"));
const newDialog = document.querySelector("#new-dialog");
const importDialog = document.querySelector("#import-dialog");
const newForm = document.querySelector("#new-form");
const importForm = document.querySelector("#import-form");
const sourceRows = document.querySelector("#source-rows");
const importTarget = document.querySelector("#import-target");
const toast = document.querySelector("#toast");
const integer = new Intl.NumberFormat("fr-FR");
const dateFormat = new Intl.DateTimeFormat("fr-FR", { dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Paris" });

const views = {
  overview: "Vue d’ensemble",
  campaigns: "Campagnes",
  processus: "Processus",
  repositories: "Dépôts",
  evidence: "Preuves",
  decisions: "Décisions",
};

const phases = {
  prepare: "Préparation",
  review: "Revue",
  evidence: "Preuves",
  replay: "Rejeu",
  decision: "Décision",
  audit: "Audit",
};

const statuses = {
  queued: ["Prête pour Codex", "neutral"],
  running: ["En cours", "info"],
  failed: ["Exécution échouée", "bad"],
  prepared: ["Rejeux en attente", "neutral"],
  measured: ["Mesurée", "good"],
  shadow: ["En observation", "warn"],
  rejected: ["Bloquée", "bad"],
  promoted: ["Promue", "good"],
  rolled_back: ["Retour effectué", "warn"],
};

const observedStatuses = new Set(["shadow", "rejected", "promoted", "rolled_back"]);
const attentionStatuses = new Set(["queued", "failed", "prepared", "shadow", "rejected", "rolled_back"]);
const tabs = new Set(["parcours", "resultats", "preuves", "decision"]);
const filters = { search: "", status: "" };
let workspace = { campaigns: [], repositories: [] };
let requestVersion = 0;
let renderedSignature = "";
let toastTimer;

function node(tag, className = "", text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function link(text, href, className = "") {
  const element = node("a", className, text);
  element.href = href;
  return element;
}

function button(text, action, className = "button button-secondary") {
  const element = node("button", className, text);
  element.type = "button";
  element.addEventListener("click", action);
  return element;
}

function routeFromHash() {
  const [path, query] = (location.hash.slice(1) || "/").split("?");
  const parts = path.split("/").filter(Boolean);
  const params = new URLSearchParams(query);
  if (!parts.length) return { view: "overview", params };
  if (parts[0] === "campaign" && parts[1]) {
    try {
      return { view: "campaign", id: decodeURIComponent(parts[1]), tab: tabs.has(parts[2]) ? parts[2] : "parcours", params };
    } catch {
      return { view: "missing", params };
    }
  }
  if (parts.length === 1 && Object.hasOwn(views, parts[0])) return { view: parts[0], params };
  return { view: "missing", params };
}

function campaignPath(id, tab) {
  return `#/campaign/${encodeURIComponent(id)}${tab ? "/" + tab : ""}`;
}

function processPath(id) {
  return id ? `#/processus?campaign=${encodeURIComponent(id)}` : "#/processus";
}

function navigate(hash) {
  const target = hash.startsWith("#") ? hash : "#" + hash;
  if (location.hash === target) refresh({ force: true });
  else location.hash = target;
}

function closeMenu() {
  shell.classList.remove("sidebar-open");
  menu.setAttribute("aria-expanded", "false");
  menu.setAttribute("aria-label", "Ouvrir la navigation");
}

function navigation(route, campaign) {
  const active = route.view === "campaign" ? "campaigns" : route.view;
  for (const entry of document.querySelectorAll(".nav-link")) {
    if (entry.dataset.view === active) entry.setAttribute("aria-current", "page");
    else entry.removeAttribute("aria-current");
  }
  const label = route.view === "campaign" ? campaign?.title || "Campagne" : views[route.view] || "Page introuvable";
  const crumb = node("span", "breadcrumb-current", label);
  crumb.setAttribute("aria-current", "page");
  const division = node("span", "breadcrumb-separator", "/");
  division.setAttribute("aria-hidden", "true");
  breadcrumbs.replaceChildren(workspaceLink, division, crumb);
  document.title = `${label} · Workbench`;
}

async function api(path, body, { allowMissing = false } = {}) {
  const request = window.workbenchFetch ?? fetch.bind(window);
  const endpoint = window.workbenchFetch ? path : `.${path}`;
  const response = await request(endpoint, body === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (allowMissing && response.status === 404) return null;
  const payload = await response.json().catch(() => null);
  if (!response.ok || !payload) throw new Error(payload?.error || payload?.message || "Service indisponible. Réessayez.");
  return payload;
}

function notice(text) {
  clearTimeout(toastTimer);
  toast.textContent = text;
  toast.hidden = false;
  toastTimer = setTimeout(() => { toast.hidden = true; }, 4500);
}

function intro(title, text, action) {
  const header = node("header", "page-intro");
  const body = node("div");
  body.append(node("h1", "", title), node("p", "muted", text));
  header.append(body);
  if (action) {
    const actions = node("div", "page-actions");
    actions.append(action);
    header.append(actions);
  }
  return header;
}

function statusPill(status) {
  const [text, tone] = statuses[status] ?? ["État indisponible", "neutral"];
  const pill = node("span", "status-pill", text);
  pill.dataset.status = status;
  pill.dataset.tone = tone;
  return pill;
}

function panel(title, action) {
  const section = node("section", "panel");
  const header = node("header", "panel-head");
  header.append(node("h2", "", title));
  if (action) header.append(action);
  const body = node("div", "panel-body");
  section.append(header, body);
  return { section, body };
}

function empty(title, detail, action) {
  const block = node("div", "blank-state");
  block.append(node("h3", "", title), node("p", "muted", detail));
  if (action) block.append(action);
  return block;
}

function visibleDate(value) {
  const date = new Date(value);
  if (!value || Number.isNaN(date.getTime())) return node("span", "muted", "—");
  const time = node("time", "", dateFormat.format(date));
  time.dateTime = date.toISOString();
  return time;
}

function scored(summary) {
  return Number.isFinite(summary?.before?.false_alerts) && Number.isFinite(summary?.after?.false_alerts);
}

function stats(campaigns) {
  const withResults = campaigns.filter((campaign) => campaign.summary);
  const measured = withResults.filter((campaign) => scored(campaign.summary));
  const count = (phase, key) => measured.reduce((total, campaign) => total + (campaign.summary[phase][key] || 0), 0);
  const totalPulls = withResults.reduce((total, campaign) => total + (campaign.summary.pull_requests || 0), 0);
  return {
    count,
    withResults: withResults.length,
    measured: measured.length,
    totalPulls,
    attention: campaigns.filter((campaign) => attentionStatuses.has(campaign.status)).length,
  };
}

function metric(label, value, note, icon) {
  const card = node("article", "metric-card");
  const head = node("div", "metric-head");
  const mark = node("span", "metric-icon", icon);
  mark.setAttribute("aria-hidden", "true");
  head.append(node("span", "metric-label", label), mark);
  card.append(head, node("strong", "metric-value", value), node("span", "metric-note", note));
  return card;
}

function table(campaigns, { tab, phaseLabel = "Étape" } = {}) {
  const wrap = node("div", "table-wrap");
  const grid = node("table", "data-table");
  grid.setAttribute("aria-label", "Campagnes Shadow Review");
  const row = node("tr");
  for (const heading of ["Campagne", phaseLabel, "Statut", "Fausses alertes", "Mise à jour", ""]) {
    const cell = node("th", "", heading);
    cell.scope = "col";
    if (!heading) cell.setAttribute("aria-label", "Ouvrir");
    row.append(cell);
  }
  const head = node("thead");
  head.append(row);
  const body = node("tbody");
  for (const campaign of campaigns) {
    const entry = node("tr");
    const title = node("td");
    const path = campaignPath(campaign.id, tab);
    const repos = campaign.repositories || [];
    title.append(link(campaign.title, path, "campaign-title"), node("span", "table-meta",
      repos.length > 1 ? `${integer.format(repos.length)} dépôts · ${repos[0]}` : repos[0] || "Dépôt à renseigner"));
    const phase = node("td", "", phases[campaign.phase] || "Préparation");
    const status = node("td");
    status.append(statusPill(campaign.status));
    const alerts = node("td", "table-count");
    const pair = campaign.summary;
    if (scored(pair)) {
      alerts.append(node("span", "table-count-before", integer.format(pair.before.false_alerts || 0)),
        node("span", "table-count-arrow", " → "), node("strong", "", integer.format(pair.after.false_alerts || 0)));
    } else alerts.textContent = "—";
    const updated = node("td", "table-date");
    updated.append(visibleDate(campaign.updated_at));
    const control = node("td", "table-action");
    const open = link("›", path, "button button-quiet");
    open.setAttribute("aria-label", `Ouvrir la campagne ${campaign.title}`);
    control.append(open);
    entry.append(title, phase, status, alerts, updated, control);
    body.append(entry);
  }
  grid.append(head, body);
  wrap.append(grid);
  return wrap;
}

function latest(campaigns) {
  return [...campaigns].sort((a, b) => (Date.parse(b.updated_at) || 0) - (Date.parse(a.updated_at) || 0));
}

function containsRepository(campaign, repo) {
  const key = repo.toLowerCase();
  return campaign.repositories?.some((name) => name.toLowerCase() === key);
}

function quality(summary) {
  const box = panel("Qualité des revues", link("Explorer les preuves →", "#/evidence", "panel-link"));
  if (!summary.measured) {
    box.body.append(empty("Aucune mesure disponible", "Les écarts apparaissent dès qu’un rapport contient des verdicts évalués sur des cas de référence."));
    return box.section;
  }
  const bars = node("div", "quality-chart");
  const legend = node("div", "chart-legend");
  const before = node("span", "series-before", "Avant ou sans preuves");
  const after = node("span", "series-after", "Après ou avec preuves");
  legend.append(before, after);
  const rows = [["false_alerts", "Fausses alertes"], ["missed", "Défauts connus manqués"], ["indeterminate", "Verdicts indéterminés"]];
  const max = Math.max(1, ...rows.flatMap(([key]) => [summary.count("before", key), summary.count("after", key)]));
  for (const [key, title] of rows) {
    const entry = node("div", "chart-row");
    entry.append(node("strong", "chart-label", title));
    for (const [name, label] of [["before", "Avant"], ["after", "Après"]]) {
      const value = summary.count(name, key);
      const line = node("div", `chart-series series-${name}`);
      const bar = node("progress", "chart-bar");
      bar.max = max;
      bar.value = value;
      bar.setAttribute("aria-label", `${title}, ${label.toLowerCase()}`);
      line.append(bar, node("span", "chart-number", integer.format(value)));
      entry.append(line);
    }
    bars.append(entry);
  }
  box.body.append(legend, bars);
  return box.section;
}

function activity(campaigns) {
  const box = panel("Activité récente");
  if (!campaigns.length) {
    box.body.append(empty("Suivi disponible après création", "Les dernières mises à jour des campagnes apparaîtront ici."));
    return box.section;
  }
  const list = node("ul", "activity-list");
  for (const campaign of campaigns.slice(0, 5)) {
    const item = node("li", "activity-item");
    const symbol = node("span", "activity-icon", observedStatuses.has(campaign.status) ? "◇" : "·");
    symbol.setAttribute("aria-hidden", "true");
    const details = node("div", "activity-copy");
    details.append(link(campaign.title, campaignPath(campaign.id), "campaign-title"),
      node("span", "activity-status", statuses[campaign.status]?.[0] || phases[campaign.phase] || "Mise à jour"),
      visibleDate(campaign.updated_at));
    item.append(symbol, details);
    list.append(item);
  }
  box.body.append(list);
  return box.section;
}

function renderOverview() {
  const campaigns = latest(workspace.campaigns);
  const summary = stats(campaigns);
  const header = intro("Vue d’ensemble", "Suivez vos campagnes Shadow Review, leurs preuves et leurs décisions.");
  const metrics = node("section", "metric-grid");
  metrics.setAttribute("aria-label", "Indicateurs de l’espace de travail");
  metrics.append(
    metric("Campagnes", integer.format(campaigns.length), `${integer.format(summary.withResults)} avec résultats`, "▤"),
    metric("PR évaluées", integer.format(summary.totalPulls), `Par campagne · ${integer.format(workspace.repositories.length)} dépôts`, "◇"),
    metric("Fausses alertes", summary.measured ? `${integer.format(summary.count("before", "false_alerts"))} → ${integer.format(summary.count("after", "false_alerts"))}` : "—",
      "Passages évalués sur des cas de référence", "↓"),
    metric("À suivre", integer.format(summary.attention), "Campagnes en attente ou à examiner", "•"),
  );
  const grid = node("div", "overview-grid");
  const main = node("div", "overview-main");
  const side = node("div", "overview-aside");
  const recent = panel("Campagnes récentes", link("Toutes les campagnes →", "#/campaigns", "panel-link"));
  if (campaigns.length) recent.body.append(table(campaigns.slice(0, 5)));
  else recent.body.append(empty("Votre première campagne", "Préparez des PR à analyser ou importez les résultats d’un passage.",
    button("Nouvelle campagne", openNew, "button button-primary")));
  main.append(quality(summary), recent.section);
  side.append(activity(campaigns));
  if (summary.attention) {
    const todo = panel("À suivre", link("Voir la file →", "#/campaigns?focus=attention", "panel-link"));
    const description = summary.attention === 1 ? "Une campagne attend un passage ou un examen." : `${summary.attention} campagnes attendent un passage ou un examen.`;
    todo.body.append(node("p", "muted", description));
    side.append(todo.section);
  }
  grid.append(main, side);
  view.replaceChildren(header, metrics, grid);
}

function renderCampaignList(route) {
  const campaigns = latest(workspace.campaigns);
  const repo = route.params.get("repo") || "";
  const filterAttention = route.params.get("focus") === "attention";
  const headline = filterAttention ? "Campagnes à suivre" : "Campagnes";
  const header = intro(headline, repo ? `Revues associées à ${repo}.` : "Préparez, suivez et comparez vos campagnes de revue.",
    repo || filterAttention ? link("Toutes les campagnes", "#/campaigns", "button button-secondary") : undefined);
  const list = panel("Campagnes de revue");
  const form = node("div", "filter-row");
  const search = node("input", "input");
  search.type = "search";
  search.placeholder = "Nom de campagne ou dépôt";
  search.value = filters.search;
  const searchLabel = node("label", "field", "Rechercher");
  searchLabel.append(search);
  const select = node("select", "input");
  select.append(new Option("Tous les statuts", ""));
  for (const [key, [title]] of Object.entries(statuses)) select.append(new Option(title, key));
  select.value = filters.status;
  const selectLabel = node("label", "field", "Statut");
  selectLabel.append(select);
  const counter = node("p", "filter-count muted");
  counter.setAttribute("aria-live", "polite");
  const results = node("div", "campaign-results");
  form.append(searchLabel, selectLabel, counter);
  const update = () => {
    const needle = filters.search.trim().toLocaleLowerCase("fr");
    const matches = campaigns.filter((campaign) =>
      (!repo || containsRepository(campaign, repo))
      && (!filterAttention || attentionStatuses.has(campaign.status))
      && (!filters.status || campaign.status === filters.status)
      && (!needle || [campaign.title, ...(campaign.repositories || [])].some((value) => value.toLocaleLowerCase("fr").includes(needle))));
    counter.textContent = `${integer.format(matches.length)} campagne${matches.length === 1 ? "" : "s"}`;
    if (matches.length) results.replaceChildren(table(matches));
    else results.replaceChildren(empty(campaigns.length ? "Aucune campagne correspondante" : "Aucune campagne",
      campaigns.length ? "Modifiez les filtres pour afficher plus de résultats." : "Créez une campagne ou importez un rapport."));
  };
  search.addEventListener("input", () => { filters.search = search.value; update(); });
  select.addEventListener("change", () => { filters.status = select.value; update(); });
  list.body.append(form, results);
  view.replaceChildren(header, list.section);
  update();
}

function renderRepositories() {
  const header = intro("Dépôts", "Retrouvez les campagnes liées à chaque dépôt GitHub.");
  const repos = [...workspace.repositories].sort((a, b) => a.localeCompare(b, "fr"));
  if (!repos.length) {
    view.replaceChildren(header, empty("Aucun dépôt suivi", "Les dépôts apparaîtront dès la préparation d’une campagne ou l’import d’un rapport."));
    return;
  }
  const folders = node("div", "repository-grid");
  for (const repo of repos) {
    const card = node("article", "panel folder-card");
    const icon = node("span", "repository-icon", "◇");
    icon.setAttribute("aria-hidden", "true");
    const related = workspace.campaigns.filter((campaign) => containsRepository(campaign, repo));
    const count = integer.format(related.length);
    card.append(icon, node("h2", "", repo), node("p", "muted", `${count} campagne${related.length === 1 ? "" : "s"}`),
      link("Voir les campagnes →", `#/campaigns?repo=${encodeURIComponent(repo)}`, "panel-link"));
    folders.append(card);
  }
  view.replaceChildren(header, folders);
}

function renderEvidence() {
  const header = intro("Preuves", "Consultez les sources récupérées, leur provenance et les verdicts qu’elles ont éclairés.");
  const found = latest(workspace.campaigns.filter((campaign) => campaign.summary));
  const list = panel("Rapports et preuves");
  list.body.append(found.length ? table(found, { tab: "preuves" }) :
    empty("Aucune preuve disponible", "Importez un rapport de revue pour consulter ses preuves par PR et passage.",
      button("Importer un rapport", () => openImport())));
  view.replaceChildren(header, list.section);
}

function renderDecisions() {
  const header = intro("Décisions", "Examinez les promotions, les blocages et les retours à la version stable.");
  const results = latest(workspace.campaigns.filter((campaign) => campaign.kind === "autocorrect" || observedStatuses.has(campaign.status)));
  const list = panel("Historique des décisions");
  list.body.append(results.length ? table(results, { tab: "decision", phaseLabel: "Dernière étape" }) :
    empty("Aucune décision d’autocorrection", "Importez un rapport d’autocorrection pour voir les règles et les verdicts de promotion."));
  view.replaceChildren(header, list.section);
}

function defaultProcessCampaign(campaigns) {
  const recent = latest(campaigns);
  for (const status of ["running", "queued", "failed"]) {
    const campaign = recent.find((item) => item.status === status);
    if (campaign) return campaign;
  }
  return recent[0];
}

function renderProcessView(route, campaign) {
  const campaigns = latest(workspace.campaigns);
  const toolbar = node("div", "process-toolbar");
  if (campaigns.length) {
    const label = node("label", "field process-picker", "Campagne");
    const select = node("select", "input");
    if (!campaign) select.append(new Option("Choisir une campagne", ""));
    select.append(...campaigns.map((item) => new Option(item.title, item.id)));
    select.value = campaign?.id ?? "";
    select.addEventListener("change", () => navigate(processPath(select.value)));
    label.append(select);
    toolbar.append(label);
  }
  if (campaign) toolbar.append(link("Ouvrir la campagne", campaignPath(campaign.id), "button button-secondary"));
  const header = intro("Processus", "Suivez chaque étape, de la file Codex à l’audit.", toolbar.childElementCount ? toolbar : undefined);
  const options = { openTab: (tab) => navigate(campaignPath(campaign.id, tab)) };
  view.replaceChildren(header);
  if (route.params.get("campaign") && !campaign) {
    const message = campaigns.length ? "Choisissez une campagne dans la liste." : "Créez une campagne ou importez un rapport.";
    view.append(empty("Campagne introuvable", message));
  }
  view.append(renderProcess(campaign, campaign ? options : {}));
}

const renders = {
  overview: renderOverview,
  campaigns: renderCampaignList,
  repositories: renderRepositories,
  evidence: renderEvidence,
  decisions: renderDecisions,
};

async function refresh({ force = false, focus = false } = {}) {
  const version = ++requestVersion;
  const route = routeFromHash();
  const process = route.view === "processus";
  const requested = process ? route.params.get("campaign") : route.id;
  const detail = requested ? api(`/api/campaigns/${encodeURIComponent(requested)}`, undefined, { allowMissing: process }) : null;
  try {
    const [data, selected] = await Promise.all([api("/api/workspace"), detail]);
    if (version !== requestVersion) return;
    let campaign = selected;
    if (process && !requested) {
      const recent = defaultProcessCampaign(data.campaigns);
      if (recent) campaign = await api(`/api/campaigns/${encodeURIComponent(recent.id)}`);
    }
    if (version !== requestVersion) return;
    workspace = data;
    const signature = JSON.stringify([location.hash, route.view === "campaign" ? campaign : workspace, process ? campaign : null]);
    if (!force && signature === renderedSignature) return;
    const active = document.activeElement;
    const activeStep = process ? active?.dataset.processStep : null;
    const activeFollow = process && active?.matches("button[data-process-follow]");
    if (!force && !focus && !activeStep && !activeFollow && active !== view && view.contains(active)) return;
    renderedSignature = signature;
    navigation(route, campaign);
    if (process) renderProcessView(route, campaign);
    else if (campaign) {
      renderCampaign(view, campaign, {
        tab: route.tab,
        openTab: (tab) => navigate(campaignPath(campaign.id, tab)),
        openImport,
        navigate,
        refresh: () => refresh({ force: true }),
        processPath: processPath(campaign.id),
      });
    } else if (Object.hasOwn(renders, route.view)) renders[route.view](route);
    else view.replaceChildren(empty("Page introuvable", "Retournez à l’espace de travail pour choisir une campagne.", link("Vue d’ensemble", "#/", "button button-secondary")));
    if (focus) view.focus();
    else if (activeStep) [...view.querySelectorAll("button[data-process-step]")]
      .find((button) => button.dataset.processStep === activeStep)?.focus({ preventScroll: true });
    else if (activeFollow) view.querySelector("button[data-process-follow]")?.focus({ preventScroll: true });
  } catch (error) {
    if (version !== requestVersion || (!force && !focus && renderedSignature)) return;
    renderedSignature = "";
    navigation(route);
    view.replaceChildren(empty("Chargement impossible", error.message, button("Réessayer", () => refresh({ force: true }))));
  }
}

function showError(id, message) {
  const target = document.querySelector("#" + id);
  target.textContent = message;
  target.hidden = !message;
}

function addSource(focus = false) {
  sourceRows.append(document.querySelector("#source-template").content.cloneNode(true));
  for (const remove of sourceRows.querySelectorAll(".remove-source")) remove.disabled = sourceRows.children.length === 1;
  if (focus) sourceRows.lastElementChild.querySelector("input").focus();
}

function openNew() {
  newForm.reset();
  sourceRows.replaceChildren();
  addSource();
  showError("new-error", "");
  newDialog.showModal();
  document.querySelector("#campaign-title").focus();
}

function openImport(campaignId) {
  importForm.reset();
  showError("import-error", "");
  importTarget.replaceChildren(new Option("Créer une campagne depuis le rapport", ""), ...latest(workspace.campaigns).map((campaign) =>
    new Option(campaign.title, campaign.id)));
  importTarget.value = campaignId || "";
  if (importTarget.selectedIndex < 0) importTarget.selectedIndex = 0;
  importDialog.showModal();
  document.querySelector("#import-file").focus();
}

function repositoryRows() {
  return [...sourceRows.children].map((row, index) => {
    const repository = row.querySelector("[name=repository]").value.trim();
    const pull_request = Number(row.querySelector("[name=pull_request]").value);
    const sha = row.querySelector("[name=sha]").value.trim().toLowerCase();
    if (!/^[a-z0-9][a-z0-9-]{0,38}\/[a-z0-9_.-]{1,100}$/i.test(repository)) throw new Error(`PR ${index + 1} · indiquez un dépôt au format propriétaire/dépôt.`);
    if (!Number.isSafeInteger(pull_request) || pull_request < 1 || pull_request > 2_147_483_647 || !/^[0-9a-f]{40}$/.test(sha)) {
      throw new Error(`PR ${index + 1} · indiquez un numéro de PR et un SHA complet de 40 caractères.`);
    }
    return { repository, pull_request, sha };
  });
}

async function submit(form, errorId, action) {
  const send = form.querySelector("button[type=submit]");
  if (send.disabled) return;
  showError(errorId, "");
  send.disabled = true;
  try {
    await action();
  } catch (error) {
    showError(errorId, error.message);
  } finally {
    send.disabled = false;
  }
}

newForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(newForm, "new-error", async () => {
    const data = new FormData(newForm);
    const title = data.get("title").trim();
    if (!title) throw new Error("Indiquez un nom de campagne.");
    const campaign = await api("/api/campaigns", {
      title,
      objective: data.get("objective").trim(),
      mode: data.get("mode"),
      repeats: Number(data.get("repeats")),
      repositories: repositoryRows(),
    });
    newDialog.close();
    navigate(campaignPath(campaign.id));
    notice(window.workbenchPortable ? "Campagne prête à lancer dans Codex." : "Campagne ajoutée à la file Codex.");
  });
});

importForm.addEventListener("submit", (event) => {
  event.preventDefault();
  submit(importForm, "import-error", async () => {
    const file = document.querySelector("#import-file").files[0];
    if (!file) throw new Error("Sélectionnez un rapport JSON.");
    let report;
    try {
      report = JSON.parse(await file.text());
    } catch {
      throw new Error("Le fichier ne contient pas un rapport JSON lisible.");
    }
    const body = { report };
    if (importTarget.value) body.campaign_id = importTarget.value;
    const campaign = await api("/api/import", body);
    importDialog.close();
    navigate(campaignPath(campaign.id, "resultats"));
    notice("Rapport importé.");
  });
});

sourceRows.addEventListener("click", (event) => {
  const remove = event.target.closest(".remove-source");
  if (!remove || sourceRows.children.length < 2) return;
  const row = remove.closest(".source-row");
  const adjacent = row.nextElementSibling || row.previousElementSibling;
  row.remove();
  for (const control of sourceRows.querySelectorAll(".remove-source")) control.disabled = sourceRows.children.length === 1;
  adjacent.querySelector("input").focus();
});

document.querySelector("#add-source").addEventListener("click", () => addSource(true));
document.querySelector("#open-new").addEventListener("click", openNew);
document.querySelector("#open-import").addEventListener("click", () => {
  const route = routeFromHash();
  const processCampaign = route.view === "processus"
    ? route.params.get("campaign") || defaultProcessCampaign(workspace.campaigns)?.id : undefined;
  openImport(route.id || processCampaign);
});
for (const control of document.querySelectorAll("[data-close]")) {
  control.addEventListener("click", () => document.getElementById(control.dataset.close).close());
}

menu.addEventListener("click", () => {
  if (shell.classList.contains("sidebar-open")) closeMenu();
  else {
    shell.classList.add("sidebar-open");
    menu.setAttribute("aria-expanded", "true");
    menu.setAttribute("aria-label", "Fermer la navigation");
    const first = document.querySelector(".nav-link[aria-current=page]") || document.querySelector(".nav-link");
    first?.focus();
  }
});
document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  view.focus();
  view.scrollIntoView();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && shell.classList.contains("sidebar-open")) {
    closeMenu();
    menu.focus();
  }
});
window.addEventListener("hashchange", () => {
  closeMenu();
  refresh({ force: true, focus: true });
});
window.setInterval(() => {
  if (!document.hidden && !newDialog.open && !importDialog.open) refresh();
}, 5000);
if (window.workbenchPortable) {
  const badge = document.querySelector(".workspace-indicator");
  const dot = badge.querySelector(".workspace-dot");
  badge.replaceChildren(dot, "Copie locale");
  document.querySelector("#new-execution-note").textContent = "Préparez la campagne ici, puis lancez-la dans une session Codex.";
}
navigation(routeFromHash());
refresh({ force: true });
