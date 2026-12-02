// Contact review list app. Vanilla JS, no build step.
// Pacing rules mirror src/cleaning_game/pacing.py (see that file for the reasoning).
"use strict";

const TOKEN = new URLSearchParams(location.search).get("token") || "";
const PAGE_SIZE = 100;
const PAGE_SECONDS = 240;

let contacts = [];
let page1Size = 10;
let page = 0;
let isPreview = false;

// --- pacing (budget is never shown) ---
let budget = 0;
let allot = 0;
let spent = 0;
let paused = false;
let ticker = null;

const $ = (id) => document.getElementById(id);

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function api(path, body) {
  const opts = body
    ? { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(Object.assign({ token: TOKEN }, body)) }
    : {};
  const url = body ? path : path + (path.includes("?") ? "&" : "?") + "token=" + encodeURIComponent(TOKEN);
  const r = await fetch(url, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok && r.status !== 202) throw new Error(data.error || ("HTTP " + r.status));
  return data;
}

function pageStart(p) { return p <= 0 ? 0 : page1Size + (p - 1) * PAGE_SIZE; }
function pageEnd(p) { return Math.min(contacts.length, p <= 0 ? page1Size : pageStart(p) + PAGE_SIZE); }
function pageCount() {
  const rest = Math.max(0, contacts.length - page1Size);
  return contacts.length ? 1 + Math.ceil(rest / PAGE_SIZE) : 0;
}

function fmt(sec) {
  const s = Math.floor(Math.abs(sec));
  return (sec < 0 ? "-" : "") + Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
}

function startClock() {
  spent = 0;
  paused = false;
  $("clock-pause").textContent = "Pause";
  if (page === 0) {
    allot = 0;
    $("clock-label").textContent = "Test page";
    $("clock-time").textContent = "untimed";
    $("clock").classList.remove("over");
    return;
  }
  const left = Math.max(1, pageCount() - page);
  allot = Math.min(PAGE_SECONDS, budget / left);
  $("clock-label").textContent = "This page";
  renderClock();
}

function renderClock() {
  if (page === 0) return;
  const remaining = allot - spent;
  $("clock-time").textContent = fmt(remaining);
  $("clock").classList.toggle("over", remaining < 0);
}

function leavePage() {
  if (page === 0) return;
  budget = Math.max(0, budget - Math.max(spent, allot));   // overruns shrink later pages
  api("/api/page-time", { page: page, seconds: spent }).catch(() => {});
}

function card(c) {
  const photo = c.headshot
    ? `<img src="${esc(c.headshot)}" alt="">`
    : `<div class="blank">${esc((c.name || "?").split(" ").map((w) => w[0]).slice(0, 2).join(""))}</div>`;
  const rel = ["client", "prospect", "connector"].map((r) =>
    `<button type="button" data-rel="${r}" class="${c.relationship_type === r ? "on" : ""}">${r[0].toUpperCase() + r.slice(1)}</button>`).join("");
  const sug = [["important", "Important", "imp"], ["do_not_contact", "Do not contact", "dnc"],
               ["wrong_linkedin", "Wrong LinkedIn", "wrong"]].map(([k, label, cls]) =>
    `<button type="button" data-sug="${k}" class="${cls} ${c.suggestion === k ? "on" : ""}">${label}</button>`).join("");
  return `
    <div class="who">
      <div class="photo">${photo}<a href="${esc(c.linkedin_url)}" target="_blank" rel="noopener">Open LinkedIn</a></div>
      <div>
        <div class="name">${esc(c.name)}</div>
        <div class="role">${esc(c.role)}</div>
        ${c.prev ? `<div class="prev">${esc(c.prev)}</div>` : ""}
        <div class="meta">${esc(c.last_email)}${c.last_contacted ? " · " + esc(c.last_contacted) : ""}</div>
      </div>
    </div>
    <div class="actions">
      <div class="group" role="group" aria-label="Relationship">${rel}</div>
      <div class="group" role="group" aria-label="Suggestion">${sug}</div>
    </div>`;
}

function renderRow(li, c) {
  li.className = "row";
  li.dataset.pk = c.pk;
  li.innerHTML = card(c);
  li.querySelectorAll("[data-rel]").forEach((b) => b.addEventListener("click", () => setRel(li, c, b.dataset.rel)));
  li.querySelectorAll("[data-sug]").forEach((b) => b.addEventListener("click", () => setSug(li, c, b.dataset.sug)));
}

