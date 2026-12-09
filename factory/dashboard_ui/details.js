const formatNumber = new Intl.NumberFormat("fr-FR");
const formatDate = new Intl.DateTimeFormat("fr-FR", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Paris",
});

const stages = [
  ["prepare", "Préparation", "Figer les révisions et le nombre de replays."],
  ["review", "Revue initiale", "Recueillir les verdicts indépendants des agents."],
  ["evidence", "Preuves", "Résoudre les vérifications ouvertes."],
  ["replay", "Rejeu", "Comparer les résultats sur les mêmes révisions."],
  ["decision", "Décision", "Appliquer les garde-fous du workflow."],
  ["audit", "Audit", "Suivre les contrôles ultérieurs."],
];

const tabs = [
  ["parcours", "Parcours"],
  ["resultats", "Résultats"],
  ["preuves", "Preuves"],
  ["decision", "Décision"],
];

const statuses = {
  queued: ["En attente de Codex", "neutral"],
  running: ["En cours", "accent"],
  failed: ["Exécution échouée", "bad"],
  prepared: ["Prête à rejouer", "neutral"],
  measured: ["Mesurée", "good"],
  shadow: ["En observation", "warn"],
  promoted: ["Promue automatiquement", "good"],
  rejected: ["Promotion bloquée", "bad"],
  rolled_back: ["Version stable réactivée", "warn"],
};

const eventLabels = {
  created: "Campagne préparée",
  queued: "Campagne préparée",
  prepared: "Références enregistrées",
  running: "Exécution en cours",
  progress: "Progression de la campagne",
  runner_started: "Campagne prise en charge par le worker Codex",
  runner_prepared: "Révisions GitHub vérifiées",
  runner_pass: "Passage Codex lancé",
  runner_failed: "Échec de l’exécution automatique",
  runner_result: "Revue automatique terminée",
  agent_started: "Relecture lancée",
  runner_pass_completed: "Relecture terminée",
  imported: "Rapport importé",
  proof_retrieved: "Preuves récupérées",
  compared: "Résultats comparés",
  replayed: "Rejeux terminés",
  promoted: "Candidat promu",
  shadow: "Candidat maintenu en observation",
  rejected: "Candidat bloqué",
  audit: "Audit enregistré",
  rolled_back: "Retour à la version stable",
};

const verdicts = {
  clear: ["Conforme", "good"],
  bug: ["Défaut", "bad"],
  unknown: ["Indéterminé", "warn"],
};

const agentVerdicts = {
  clear: ["Aucun défaut signalé", "neutral"],
  defect: ["Défaut signalé", "warn"],
  unknown: verdicts.unknown,
};

const metrics = [
  ["false_alerts", "Fausses alertes"],
  ["detected", "Défauts détectés"],
  ["missed", "Défauts manqués"],
  ["indeterminate", "Verdicts indéterminés"],
];

const ruleLabels = {
  incident_reproduced: "Fausse alerte initiale reproduite",
  positive_control: "Témoin positif présent",
  real_holdout: "Contrôle sur des PR inédites",
  no_false_alert: "Zéro fausse alerte confirmée",
  no_known_miss: "Zéro défaut connu manqué",
  conclusive: "Verdicts concluants",
  stable_unchanged: "Version active stable pendant la campagne",
};

const selectionByCampaign = new Map();
const phaseIndex = new Map(stages.map(([id], index) => [id, index]));

function node(tag, className = "", text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function button(text, onClick, className = "detail-button") {
  const item = node("button", className, text);
  item.type = "button";
  item.addEventListener("click", onClick);
  return item;
}

function link(text, href, className = "detail-link") {
  const item = node("a", className, text);
  item.href = href;
  return item;
}

function badge([text, tone]) {
  const item = node("span", "detail-badge", text);
  item.dataset.tone = tone;
  return item;
}

function statusLabel(status, report) {
  if (report?.evaluation === "unscored" && (status ?? report.status) === "measured") return ["Revue terminée", "good"];
  return statuses[status] ?? statuses[report?.status] ?? ["État enregistré", "neutral"];
}

function dateLabel(value) {
  if (!value) return "";
  const date = new Date(value);
  return Number.isNaN(date.valueOf()) ? "" : formatDate.format(date);
}

function valueLabel(value) {
  return Number.isFinite(value) ? formatNumber.format(value) : "—";
}

function safeSource(value) {
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password ? url : null;
  } catch {
    return null;
  }
}

