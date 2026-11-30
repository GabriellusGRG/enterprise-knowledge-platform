const live = document.documentElement.dataset.mode === "live";
const main = document.querySelector("main");
const dialog = document.querySelector("#details");
const dialogBody = document.querySelector("#detail-body");
const nav = document.querySelector("#nav");
const sections = {
  overview: ["Overview", "▦", "A shared view of field service records and the evidence behind them."],
  customers: ["Customers", "◎", "Find customer records and follow their sites."],
  assets: ["Sites & Assets", "◇", "Browse service locations and equipment from the ERP."],
  orders: ["Work Orders", "▤", "Inspect assignments, dispatch notes and published documents."],
  documents: ["Documents", "▧", "Explore approved versions and their source observations."],
  search: ["Knowledge Search", "⌕", "Search the published document collection and trace each result to an original."],
  pipeline: ["Ingestion Pipeline", "⇥", "Inspect ingestion runs, replay and transient recovery."],
  review: ["Review Queue", "◈", "Inspect incomplete, invalid and conflicting records before publication."],
  audit: ["Audit & Provenance", "≡", "Follow the events recorded during acquisition and review."],
};
let token = "";
let session = null;
let snapshot = "base";
let routeEpoch = 0;
let detailEpoch = 0;
const fixtures = new Map();

function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== null && value !== undefined) node.setAttribute(key, value);
  }
  for (const child of children.flat(Infinity)) {
    if (child !== null && child !== undefined) node.append(child);
  }
  return node;
}

function panel(name, body, action) {
  return h("section", {class: "panel"},
    h("div", {class: "panel-head"}, h("h2", {}, name), action),
    h("div", {class: "panel-body"}, body));
}

function link(label, href) {
  return h("a", {class: "text-link", href}, label);
}

function viewButton(label, type, id) {
  return h("button", {type: "button", class: "text-link", onclick: () => detail(type, id)}, label);
}

function pill(status) {
  return h("span", {class: "pill " + status}, String(status).replaceAll("_", " "));
}

function dateLabel(value) {
  return value ? value.replace("T", " ").slice(0, 19) + (value.includes("T") ? " UTC" : "") : "—";
}

function message(value, error = false) {
  return h("p", {class: error ? "error" : "empty", role: error ? "alert" : "status"}, value);
}

function dl(entries) {
  return h("dl", {class: "detail-list"}, Object.entries(entries).map(([name, value]) =>
    [h("dt", {}, name), h("dd", {}, value ?? "—")]));
}

function table(headers, data, empty = "No records match the current filters.") {
  if (!data.length) return h("div", {class: "panel"}, message(empty));
  return h("div", {class: "panel table-wrap responsive"},
    h("table", {}, h("thead", {}, h("tr", {}, headers.map(label => h("th", {scope: "col"}, label)))),
      h("tbody", {}, data.map(row => h("tr", {}, row.map((cell, i) =>
        h("td", {"data-label": headers[i]}, h("span", {}, cell))))))));
}

function choices(label, name, current, options) {
  const id = "filter-" + name;
  const select = h("select", {name, id}, options.map(([value, text]) => h("option", {value}, text)));
  select.value = current || "";
  return h("div", {class: "filter-option"}, h("label", {for: id}, label), select);
}

function go(id, values = {}) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value) params.set(key, value);
  const hash = "#" + id + (params.size ? "?" + params : "");
  if (location.hash === hash) render();
  else location.hash = hash;
}

function filterForm(id, fields, label = "Apply filters") {
  return h("form", {class: "filters", onsubmit: event => {
    event.preventDefault();
    go(id, Object.fromEntries(new FormData(event.currentTarget)));
  }}, fields, h("button", {class: "primary", type: "submit"}, label));
}

function searchForm(id, value = "", hero = false, format = "") {
  const query = h("label", {class: hero ? "" : "search-label"},
    h("span", {class: hero ? "visually-hidden" : ""}, "Search terms"),
    h("input", {name: "q", value, type: "search", required: "", maxlength: 160,
      placeholder: "Try cavitation, inlet pressure or damper"}));
  if (!hero) return filterForm(id, [query, choices("Format", "format", format, formats)], "Search documents");
  return h("form", {onsubmit: event => {
    event.preventDefault();
    go(id, {q: new FormData(event.currentTarget).get("q").trim()});
  }}, query, h("button", {class: "primary", type: "submit"}, "Search"));
}

