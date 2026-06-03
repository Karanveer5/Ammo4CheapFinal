"use strict";

const state = {
  calibers: [],
  active: null,
  rows: [],          // current priced rows
  unknown: [],       // current unknown-count rows
  sortKey: "price_per_round",
  sortDir: 1,        // 1 asc, -1 desc
  filter: "",
};

const $ = (sel) => document.querySelector(sel);

// Per-caliber deep links to ammobin.ca so visitors can cross-reference prices.
const AMMOBIN_URLS = {
  "5.56_223": "https://ammobin.ca/en/centerfire/5.56%20NATO",
  "22lr": "https://ammobin.ca/en/rimfire/.22%20LR",
  "9mm": "https://ammobin.ca/en/centerfire/9MM",
  "12ga": "https://ammobin.ca/en/shotgun/12%20GA",
};

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`${url} -> ${r.status}`);
  return r.json();
}

function fmtMoney(v) {
  if (v === null || v === undefined) return "\u2014";
  return "$" + Number(v).toFixed(2);
}
function fmtPPR(v) {
  if (v === null || v === undefined) return "\u2014";
  return "$" + Number(v).toFixed(3) + "/rd";
}
function fmtAgo(iso) {
  if (!iso) return "\u2014";
  const t = new Date(iso).getTime();
  const mins = Math.round((Date.now() - t) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return mins + "m ago";
  const h = Math.round(mins / 60);
  if (h < 24) return h + "h ago";
  return Math.round(h / 24) + "d ago";
}
function esc(s) {
  return (s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function specLine(r) {
  const bits = [r.brand, r.grain ? r.grain + "gr" : null, r.bullet_type, r.casing].filter(Boolean);
  return bits.join(" \u00b7 ");
}

function thumb(r) {
  if (r.image_url) return `<img class="thumb" loading="lazy" src="${esc(r.image_url)}" alt="" onerror="this.outerHTML='<span class=&quot;thumb-empty&quot;></span>'">`;
  return `<span class="thumb-empty"></span>`;
}

function renderTabs() {
  const nav = $("#tabs");
  nav.innerHTML = "";
  state.calibers.forEach((c) => {
    const el = document.createElement("button");
    el.className = "tab" + (c.key === state.active ? " active" : "");
    el.innerHTML = `${esc(c.label)}<span class="count">${c.count}</span>`;
    el.onclick = () => selectCaliber(c.key);
    nav.appendChild(el);
  });
}

function applyFilter(rows) {
  if (!state.filter) return rows;
  const f = state.filter.toLowerCase();
  return rows.filter((r) =>
    [r.title, r.brand, r.retailer_name, r.bullet_type, r.casing, r.grain]
      .filter(Boolean).join(" ").toLowerCase().includes(f));
}

function sortRows(rows) {
  const k = state.sortKey, d = state.sortDir;
  return rows.slice().sort((a, b) => {
    let av = a[k], bv = b[k];
    if (typeof av === "string") { av = av.toLowerCase(); bv = (bv || "").toLowerCase(); }
    if (av === null || av === undefined) return 1;   // nulls last
    if (bv === null || bv === undefined) return -1;
    return av < bv ? -d : av > bv ? d : 0;
  });
}

function renderTable() {
  const body = $("#listings-body");
  const rows = sortRows(applyFilter(state.rows));
  body.innerHTML = rows.map((r) => `
    <tr>
      <td>${thumb(r)}</td>
      <td class="ppr">${fmtPPR(r.price_per_round)}</td>
      <td class="total">${fmtMoney(r.price)}</td>
      <td>${r.round_count ?? "\u2014"}</td>
      <td>
        <div>${esc(r.title)}</div>
        <div class="specs">${esc(specLine(r))}</div>
        ${r.in_stock === 0 ? '<div class="oos">Out of stock</div>' : ""}
      </td>
      <td>${esc(r.retailer_name)}</td>
      <td>${fmtAgo(r.last_updated)}</td>
      <td><a class="buy-link" href="${esc(r.product_url)}" target="_blank" rel="noopener">View \u2197</a></td>
    </tr>`).join("");

  $("#empty-msg").classList.toggle("hidden", rows.length > 0);

  // Unknown-count section
  const u = applyFilter(state.unknown);
  $("#unknown-section").classList.toggle("hidden", u.length === 0);
  $("#unknown-body").innerHTML = u.map((r) => `
    <tr>
      <td>${thumb(r)}</td>
      <td class="total">${fmtMoney(r.price)}</td>
      <td><div>${esc(r.title)}</div><div class="specs">${esc(specLine(r))}</div></td>
      <td>${esc(r.retailer_name)}</td>
      <td>${fmtAgo(r.last_updated)}</td>
      <td><a class="buy-link" href="${esc(r.product_url)}" target="_blank" rel="noopener">View \u2197</a></td>
    </tr>`).join("");

  // sort header indicators
  document.querySelectorAll("th.sortable").forEach((th) => {
    th.classList.toggle("active", th.dataset.sort === state.sortKey);
    th.classList.toggle("desc", th.dataset.sort === state.sortKey && state.sortDir === -1);
  });
}

async function selectCaliber(key) {
  state.active = key;
  const c = state.calibers.find((x) => x.key === key);
  $("#caliber-title").textContent = c ? c.label : "";
  const link = $("#ammobin-link");
  const url = AMMOBIN_URLS[key];
  if (url) { link.href = url; link.classList.remove("hidden"); }
  else { link.classList.add("hidden"); }
  renderTabs();
  const data = await getJSON(`/api/listings/${key}`);
  state.rows = data.priced || [];
  state.unknown = data.unknown_count || [];
  renderTable();
}

async function loadStatus() {
  const s = await getJSON("/api/status");
  $("#interval-note").textContent =
    `Re-scrapes every ${s.interval_minutes} min \u00b7 robots.txt ${s.respect_robots ? "respected" : "ignored"}`;
  $("#status-list").innerHTML = s.retailers.map((r) => `
    <li>
      <span class="dot ${r.status || "pending"}"></span>
      <div>
        <div class="st-name">${esc(r.retailer_name)} <span class="muted">(${r.listing_count})</span></div>
        <div class="st-msg">${esc(r.status)}${r.message ? " \u2014 " + esc(r.message) : ""}</div>
      </div>
    </li>`).join("");
}

async function refreshCounts() {
  state.calibers = await getJSON("/api/calibers");
  renderTabs();
}

async function init() {
  // sort handlers
  document.querySelectorAll("th.sortable").forEach((th) => {
    th.onclick = () => {
      const k = th.dataset.sort;
      if (state.sortKey === k) state.sortDir *= -1;
      else { state.sortKey = k; state.sortDir = 1; }
      renderTable();
    };
  });
  $("#filter").addEventListener("input", (e) => { state.filter = e.target.value; renderTable(); });
  $("#refresh-btn").onclick = async () => {
    const b = $("#refresh-btn");
    b.disabled = true; b.textContent = "Scraping\u2026";
    await fetch("/api/refresh", { method: "POST" });
    setTimeout(async () => {
      await refreshCounts(); await loadStatus(); if (state.active) await selectCaliber(state.active);
      b.disabled = false; b.textContent = "Refresh now";
    }, 6000);
  };

  state.calibers = await getJSON("/api/calibers");
  renderTabs();
  if (state.calibers.length) await selectCaliber(state.calibers[0].key);
  await loadStatus();

  // Live-ish updates: refresh counts + status + current tab periodically.
  setInterval(async () => {
    await refreshCounts();
    await loadStatus();
    if (state.active) await selectCaliber(state.active);
  }, 30000);
}

init().catch((e) => {
  document.querySelector("main").innerHTML = `<p class="empty">Failed to load: ${esc(e.message)}</p>`;
});