function sourceLink(value, label) {
  const url = safeSource(value);
  if (!url) return node("span", "detail-muted", label ?? value ?? "");
  const item = link(label ?? url.hostname, url.href);
  item.target = "_blank";
  item.rel = "noopener noreferrer";
  item.title = url.href;
  return item;
}

function panel(title, description) {
  const item = node("section", "detail-panel detail-stack");
  const header = node("div", "detail-panel-header");
  header.append(node("h2", "", title));
  if (description) header.append(node("p", "detail-muted", description));
  item.append(header);
  return item;
}

function empty(text) {
  return node("p", "detail-empty", text);
}

function table(label, columns) {
  const wrap = node("div", "detail-table-wrap");
  const grid = node("table", "detail-table");
  grid.setAttribute("aria-label", label);
  const head = grid.createTHead().insertRow();
  for (const column of columns) {
    const cell = node("th", "", column);
    cell.scope = "col";
    head.append(cell);
  }
  const body = grid.createTBody();
  wrap.append(grid);
  return { wrap, body };
}

function addRow(body, cells) {
  const row = body.insertRow();
  for (const value of cells) {
    const cell = row.insertCell();
    if (typeof value === "string" || typeof value === "number") cell.textContent = value;
    else if (value) cell.append(value);
  }
  return row;
}

function apiPath(campaign, name) {
  const prefix = globalThis.workbenchPortable ? "/" : "./";
  return `${prefix}api/campaigns/${encodeURIComponent(campaign.id)}/${name}`;
}

function caseLabel(item) {
  if (item.repository && item.pull_request) return `${item.repository} #${item.pull_request}`;
  return item.id ?? "Cas local";
}

function caseRows(campaign) {
  return Array.isArray(campaign.report?.cases) ? campaign.report.cases : [];
}

function eventPanel(campaign, title = "Journal de la campagne") {
  const block = panel(title);
  const events = Array.isArray(campaign.events) ? campaign.events : [];
  if (!events.length) {
    block.append(empty("Les événements des agents et du moteur de décision s’afficheront ici."));
    return block;
  }
  const timeline = node("ol", "timeline");
  for (const event of [...events].reverse()) {
    const item = node("li", "timeline-item");
    const heading = node("div", "timeline-heading");
    const title = eventLabels[event.type] ?? stages[phaseIndex.get(event.phase)]?.[1] ?? event.type ?? "Événement";
    heading.append(node("strong", "", title));
    const formatted = dateLabel(event.time ?? event.created_at);
    if (formatted) {
      const time = node("time", "detail-muted", formatted);
      time.dateTime = event.time ?? event.created_at;
      heading.append(time);
    }
    item.append(heading);
    if (event.detail) item.append(node("p", "", event.detail));
    if (event.evidence?.detail) item.append(node("p", "detail-muted", event.evidence.detail));
    if (event.evidence?.source) item.append(sourceLink(event.evidence.source, "Voir la source"));
    timeline.append(item);
  }
  block.append(timeline);
  return block;
}

function journeyPanel(campaign) {
  const block = panel("Étapes du workflow");
  const list = node("ol", "journey-list");
  const mode = campaign.kind ?? campaign.request?.mode;
  const phase = phaseIndex.get(campaign.phase) ?? 0;
  const finished = ["measured", "shadow", "promoted", "rejected", "rolled_back"].includes(campaign.status);
  for (const [index, [id, title, description]] of stages.entries()) {
    if (mode === "code_mode_evidence" && index > phaseIndex.get("replay") && index > phase) continue;
    const stage = node("li", "journey-step");
    const reached = index < phase || (index === phase && finished);
    stage.dataset.state = reached ? "done" : index === phase ? "current" : "pending";
    if (stage.dataset.state === "current") stage.setAttribute("aria-current", "step");
    const icon = node("span", "journey-marker", reached ? "✓" : String(index + 1));
    icon.setAttribute("aria-hidden", "true");
    const info = node("div", "journey-info");
    const outcome = mode === "code_mode_evidence" && id === "decision" ? "Consulter les verdicts vérifiés." : description;
    info.append(node("strong", "", title), node("p", "detail-muted", outcome));
    const label = reached ? ["Terminée", "good"] : index === phase ? statuses[campaign.status] ?? statuses.running : ["À venir", "neutral"];
    stage.append(icon, info, badge(label));
    list.append(stage);
  }
  block.append(list);
  return block;
}