async function fixture() {
  if (!fixtures.has(snapshot)) {
    const key = snapshot;
    const pending = fetch("./assets/fixture-" + key + ".json").then(response => {
      if (!response.ok) throw new Error("The demonstration data could not be loaded.");
      return response.json();
    }).catch(error => {
      fixtures.delete(key);
      throw error;
    });
    fixtures.set(key, pending);
  }
  return fixtures.get(snapshot);
}

async function api(path, query = {}, binary = false) {
  if (live) {
    const params = new URLSearchParams(Object.entries(query).filter(([, value]) => value));
    const response = await fetch("./v1/" + path + (params.size ? "?" + params : ""), {
      headers: {Authorization: "Bearer " + token}, cache: "no-store",
    });
    if (!response.ok) {
      if (response.status === 401) throw new Error("The laboratory API rejected this token.");
      if (response.status === 404) throw new Error("The requested record is unavailable.");
      if (response.status === 403) throw new Error("This operation requires an auditor token.");
      throw new Error("The laboratory API returned " + response.status + ".");
    }
    return binary ? response.blob() : response.json();
  }
  const data = await fixture();
  const [resource, id, action] = path.split("/");
  if (resource === "customers") {
    if (id) return data.customerDetails[id];
    const term = (query.q || "").toLowerCase();
    return data.customers.filter(row => [row.name, row.id, row.segment].join(" ").toLowerCase().includes(term));
  }
  if (resource === "sites") return data.sites.filter(row => !query.customer_id || row.customer_id === query.customer_id);
  if (resource === "assets") {
    if (id) return data.assetDetails[id];
    return data.assets.filter(row => !query.site_id || row.site_id === query.site_id);
  }
  if (resource === "work-orders") {
    if (id) return data.orderDetails[id];
    return data.work_orders.filter(row => (!query.asset_id || row.asset_id === query.asset_id) &&
      (!query.status || row.status === query.status));
  }
  if (resource === "documents" && action === "sources") return data.documentSources[id];
  if (resource === "documents" && action === "original") {
    return new Blob([Uint8Array.from(atob(data.originals[id]), character => character.charCodeAt(0))],
      {type: "application/octet-stream"});
  }
  if (resource === "documents" && id) return data.documents.find(row => String(row.version_id) === id);
  if (resource === "documents" || resource === "search") {
    const terms = (query.q || "").toLowerCase().match(/[a-z0-9]+/g) || [];
    return data.documents.filter(row => (!query.format || row.format === query.format) &&
      (!query.work_order || row.work_orders.includes(query.work_order)) &&
      terms.every(term => (row.title + " " + row.excerpt).toLowerCase().includes(term)));
  }
  return data[resource];
}

const formats = [["", "All formats"], ["pdf", "PDF"], ["csv", "CSV"], ["txt", "Text"]];
const orderStates = [["", "All statuses"], ["active", "Active"], ["scheduled", "Scheduled"], ["closed", "Closed"]];
const outcomes = {"ambiguous_asset": "Ambiguous asset label", "missing_work_order": "Missing work order",
  "contradictory_asset": "Conflicting asset reference", "incomplete_or_invalid_record": "Incomplete source record",
  "invalid_file": "Unreadable document", "format_mismatch": "Wrong format", "checksum_mismatch": "Checksum mismatch"};
const reason = value => value ? (outcomes[value] || value.replaceAll("_", " ")) : "—";

function stage(title, subtitle, state) {
  return h("div", {class: "stage"},
    h("div", {}, h("strong", {}, title), h("span", {class: "sub"}, subtitle)), state ? pill(state) : null);
}

function visibleToAuditor() { return !live || session?.audit; }

