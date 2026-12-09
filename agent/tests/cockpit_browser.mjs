// From the repository root: node agent/tests/cockpit_browser.mjs
// Uses Node 22+, local Chrome, and the project's Python environment.
import { randomBytes } from "node:crypto";
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline";
import { setTimeout as sleep } from "node:timers/promises";

const dir = await mkdtemp(join(tmpdir(), "trackaroo-browser-"));
const children = [];
let ws;
const unexpected = [];
const expected = [];
function launch(command, args, env = process.env) {
  const child = spawn(command, args, { env, stdio: ["ignore", "pipe", "inherit"] });
  children.push(child);
  return child;
}
async function wait(check, description) {
  for (let i = 0; i < 150; i++) {
    if (await check()) return;
    await sleep(60);
  }
  throw Error("Timed out waiting for " + description);
}
async function main() {
  const env = { ...process.env, ADVISOR_DB_PATH: join(dir, "desk.sqlite3"), ADVISOR_IMPORT_HISTORY: "1" };
  const capture = process.argv.includes("--capture-previews");
  if (capture) {
    env.ADVISOR_IMPORT_HISTORY = "0";
    execFileSync(".venv/bin/python", ["-B", "-m", "demo.preview_data", env.ADVISOR_DB_PATH]);
  }
  env.ADVISOR_USERNAME = "browser-check";
  env.ADVISOR_PASSWORD = randomBytes(32).toString("hex");
  const authorization = "Basic " + Buffer.from(env.ADVISOR_USERNAME + ":" + env.ADVISOR_PASSWORD).toString("base64");
  for (const key of [
    "LLM_PROVIDER",
    "LLM_API_KEY",
    "LLM_MODEL",
    "GROQ_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
  ])
    delete env[key];
  const server = launch(
    ".venv/bin/python",
    [
      "-B",
      "-c",
      [
        "import socket, uvicorn",
        "s=socket.socket()",
        "s.bind(('127.0.0.1',0))",
        "s.listen()",
        "print(s.getsockname()[1],flush=True)",
        "uvicorn.run('agent.api:app',fd=s.fileno(),log_level='error')",
      ].join("\n"),
    ],
    env,
  );
  const lines = createInterface({ input: server.stdout });
  const port = (await lines[Symbol.asyncIterator]().next()).value;
  const base = "http://127.0.0.1:" + port;
  await wait(async () => {
    try {
      return (await fetch(base + "/health", { signal: AbortSignal.timeout(500) })).ok;
    } catch {
      return false;
    }
  }, "isolated FastAPI");
  const profile = join(dir, "chrome");
  launch(process.env.CHROME_BIN || "google-chrome", [
    "--headless=new",
    "--disable-gpu",
    "--disable-extensions",
    "--no-first-run",
    "--disable-dev-shm-usage",
    "--disable-background-networking",
    "--no-sandbox",
    "--log-level=3",
    "--remote-debugging-port=0",
    "--user-data-dir=" + profile,
    "about:blank",
  ]);
  let debugPort;
  await wait(async () => {
    try {
      debugPort = (await readFile(join(profile, "DevToolsActivePort"), "utf8")).split("\n")[0];
      return !!debugPort;
    } catch {
      return false;
    }
  }, "Chrome debugging port");
  const pages = await (await fetch("http://127.0.0.1:" + debugPort + "/json/list")).json();
  ws = new WebSocket(pages.find((p) => p.type === "page").webSocketDebuggerUrl);
  await new Promise((resolve, reject) => {
    ws.onopen = resolve;
    ws.onerror = reject;
  });
  const calls = new Map();
  let id = 0;
  let openingDesk = false;
  const challenges = [];
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) {
      const { resolve, reject } = calls.get(m.id);
      calls.delete(m.id);
      if (m.error) reject(Error(m.error.message));
      else resolve(m.result);
    } else if (m.method === "Fetch.requestPaused") {
      void cdp("Fetch.continueRequest", { requestId: m.params.requestId });
    } else if (m.method === "Fetch.authRequired") {
      const { requestId, request, authChallenge } = m.params;
      challenges.push(request.url);
      const isDesk = openingDesk && challenges.length === 1 && request.url === base + "/app" && authChallenge.origin === base;
      void cdp("Fetch.continueWithAuth", { requestId, authChallengeResponse: isDesk
        ? { response: "ProvideCredentials", username: env.ADVISOR_USERNAME, password: env.ADVISOR_PASSWORD }
        : { response: "CancelAuth" } });
    } else if (
      m.method === "Runtime.exceptionThrown" ||
      (m.method === "Runtime.consoleAPICalled" && m.params.type === "error")
    ) {
      unexpected.push(m.method);
    } else if (m.method === "Network.responseReceived" && m.params.response.status >= 400) {
      const { url, status } = m.params.response;
      (status === 409 && url.includes("/api/advisor/requests/") ? expected : unexpected).push(
        status + " " + new URL(url).pathname,
      );
    } else if (m.method === "Network.loadingFailed" && !m.params.canceled) {
      unexpected.push(m.params.errorText);
    } else if (m.method === "Log.entryAdded" && m.params.entry.level === "error") {
      const { text, url } = m.params.entry;
      (text.includes("409") && url?.includes("/api/advisor/requests/") ? expected : unexpected).push(text);
    }
  };
  function cdp(method, params = {}) {
    return new Promise((resolve, reject) => {
      calls.set(++id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async function js(expression) {
    const r = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    assert.ok(!r.exceptionDetails, r.exceptionDetails?.exception?.description || expression);
    return r.result.value;
  }
  const until = (expression) => wait(() => js(expression), expression);
  const click = (selector) => js("document.querySelector(" + JSON.stringify(selector) + ").click()");
  const change = (selector, value, event = "change") =>
    js(
      "(()=>{const e=document.querySelector(" +
        JSON.stringify(selector) +
        ");e.value=" +
        JSON.stringify(value) +
        ";e.dispatchEvent(new Event(" +
        JSON.stringify(event) +
        ",{bubbles:true}));})()",
    );
  const read = (path) =>
    fetch(base + path, { headers: { authorization } }).then((r) => {
      assert.equal(r.status, 200);
      return r.json();
    });
  const rows = () => read("/api/advisor/requests");
  const done = () => until("document.querySelector('#detail')?.getAttribute('aria-busy')==='false'");
  async function select(row) {
    if (await js("document.querySelector('#back-list').offsetWidth > 0")) await click("#back-list");
    await click('.row[data-id="' + row.id + '"]');
    await done();
    assert.equal(await js("document.querySelector('.row.current').dataset.id"), String(row.id));
  }
  async function filter(value) {
    await click('nav [data-view="queue"][data-filter="' + value + '"]');
    await done();
  }
  async function metrics() {
    const summary = await read("/api/advisor/summary");
    const counters = await js(
      "Object.fromEntries([...document.querySelectorAll('nav [data-count]')].map(n=>[n.dataset.count,Number(n.textContent)]))",
    );
    for (const key of ["active", "completed", "attention", "total", "awaiting", "opportunities"])
      assert.equal(counters[key], summary[key]);
    assert.equal(
      await js("Number(document.querySelector('#list-count').textContent)"),
      await js("document.querySelectorAll('.row').length"),
    );
    return summary;
  }
  async function checkPanel(row, status) {
    assert.equal(await js("document.querySelector('#handling').value"), status);
    const detail = await read("/api/advisor/requests/" + row.id);
    assert.equal(detail.status, status);
    assert.equal(
      await js("document.querySelector('.customerhead h2').textContent"),
      detail.name || detail.phone || "Unidentified customer",
    );
    for (const selector of [".summaryline", ".row.current"]) {
      const content = await js("document.querySelector(" + JSON.stringify(selector) + ").textContent");
      assert.ok(content.includes("Awaiting booking") && content.includes("Booking reviewed"), content);
    }
    await metrics();
  }
  for (const domain of ["Page", "Runtime", "Network", "Log"]) await cdp(domain + ".enable");
  await cdp("Fetch.enable", { handleAuthRequests: true, patterns: [{ urlPattern: base + "/*" }] });
  await cdp("Page.navigate", { url: base + "/" });
  await until("document.querySelector('a[href=\"/app\"]') && document.readyState==='complete'");
  for (const [width, height] of [[320, 700], [390, 844], [768, 1024], [1280, 720], [1440, 900]]) {
    await cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
    // The preview controls below can move focus down the page between viewport checks.
    await js("window.scrollTo({ top: 0, behavior: 'instant' })");
    const guidanceVisible = await js(`(() => {
      const button = document.querySelector('.hero-actions a[href="/app"]');
      const note = document.getElementById(button.getAttribute('aria-describedby'));
      const rect = note.getBoundingClientRect();
      const gap = rect.top - button.getBoundingClientRect().bottom;
      return scrollY === 0 && note.checkVisibility() && rect.height > 0 &&
        gap >= 0 && gap <= 24 && rect.bottom <= innerHeight && rect.left >= 0 && rect.right <= innerWidth;
    })()`);
    assert.ok(guidanceVisible, "Sign-in guidance must be visible below Open Desk at " + width + "×" + height);
    assert.ok(await js("document.documentElement.scrollWidth<=innerWidth"));
    await click('label[for="shot-sales"]');
    await until("document.querySelector('.gallery-frame.sales img').naturalWidth > 0");
    await click('label[for="shot-queue"]');
    await until("document.querySelector('.gallery-frame.queue img').naturalWidth > 0");
    assert.ok(await js("Array.from(document.links).filter(a=>a.hash).every(a=>document.getElementById(a.hash.slice(1)))"));
  }
  assert.deepEqual(challenges, [], "The public page and its assets must load anonymously");
  openingDesk = true;
  await click('.hero-actions a[href="/app"]');
  await until("document.querySelector('.row.current') && !document.querySelector('#detail').inert");
  assert.deepEqual(challenges, [base + "/app"]);
  console.log("Anonymous landing page and sign-in instructions at five widths; Open Desk prompted once and authenticated the cockpit.");
  if (capture) {
    const save = async (name) => {
      await js("document.fonts.ready.then(()=>true)");
      const screen = await cdp("Page.captureScreenshot", { format: "webp", quality: 88 });
      await writeFile("agent/landing/" + name + ".webp", Buffer.from(screen.data, "base64"));
    };
    await select((await rows()).find(r => r.thread_id === "PREVIEW-1"));
    await click('[data-tab="booking"]');
    await until("document.querySelector('.attentionbox') && document.querySelector('[data-action=review_booking]')");
    await save("queue");
    await click('[data-view="sales"]');
    await done();
    await until("document.querySelector('blockquote')?.textContent.includes('exchange')");
    await save("sales");
    assert.deepEqual(unexpected, []);
    console.log("Captured both cockpit views from the isolated synthetic database at 1440 × 900.");
    return;
  }
  for (const [width, height] of [
    [1440, 900],
    [768, 1024],
    [390, 844],
    [320, 700],
  ]) {
    await cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
    const toggleState = () => js("document.querySelector('#sidebar-toggle').getAttribute('aria-expanded')");
    if ((await toggleState()) === "false") await click("#sidebar-toggle");
    assert.ok(await js("document.querySelector('.navtext').offsetWidth>0"));
    assert.ok(
      await js(
        "document.querySelector('#sidebar-toggle').getBoundingClientRect().left - document.querySelector('.wordmark').getBoundingClientRect().right >= 14",
      ),
    );
    await click("#sidebar-toggle");
    assert.ok(
      await js(
        "document.querySelector('.navtext').offsetWidth===0 && document.querySelector('nav strong').offsetWidth===0",
      ),
    );
    await cdp("Page.reload");
    await until("document.querySelector('.row.current') && !document.querySelector('#detail').inert");
    assert.equal(await toggleState(), "false");
    await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", x: width - 1, y: height - 1 });
    assert.ok(
      await js(
        "document.querySelector('#sidebar-toggle .brandmark').offsetWidth>0 && !document.querySelector('#sidebar-toggle .toggle-glyph').offsetWidth",
      ),
    );
    const center = await js(
      "(()=>{const r=document.querySelector('#sidebar-toggle').getBoundingClientRect();return {x:r.x+r.width/2,y:r.y+r.height/2}})()",
    );
    await cdp("Input.dispatchMouseEvent", { type: "mouseMoved", ...center });
    if (await js("matchMedia('(hover:hover)').matches"))
      assert.ok(
        await js(
          "document.querySelector('#sidebar-toggle .toggle-glyph').offsetWidth>0 && !document.querySelector('#sidebar-toggle .brandmark').offsetWidth",
        ),
      );
    await click("#sidebar-toggle");
    await click('nav [data-view="attention"]');
    await done();
    const attentionIds = (await rows())
      .filter((r) => r.attention && r.status !== "resolved")
      .map((r) => r.id)
      .sort();
    assert.deepEqual(
      (await js("[...document.querySelectorAll('.row')].map(b=>Number(b.dataset.id))")).sort(),
      attentionIds,
    );
    await filter("active");
    assert.ok(await js("document.querySelector('.pagehead #filter').offsetWidth > 0"));
    await change("#filter", "new");
    await done();
    assert.equal(await js("document.querySelector('#page-title').textContent"), "Active requests");
    assert.ok(await js("!document.querySelector('#requests').textContent.includes('Read customer message')"));
    const newIds = (await rows())
      .filter((r) => r.status === "new")
      .map((r) => r.id)
      .sort();
    assert.deepEqual(
      (await js("[...document.querySelectorAll('.row')].map(b=>Number(b.dataset.id))")).sort(),
      newIds,
    );
    await change("#filter", "active");
    await done();
    const all = await rows();
    const row = all.find((r) => r.booking.status === "awaiting_customer" && !r.booking_reviewed);
    const before = await metrics();
    await select(row);
    assert.ok(await js("document.querySelector('#detail').offsetWidth>0"));
    const day = await js("document.querySelector('.day span').textContent");
    assert.ok(day.includes("2026"), day);
    await click('[data-tab="details"]');
    const refs = await js(
      "Object.fromEntries([...document.querySelectorAll('.facts div')].map(d=>[d.firstElementChild.textContent,d.lastElementChild.textContent]))",
    );
    assert.equal(refs["Thread ID"], row.thread_id);
    assert.equal(refs["Ticket ID"], row.booking.ticket_id || "Unconfirmed");
    if (row.customer_id) assert.equal(refs["Customer ID"], row.customer_id);
    await click('[data-tab="booking"]');
    await click('[data-action="review_booking"]');
    await done();
    await checkPanel(row, "new");
    assert.equal(await js("document.querySelector('[data-action=review_booking]').disabled"), true);
    await cdp("Page.reload");
    await until(
      "document.querySelector('[data-action=review_booking]')?.disabled && !document.querySelector('#detail').inert",
    );
    await checkPanel(row, "new");
    assert.equal(await js("document.documentElement.scrollWidth<=innerWidth"), true);
    await change("#handling", "in_progress");
    await done();
    await checkPanel(row, "in_progress");
    await click('[data-action="follow_up"]');
    await done();
    await checkPanel(row, "follow_up");
    await click('[data-action="resolved"]');
    await done();
    assert.equal(await js("document.querySelector('.row[data-id=\"" + row.id + "\"]')===null"), true);
    const after = await metrics();
    assert.equal(after.active, before.active - 1);
    assert.equal(after.completed, before.completed + 1);
    assert.equal(after.awaiting, before.awaiting - 1);
    await filter("resolved");
    await select(row);
    await checkPanel(row, "resolved");
    await filter("all");
    await select(row);
    await checkPanel(row, "resolved");
    await change("#handling", "in_progress");
    await done();
    await filter("active");
    await select(row);
    await checkPanel(row, "in_progress");
    assert.equal((await metrics()).active, before.active);
    console.log(
      width + "×" + height + ": review, reload, follow-up, completion, history, reopening and counts passed",
    );
  }
  const currentId = await js("Number(document.querySelector('.row.current').dataset.id)");
  const url = "/api/advisor/requests/" + currentId;
  const old = await read(url);
  // Emulate disconnected transport for both mutation and reconciliation, then retry against FastAPI.
  await js("window.realFetch=window.fetch; window.fetch=()=>Promise.reject(new TypeError('Offline'))");
  await change("#handling", "new");
  await done();
  assert.ok((await js("document.querySelector('#notice.error').textContent")).includes("last confirmed"));
  assert.equal(await js("document.querySelector('#handling').value"), old.status);
  assert.equal((await read(url)).version, old.version);
  await js("window.fetch=window.realFetch");
  await change("#handling", "new");
  await done();
  assert.equal((await read(url)).status, "new");
  const stale = await read(url);
  const concurrent = await fetch(base + url, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", authorization },
    body: JSON.stringify({ action: "follow_up", version: stale.version }),
  });
  assert.equal(concurrent.status, 200);
  await change("#handling", "in_progress");
  await done();
  assert.ok((await js("document.querySelector('#notice.error').textContent")).includes("Another update"));
  assert.equal(await js("document.querySelector('#handling').value"), "follow_up");
  await change("#handling", "in_progress");
  await done();
  assert.equal((await read(url)).status, "in_progress");
  // Deliver a real, older response after a later selection, even if the first request was aborted.
  await cdp("Emulation.setDeviceMetricsOverride", {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false,
  });
  const [a, b] = (await rows()).filter((r) => r.id !== currentId).slice(0, 2);
  await js(
    "window.fetch=async (url,opts)=>{window.fetch=window.realFetch;const result=await window.realFetch(url,{...opts,signal:undefined});await new Promise(resolve=>window.releaseRead=resolve);return result}",
  );
  await click('.row[data-id="' + a.id + '"]');
  await until("typeof window.releaseRead==='function'");
  await select(b);
  await js("window.releaseRead()");
  await sleep(100);
  assert.equal(await js("document.querySelector('.row.current').dataset.id"), String(b.id));
  await click('[data-view="sales"]');
  await done();
  const sale = await read(
    "/api/advisor/requests/" + (await js("document.querySelector('.row.current').dataset.id")),
  );
  assert.deepEqual(
    await js("[...document.querySelectorAll('blockquote')].map(b=>b.textContent)"),
    sale.evidence,
  );
  await click('[data-view="attention"]');
  await done();
  assert.ok(await js("Boolean(document.querySelector('.attentionbox'))"));
  await metrics();
  await change("#search", "no matching customer xyz", "input");
  await done();
  assert.equal(await js("document.querySelectorAll('.row').length"), 0);
  assert.ok(await js("document.querySelector('#detail').textContent.includes('No request selected')"));
  assert.ok(
    expected.some((m) => m.startsWith("409 ")),
    "expected real stale-write 409",
  );
  assert.deepEqual(unexpected, []);
  console.log(
    "Landing CTA, sales evidence, attention, empty search, offline rollback/retry, real 409 recovery and out-of-order reads passed. No unexpected console or network errors.",
  );
}
try {
  await main();
} finally {
  ws?.close();
  for (const child of children.reverse()) {
    if (child.exitCode === null && child.signalCode === null) {
      const stopped = new Promise((resolve) => child.once("exit", resolve));
      child.kill();
      await stopped;
    }
  }
  await rm(dir, { recursive: true, force: true, maxRetries: 3, retryDelay: 100 });
}
