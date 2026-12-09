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
  follow_up: "Human follow-up",
  resolved: "Completed",
  service_booking: "Service appointment",
  reschedule: "Change an appointment",
  cancel: "Cancel an appointment",
  pickup_drop: "Pickup or drop-off",
  complaint: "Service complaint",
  insurance_renewal: "Insurance renewal",
  payment_query: "Payment question",
  status_query: "Service update",
  other: "General enquiry",
  periodic_service: "Routine service",
  brakes: "Brakes",
  ac: "Air conditioning",
  engine: "Engine",
  electrical: "Electrical",
  battery: "Battery",
  tyres: "Tyres & alignment",
  body_paint: "Body & paint",
  noise_vibration: "Noise or vibration",
  none: "No repair reported",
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
  sales: "Buying enquiries and the customer’s own words.",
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
const requestTitle = (r) =>
  r.issue === "none" || r.issue === "other"
    ? text(r.request_type)
    : text(r.issue) + " · " + text(r.request_type);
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
const state = {
  rows: [],
  summary: null,
  view: "queue",
  filter: "all",
  term: "",
  id: null,
  detail: null,
  tab: "conversation",
  saving: false,
};
const initialId = Number(new URLSearchParams(location.search).get("request"));
let listRun = 0,
  detailRun = 0;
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
    signal: AbortSignal.timeout(15000),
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
    ["total", "All requests", "inbox", "sage", "queue", "all"],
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
  const options =
    state.view === "sales"
      ? [
          ["all", "All opportunities"],
          ...["new_car", "exchange", "accessories", "extended_warranty"].map((v) => [v, text(v)]),
        ]
      : state.view === "attention"
        ? [
            ["all", "All needing attention"],
            ["new", "New"],
            ["follow_up", "Human follow-up"],
            ["in_progress", "In progress"],
          ]
        : [
            ["all", "All requests"],
            ["new", "New"],
            ["awaiting", "Awaiting booking"],
            ["attention", "Needs attention"],
            ["resolved", "Completed"],
          ];
  $("filter").innerHTML = options
    .map(([key, label]) => '<option value="' + key + '">' + label + "</option>")
    .join("");
  $("filter").value = state.filter;
}
function visibleRows() {
  const q = state.term.trim().toLocaleLowerCase();
  const compact = q.replace(/[\s()-]/g, "");
  return state.rows.filter((r) => {
    if (
      state.view === "sales" &&
      (r.opportunity === "none" || (state.filter !== "all" && state.filter !== r.opportunity))
    )
      return false;
    if (state.view === "attention" && !r.attention) return false;
    if (state.view !== "sales") {
      if (state.filter === "attention" && !r.attention) return false;
      if (
        state.filter === "awaiting" &&
        (r.booking.status !== "awaiting_customer" || r.status === "resolved")
      )
        return false;
      if (["new", "resolved", "follow_up", "in_progress"].includes(state.filter) && r.status !== state.filter)
        return false;
    }
    return (
      !q ||
      [
        r.name,
        r.phone,
        r.vehicle.model,
        r.vehicle.reg_number,
        r.thread_id,
        r.booking.ticket_id,
        requestTitle(r),
      ]
        .join(" ")
        .toLocaleLowerCase()
        .includes(q) ||
      Boolean(
        compact &&
        [r.vehicle.reg_number, r.phone].some(
          (v) =>
            v &&
            v
              .toLowerCase()
              .replace(/[\s()-]/g, "")
              .includes(compact),
        ),
      )
    );
  });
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
    escape(state.view === "sales" ? text(r.opportunity) : requestTitle(r)) +
    '</span><span class="rowfoot">' +
    urgency(r) +
    badge(text(r.booking.status), r.booking.status === "booked" ? "mint" : "outline") +
    (r.attention
      ? '<span class="attentionmark" title="Needs attention" aria-label="Needs attention">' +
        icon("flag") +
        "</span>"
      : "") +
    "</span></button>"
  );
}
function renderList(rows) {
  $("list-count").textContent = rows.length;
  $("requests").innerHTML = rows.length
    ? rows.map(listRow).join("")
    : empty(
        state.rows.length ? "No matching requests" : "Your queue is clear",
        state.rows.length ? "Try another filter or search." : "Processed customer requests will appear here.",
      );
}
function selection(rows, preferred) {
  const id = rows.some((r) => r.id === preferred) ? preferred : rows[0]?.id;
  renderList(rows);
  if (id !== state.id || !state.detail) select(id);
}
function viewPage(view, filter = "all") {
  notify("");
  state.view = view;
  state.filter = filter;
  state.term = "";
  $("search").value = "";
  state.tab = view === "sales" ? "opportunity" : "conversation";
  setControls();
  selection(visibleRows(), null);
  if (state.detail) renderDetail();
}
async function refresh(prefer = state.id) {
  const run = ++listRun;
  $("refresh").disabled = true;
  notify("");
  try {
    const [summary, rows] = await Promise.all([api("summary"), api("requests")]);
    if (run !== listRun) return;
    state.summary = summary;
    state.rows = rows;
    renderOverview();
    setControls();
    const visible = visibleRows();
    await select(visible.some((r) => r.id === prefer) ? prefer : visible[0]?.id);
  } catch {
    if (run !== listRun) return;
    ++detailRun;
    state.detail = null;
    state.rows = [];
    state.summary = null;
    state.id = null;
    renderOverview();
    $("list-count").textContent = "—";
    $("requests").innerHTML = empty("Requests could not load", "Use Refresh to try again.", "alert");
    $("detail").innerHTML = empty("Conversation unavailable", "Refresh the request queue.", "chat");
    notify("Could not reach the service desk. Refresh to try again.", true);
  } finally {
    if (run === listRun) {
      $("refresh").disabled = false;
      $("detail").setAttribute("aria-busy", "false");
    }
  }
}
async function select(id) {
  if (id !== state.id) notify("");
  const run = ++detailRun;
  state.id = id ?? null;
  state.detail = null;
  renderList(visibleRows());
  const url = new URL(location.href);
  if (id) url.searchParams.set("request", id);
  else url.searchParams.delete("request");
  history.replaceState({}, "", url);
  if (!id) {
    $("detail").innerHTML = empty(
      "No request selected",
      "Choose a customer request to see its conversation.",
      "chat",
    );
    return;
  }
  $("detail").setAttribute("aria-busy", "true");
  $("detail").innerHTML = empty("Opening request…", "Loading the conversation and service details.", "chat");
  try {
    const d = await api("requests/" + id);
    if (run !== detailRun) return;
    state.detail = d;
    renderDetail();
    if (state.tab === "conversation") {
      const latest = $("detail").querySelector(".message:has(.latest)");
      const pane = $("detail").querySelector(".detailcontent");
      if (latest && latest.getBoundingClientRect().bottom > pane.getBoundingClientRect().bottom) {
        pane.scrollTop += latest.getBoundingClientRect().bottom - pane.getBoundingClientRect().bottom + 12;
      }
    }
  } catch {
    if (run === detailRun)
      $("detail").innerHTML = empty(
        "Could not open this request",
        "Select it again or refresh the queue.",
        "alert",
      );
  } finally {
    if (run === detailRun) $("detail").setAttribute("aria-busy", "false");
  }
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
      ["Request", text(r.request_type)],
      ["Reported issue", r.issue === "other" ? "Other repair" : text(r.issue)],
      ["Priority", text(r.urgency)],
      ["Handling status", text(r.status)],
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
    "<span>" +
    escape(requestTitle(r)) +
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
        "Mark resolved</button>"
      : '<span class="done">' + icon("circlecheck") + "Resolved</span>") +
    "</div>";
}
async function save(action) {
  const r = state.detail;
  if (!r || state.saving) return;
  state.saving = true;
  notify("Saving change…");
  $("detail")
    .querySelectorAll("button,select")
    .forEach((el) => (el.disabled = true));
  try {
    await api("requests/" + r.id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, version: r.version }),
    });
    await refresh(state.id);
    if (state.summary)
      notify(action === "review_booking" ? "Booking review saved." : "Handling status saved.");
  } catch (err) {
    if (err.status === 409) {
      await refresh(state.id);
      notify("Another update was saved. Review the latest details before trying again.", true);
    } else {
      if (state.detail) renderDetail();
      notify("Could not confirm the change. Refresh to check the saved status.", true);
    }
  } finally {
    state.saving = false;
  }
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b) return;
  if (b.dataset.view || b.dataset.goto) viewPage(b.dataset.view || b.dataset.goto, b.dataset.filter || "all");
  else if (b.dataset.id) {
    state.tab = state.view === "sales" ? "opportunity" : "conversation";
    select(Number(b.dataset.id));
    if (matchMedia("(max-width: 760px)").matches) $("detail").scrollIntoView({ block: "start" });
  } else if (b.dataset.tab) {
    state.tab = b.dataset.tab;
    renderDetail();
  } else if (b.dataset.action) save(b.dataset.action);
  else if (b.id === "refresh") refresh();
});
$("filter").addEventListener("change", (e) => {
  state.filter = e.target.value;
  selection(visibleRows(), state.id);
});
$("search").addEventListener("input", (e) => {
  state.term = e.target.value;
  selection(visibleRows(), state.id);
});
$("detail").addEventListener("change", (e) => {
  if (e.target.id === "handling") save(e.target.value);
});
setControls();
renderOverview();
refresh(initialId);