function pinnedRevisions(campaign) {
  const request = campaign.request?.repositories;
  if (Array.isArray(request) && request.length) return request;
  const rows = new Map();
  for (const item of caseRows(campaign)) {
    if (!item.repository || !item.pull_request || !item.sha) continue;
    rows.set(`${item.repository}/${item.pull_request}/${item.sha}`, item);
  }
  return [...rows.values()];
}

function revisionPanel(campaign) {
  const revisions = pinnedRevisions(campaign);
  const block = panel("Révisions de la campagne");
  if (campaign.request?.objective) block.append(node("p", "", campaign.request.objective));
  if (!revisions.length) {
    block.append(empty("Les numéros de PR et leurs SHA apparaîtront après l’association d’un rapport."));
    return block;
  }
  const { wrap, body } = table("Révisions épinglées", ["Pull request", "Révision"]);
  for (const item of revisions) {
    const repoPath = item.repository?.split("/").map(encodeURIComponent).join("/");
    const label = caseLabel(item);
    const pr = repoPath && /^\d+$/.test(String(item.pull_request))
      ? sourceLink(`https://github.com/${repoPath}/pull/${item.pull_request}`, label)
      : label;
    const sha = node("code", "detail-code", item.sha ?? "—");
    addRow(body, [pr, sha]);
  }
  block.append(wrap);
  if (campaign.request?.repositories?.length) {
    block.append(link("Télécharger les révisions", apiPath(campaign, "request")));
  }
  return block;
}

function handoffText(campaign) {
  const header = [
    `Poursuis la campagne Shadow Review « ${campaign.title} » avec le skill-workshop et les sous-agents Codex.`,
    campaign.request?.objective ? `Objectif de la campagne — ${campaign.request.objective}` : "",
    campaign.repeats ? `Planifie ${campaign.repeats} rejeu(x) apparié(s) par cas.` : "",
  ];
  const offline = campaign.offline || globalThis.workbenchPortable || globalThis.location?.protocol === "file:";
  if (!offline && /^[a-zA-Z0-9_-]+$/.test(campaign.id)) {
    header.push(
      "Pour un dossier de données personnalisé, passe aux commandes le même --workspace que celui du serveur.",
      `Charge le manifeste avec python3 -m factory dashboard-request --campaign ${campaign.id}.`,
      `Journalise chaque étape avec python3 -m factory dashboard-event --campaign ${campaign.id} --phase review --detail "Revue lancée", en adaptant la phase et le message.`,
      `Associe la sortie avec python3 -m factory dashboard-import --campaign ${campaign.id} --report CHEMIN_DU_RAPPORT.json.`,
    );
  } else {
    for (const item of pinnedRevisions(campaign)) {
      header.push(`- ${caseLabel(item)} · ${item.sha}`);
    }
  }
  const workflow = (campaign.kind ?? campaign.request?.mode) === "code_mode_evidence"
    ? "Compare la relecture aux mêmes SHA avec et sans preuves Code Mode. Conserve les défauts établis et les indéterminations dans le rapport."
    : "Rejoue le candidat sur les mêmes SHA, conserve les témoins et laisse la politique du kit calculer la décision. Ensuite, génère le rapport JSON.";
  header.push(workflow);
  return header.filter(Boolean).join("\n");
}

function handoffPanel(campaign, openImport) {
  const block = panel("Passer la campagne à Codex", "Copiez la consigne dans une session Codex, puis associez le rapport produit.");
  const prompt = handoffText(campaign);
  const detail = node("details", "detail-disclosure");
  const content = node("pre", "detail-code", prompt);
  detail.append(node("summary", "", "Afficher la consigne Codex"), content);
  const actions = node("div", "campaign-actions");
  const announce = node("p", "detail-muted");
  announce.setAttribute("role", "status");
  const copy = button("Copier la consigne", async () => {
    try {
      await navigator.clipboard.writeText(prompt);
      announce.textContent = "Consigne copiée.";
    } catch {
      detail.open = true;
      const selection = globalThis.getSelection?.();
      if (selection) {
        const range = document.createRange();
        range.selectNodeContents(content);
        selection.removeAllRanges();
        selection.addRange(range);
      }
      announce.textContent = "Consigne affichée pour copie manuelle.";
    }
  }, "detail-button detail-button-primary");
  actions.append(copy, link("Télécharger le manifeste", apiPath(campaign, "request"), "detail-button"));
  if (openImport) actions.append(button("Importer le rapport", () => openImport(campaign.id)));
  block.append(actions, detail, announce);
  return block;
}