async function overview() {
  const summary = await api("overview");
  const [jobs, review] = visibleToAuditor() ? await Promise.all([api("jobs"), api("review")]) : [[], []];
  const latest = jobs[0];
  return [
    h("section", {class: "hero", "aria-label": "Find source evidence"},
      h("div", {}, h("h2", {}, "From field report to source"), h("p", {}, "Search service evidence, open the work order and check the original file."),
        searchForm("search", "cavitation", true)),
      h("div", {class: "trace", "aria-label": "Evidence trail"},
        ["Search evidence", "Open the work order", "Verify the original"].map((label, i) =>
          h("span", {}, h("b", {"aria-hidden": "true"}, String(i + 1)), label)))),
    h("section", {class: "metrics", "aria-label": "Workspace metrics"},
      [["Customers", summary.customers], ["Work orders", summary.work_orders], ["Documents", summary.documents],
        ["Searchable versions", summary.searchable_versions]].map(([label, count]) =>
        h("div", {class: "tile"}, h("span", {}, label), h("strong", {}, String(count))))),
    h("div", {class: "two-cols"},
      panel("Source systems", [
        stage("Legacy ERP", "Customers, service sites and assets"),
        stage("Field service", "Work orders and technician assignments"),
        stage("Archive and dispatch", "Original reports, readings and communications"),
      ], link("See pipeline", "#pipeline")),
      visibleToAuditor() ? panel("Latest ingestion", latest ? [
        stage("Run " + latest.id, dateLabel(latest.finished_at), latest.state),
        stage("Pending review", String(review.filter(row => row.state === "review").length) + " source records"),
        stage("Quarantined", String(review.filter(row => row.state === "quarantined").length) + " source records"),
      ] : [message("Run the ingestion worker to populate the laboratory.")], link("Open queue", "#review"))
        : panel("Branch access", h("p", {}, "Signed in to the " + session.role + " branch."))),
  ];
}

async function customers(params) {
  const q = params.get("q") || "";
  const rows = await api("customers", {q});
  return [filterForm("customers", h("label", {class: "search-label"}, "Customer name, ID or segment",
    h("input", {type: "search", name: "q", value: q, maxlength: 160, placeholder: "Find a customer"})), "Find customers"),
    table(["Customer", "Branch", "Segment", "Sites"], rows.map(row => [
      [viewButton(row.name, "customer", row.id), h("span", {class: "sub"}, row.id.toUpperCase())],
      row.branch, row.segment, String(row.sites),
    ]))];
}

async function assets(params) {
  const selected = params.get("site_id") || "";
  const customer = params.get("customer_id") || "";
  const [locations, equipment] = await Promise.all([api("sites", {customer_id: customer}), api("assets", {site_id: selected})]);
  const siteIds = new Set(locations.map(site => site.id));
  return [filterForm("assets", [
    choices("Site", "site_id", selected, [["", "All sites"], ...locations.map(site => [site.id, site.name])]),
    h("input", {type: "hidden", name: "customer_id", value: customer}),
  ]),
    customer ? h("p", {class: "intro"}, link("Clear customer filter", "#assets")) : null,
    table(["Asset", "Type", "Site", "Customer"], equipment.filter(row => siteIds.has(row.site_id)).map(row => [
      [viewButton(row.label, "asset", row.id), h("span", {class: "sub"}, row.id.toUpperCase() + " · " + row.model)],
      row.kind, row.site, row.customer,
    ]))];
}

async function orders(params) {
  const status = params.get("status") || "";
  const asset = params.get("asset_id") || "";
  const rows = await api("work-orders", {status, asset_id: asset});
  return [filterForm("orders", [choices("Status", "status", status, orderStates),
    h("input", {type: "hidden", name: "asset_id", value: asset})]),
    asset ? h("p", {class: "intro"}, link("Clear asset filter", "#orders")) : null,
    table(["Work order", "Customer and asset", "Service date", "Status"], rows.map(row => [
      [viewButton(row.title, "order", row.id), h("span", {class: "sub"}, row.id.toUpperCase())],
      [row.customer, h("span", {class: "sub"}, row.asset)], row.service_date, pill(row.status),
    ]))];
}

function results(rows) {
  return h("section", {class: "panel results", "aria-label": "Matched documents"},
    rows.length ? rows.map(row => h("article", {},
      h("div", {class: "result-title"}, h("h3", {}, viewButton(row.title, "document", row.version_id)), pill(row.format)),
      h("p", {class: "excerpt"}, row.excerpt),
      h("div", {class: "result-meta"}, h("span", {class: "sub"},
        row.document_id.toUpperCase() + " · Version " + row.version_id + " · " + row.source_count + " source" + (row.source_count === 1 ? "" : "s")),
      row.work_orders.map(id => viewButton(id.toUpperCase(), "order", id))))) : message("No published documents match these filters."));
}

