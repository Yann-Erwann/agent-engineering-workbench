(() => {
  "use strict";

  const snapshot = JSON.parse(document.getElementById("workbench-snapshot").textContent);
  const storageKey = `workbench-dashboard:${snapshot.id}`;
  const base = ["http:", "https:", "file:"].includes(window.location.protocol)
    ? new URL(window.location.href)
    : new URL("https://workbench.invalid/");
  const modes = new Set(["autocorrect", "code_mode_evidence"]);
  const reportStages = new Map([
    ["prepared", "prepare"], ["measured", "decision"], ["shadow", "decision"],
    ["rejected", "decision"], ["promoted", "decision"], ["rolled_back", "audit"],
  ]);
  const stages = new Set(["prepare", "review", "evidence", "replay", "decision", "audit"]);
  const eventStages = new Map([...reportStages,
    ["proof_retrieved", "evidence"], ["compared", "replay"], ["replayed", "replay"], ["audit", "audit"],
  ]);
  let campaigns = snapshot.campaigns;
  try {
    const saved = JSON.parse(window.localStorage.getItem(storageKey));
    if (Array.isArray(saved)) campaigns = saved;
  } catch {
    // The exported snapshot also works when the browser blocks file storage.
  }

  window.workbenchPortable = true;

  function persist() {
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(campaigns));
    } catch {
      // Keep the useful current session if the quota is exhausted.
    }
  }

  const object = (value) => value && typeof value === "object" && !Array.isArray(value);
  const validRepository = (value) => typeof value === "string" && /^[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9_.-]{1,100}$/.test(value);
  const validSha = (value) => typeof value === "string" && /^[a-f0-9]{40}$/i.test(value);
  const validRepeats = (value) => Number.isInteger(value) && value >= 1 && value <= 100;
  const stamp = () => new Date().toISOString();
  const identifier = () => Array.from(window.crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");
  const unique = (values) => [...new Set(values)];
  const names = (values) => [...new Map(values.map((name) => [name.toLowerCase(), name])).values()]
    .sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }));

  function assert(condition, message) {
    if (!condition) throw new Error(message);
  }

  function revisionKey(row) {
    return `${row.repository.toLowerCase()}#${row.pull_request}@${row.sha.toLowerCase()}`;
  }

  function revisions(rows) {
    const seen = new Map();
    for (const row of rows) {
      assert(object(row) && validRepository(row.repository) && Number.isInteger(row.pull_request)
        && row.pull_request > 0 && row.pull_request <= 2_147_483_647 && validSha(row.sha),
      "Indiquez un dépôt, un numéro de PR et un SHA complet pour chaque révision.");
      const { repository, pull_request, sha } = row;
      const key = revisionKey(row);
      if (!seen.has(key)) seen.set(key, { repository, pull_request, sha: sha.toLowerCase() });
    }
    return [...seen.values()];
  }

  function sameRevisions(left, right) {
    const keys = (rows) => unique(rows.map(revisionKey)).sort();
    return JSON.stringify(keys(left)) === JSON.stringify(keys(right));
  }

  function canonicalJson(value) {
    if (Array.isArray(value)) return `[${value.map(canonicalJson).join(",")}]`;
    if (!object(value)) return JSON.stringify(value);
    return `{${Object.keys(value).sort().map((key) => `${JSON.stringify(key)}:${canonicalJson(value[key])}`).join(",")}}`;
  }

  function reportEvents(report, phase) {
    const events = report.events ?? [];
    assert(Array.isArray(events) && events.length <= 10_000, "Le journal du rapport est invalide.");
    return events.map((event) => {
      assert(object(event) && typeof event.type === "string" && event.type.trim() && typeof event.time === "string"
        && !Number.isNaN(Date.parse(event.time)), "Un événement du rapport est invalide.");
      return {
        time: new Date(event.time).toISOString(), type: event.type,
        phase: stages.has(event.phase) ? event.phase : eventStages.get(event.type) ?? phase,
        detail: typeof event.detail === "string" ? event.detail : "",
      };
    });
  }

  function record({ title, mode, repositories, repeats, objective = "" }) {
    const time = stamp();
    const id = identifier();
    return {
      id, title, kind: mode, repeats, repositories: names(repositories.map((row) => row.repository)),
      created_at: time, updated_at: time, phase: "prepare", status: "queued", summary: null,
      request: { campaign_id: id, title, objective, mode, repeats, repositories },
      report: null, events: [],
    };
  }

  function createCampaign(payload) {
    assert(object(payload), "Un objet de campagne est attendu.");
    const title = typeof payload.title === "string" ? payload.title.trim() : "";
    assert(title.length > 0 && title.length <= 200, "Saisissez un nom de 1 à 200 caractères.");
    assert(modes.has(payload.mode), "Choisissez un protocole connu.");
    assert(validRepeats(payload.repeats), "Choisissez entre 1 et 100 répétitions.");
    const objective = payload.objective ?? "";
    assert(typeof objective === "string" && objective.length <= 4000, "L’objectif est limité à 4 000 caractères.");
    assert(Array.isArray(payload.repositories) && payload.repositories.length > 0 && payload.repositories.length <= 500, "Ajoutez entre 1 et 500 révisions de PR.");
    const repositories = revisions(payload.repositories);
    assert(repositories.length === payload.repositories.length, "Une révision ne peut être ajoutée qu’une fois.");
    const campaign = record({ title, mode: payload.mode, repeats: payload.repeats, objective: objective.trim(), repositories });
    campaign.events.push({ time: campaign.created_at, type: "queued", phase: "prepare", detail: "Campagne préparée dans la copie locale." });
    campaigns.push(campaign);
    persist();
    return campaign;
  }

  function prepareReport(report) {
    assert(object(report) && report.schema_version === 1 && reportStages.has(report.status)
      && typeof report.campaign_id === "string" && report.campaign_id.trim() && report.campaign_id.length <= 200,
    "Le fichier doit contenir un rapport Workbench de version 1.");
    const mode = report.kind ?? "autocorrect";
    assert(modes.has(mode) && (mode === "code_mode_evidence") === (report.status === "measured"), "Le protocole et le statut du rapport sont incompatibles.");
    assert(validRepeats(report.repeats) && object(report.summary) && Array.isArray(report.cases) && report.cases.length > 0
      && report.cases.length <= 5000 && report.cases.every((row) => object(row)
        && ["github", "fixture"].includes(row.kind ?? "github")
        && [row.before, row.after].every((runs) => Array.isArray(runs) && runs.every(object))),
    "Le rapport doit fournir un résumé et des résultats avant et après.");
    const repositories = revisions(report.cases.filter((row) => (row.kind ?? "github") === "github"));
    return { mode, repositories, events: reportEvents(report, reportStages.get(report.status)) };
  }

  function importReport(payload) {
    assert(object(payload), "Un objet d’import est attendu.");
    const { report, campaign_id: campaignId } = payload;
    const { mode, repositories, events } = prepareReport(report);
    const encoded = canonicalJson(report);
    let campaign;
    if (campaignId) {
      campaign = campaigns.find((candidate) => candidate.id === campaignId);
      assert(campaign, "Cette campagne est introuvable.");
      assert(campaign.kind === mode && campaign.repeats === report.repeats, "Le protocole ou le nombre de répétitions du rapport diffère de celui de la campagne.");
      assert(sameRevisions(campaign.request.repositories, repositories), "Les révisions GitHub du rapport diffèrent de celles de la campagne.");
      if (campaign.report && canonicalJson(campaign.report) === encoded) return campaign;
    } else {
      const existing = campaigns.find((candidate) => candidate.report && canonicalJson(candidate.report) === encoded);
      if (existing) return existing;
      campaign = record({ title: report.campaign_id.trim(), mode, repeats: report.repeats, repositories });
      if (events.length) campaign.created_at = events.map((event) => event.time).sort()[0];
      campaigns.push(campaign);
    }

    const time = stamp();
    const phase = reportStages.get(report.status);
    Object.assign(campaign, { updated_at: time, phase, status: report.status, summary: report.summary ?? null, report });
    const recorded = [...campaign.events, ...events, { time, phase, type: "imported", detail: "Rapport importé dans la copie locale." }];
    campaign.events = [...new Map(recorded.map((event) => [canonicalJson([event.time, event.type, event.detail]), event])).values()]
      .sort((a, b) => a.time.localeCompare(b.time));
    persist();
    return campaign;
  }

  function workspace() {
    return {
      campaigns: campaigns.map(({ request, report, events, ...row }) => ({ ...row, summary: report?.summary ?? null }))
        .sort((a, b) => String(b.updated_at).localeCompare(String(a.updated_at))),
      repositories: names(campaigns.flatMap((campaign) => campaign.repositories)),
    };
  }

  function route(input) {
    const url = new URL(input, base);
    if (url.protocol !== base.protocol || url.host !== base.host) return null;
    if (url.pathname === "/api/workspace") return { key: "workspace" };
    if (url.pathname === "/api/campaigns") return { key: "campaigns" };
    if (url.pathname === "/api/import") return { key: "import" };
    const match = url.pathname.match(/^\/api\/campaigns\/([^/]+)(?:\/(report|request))?$/);
    if (!match) return null;
    const id = decodeURIComponent(match[1]);
    return { key: match[2] ?? "campaign", id };
  }

  const response = (data, status = 200) => new Response(JSON.stringify(data), {
    status, headers: { "Content-Type": "application/json; charset=utf-8" },
  });

  window.workbenchFetch = async (input, options = {}) => {
    try {
      const request = typeof input === "string" || input instanceof URL ? null : input;
      const endpoint = route(request?.url ?? input);
      const method = (options.method ?? request?.method ?? "GET").toUpperCase();
      if (method === "GET" && endpoint?.key === "workspace") return response(workspace());
      if (method === "GET" && endpoint?.id) {
        const campaign = campaigns.find((candidate) => candidate.id === endpoint.id);
        const data = endpoint.key === "campaign" ? campaign : campaign?.[endpoint.key];
        if (data) return response(data);
      }
      if (method === "POST" && (endpoint?.key === "campaigns" || endpoint?.key === "import")) {
        const body = options.body ?? await request?.text() ?? "null";
        if (new TextEncoder().encode(body).length > 8 * 1024 * 1024) return response({ error: "Le document dépasse 8 Mio." }, 413);
        const payload = JSON.parse(body);
        return endpoint.key === "campaigns" ? response(createCampaign(payload), 201) : response(importReport(payload), 201);
      }
      return response({ error: "Cette ressource est introuvable dans la copie locale." }, 404);
    } catch (error) {
      return response({ error: error.message }, 400);
    }
  };

  document.addEventListener("click", (event) => {
    const anchor = event.target.closest?.("a[href]");
    if (!anchor) return;
    let endpoint;
    try {
      endpoint = route(anchor.href);
    } catch {
      return;
    }
    if (endpoint?.key !== "report" && endpoint?.key !== "request") return;
    event.preventDefault();
    const data = campaigns.find((campaign) => campaign.id === endpoint.id)?.[endpoint.key];
    if (!data) return;
    const download = document.createElement("a");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2) + "\n"], { type: "application/json" }));
    download.href = url;
    download.download = `${endpoint.id}-${endpoint.key}.json`;
    download.click();
    setTimeout(() => URL.revokeObjectURL(url), 0);
  });
})();