function renderJourney(campaign, options) {
  const grid = node("div", "detail-grid");
  const execution = node("div", "detail-stack");
  execution.append(journeyPanel(campaign), eventPanel(campaign));
  const preparation = node("div", "detail-stack");
  preparation.append(revisionPanel(campaign));
  if (!globalThis.workbenchPortable && campaign.status === "queued") {
    preparation.append(panel("En file d’attente", "Un worker Codex actif prendra cette campagne en charge. Vous pourrez suivre ses étapes dans le journal."));
  }
  if (!campaign.report || campaign.status === "running" || campaign.status === "prepared") {
    preparation.append(handoffPanel(campaign, options.openImport));
  }
  grid.append(execution, preparation);
  return grid;
}

function phaseLabels(report) {
  if (report.evaluation === "unscored") return ["Revue initiale", "Verdict final"];
  return report.kind === "code_mode_evidence" ? ["Sans preuve", "Avec preuve"] : ["Stable", "Candidat"];
}

function score(rows, phase) {
  const counts = { false_alerts: 0, detected: 0, missed: 0, indeterminate: 0, size: 0 };
  for (const item of rows) {
    for (const run of item[phase] ?? []) {
      counts.size += 1;
      if (item.expectation === "unknown" || run.verdict === "unknown") counts.indeterminate += 1;
      if (item.expectation === "clear" && run.verdict === "bug") counts.false_alerts += 1;
      if (item.expectation === "bug" && run.verdict === "bug") counts.detected += 1;
      if (item.expectation === "bug" && run.verdict !== "bug") counts.missed += 1;
    }
  }
  return counts;
}

function comparisonPanel(report, rows, filtered) {
  const block = panel("Comparaison des relectures", "Chaque résultat correspond à une exécution d’un critère.");
  const [before, after] = phaseLabels(report);
  const noEvidence = report.summary?.reread_without_evidence;
  const headings = ["Mesure", before];
  if (noEvidence) headings.push("Rejeu sans preuve");
  headings.push(after);
  const { wrap, body } = table("Scores comparés des variantes", headings);
  const left = score(rows, "before");
  const right = score(rows, "after");
  for (const [key, label] of metrics) {
    const values = [label, left.size ? valueLabel(left[key]) : "—"];
    if (noEvidence) values.push(filtered ? "—" : valueLabel(noEvidence[key]));
    values.push(right.size ? valueLabel(right[key]) : "—");
    addRow(body, values);
  }
  block.append(wrap);
  if (filtered && noEvidence) block.append(node("p", "detail-muted", "Le rejeu sans preuve est agrégé à l’échelle de la campagne."));
  return block;
}

function repositoryFilter(rows, selected, change) {
  const repos = [...new Set(rows.map((item) => item.repository).filter(Boolean))].sort();
  const field = node("label", "detail-filter", "Dépôt");
  const select = node("select", "detail-select");
  const all = node("option", "", "Tous les dépôts");
  all.value = "";
  select.append(all);
  for (const repo of repos) {
    const option = node("option", "", repo);
    option.value = repo;
    select.append(option);
  }
  select.value = repos.includes(selected) ? selected : "";
  select.addEventListener("change", () => change(select.value));
  field.append(select);
  return field;
}

function resourceList(resources) {
  const list = node("ul", "proof-sources");
  for (const item of resources) {
    const row = node("li", "proof-row");
    const label = item.path ?? item.label ?? item.id ?? "Source";
    row.append(item.source ? sourceLink(item.source, label) : node("strong", "", label));
    const revision = item.sha256 ?? item.revision ?? item.sha;
    const facts = [
      Number.isFinite(item.bytes) ? `${valueLabel(item.bytes)} octets` : "",
      item.start ? `lignes ${item.start}${item.end ? `–${item.end}` : ""}` : "",
      revision ? `SHA ${String(revision).slice(0, 12)}` : "",
    ].filter(Boolean);
    if (facts.length) {
      const meta = node("span", "detail-muted", facts.join(" · "));
      if (revision) meta.title = String(revision);
      row.append(meta);
    }
    list.append(row);
  }
  return list;
}