async function documents(params, search = false) {
  const q = (params.get("q") || "").trim();
  const format = params.get("format") || "";
  const order = params.get("work_order") || "";
  const controls = search ? searchForm("search", q, false, format) : filterForm("documents", [
    choices("Format", "format", format, formats), h("input", {type: "hidden", name: "work_order", value: order}),
  ]);
  const rows = (!search || q) ? await api(search ? "search" : "documents", {q, format, work_order: order}) : null;
  return [controls,
    search ? h("p", {class: "intro"}, live ? "Search engine · PostgreSQL full-text search" : "Search engine · Browser-side fixture matching") : null,
    order ? h("p", {class: "intro"}, link("Clear work order filter", "#documents")) : null,
    rows ? h("div", {class: "stack"}, h("p", {class: "sub", role: "status"},
      String(rows.length) + (rows.length === 1 ? " result" : " results")), results(rows))
      : message("Enter a term or try cavitation to start an evidence trail.")];
}

function auditGate() {
  return message("Sign in with a laboratory auditor token to open this section.");
}

function changeSnapshot(key) {
  snapshot = key;
  render();
}

async function pipeline() {
  if (!visibleToAuditor()) return auditGate();
  const rows = await api("jobs");
  const events = await api("audit", {limit: "500"});
  const retries = events.filter(event => event.event === "source_retry");
  return h("div", {class: "stack"},
    !live ? panel("Replay an ingestion scenario", [
      h("div", {class: "scenarios"},
        [["base", "Initial acquisition"], ["updated", "Replay & upstream update"]].map(([key, label]) =>
          h("button", {type: "button", "aria-pressed": String(snapshot === key), onclick: () => changeSnapshot(key)}, label))),
      h("p", {class: "sub"}, "The snapshots come from laboratory runs. Switching between them changes the displayed fixture."),
    ]) : null,
    table(["Run", "State", "Outcomes", "Finished"], rows.map(row => [
      "Run " + row.id, pill(row.state),
      Object.entries(row.counts).map(([key, value]) => value + " " + key.replaceAll("_", " ")).join(" · ") || "—",
      dateLabel(row.finished_at),
    ]), "Ingestion has yet to run."),
    panel("Scenarios recorded in the evidence", [
      stage("Repeated source observation", "The same source revision is skipped on replay.") ,
      stage("Duplicate attachment", "Archive and mailbox observations can share a version. Verify the initial cavitation report."),
      h("p", {}, link("Trace the cavitation report", "#search?q=cavitation")),
      stage("Transient fetch failure", retries.length + " retry events are visible in the audit log."),
      h("p", {}, link("Inspect retry events", "#audit?event=source_retry")),
      stage("Missing and invalid inputs", "A corrected upstream record can be published in a later run."),
      h("p", {}, link("Open review queue", "#review")),
    ]));
}

async function review(params) {
  if (!visibleToAuditor()) return auditGate();
  const state = params.get("state") || "";
  const rows = (await api("review")).filter(row => !state || row.state === state);
  return [filterForm("review", choices("State", "state", state, [
      ["", "All exceptions"], ["review", "Needs review"], ["quarantined", "Quarantined"], ["dismissed", "Dismissed"],
    ])),
    table(["Observation", "State", "Reason", "Candidates"], rows.map(row => [
      [row.external_id, h("span", {class: "sub"}, row.system + " · r" + row.revision + " · #" + row.id)],
      pill(row.state), reason(row.reason),
      row.candidates.length ? row.candidates.map(id => h("span", {class: "sub"}, viewButton(id.toUpperCase(), "order", id))) : "—",
    ])),
    h("p", {class: "intro"}, live ? "Review decisions use the operator CLI. The browser session has read access."
      : "The replay and update snapshot shows how a corrected upstream reference leaves this queue."),
  ];
}