function render() {
  const ul = $("rows");
  ul.innerHTML = "";
  for (const c of contacts.slice(pageStart(page), pageEnd(page))) {
    const li = document.createElement("li");
    renderRow(li, c);
    ul.appendChild(li);
  }
  const last = page >= pageCount() - 1;
  $("page-label").textContent = page === 0
    ? `Test page: your ${pageEnd(0)} best contacts to start with`
    : `Page ${page + 1} of ${pageCount()} · contacts ${pageStart(page) + 1}–${pageEnd(page)}`;
  $("prev").disabled = page === 0;
  $("next").textContent = last ? "Submit" : "Next";
  $("next").classList.toggle("submit", last);
  window.scrollTo(0, 0);
  startClock();
}

async function setRel(li, c, rel) {
  c.relationship_type = rel;
  li.querySelectorAll("[data-rel]").forEach((b) => b.classList.toggle("on", b.dataset.rel === rel));
  await api("/api/verdict", { pk: c.pk, relationship_type: rel }).catch(showError);
}

async function setSug(li, c, sug) {
  const next = c.suggestion === sug && sug !== "wrong_linkedin" ? "" : sug;  // tap again to clear
  c.suggestion = next;
  li.querySelectorAll("[data-sug]").forEach((b) => b.classList.toggle("on", b.dataset.sug === next));
  const old = li.querySelector(".panel");
  if (old) old.remove();
  await api("/api/verdict", { pk: c.pk, suggestion: next }).catch(showError);
  if (next === "wrong_linkedin") openCandidates(li, c);
}

async function openCandidates(li, c) {
  const panel = document.createElement("div");
  panel.className = "panel";
  panel.textContent = "Looking for the right profile…";
  li.appendChild(panel);
  let data = { candidates: [] };
  try { data = await api("/api/wrong-linkedin", { pk: c.pk }); } catch (e) { showError(e); }
  const items = (data.candidates || []).map((x, i) => `
    <div class="cand">
      ${x.headshot ? `<img src="${esc(x.headshot)}" alt="">` : ""}
      <div class="c-text"><b>${esc(x.name)}</b><br>${esc(x.headline)}</div>
      <a href="${esc(x.linkedin_url)}" target="_blank" rel="noopener">View</a>
      <button type="button" data-i="${i}">This is them</button>
    </div>`).join("");
  panel.innerHTML = (items || "<p>No close matches found.</p>") + `
    <div class="paste"><input type="url" placeholder="Or paste the right LinkedIn URL">
    <button type="button" class="use">Use</button></div>`;
  panel.querySelectorAll("[data-i]").forEach((b) =>
    b.addEventListener("click", () => swap(li, c, data.candidates[+b.dataset.i].linkedin_url)));
  panel.querySelector(".use").addEventListener("click", () =>
    swap(li, c, panel.querySelector("input").value.trim()));
}

async function swap(li, c, url) {
  if (!url) return;
  try {
    const data = await api("/api/swap", { pk: c.pk, new_linkedin_url: url });
    const idx = contacts.findIndex((x) => x.pk === c.pk);
    contacts[idx] = data.contact;              // fresh card, no carried verdict
    renderRow(li, data.contact);
  } catch (e) { showError(e); }
}

function showError(e) { $("msg").textContent = "Could not save: " + e.message; }

async function go(delta) {
  leavePage();
  const pks = contacts.slice(pageStart(page), pageEnd(page)).map((c) => c.pk);
  api("/api/apply-page", { pks }).catch(() => {});        // light save, fire and forget
  if (delta > 0 && page >= pageCount() - 1) return submit();
  page = Math.max(0, Math.min(pageCount() - 1, page + delta));
  render();
}

async function submit() {
  clearInterval(ticker);
  $("clock").hidden = true;
  $("rows").innerHTML = "";
  $("next").disabled = true;
  $("prev").disabled = true;
  const r = await api("/api/submit", {}).catch(showError);
  $("msg").textContent = r && r.status === "acknowledged"
    ? "Preview submitted. Nothing was applied."
    : "Thank you. Your answers are being applied now. You can close this page.";
}

async function init() {
  try {
    const data = await api("/api/queue");
    contacts = data.contacts;
    page1Size = data.page1_size;
    isPreview = data.preview;
  } catch (e) {
    $("msg").textContent = "This link is invalid or has expired.";
    $("next").disabled = true;
    return;
  }
  $("preview-banner").hidden = !isPreview;
  budget = Math.max(0, pageCount() - 1) * PAGE_SECONDS;   // timed pages only
  $("clock").hidden = false;
  $("clock-pause").addEventListener("click", () => {
    paused = !paused;
    $("clock-pause").textContent = paused ? "Resume" : "Pause";
  });
  $("prev").addEventListener("click", () => go(-1));
  $("next").addEventListener("click", () => go(1));
  ticker = setInterval(() => { if (!paused && page > 0) { spent += 1; renderClock(); } }, 1000);
  render();
}

init();
