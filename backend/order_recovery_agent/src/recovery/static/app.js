"use strict";
const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v).replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );
const time = (ts) =>
  new Date(ts * 1000).toLocaleTimeString("en-GB", {
    hour12: false,
    timeZone: "Europe/Paris",
  });
const local = (ts) =>
  new Date(ts).toLocaleString("en-GB", {
    timeZone: "Europe/Paris",
    weekday: "short",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
const phases = {
  WAIT_USER: "Awaiting preferences",
  WAIT_APPROVAL: "Awaiting approval",
  HANDOFF: "Handed off",
  RESOLVED: "Resolved",
  VERIFYING: "Awaiting verification",
  EXECUTING: "Executing",
  RUNNING: "Processing",
};
const labels = {
  goal: "Customer goal",
  answer: "Customer response",
  approval: "Operator decision",
  propose: "Proposal",
  commit: "Transaction",
  capacity_changed: "Capacity change",
  redirect: "Redirect delivery",
  expedite: "Expedite delivery",
  stock_changed: "Stock change",
  ask_user: "Confirm preferences",
  blocked: "Validation blocked",
  decision: "Policy decision",
  dispatch: "Policy call",
  handoff_reason: "Handoff reason",
  RESOLVED: "Outcome",
  HANDOFF: "Operator handoff",
};
const paths = {
  box: "M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5M12 12v10M7.5 4.5l9 5v4",
  ask: "M21 11a9 9 0 0 1-12 8.5L3 21l1.5-5A9 9 0 1 1 21 11M8 11h.2M12 11h.2M16 11h.2",
  truck:
    "M2 17V6h12v11H8m6-8h4l4 4v4h-2m-6 0h2M4 17H2 M4 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0M16 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6",
  ok: "M4 12l5 5L20 6",
  alert: "M12 8v5m0 3v.2M12 2 1 21h22L12 2Z",
  doc: "M5 3h10l4 4v14H5z M9 10h6M9 14h6M9 18h3",
};
const icon = (name, cls = "") =>
  `<span class="icon ${cls}"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[name]}"/></svg></span>`;
let settings,
  c,
  all = false,
  editing = false,
  busy = false,
  timer;
const readHistory = () =>
  JSON.parse(localStorage.getItem("recoveryHistory") || "[]");
function notice(text, timeout = 5000) {
  clearTimeout(timer);
  $("notice").textContent = text;
  $("notice").hidden = !text;
  if (timeout) timer = setTimeout(() => notice("", 0), timeout);
}
function freeze(value) {
  busy = value;
  document.querySelectorAll("button").forEach((el) => (el.disabled = value));
}
async function request(path, data, role = "customer") {
  if (busy) return;
  let token = settings.tokens[role];
  if (!token && role === "operator") {
    token = prompt("Enter the local operator key");
    if (!token) return;
  }
  freeze(true);
  notice("Processing order…", 0);
  try {
    const response = await fetch(
      path,
      data
        ? {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Authorization: "Bearer " + token,
            },
            body: JSON.stringify(data),
          }
        : {},
    );
    const body = await response.json();
    if (!response.ok) {
      if (response.status === 409 && c) {
        const updated = await fetch("/cases/" + c.id);
        if (updated.ok) {
          c = await updated.json();
          render();
        }
      }
      throw Error(
        typeof body.detail === "string"
          ? body.detail
          : "Check the form and try again.",
      );
    }
    c = body;
    editing = false;
    history.replaceState(null, "", "#" + c.id);
    const recent = readHistory().filter((r) => r.id !== c.id);
    recent.unshift({ id: c.id, oid: c.oid, phase: c.phase });
    localStorage.setItem(
      "recoveryHistory",
      JSON.stringify(recent.slice(0, 40)),
    );
    render();
    notice("");
  } catch (e) {
    notice(e.message || "Request failed. Refresh to check the order.");
  } finally {
    freeze(false);
  }
}
function entry(e) {
  const warn =
    e.data.error ||
    ["blocked", "capacity_changed", "stock_changed", "HANDOFF"].includes(
      e.name,
    );
  const good =
    ["commit", "approval", "RESOLVED", "get_action_status"].includes(e.name) &&
    e.data.approved !== false;
  const symbol = warn
    ? "alert"
    : good
      ? "ok"
      : {
          get_order: "box",
          get_shipment: "truck",
          find_recovery_options: "search",
          goal: "ask",
          answer: "ask",
          ask_user: "ask",
        }[e.name] || "doc";
  const title = labels[e.name] || e.name;
  return `<details><summary>${icon(symbol, warn ? "alert" : good ? "good" : "")}
 <div><b>${esc(e.summary)}</b><small>${esc(title)} · E${String(e.seq).padStart(2, "0")}</small></div>
 <span class="stamp">${time(e.ts)}</span></summary>
 <pre>${esc(JSON.stringify({ actor: e.actor, ...e.data }, null, 2))}</pre></details>`;
}
const serviceNames = {
  expedite: "Express delivery",
  redirect: "Office reception",
};
const money = (cents) => "€" + (cents / 100).toFixed(2);
function offers(p) {
  if (!c.obs.services) return "";
  return `<div class="offers"><h3>Compare options</h3>${c.obs.options
    .map((v) => {
      const reason = v.fee
        ? "Customer fee"
        : v.ready >= c.obs.deadline
          ? "Too late"
          : v.cost > v.remaining
            ? "Over budget"
            : v.site === p.site
              ? "Proposed"
              : "Eligible";
      return `<div class="offer ${v.site === p.site ? "chosen" : ""}">
      <b>${serviceNames[v.action] || "Pickup at " + esc(v.site)}</b>
      <span>${local(v.ready)}</span><span>Merchant ${money(v.cost || 0)}</span>
      <span>${reason}</span></div>`;
    })
    .join("")}</div>`;
}
function deadlineField() {
  const info = c.deadline_info;
  const choices = info?.options || [];
  const presets = choices
    .map(
      ({ value, label }) =>
        `<option value="${esc(value)}">${esc(label)}</option>`,
    )
    .join("");
  return `<label>Deadline (Paris time)<select name="deadline" required>${presets}<option value="custom">${choices.length ? "Custom date and time…" : "Choose a deadline"}</option></select></label>
    <label id="customTime" ${choices.length ? "hidden" : ""}>Receive before<input name="cutoff" type="datetime-local" value="${esc(info?.local || "")}" min="${esc(info?.minimum || "")}" max="${esc(info?.maximum || "")}" required ${choices.length ? "disabled" : ""}></label>`;
}
function interaction() {
  const p = c.proposal;
  if (c.phase === "WAIT_USER" || editing) {
    const missed = c.packages.some((s) => s.status === "missed");
    return `<form id="answer"><h3>Confirm preferences</h3><p>${missed ? "No one was home for delivery. " : !c.obs.deadline ? "Choose a deadline this week. " : "The package is likely to arrive late. "}Choose the options you accept at no extra charge.</p>
  <div class="fields">
  <label>Pickup<select name="pickup" required><option value="" disabled ${editing ? "" : "selected"}>Choose an option</option><option value="yes" ${editing && c.obs.pickup ? "selected" : ""}>Allow free pickup</option><option value="no" ${editing && !c.obs.pickup ? "selected" : ""}>No pickup</option></select></label>
  ${deadlineField()}
  </div>
  <div class="permissions">${(c.obs.services || []).map((k) => `<label><input type="checkbox" name="${k}" ${c.obs[k] ? "checked" : ""}>${k === "expedite" ? "Allow express delivery" : "Allow delivery to office reception"}</label>`).join("")}</div>
  <button class="primary wide">Confirm and continue</button>${editing ? '<button type="button" class="quiet" data-act="edit">Back to approval</button>' : ""}</form>`;
  }
  if (c.phase === "WAIT_APPROVAL") {
    const delivery = p.action !== "reserve_inventory";
    const simulate = (delivery || p.site === "A") && !c.changed;
    const stale = c.changed && (c.changed_version || 1) === p.version;
    return `${offers(p)}<div class="between"><h3>${serviceNames[p.action] || "Reserve at site " + esc(p.site)} <small> · v${p.version}</small></h3><button class="quiet" data-act="edit">Edit preferences</button></div>
   <p>${p.oid} / ${p.shipment} / ${p.sku} × ${p.qty} · Customer €0.00 · Merchant ${money(p.cost || 0)}</p>
   <p>Deadline · ${esc(c.deadline_info?.label || local(c.obs.deadline))}</p>
   <p>${local(p.ready)} ${delivery ? `Expected delivery · Capacity v${p.slot_version} · Budget v${p.budget_version}` : `Ready for pickup · Stock v${p.stock_version}`} · Expires ${time(p.expires)}</p>
   <p class="muted">Approval digest <code>${p.digest.slice(0, 16)}…</code></p>
   ${stale ? "<p>Availability changed. Approval will trigger a fresh check of this proposal.</p>" : p.version > 1 ? "<p>The previous proposal is no longer valid. The new proposal needs separate approval.</p>" : ""}
   <div class="row">${simulate ? `<button class="simulate" data-act="change">${delivery ? "Fill carrier slots" : "Sell out site A"}</button>` : ""}
   <button data-act="reject">Reject</button><button class="primary approve" data-act="approve">Approve v${p.version}</button></div>`;
  }
  if (c.result)
    return `<h3>${phases[c.phase]}</h3><p>${esc(c.result)}</p><button class="quiet" data-act="new">Start again with this goal →</button>`;
  return '<button class="primary" data-act="resume">Resume and verify</button>';
}
function render() {
  const events = c.events.filter(
    (e) => all || !["decision", "dispatch"].includes(e.name),
  );
  const count = c.events.filter((e) => e.actor === "tool").length;
  const boxes = c.packages
    .map((s) => {
      const done = s.status === "delivered",
        r = c.reservations.find((r) => r.shipment === s.id);
      const delivery = c.delivery_changes?.find((d) => d.shipment === s.id);
      const late =
        !done &&
        (s.status === "missed" || (c.obs.deadline && s.eta >= c.obs.deadline));
      return `<div class="box">${icon("box")}
   <div><h3>${s.id} · ${s.sku} × ${s.qty}</h3>
   <p class="muted">${done ? "Delivery complete" : r ? "Pickup at " + esc(r.site) + " · " + local(r.ready) : s.status === "missed" ? "No one was home" : "Expected " + local(s.eta)}</p></div>
   <span class="badge ${late && !r ? "warn" : ""}">${done ? "Delivered" : r ? "Reserved" : delivery ? serviceNames[delivery.action] : s.status === "missed" ? "Missed delivery" : late ? "Delayed" : "In transit"}</span></div>`;
    })
    .join("");
  const simulated =
    c.fault === "timeout"
      ? "Timeout after commit"
      : c.fault === "rollback" ||
          c.events.some((e) => e.data.error === "NOT_APPLIED")
        ? "Rollback before commit"
        : "Simulated delivery";
  const customer =
    c.obs.pickup == null
      ? "Pickup pending"
      : c.obs.pickup
        ? "Pickup allowed"
        : "Pickup declined";
  $("workspace").innerHTML = `
 <div class="between intro"><div>
 <div class="title"><h1>Order ${c.oid}</h1><span class="badge ${c.phase === "RESOLVED" ? "" : "warn"}"><i></i>${phases[c.phase]}</span></div>
 <div class="meta"><span>${c.policy === "agent" ? "Local model · " + esc(settings.model) : "Fixed workflow"}</span><span>${simulated}</span><span>Paris time</span></div></div>
 <button class="quiet" data-act="reload">Refresh</button></div>
 <div class="grid"><div class="side">
 <section class="pad"><div class="between"><h2>Customer preferences</h2><span class="muted">v${c.constraints_version}</span></div>
 <p class="goal">“${esc(c.obs.goal)}”</p>
 ${c.deadline_info.goal_label && c.deadline_info.label !== c.deadline_info.goal_label ? `<p class="muted">Original deadline · ${esc(c.deadline_info.goal_label)}<br>Confirmed · ${esc(c.deadline_info.label)}</p>` : ""}
 <div class="tags"><span>${esc(c.deadline_info.label)}</span><span>No extra charge</span><span>No cancellation</span><span>${customer}</span>${(c.obs.services || []).map((k) => `<span>${serviceNames[k]} · ${c.obs.pickup == null ? "Pending" : c.obs[k] ? "Allowed" : "Declined"}</span>`).join("")}</div></section>
 <section class="pad order"><div class="between"><h2>Order status</h2><span class="count">${c.packages.length} package${c.packages.length === 1 ? "" : "s"}</span></div>
 ${boxes}
 ${c.budget ? `<div class="foot"><span>Remaining merchant budget</span><b>${money(c.budget.remaining)}</b></div>` : ""}
 ${c.delivery_changes?.length ? c.delivery_changes.map((d) => `<p class="muted">${d.id} · Customer €0.00 · Merchant ${money(d.cost)}</p>`).join("") : `<div class="foot"><span>Reserved</span><b>${c.reservations.length} unit${c.reservations.length === 1 ? "" : "s"} · €0.00</b></div>`}
 ${c.reservations.map((r) => `<p class="muted">Reservation ${r.id}</p>`).join("")}</section></div>
 <section><div class="between secHead"><div class="row"><h2>Activity</h2><span class="count">${count} tool call${count === 1 ? "" : "s"}</span></div>
 <button class="quiet" data-act="filter" aria-pressed="${all}">${all ? "Hide decisions" : "Show decisions"}</button></div>
 <div class="timeline" tabindex="0" aria-label="Activity log">${events.map(entry).join("")}</div>
 <div class="action ${c.phase === "HANDOFF" ? "handoff" : ""}">${interaction()}</div></section></div>`;
  const log = document.querySelector(".timeline");
  requestAnimationFrame(() => {
    log.scrollTop = log.scrollHeight;
  });
}
$("workspace").addEventListener("change", (e) => {
  if (e.target.name !== "deadline") return;
  const custom = e.target.value === "custom";
  $("customTime").hidden = !custom;
  e.target.form.elements.cutoff.disabled = !custom;
});
$("workspace").addEventListener("submit", (e) => {
  e.preventDefault();
  const data = new FormData(e.target);
  request("/cases/" + c.id + "/answers", {
    revision: c.revision,
    pickup: data.get("pickup") === "yes",
    expedite: data.has("expedite"),
    redirect: data.has("redirect"),
    deadline:
      data.get("deadline") === "custom"
        ? data.get("cutoff")
        : data.get("deadline"),
  });
});
$("workspace").addEventListener("click", (e) => {
  const action = e.target.closest("button")?.dataset.act;
  if (action === "retry") return initialize();
  if (!c) return;
  const path = "/cases/" + c.id;
  if (action === "edit") {
    editing = !editing;
    render();
  }
  if (action === "filter") {
    all = !all;
    render();
  }
  if (action === "new") {
    $("newform").elements.goal.value = c.obs.goal;
    $("newform").elements.policy.value = c.policy;
    $("new").click();
  }
  if (action === "reload") request(path);
  if (action === "resume") request(path + "/resume", {});
  if (action === "change")
    request(
      "/demo/" +
        c.id +
        (c.proposal.action === "reserve_inventory"
          ? "/stock-change"
          : "/capacity-change"),
      { revision: c.revision },
      "simulator",
    );
  if (["approve", "reject"].includes(action))
    request(
      path + "/approvals",
      {
        revision: c.revision,
        version: c.proposal.version,
        digest: c.proposal.digest,
        approved: action === "approve",
      },
      "operator",
    );
});
$("new").onclick = () => $("create").showModal();
$("newform").onsubmit = (e) => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  $("create").close();
  request("/cases", data);
};
$("history").onclick = () => {
  $("list").replaceChildren();
  for (const r of readHistory()) {
    const b = document.createElement("button");
    b.textContent = r.oid + " · " + phases[r.phase];
    b.onclick = () => {
      $("recent").close();
      request("/cases/" + r.id);
    };
    $("list").append(b);
  }
  $("recent").showModal();
};
document
  .querySelectorAll("[data-close]")
  .forEach((b) => (b.onclick = () => b.closest("dialog").close()));
async function init() {
  const response = await fetch("/demo");
  if (!response.ok) throw Error("Could not load simulation settings");
  settings = await response.json();
  $("newform").elements.goal.value = settings.goal;
  $("newform").elements.policy.options[0].textContent =
    "Local model · " + settings.model;
  if (!restoreId) {
    await request("/cases", { policy: "fixed", scenario: "mixed" });
  } else if (/^[a-f0-9]{12}$/.test(restoreId)) {
    await request("/cases/" + restoreId);
  }
  if (!c) showFailure();
}
let restoreId;
function showFailure() {
  const title = restoreId
    ? "Could not restore case " + esc(restoreId)
    : "Could not load the workspace";
  $("workspace").innerHTML = `<section class="intro pad"><h2>${title}</h2>
    <p>Check the case link and local server, then try again.</p>
    <button class="primary" data-act="retry">Reload</button></section>`;
}
async function initialize() {
  try {
    restoreId ??= location.hash.slice(1) || readHistory()[0]?.id;
    await init();
  } catch {
    showFailure();
  }
}
initialize();