async function audit(params) {
  if (!visibleToAuditor()) return auditGate();
  const filter = params.get("event") || "";
  const events = await api("audit", {limit: "500"});
  const names = [...new Set(events.map(row => row.event))].sort();
  const rows = events.filter(row => !filter || row.event === filter);
  return [filterForm("audit", choices("Event", "event", filter, [["", "All events"],
      ...names.map(event => [event, event.replaceAll("_", " ")])])),
    table(["Event", "Actor", "Run / record", "Details"], rows.map(row => [
      [row.event.replaceAll("_", " "), h("span", {class: "sub"}, dateLabel(row.occurred_at))], row.actor,
      [row.job_id ? ("Run " + row.job_id) : "—", row.source_record_id ? h("span", {class: "sub"}, "Record " + row.source_record_id) : null],
      h("code", {}, JSON.stringify(row.detail)),
    ]))];
}

function related(title, nodes) {
  return h("section", {}, h("h3", {}, title), nodes.length ? nodes : message("No linked records."));
}

async function download(doc) {
  try {
    const blob = await api("documents/" + doc.version_id + "/original", {}, true);
    const url = URL.createObjectURL(blob);
    const anchor = h("a", {href: url, download: doc.document_id + "-v" + doc.version_id + "." + doc.format});
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    dialogBody.append(message(error.message, true));
  }
}

async function detail(type, id) {
  const mark = ++detailEpoch;
  if (!dialog.open) dialog.showModal();
  dialogBody.replaceChildren(h("h2", {id: "detail-title"}, "Loading record…"));
  try {
    let title, body;
    if (type === "customer") {
      const item = await api("customers/" + id);
      title = item.name;
      body = [dl({"Record": item.id.toUpperCase(), "Branch": item.branch, "Segment": item.segment, "Source": "Legacy ERP"}),
        related("Contact roles", item.contacts.map(row => stage(row.label, row.responsibility))),
        related("Service sites", item.locations.map(row => stage(row.name, row.locality))),
        link("Browse customer assets", "#assets?customer_id=" + id)];
    } else if (type === "asset") {
      const item = await api("assets/" + id);
      title = item.label;
      body = [dl({"Record": item.id.toUpperCase(), "Model": item.model, "Site": item.site,
        "Customer": item.customer, "Source": "Legacy ERP"}), related("Linked work orders",
        item.work_orders.map(row => stage(viewButton(row.id.toUpperCase() + " · " + row.title, "order", row.id),
          row.service_date, row.status)))];
    } else if (type === "order") {
      const item = await api("work-orders/" + id);
      title = item.id.toUpperCase() + " · " + item.title;
      body = [dl({"Status": pill(item.status), "Service date": item.service_date, "Customer": item.customer,
        "Asset": viewButton(item.asset, "asset", item.asset_id), "Source": "Field service"}),
        related("Published evidence", item.documents.map(row => stage(viewButton(row.title, "document", row.version_id),
          row.format.toUpperCase() + " · " + row.source_count + " source records"))),
        related("Technician assignments", item.assignments.map(row => stage(row.label, row.specialty, row.duty))),
        related("Dispatch communications", item.communications.map(row => h("div", {class: "stage"},
          h("strong", {}, row.subject), h("span", {class: "sub"}, dateLabel(row.sent_at)), h("p", {}, row.body))))];
    } else {
      const [doc, sources] = await Promise.all([api("documents/" + id), api("documents/" + id + "/sources")]);
      if (!doc) throw new Error("The requested document is unavailable.");
      title = doc.title;
      body = [dl({"Document": doc.document_id.toUpperCase(), "Version": String(doc.version_id), "Format": doc.format.toUpperCase(),
        "SHA-256": h("code", {}, doc.sha256)}),
        h("div", {class: "links-row"}, h("button", {type: "button", class: "primary", onclick: () => download(doc)}, "Download original"),
          doc.work_orders.map(order => viewButton(order.toUpperCase(), "order", order))),
        h("section", {}, h("h3", {}, "Extracted text"), h("p", {class: "excerpt"}, doc.excerpt)),
        related("Source observations", sources.map(row => stage(row.system + " · " + row.external_id,
          row.filename + " · revision " + row.revision + " · run " + row.job_id, row.active ? "active" : "superseded")))];
    }
    if (mark === detailEpoch) {
      const heading = h("h2", {id: "detail-title", tabindex: "-1"}, title);
      dialogBody.replaceChildren(heading, ...body);
      heading.focus();
    }
  } catch (error) {
    if (mark === detailEpoch) dialogBody.replaceChildren(h("h2", {id: "detail-title"}, "Record unavailable"),
      message(error.message, true));
  }
}