function reviewList(runs, title, unscored) {
  const group = node("section", "detail-stack");
  group.append(node("h3", "", title));
  if (!runs.length) {
    group.append(empty("Aucun rejeu enregistré."));
    return group;
  }
  const list = node("ol", "detail-replays");
  const verdictLabels = unscored ? agentVerdicts : verdicts;
  const label = unscored ? "Passage" : "Rejeu";
  for (const run of runs) {
    const item = node("li", "proof-card");
    const header = node("div", "timeline-heading");
    const heading = run.replay ? `${label} ${run.replay}` : "Relecture";
    header.append(node("strong", "", heading), badge(verdictLabels[run.verdict] ?? verdictLabels.unknown));
    item.append(header);
    if (run.reviewer) item.append(node("p", "detail-muted", run.reviewer));
    if (run.detail) item.append(node("p", "", run.detail));
    if (run.resources?.length) item.append(resourceList(run.resources));
    list.append(item);
  }
  group.append(list);
  return group;
}

function caseDetail(item, report) {
  const block = panel(caseLabel(item), item.criterion);
  if (item.sha) block.append(node("code", "detail-code", item.sha));
  if (item.expectation) {
    const label = verdicts[item.expectation] ?? verdicts.unknown;
    block.append(badge([`Référence · ${label[0]}`, label[1]]));
  }
  if (item.evidence?.detail || item.evidence?.source) {
    const evidence = node("div", "detail-notice");
    evidence.append(node("strong", "", "Preuve de référence"));
    if (item.evidence.detail) evidence.append(node("p", "", item.evidence.detail));
    if (item.evidence.source) evidence.append(sourceLink(item.evidence.source, "Voir la source"));
    if (item.evidence.verifier) evidence.append(node("small", "detail-muted", `Vérification · ${item.evidence.verifier}`));
    block.append(evidence);
  }
  const labels = phaseLabels(report);
  const unscored = report.evaluation === "unscored";
  const columns = node("div", "detail-grid");
  columns.append(reviewList(item.before ?? [], labels[0], unscored), reviewList(item.after ?? [], labels[1], unscored));
  block.append(columns);
  return block;
}

function renderResults(campaign, state, options) {
  const report = campaign.report;
  const root = node("section", "detail-stack");
  if (!report) {
    const block = panel("Résultats appariés");
    block.append(empty("Associez un rapport pour comparer les verdicts sur les révisions figées."));
    if (options.openImport) block.append(button("Importer le rapport", () => options.openImport(campaign.id)));
    root.append(block);
    return root;
  }
  const cases = caseRows(campaign);
  const selector = node("div", "detail-panel-header");
  selector.append(node("h2", "", "Résultats par dépôt"));
  const content = node("div", "detail-stack");
  const filter = repositoryFilter(cases, state.resultsRepo, (value) => {
    state.resultsRepo = value;
    paint();
  });
  selector.append(filter);
  root.append(selector, content);

  function paint() {
    const filtered = state.resultsRepo && cases.some((item) => item.repository === state.resultsRepo);
    const visible = filtered ? cases.filter((item) => item.repository === state.resultsRepo) : cases;
    if (report.evaluation === "unscored") {
      content.replaceChildren(panel("Verdicts des sous-agents", "Des cas de référence sont nécessaires pour mesurer les fausses alertes et les défauts manqués. Les verdicts et leurs justifications figurent dans chaque cas."));
    } else {
      content.replaceChildren(comparisonPanel(report, visible, filtered));
    }
    if (!visible.length) {
      content.append(empty("Aucun cas de revue enregistré."));
      return;
    }
    const list = panel("Critères examinés", `${visible.length} cas de revue`);
    const detail = node("div", "detail-case-body");
    const layout = node("div", "detail-case-layout");
    const caseButtons = node("div", "detail-case-sidebar");
    const selected = visible.find((item) => item.id === state.caseId) ?? visible[0];
    const select = (item) => {
      state.caseId = item.id;
      for (const option of caseButtons.children) {
        option.setAttribute("aria-pressed", String(option.dataset.caseId === item.id));
      }
      detail.replaceChildren(caseDetail(item, report));
    };
    for (const item of visible) {
      const option = button(caseLabel(item), () => select(item), "detail-case-button");
      option.dataset.caseId = item.id;
      if (item.criterion) option.append(node("span", "detail-muted", item.criterion));
      caseButtons.append(option);
    }
    list.append(caseButtons);
    layout.append(list, detail);
    select(selected);
    content.append(layout);
  }

  paint();
  return root;
}

