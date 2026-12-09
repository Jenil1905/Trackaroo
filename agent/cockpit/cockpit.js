import { icon } from "./icons.js";

const $ = (id) => document.getElementById(id);
const escape = (text) =>
  String(text ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const labels = {
  queue: "Request queue",
  attention: "Needs attention",
  sales: "Sales opportunities",
  new: "New",
  in_progress: "In progress",
  follow_up: "Follow-up",
  resolved: "Completed",
  booked: "Booked",
  awaiting_customer: "Awaiting booking",
  not_needed: "No booking needed",
  low: "Routine",
  medium: "Standard",
  high: "Urgent",
  new_car: "New vehicle",
  exchange: "Vehicle exchange",
  extended_warranty: "Extended warranty",
  accessories: "Accessories",
  whatsapp: "WhatsApp",
  sms: "SMS",
};

const dateFormat = (value, options) =>
  new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", ...options }).format(new Date(value));
const shortDay = (value) => dateFormat(value, { day: "numeric", month: "short" });
const longDay = (value) => dateFormat(value, { day: "numeric", month: "short", year: "numeric" });
const calendarDate = (r, value) =>
  new Date(new Date(value).getTime() + (r.demo_calendar_offset_days || 0) * 86400000);
const time = (value) => dateFormat(value, { hour: "numeric", minute: "2-digit" });
const text = (key) => labels[key] || key;
const displayName = (r) => r.name || r.phone || "Unidentified customer";
const vehicle = (r) =>
  [r.vehicle.model, r.vehicle.reg_number].filter(Boolean).join(" · ") || "Vehicle unconfirmed";
const badge = (content, tone = "muted", dot = false) =>
  '<span class="badge ' + tone + '">' + (dot ? "<i></i>" : "") + escape(content) + "</span>";
const urgency = (r) =>
  badge(text(r.urgency), { low: "muted", medium: "amber", high: "red" }[r.urgency], true);
const avatar = (r, large = false) => {
  if (!r.name) return '<span class="avatar av0' + (large ? " large" : "") + '">' + icon("person") + "</span>";
  const letters = r.name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
  return '<span class="avatar av' + (r.id % 5) + (large ? " large" : "") + '">' + escape(letters) + "</span>";
};
const options = {
  queue: [
    ["active", "Active requests"],
    ["all", "All requests"],
    ["new", "New"],
    ["in_progress", "In progress"],
    ["follow_up", "Follow-up"],
    ["awaiting", "Awaiting booking"],
    ["attention", "Needs attention"],
    ["resolved", "Completed"],
  ],
  attention: [
    ["all", "All needing attention"],
    ["new", "New"],
    ["in_progress", "In progress"],
    ["follow_up", "Follow-up"],
  ],
  sales: [
    ["all", "All opportunities"],
    ...["new_car", "exchange", "accessories", "extended_warranty"].map((key) => [key, text(key)]),
  ],
};
const locationParams = new URLSearchParams(location.search);
const requestedView = Object.hasOwn(options, locationParams.get("view"))
  ? locationParams.get("view")
  : "queue";
const initialView =
  requestedView === "queue" && locationParams.get("filter") === "attention" ? "attention" : requestedView;
const initialFilter =
  options[initialView].find(([key]) => key === locationParams.get("filter"))?.[0] ||
  (initialView === "queue" && locationParams.has("request") ? "all" : options[initialView][0][0]);
const state = {
  rows: [],
  matched: 0,
  summary: null,
  detail: null,
  id: null,
  saving: false,
  loading: false,
  view: initialView,
  filter: initialFilter,
  term: locationParams.get("q") || "",
  tab: locationParams.get("tab") || (initialView === "sales" ? "opportunity" : "conversation"),
};
let confirmedNavigation = null;
let pendingRead = null;
document.querySelectorAll("[data-icon]").forEach((el) => {
  el.innerHTML = icon(el.dataset.icon);
});
const notify = (message, error = false) => {
  $("notice").className = message ? (error ? "notice error" : "notice") : "";
  $("notice").textContent = message;
};
function empty(title, body, symbol = "inbox") {
  return (
    '<div class="empty"><span class="emptyicon">' +
    icon(symbol) +
    "</span><strong>" +
    escape(title) +
    "</strong><p>" +
    escape(body) +
    "</p></div>"
  );
}
async function api(path, options) {
  const response = await fetch("/api/advisor/" + path, {
    cache: "no-store",
    ...options,
    signal: options?.signal
      ? AbortSignal.any([options.signal, AbortSignal.timeout(15000)])
      : AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const err = new Error("Request failed");
    err.status = response.status;
    throw err;
  }
  return response.json();
}
const shell = document.querySelector(".shell");
const narrow = matchMedia("(max-width: 900px)");
const mobile = matchMedia("(max-width: 760px)");
let requestPane =
  locationParams.get("pane") === "request" || (locationParams.has("request") && !locationParams.has("pane"));
function updatePane() {
  shell.classList.toggle("request-open", !!state.detail && requestPane);
}
function setCollapsed(value, persist = false) {
  shell.classList.toggle("compact", value);
  const button = $("sidebar-toggle");
  const label = value ? "Expand sidebar" : "Collapse sidebar";
  button.setAttribute("aria-expanded", String(!value));
  button.setAttribute("aria-label", label);
  button.title = label;
  if (persist) {
    try {
      localStorage.setItem("trackaroo.sidebar." + (narrow.matches ? "small" : "large"), String(value));
    } catch {}
  }
}
function restoreSidebar() {
  let saved = null;
  try {
    saved = localStorage.getItem("trackaroo.sidebar." + (narrow.matches ? "small" : "large"));
  } catch {}
  setCollapsed(saved === null ? narrow.matches : saved === "true");
}
restoreSidebar();
narrow.addEventListener("change", restoreSidebar);
$("sidebar-toggle").addEventListener("click", () => setCollapsed(!shell.classList.contains("compact"), true));
$("back-list").addEventListener("click", () => {
  requestPane = false;
  updatePane();
  rememberNavigation();
  document.querySelector(".row.current")?.focus();
});
function renderOverview() {
  for (const counter of document.querySelectorAll("[data-count]")) {
    counter.textContent = state.summary?.[counter.dataset.count] ?? "—";
  }
  const locations = state.summary?.dealerships || [];
  $("location").textContent = locations.length === 1 ? locations[0] : "Dealership workspace";
}
function setControls() {
  const items = options[state.view];
  const activeBucket =
    state.view === "queue" && ["new", "in_progress", "follow_up"].includes(state.filter)
      ? "active"
      : state.filter;
  for (const b of document.querySelectorAll("nav button")) {
    const on = b.dataset.view === state.view && (state.view !== "queue" || b.dataset.filter === activeBucket);
    b.classList.toggle("active", on);
    if (on) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  }
  const selected = items.find(([key]) => key === activeBucket);
  const heading = state.view === "queue" ? selected?.[1] : text(state.view);
  $("page-title").textContent = heading || "Request queue";
  document.title = $("page-title").textContent + " · Trackaroo";
  $("list-title").textContent = state.view === "sales" ? "Opportunities" : "Requests";
  const subitems =
    state.view === "queue"
      ? items.filter(([key]) => ["active", "new", "in_progress", "follow_up"].includes(key))
      : items;
  $("filter").setAttribute(
    "aria-label",
    state.view === "sales" ? "Filter by sales interest" : "Filter by handling status",
  );
  const anyLabel = state.view === "sales" ? "All interests" : "All statuses";
  $("filter").hidden = state.view === "queue" && activeBucket !== "active";
  $("filter").innerHTML = subitems
    .map(
      ([key, label], i) =>
        '<option value="' + key + '">' + (i === 0 ? anyLabel : escape(label)) + "</option>",
    )
    .join("");
  $("filter").value = state.filter;
  $("search").value = state.term;
}
function reviewLabel(row) {
  return row.booking_reviewed ? "Booking reviewed" : "Booking not reviewed";
}
function bookingBadges(row, compact = false) {
  return (
    badge(text(row.booking.status), row.booking.status === "booked" ? "mint" : "outline") +
    (compact && !row.booking_reviewed
      ? ""
      : badge(reviewLabel(row), row.booking_reviewed ? "mint" : "outline"))
  );
}
function nextAction(r) {
  if (r.status === "resolved") return "";
  if (r.attention_reason === "safety_risk") return "Review safety concern";
  if (r.attention_reason === "legal_threat") return "Review legal complaint";
  if (r.status === "follow_up") return "Follow up with customer";
  if (r.attention) return "Review customer request";
  if (r.booking.status !== "not_needed" && !r.booking_reviewed) return "Review booking details";
  if (r.booking.status === "awaiting_customer") return "Confirm the appointment with the customer";
  if (r.opportunity !== "none") return "Review sales enquiry";
  return r.status === "in_progress" ? "Continue handling" : "";
}
function listRow(r) {
  const isCurrent = r.id === state.id;
  const next = nextAction(r);
  return (
    '<button class="row' +
    (isCurrent ? " current" : "") +
    '" data-id="' +
    r.id +
    '" aria-pressed="' +
    isCurrent +
    '">' +
    '<span class="rowtop">' +
    avatar(r) +
    '<span class="rowidentity"><strong>' +
    escape(displayName(r)) +
    "</strong><small>" +
    escape(vehicle(r)) +
    '</small></span><time title="' +
    escape(time(r.last_activity)) +
    '">' +
    shortDay(calendarDate(r, r.last_activity)) +
    "<small>" +
    time(r.last_activity) +
    "</small></time></span>" +
    '<span class="subject">' +
    escape(state.view === "sales" ? text(r.opportunity) : r.subject) +
    '</span><span class="rowfoot">' +
    urgency(r) +
    badge(text(r.status), "outline") +
    (r.booking.status !== "not_needed" ? bookingBadges(r, true) : "") +
    (r.attention
      ? '<span class="attentionmark" title="Needs attention" aria-label="Needs attention">' +
        icon("flag") +
        "</span>"
      : "") +
    "</span>" +
    (next ? '<span class="next-line">' + icon("arrow") + escape(next) + "</span>" : "") +
    "</button>"
  );
}
function renderList(rows) {
  $("list-count").textContent = state.matched;
  $("requests").innerHTML = rows.length
    ? rows.map(listRow).join("")
    : empty(
        state.summary?.total ? "No matching requests" : "Your queue is clear",
        state.summary?.total
          ? "Try another filter or search."
          : "Processed customer requests will appear here.",
      );
}
function rememberNavigation() {
  const { view, filter, term, tab, id } = state;
  confirmedNavigation = { view, filter, term, tab, id, requestPane };
  const url = new URL(location.href);
  for (const [key, value] of Object.entries({
    view,
    filter,
    q: term,
    tab,
    pane: requestPane ? "request" : "list",
    request: id,
  })) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  history.replaceState({}, "", url);
}
function workspaceParams(id) {
  const params = new URLSearchParams({ workspace: "true", view: state.view, bucket: state.filter });
  if (state.term) params.set("q", state.term);
  if (id) params.set("selected_id", id);
  return params;
}
function renderWorkspace() {
  renderOverview();
  setControls();
  renderList(state.rows);
  updatePane();
  if (state.detail) renderDetail();
  else
    $("detail").innerHTML = empty(
      "No request selected",
      "Choose a customer request to see its conversation.",
      "chat",
    );
}
function apply(snapshot, preferred) {
  state.summary = snapshot.summary;
  state.rows = snapshot.requests;
  state.matched = snapshot.matched;
  state.detail = snapshot.detail;
  state.id = snapshot.detail?.id ?? null;
  if (preferred && preferred !== state.id)
    state.tab = state.view === "sales" ? "opportunity" : "conversation";
  renderWorkspace();
  rememberNavigation();
}
function busyControls() {
  // Keep pending writes attached to the visible customer. During reads, filters and search can supersede them.
  const busy = state.loading || state.saving;
  $("workspace-nav").setAttribute("aria-busy", String(busy));
  $("refresh").disabled = busy;
  $("detail").inert = busy;
  $("detail").setAttribute("aria-busy", String(busy));
  $("requests").inert = state.saving;
  $("requests").setAttribute("aria-busy", String(busy));
  for (const el of document.querySelectorAll("nav, .secondary-filter, .listtools")) el.inert = state.saving;
}
async function refresh(preferred = state.id) {
  if (state.saving) return;
  pendingRead?.abort();
  const controller = new AbortController();
  pendingRead = controller;
  state.loading = true;
  busyControls();
  notify("");
  try {
    const snapshot = await api("summary?" + workspaceParams(preferred), { signal: controller.signal });
    if (controller !== pendingRead) return;
    apply(snapshot, preferred);
  } catch {
    if (controller !== pendingRead) return;
    if (confirmedNavigation) {
      requestPane = confirmedNavigation.requestPane;
      Object.assign(state, confirmedNavigation);
      renderWorkspace();
      notify("Could not load the latest requests. Showing your last loaded view. Try again.", true);
    } else {
      $("list-count").textContent = "—";
      $("requests").innerHTML = empty("Requests could not load", "Use Refresh to try again.", "alert");
      $("detail").innerHTML = empty("Conversation unavailable", "Refresh the request queue.", "chat");
      notify("Could not reach the service desk. Refresh to try again.", true);
    }
  } finally {
    if (controller === pendingRead) {
      state.loading = false;
      pendingRead = null;
      busyControls();
    }
  }
}
function viewPage(view, filter = options[view][0][0]) {
  state.view = view;
  state.filter = filter;
  state.term = "";
  state.tab = view === "sales" ? "opportunity" : "conversation";
  setControls();
  requestPane = false;
  refresh(state.id);
}
function attentionText(r) {
  const reasons = [];
  if (r.attention_reason === "legal_threat") reasons.push("The customer raised a legal complaint.");
  if (r.attention_reason === "safety_risk") reasons.push("The conversation reports a possible safety risk.");
  if (r.attention_reason === "angry" || r.angry)
    reasons.push("The customer is angry and needs a personal response.");
  if (r.review_needed) reasons.push("An advisor needs to check the request details.");
  if (!reasons.length && r.status === "follow_up") reasons.push("Assigned to the advisor follow-up queue.");
  return reasons.join(" ");
}
function chat(r) {
  let day = "";
  const latest = r.messages.findLastIndex((m) => m.sender === "customer");
  return (
    '<div class="chatlog">' +
    r.messages
      .map((m, i) => {
        const own = m.sender === "customer",
          next = longDay(calendarDate(r, m.ts));
        const divider = next !== day ? '<div class="day"><span>' + next + "</span></div>" : "";
        day = next;
        const kind =
          m.type === "forwarded"
            ? " · Forwarded"
            : m.type === "voice_note_transcript"
              ? " · Voice message"
              : "";
        return (
          divider +
          '<article class="message ' +
          (own ? "customer" : "dealer") +
          '"><div class="msgby">' +
          (own ? "Customer" : "Dealership") +
          (i === latest ? ' <span class="latest">Latest from customer</span>' : "") +
          "</div>" +
          '<div class="bubble">' +
          escape(m.text) +
          '</div><div class="msgmeta">' +
          icon(m.channel === "sms" ? "sms" : "chat") +
          text(m.channel) +
          kind +
          "<b>·</b>" +
          time(m.ts) +
          "</div></article>"
        );
      })
      .join("") +
    "</div>"
  );
}
function facts(items) {
  return (
    '<dl class="facts">' +
    items
      .map(([k, v]) => "<div><dt>" + escape(k) + "</dt><dd>" + escape(v || "Unconfirmed") + "</dd></div>")
      .join("") +
    "</dl>"
  );
}
function details(r) {
  return (
    '<div class="tabbody"><h3>Customer & vehicle</h3>' +
    facts([
      ["Customer", r.name],
      ["Contact number", r.phone],
      ...(r.customer_id ? [["Customer ID", r.customer_id]] : []),
      ["Vehicle", r.vehicle.model],
      ["Registration", r.vehicle.reg_number],
    ]) +
    "<h3>Request details</h3>" +
    facts([
      ["Request", r.request_label],
      ["Reported issue", r.issue_label],
      ["Priority", text(r.urgency)],
      ["Handling status", text(r.status)],
      ["Booking status", text(r.booking.status)],
      ["Booking review", reviewLabel(r)],
      ["Ticket status", r.booking.ticket_id ? "Created" : "Creation unconfirmed"],
      ["Thread ID", r.thread_id],
      ["Ticket ID", r.booking.ticket_id || "Unconfirmed"],
    ]) +
    "</div>"
  );
}
function booking(r) {
  return (
    '<div class="tabbody"><h3>Booking information</h3>' +
    facts([
      ["Booking status", text(r.booking.status)],
      ["Booking review", reviewLabel(r)],
      [
        "Requested date",
        r.requested_slot
          ? longDay(calendarDate(r, r.requested_slot.date + "T12:00:00+05:30"))
          : "No confirmed request",
      ],
      ["Time window", r.requested_slot ? r.requested_slot.window : "Not specified"],
      ["Confirmed slot", r.booking.slot_id || "No confirmed slot"],
      ["Ticket reference", r.booking.ticket_id || "Ticket unconfirmed"],
    ]) +
    '<button class="btn" data-action="review_booking" ' +
    (r.booking_reviewed ? "disabled" : "") +
    ">" +
    icon("circlecheck") +
    (r.booking_reviewed ? "Booking details reviewed" : "Mark booking details reviewed") +
    "</button></div>"
  );
}
function opportunity(r) {
  return (
    '<div class="tabbody"><h3>' +
    escape(text(r.opportunity)) +
    '</h3><p class="mutedtext">Customer’s own words</p>' +
    r.evidence.map((q) => "<blockquote>" + escape(q) + "</blockquote>").join("") +
    "</div>"
  );
}
function renderDetail() {
  const r = state.detail;
  if (!r) return;
  const tabs = [
    ["conversation", "chat", "Conversation"],
    ["details", "details", "Details"],
    ["booking", "calendar", "Booking"],
  ];
  if (r.opportunity !== "none") tabs.push(["opportunity", "spark", "Sales"]);
  if (!tabs.some(([k]) => k === state.tab)) state.tab = "conversation";
  const reason = attentionText(r);
  const archive = r.demo_calendar_offset_days
    ? '<span class="ref" title="Dates shown on the historical demo calendar">Demo archive</span>'
    : "";
  $("detail").innerHTML =
    '<div class="customerhead">' +
    avatar(r, true) +
    '<div class="identity"><h2>' +
    escape(displayName(r)) +
    "</h2><div>" +
    icon("car") +
    escape(vehicle(r)) +
    "</div></div>" +
    archive +
    "</div>" +
    '<div class="summaryline">' +
    urgency(r) +
    badge(text(r.status), "outline") +
    (r.booking.status !== "not_needed" || r.booking_reviewed ? bookingBadges(r) : "") +
    "<span>" +
    escape(r.subject) +
    "</span></div>" +
    (reason && r.status !== "resolved"
      ? '<div class="attentionbox">' +
        icon("flag") +
        "<span><strong>Needs attention</strong> " +
        escape(reason) +
        "</span></div>"
      : "") +
    '<div class="tabs" aria-label="Request sections">' +
    tabs
      .map(
        ([key, symbol, label]) =>
          '<button data-tab="' +
          key +
          '" aria-pressed="' +
          (key === state.tab) +
          '" class="' +
          (key === state.tab ? "selected" : "") +
          '">' +
          icon(symbol) +
          label +
          "</button>",
      )
      .join("") +
    "</div>" +
    '<div class="detailcontent">' +
    { conversation: chat, details, booking, opportunity }[state.tab](r) +
    "</div>" +
    '<div class="actions"><label class="handling">Handling status<select aria-label="Handling status" id="handling">' +
    ["new", "in_progress", "follow_up", "resolved"]
      .map(
        (k) =>
          '<option value="' + k + '" ' + (k === r.status ? "selected" : "") + ">" + text(k) + "</option>",
      )
      .join("") +
    "</select></label>" +
    (r.status !== "resolved"
      ? '<button class="btn follow" data-action="follow_up" ' +
        (r.status === "follow_up" ? "disabled" : "") +
        ">" +
        icon("hand") +
        'Assign follow-up</button><button class="btn primary" data-action="resolved">' +
        icon("check") +
        "Mark completed</button>"
      : '<span class="done">' + icon("circlecheck") + "Resolved</span>") +
    "</div>";
  const pane = $("detail").querySelector(".detailcontent");
  const latest = pane.querySelector(".latest")?.closest("article");
  if (latest && latest.getBoundingClientRect().bottom > pane.getBoundingClientRect().bottom) {
    pane.scrollTop += latest.getBoundingClientRect().bottom - pane.getBoundingClientRect().bottom + 12;
  }
}
async function save(action) {
  const row = state.detail;
  if (!row || state.saving || state.loading) return;
  state.saving = true;
  // A native select changes before its change event. Display the persisted value until SQLite confirms.
  $("handling").value = row.status;
  busyControls();
  notify("Saving change…");
  const params = workspaceParams(row.id);
  try {
    const snapshot = await api("requests/" + row.id + "?" + params, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, version: row.version }),
    });
    apply(snapshot, row.id);
    const result =
      action === "review_booking" ? "Booking details reviewed." : "Handling status: " + text(action) + ".";
    notify(displayName(row) + " — " + result);
  } catch (err) {
    let message =
      err.status === 409
        ? "Another update was saved. Review the current details before retrying."
        : "Could not confirm your change. Check the current status before retrying.";
    try {
      const current = await api("summary?" + params);
      apply(current, row.id);
    } catch {
      renderWorkspace();
      message += " Showing the last confirmed view. Refresh to check again.";
    }
    notify(message, true);
  } finally {
    state.saving = false;
    busyControls();
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || state.saving) return;
  if (b.dataset.view) viewPage(b.dataset.view, b.dataset.filter);
  else if (b.dataset.id) {
    requestPane = true;
    if (narrow.matches) setCollapsed(true, true);
    state.tab = state.view === "sales" ? "opportunity" : "conversation";
    refresh(Number(b.dataset.id)).then(() => {
      if (state.id === Number(b.dataset.id) && mobile.matches) $("detail").scrollIntoView({ block: "start" });
    });
  } else if (b.dataset.tab && !state.loading) {
    state.tab = b.dataset.tab;
    renderDetail();
    rememberNavigation();
  } else if (b.dataset.action) save(b.dataset.action);
  else if (b.id === "refresh") refresh();
});
$("filter").addEventListener("change", (e) => {
  state.filter = e.target.value;
  requestPane = false;
  refresh();
});
$("search").addEventListener("input", (e) => {
  state.term = e.target.value;
  refresh();
});
$("detail").addEventListener("change", (e) => {
  if (e.target.id === "handling") save(e.target.value);
});
setControls();
renderOverview();
refresh(Number(locationParams.get("request")) || null);
