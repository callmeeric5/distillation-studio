const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const code = fs.readFileSync("src/recovery/static/app.js", "utf8");

function page(hash, storedId, failure) {
  const calls = [],
    writes = [],
    elements = {};
  const view = (id) =>
    (elements[id] ??= {
      elements: { goal: {}, policy: { options: [{}] } },
      addEventListener(name, fn) {
        this[name] = fn;
      },
    });
  const ctx = {
    document: { getElementById: view, querySelectorAll: () => [] },
    location: { hash },
    history: {
      replaceState(...args) {
        writes.push(args);
      },
    },
    localStorage: {
      getItem() {
        return storedId ? JSON.stringify([{ id: storedId }]) : null;
      },
      setItem() {
        writes.push("write");
      },
    },
    setTimeout() {},
    clearTimeout() {},
    async fetch(path, req) {
      calls.push([path, req?.method || "GET"]);
      if (path === "/demo")
        return { ok: true, json: async () => ({ tokens: { customer: "x" } }) };
      if (failure === "network") throw Error("offline");
      return {
        ok: false,
        status: 404,
        json: async () => ({ detail: "Case not found." }),
      };
    },
  };
  vm.runInNewContext(code, ctx);
  return { calls, writes, view, ctx };
}
const tick = () => new Promise((resolve) => setImmediate(resolve));
for (const [hash, stored, mode] of [
  ["#123456abcdef", null, "404"],
  ["", "123456abcdef", "network"],
  ["#bad-id", null, "404"],
]) {
  test(
    "failed restore never replaces the selected case " + hash + " " + mode,
    async () => {
      const { calls, writes, view } = page(hash, stored, mode);
      await tick();
      assert.equal(calls.filter((x) => x[1] === "POST").length, 0);
      assert.deepEqual(writes, []);
      const ws = view("workspace");
      assert.match(ws.innerHTML, /Reload/);
      if (hash !== "#bad-id") {
        assert.match(ws.innerHTML, /123456abcdef/);
        ws.click({
          target: { closest: () => ({ dataset: { act: "retry" } }) },
        });
        await tick();
        assert.deepEqual(calls.at(-1), ["/cases/123456abcdef", "GET"]);
      }
    },
  );
}
test("a fresh visit can still create the sample", async () => {
  const { calls } = page("", null, "404");
  await tick();
  assert.deepEqual(calls.at(-1), ["/cases", "POST"]);
});

function card(state, edit = false) {
  const { ctx } = page("#bad-id", null, "404");
  ctx.loaded = state;
  return vm.runInNewContext(`c=loaded;editing=${edit};interaction()`, ctx);
}
test("a failed delivery never implies consent", () => {
  const html = card({
    phase: "WAIT_USER",
    packages: [{ status: "missed" }],
    obs: { services: ["redirect"] },
  });
  assert.match(html, /No one was home/);
  assert.match(html, /Allow delivery to office reception/);
  assert.doesNotMatch(html, /checked|Express delivery/);
});
test("editing a proposal keeps previous denials and authorizations", () => {
  const html = card(
    {
      phase: "WAIT_APPROVAL",
      packages: [],
      obs: {
        pickup: false,
        services: ["redirect", "expedite"],
        redirect: true,
        expedite: false,
        deadline: "2026-03-19T23:00:00+00:00",
      },
    },
    true,
  );
  assert.match(html, /value="no" selected>No pickup/);
  assert.match(html, /name="redirect" checked/);
  assert.doesNotMatch(html, /name="expedite" checked/);
});
test("the proposal distinguishes merchant costs, budget and customer charge", () => {
  const ready = "2026-03-18T10:00:00+00:00";
  const home = {
    site: "HOME",
    action: "expedite",
    remaining: 300,
    cost: 850,
    ready,
  };
  const office = {
    site: "DESK",
    action: "redirect",
    remaining: 300,
    cost: 200,
    ready,
  };
  const html = card({
    phase: "WAIT_APPROVAL",
    obs: {
      services: ["redirect", "expedite"],
      deadline: "2026-03-19T23:00:00+00:00",
      options: [home, office],
    },
    proposal: {
      ...office,
      slot_version: 1,
      budget_version: 3,
      version: 2,
      digest: "abc",
      expires: 1773648000,
    },
  });
  assert.match(html, /Over budget/);
  assert.match(html, /Customer €0.00 · Merchant €2.00/);
  assert.match(html, /Budget v3/);
  assert.match(html, /new proposal needs separate approval/);
  assert.match(html, /Fill carrier slots/);
});

test("Thursday's exact cutoff is the first choice, with no Friday fallback", () => {
  const html = card({
    phase: "WAIT_USER",
    packages: [],
    obs: { deadline: "2026-03-19T17:00:00+00:00" },
    deadline_info: {
      options: [
        { label: "Before Thursday 18:00", value: "2026-03-19T17:00:00+00:00" },
        { label: "By end of Thursday", value: "2026-03-19T23:00:00+00:00" },
      ],
      local: "2026-03-19T18:00",
    },
  });
  assert.match(
    html,
    /name="deadline" required><option value="2026-03-19T17:00:00\+00:00">Before Thursday 18:00/,
  );
  assert.match(html, /By end of Thursday/);
  assert.match(html, /Custom date and time/);
  assert.doesNotMatch(html, /Friday|friday/);
});
test("an unresolved time requires an explicit custom deadline", () => {
  const html = card({
    phase: "WAIT_USER",
    packages: [],
    obs: { deadline: null },
    deadline_info: { options: [] },
  });
  assert.match(html, /Choose a deadline/);
  assert.match(html, /type="datetime-local"[^>]+required/);
  assert.doesNotMatch(html, /id="customTime" hidden|Friday|friday/);
});