function renderProofs(campaign, state) {
  const report = campaign.report;
  const root = node("section", "detail-stack");
  const overview = panel("Récupération des preuves");
  if (report?.retrieval) {
    const counters = [
      ["Cas déclenchés", report.retrieval.triggered_cases],
      ["Cas enrichis", report.retrieval.retrieved_cases],
      ["Lectures", report.retrieval.reads],
      ["Octets récupérés", report.retrieval.bytes],
      ["Cas sans ressource", report.retrieval.unresolved_cases],
    ].filter(([, value]) => Number.isFinite(value));
    const stats = node("dl", "detail-metrics");
    for (const [label, value] of counters) {
      const cell = node("div", "detail-metric");
      cell.append(node("dt", "", label), node("dd", "", valueLabel(value)));
      stats.append(cell);
    }
    overview.append(stats);
  } else {
    overview.append(empty("Les compteurs Code Mode s’affichent lorsque le rapport contient des traces de récupération."));
  }
  root.append(overview);
  const rows = caseRows(campaign).filter((item) =>
    item.evidence?.detail || item.evidence?.source || [...(item.before ?? []), ...(item.after ?? [])].some((run) => run.resources?.length),
  );
  const block = panel("Sources par pull request");
  if (!rows.length) {
    block.append(empty("Aucune preuve associée à cette campagne."));
    root.append(block);
    return root;
  }
  const content = node("div", "detail-stack");
  const filter = repositoryFilter(rows, state.proofsRepo, (value) => {
    state.proofsRepo = value;
    paint();
  });
  block.append(filter, content);
  root.append(block);

  function paint() {
    const visible = rows.filter((item) => !state.proofsRepo || item.repository === state.proofsRepo);
    content.replaceChildren();
    for (const item of visible.length ? visible : rows) {
      const card = node("details", "proof-card");
      card.dataset.caseId = item.id;
      card.open = state.proofOpen.has(item.id);
      card.addEventListener("toggle", () => {
        if (card.open) state.proofOpen.add(item.id);
        else state.proofOpen.delete(item.id);
      });
      card.append(node("summary", "", caseLabel(item)));
      if (item.criterion) card.append(node("p", "detail-muted", item.criterion));
      if (item.evidence?.detail) card.append(node("p", "", item.evidence.detail));
      if (item.evidence?.source) card.append(sourceLink(item.evidence.source, "Ouvrir la preuve de référence"));
      for (const [phase, label] of [["before", "Avant"], ["after", "Après"]]) {
        for (const run of item[phase] ?? []) {
          if (!run.resources?.length) continue;
          card.append(node("p", "detail-muted", `${label} · Rejeu ${run.replay ?? "—"} · ${run.reviewer ?? "Agent"}`), resourceList(run.resources));
        }
      }
      content.append(card);
    }
  }

  paint();
  return root;
}