function signIn() {
  const input = h("input", {type: "password", name: "token", required: "", maxlength: 256, autocomplete: "off"});
  return h("div", {class: "signin"}, panel("Connect to the laboratory", h("form", {onsubmit: async event => {
    event.preventDefault();
    token = input.value.trim();
    try {
      session = await api("session");
      input.value = "";
      render();
    } catch (error) {
      token = "";
      const form = input.closest("form");
      form.querySelector(".error")?.remove();
      form.append(message(error.message, true));
    }
  }}, h("p", {}, "Enter a branch or auditor token generated during local setup."),
  h("label", {}, "Laboratory token", input), h("button", {class: "primary", type: "submit"}, "Connect"))));
}

const views = {overview, customers, assets, orders, documents, search: params => documents(params, true), pipeline, review, audit};
const toggle = document.querySelector("#toggle");
const sidebar = document.querySelector("#sidebar");

function menu(open) {
  toggle.setAttribute("aria-expanded", String(open));
  sidebar.classList.toggle("open", open);
}
toggle.addEventListener("click", () => menu(!sidebar.classList.contains("open")));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && sidebar.classList.contains("open")) {
    menu(false);
    toggle.focus();
  }
});
dialog.addEventListener("close", () => { detailEpoch++; });
dialog.addEventListener("click", event => {
  if (event.target.closest("a[href^='#']")) dialog.close();
});

const navLinks = {};
for (const [group, keys] of [
  ["Workspace", ["overview", "customers", "assets", "orders", "documents", "search"]],
  ["Operations", ["pipeline", "review", "audit"]],
]) {
  nav.append(h("p", {class: "nav-caption"}, group), keys.map(key => {
    const [label, symbol] = sections[key];
    const anchor = h("a", {href: "#" + key, class: "nav-link", onclick: () => menu(false)},
      h("span", {class: "nav-icon", "aria-hidden": "true"}, symbol), label);
    navLinks[key] = anchor;
    return anchor;
  }).reduce((fragment, anchor) => { fragment.append(anchor); return fragment; }, document.createDocumentFragment()));
}
document.querySelector("#sidebar-mode").textContent = live ? "Local laboratory" : "Static demonstration";

async function render(focus = false) {
  if (location.hash === "#main") return;
  const epoch = ++routeEpoch;
  const [path, query] = (location.hash.slice(1) || "overview").split("?");
  const name = Object.hasOwn(sections, path) ? path : "overview";
  const [label, , intro] = sections[name];
  for (const [id, element] of Object.entries(navLinks)) {
    if (id === name) element.setAttribute("aria-current", "page");
    else element.removeAttribute("aria-current");
  }
  document.querySelector("#crumb").textContent = label;
  document.querySelector("#mode-actions").replaceChildren(h("span", {class: "mode-pill"},
    live ? "Live lab" : "Static demo"), ...(session ? [
      h("button", {type: "button", onclick: () => { token = ""; session = null; render(); }}, "Disconnect"),
    ] : []));
  const heading = h("h1", {tabindex: "-1"}, label);
  const title = h("div", {class: "titlebar"}, h("div", {}, heading, h("p", {class: "intro"}, intro)),
    !live && name !== "pipeline" ? link(snapshot === "base" ? "Initial snapshot" : "Updated snapshot", "#pipeline") : null);
  if (live && !session) {
    main.replaceChildren(title, signIn());
    main.removeAttribute("aria-busy");
    return;
  }
  main.setAttribute("aria-busy", "true");
  main.replaceChildren(title, message("Loading…"));
  try {
    const body = await views[name](new URLSearchParams(query));
    if (epoch === routeEpoch) {
      const fragment = h("div", {class: "stack"}, body);
      main.replaceChildren(title, fragment);
      if (focus) heading.focus();
    }
  } catch (error) {
    if (epoch === routeEpoch) main.replaceChildren(title, message(error.message || "The workspace could not load.", true));
  } finally {
    if (epoch === routeEpoch) main.removeAttribute("aria-busy");
  }
}

window.addEventListener("hashchange", () => {
  if (dialog.open) dialog.close();
  render(true);
});
render();
