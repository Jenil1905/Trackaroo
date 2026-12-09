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
const descriptions = {
  queue: "Customer conversations, bookings and follow-ups.",
  attention: "Requests that need a service advisor to step in.",
  sales: "Buying enquiries across active and completed requests.",
};
const dateFormat = (value, options) =>
  new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", ...options }).format(new Date(value));
const shortDay = (value) => dateFormat(value, { day: "numeric", month: "short" });
const longDay = (value) => dateFormat(value, { day: "numeric", month: "short", year: "numeric" });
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
const initialView = Object.hasOwn(options, locationParams.get("view")) ? locationParams.get("view") : "queue";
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
function renderOverview() {
  const s = state.summary;
  const cards = [
    ["active", "Active requests", "inbox", "sage", "queue", "active"],
    ["completed", "Completed", "circlecheck", "sage", "queue", "resolved"],
    ["attention", "Needs attention", "flag", "coral", "attention", "all"],
    ["awaiting", "Awaiting booking", "calendar", "sand", "queue", "awaiting"],
    ["opportunities", "Sales opportunities", "spark", "lavender", "sales", "all"],
  ];
  $("metrics").innerHTML = cards
    .map(
      ([key, title, symbol, tone, view, filter]) =>
        '<button class="metric ' +
        tone +
        '" data-goto="' +
        view +
        '" data-filter="' +
        filter +
        '"><span class="metric-icon">' +
        icon(symbol) +
        '</span><span class="metric-title">' +
        title +
        "</span><strong>" +
        (s ? s[key] : "—") +
        "</strong></button>",
    )
    .join("");
  $("nav-attention").textContent = s ? s.attention : "";
  $("location").textContent = s?.dealerships.length === 1 ? s.dealerships[0] : "Service desk";
}
function setControls() {
  $("crumb").textContent = $("page-title").textContent = text(state.view);
  document.title = text(state.view) + " · Trackaroo";
  $("subtitle").textContent = descriptions[state.view];
  document.querySelectorAll("nav button").forEach((b) => {
    const on = b.dataset.view === state.view;
    b.classList.toggle("active", on);
    if (on) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  $("list-title").textContent = {
    queue: "Customer requests",
    attention: "Follow-up queue",
    sales: "Opportunities",
  }[state.view];
  $("filter").innerHTML = options[state.view]
    .map(([key, label]) => {
      const metric = { all: "total", resolved: "completed" }[key] || key;
      const count = state.summary && state.view === "queue" ? " (" + state.summary[metric] + ")" : "";
      return '<option value="' + key + '">' + label + count + "</option>";
    })
    .join("");
  $("filter").value = state.filter;
  $("search").value = state.term;
}
function reviewLabel(row) {
  return row.booking_reviewed ? "Booking reviewed" : "Booking not reviewed";
}
function bookingBadges(row) {
  return (
    badge(text(row.booking.status), row.booking.status === "booked" ? "mint" : "outline") +
    badge(reviewLabel(row), row.booking_reviewed ? "mint" : "outline")
  );
}
function listRow(r) {
  const isCurrent = r.id === state.id;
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
    shortDay(r.last_activity) +
    "<small>" +
    time(r.last_activity) +
    "</small></time></span>" +
    '<span class="subject">' +
    escape(state.view === "sales" ? text(r.opportunity) : r.subject) +
    '</span><span class="rowfoot">' +
    urgency(r) +
    badge(text(r.status), "outline") +
    bookingBadges(r) +
    (r.attention
      ? '<span class="attentionmark" title="Needs attention" aria-label="Needs attention">' +
        icon("flag") +
        "</span>"
      : "") +
    "</span></button>"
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
  confirmedNavigation = { view, filter, term, tab, id };
  const url = new URL(location.href);
  for (const [key, value] of Object.entries({ view, filter, q: term, tab, request: id })) {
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
  $("metrics").setAttribute("aria-busy", String(busy));
  $("refresh").disabled = busy;
  $("detail").inert = busy;
  $("detail").setAttribute("aria-busy", String(busy));
  $("requests").inert = state.saving;
  $("requests").setAttribute("aria-busy", String(busy));
  for (const el of document.querySelectorAll("nav, #metrics, .listtools")) el.inert = state.saving;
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
  refresh(null);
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
          next = longDay(m.ts);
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
      ["Customer reference", r.customer_id],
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
      ["Ticket reference", r.booking.ticket_id || "Ticket unconfirmed"],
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
        r.requested_slot ? longDay(r.requested_slot.date + "T12:00:00+05:30") : "No confirmed request",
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
  $("detail").innerHTML =
    '<div class="customerhead">' +
    avatar(r, true) +
    '<div class="identity"><h2>' +
    escape(displayName(r)) +
    "</h2><div>" +
    icon("car") +
    escape(vehicle(r)) +
    '</div></div><span class="ref">' +
    escape(r.booking.ticket_id || r.thread_id) +
    "</span></div>" +
    '<div class="summaryline">' +
    urgency(r) +
    badge(text(r.status), "outline") +
    bookingBadges(r) +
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
  if (b.dataset.view || b.dataset.goto) viewPage(b.dataset.view || b.dataset.goto, b.dataset.filter);
  else if (b.dataset.id) {
    state.tab = state.view === "sales" ? "opportunity" : "conversation";
    refresh(Number(b.dataset.id)).then(() => {
      if (state.id === Number(b.dataset.id) && matchMedia("(max-width: 760px)").matches)
        $("detail").scrollIntoView({ block: "start" });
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