function renderDecision(campaign, options) {
  const report = campaign.report;
  const root = node("div", "detail-grid");
  const controls = panel("Décision et garde-fous");
  if (report) controls.append(badge(statusLabel(report.status ?? campaign.status, report)));
  if (report?.evaluation === "unscored") {
    const description = report.kind === "code_mode_evidence"
      ? "Un benchmark sur des cas de référence permettrait de vérifier les verdicts de cette campagne."
      : "L’évaluation sur des cas de référence est requise pour une décision de promotion.";
    controls.append(node("p", "", description));
    const proposals = Array.isArray(report.proposals) ? report.proposals.filter((item) => typeof item?.summary === "string") : [];
    if (proposals.length) {
      const cases = new Map(caseRows(campaign).map((item) => [item.id, item]));
      const { wrap, body } = table("Cas de régression proposés", ["Cas", "Proposition"]);
      for (const proposal of proposals) {
        const item = cases.get(proposal.case_id);
        addRow(body, [item ? caseLabel(item) : proposal.case_id ?? "—", proposal.summary]);
      }
      controls.append(node("h3", "", "Cas de régression proposés"), wrap);
    }
    controls.append(button("Examiner les résultats", () => options.openTab?.("resultats")));
  } else if (report?.kind === "code_mode_evidence") {
    controls.append(node("p", "", "Le rapport rend compte des résultats du benchmark. La promotion d’un skill relève de sa campagne d’autocorrection."));
    controls.append(button("Examiner les résultats", () => options.openTab?.("resultats")));
  } else if (report) {
    const versions = [
      ["Version stable", report.stable_version],
      ["Version candidate", report.candidate],
      ["Version active", report.active_version],
    ].filter(([, value]) => value);
    if (versions.length) {
      const { wrap, body } = table("Versions", ["Rôle", "Révision"]);
      for (const [label, value] of versions) addRow(body, [label, node("code", "detail-code", value)]);
      controls.append(wrap);
    }
    if (report.rules?.length) {
      const { wrap, body } = table("Garde-fous contrôlés", ["Contrôle", "État"]);
      for (const rule of report.rules) {
        const description = node("div", "detail-stack");
        description.append(node("strong", "", ruleLabels[rule.id] ?? rule.id));
        if (rule.detail) description.append(node("p", "detail-muted", rule.detail));
        addRow(body, [description, badge(rule.passed ? ["Validé", "good"] : ["Bloquant", "bad"])]);
      }
      controls.append(wrap);
    } else controls.append(empty("Les contrôles s’affichent à la fin de l’évaluation."));
    if (typeof report.correction_diff === "string" && report.correction_diff) {
      const detail = node("details", "detail-disclosure");
      detail.append(node("summary", "", "Afficher la correction évaluée"), node("pre", "detail-code", report.correction_diff));
      controls.append(detail);
    }
  } else {
    controls.append(empty("La décision et ses garde-fous s’afficheront avec le rapport du kit."));
  }
  root.append(controls, eventPanel(campaign, "Journal et audit"));
  return root;
}

export function renderCampaign(container, campaign, options = {}) {
  const activeTab = tabs.some(([id]) => id === options.tab) ? options.tab : "parcours";
  if (!selectionByCampaign.has(campaign.id)) {
    selectionByCampaign.set(campaign.id, { resultsRepo: "", proofsRepo: "", caseId: "", proofOpen: new Set() });
  }
  const state = selectionByCampaign.get(campaign.id);
  const root = node("article", "campaign-detail detail-stack");
  const heading = node("header", "campaign-heading");
  const summary = node("div", "campaign-summary detail-stack");
  const type = (campaign.kind ?? campaign.request?.mode) === "code_mode_evidence" ? "Code Mode" : "Autocorrection";
  const flags = node("div", "campaign-actions");
  flags.append(badge([type, "accent"]), badge(statusLabel(campaign.status, campaign.report)));
  if (campaign.report?.evaluation === "unscored") flags.append(badge(["Sans cas de référence", "neutral"]));
  summary.append(flags, node("h1", "", campaign.title));
  const updated = dateLabel(campaign.updated_at);
  const repositoryCount = Array.isArray(campaign.repositories) ? campaign.repositories.length : 0;
  const facts = [
    repositoryCount ? `${valueLabel(repositoryCount)} dépôt${repositoryCount === 1 ? "" : "s"}` : "",
    campaign.repeats ? `${valueLabel(campaign.repeats)} rejeu${campaign.repeats === 1 ? "" : "x"} par variante` : "",
    updated ? `Mise à jour le ${updated}` : "",
  ].filter(Boolean);
  if (facts.length) summary.append(node("p", "detail-muted", facts.join(" · ")));
  const actions = node("div", "campaign-actions");
  if (campaign.report) actions.append(link("Exporter le rapport", apiPath(campaign, "report"), "detail-button detail-button-primary"));
  if (options.refresh) actions.append(button("Actualiser", options.refresh));
  heading.append(summary, actions);

  const nav = node("nav", "detail-tabs");
  nav.setAttribute("aria-label", "Parcours de la campagne");
  for (const [id, label] of tabs) {
    const active = activeTab === id;
    const tab = button(label, () => options.openTab?.(id), `detail-tab${active ? " is-active" : ""}`);
    if (active) tab.setAttribute("aria-current", "page");
    nav.append(tab);
  }
  const content = {
    parcours: () => renderJourney(campaign, options),
    resultats: () => renderResults(campaign, state, options),
    preuves: () => renderProofs(campaign, state),
    decision: () => renderDecision(campaign, options),
  };
  root.append(heading, nav, content[activeTab]());
  container.replaceChildren(root);
}
