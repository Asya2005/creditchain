// Знімає скриншоти повного сценарію dApp CreditChain: безголовий Edge керується через DevTools Protocol.
// Потрібні: запущена локальна нода (npm run node), розгорнуті контракти (scripts/start-local.ps1),
// і запущений UI (npm run ui). Результат: docs/screens/*.png
//   node tools/shoot-ui.js
const { spawn } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const EDGE = "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe";
const OUT = path.join(__dirname, "..", "docs", "screens");
const BASE = "http://localhost:8080/";
fs.mkdirSync(OUT, { recursive: true });

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let ws, seq = 0;
const pending = new Map();
function cdp(method, params = {}) {
  return new Promise((res, rej) => {
    const id = ++seq;
    pending.set(id, { res, rej });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
const ev = async (expr) => {
  const r = await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || "eval error");
  return r.result.value;
};

async function shot(name) {
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1180, height: 1800, deviceScaleFactor: 1, mobile: false });
  await sleep(200);
  const h = await ev("Math.ceil(document.querySelector('main').getBoundingClientRect().bottom + window.scrollY + 70)");
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1180, height: Math.min(Math.max(h, 500), 1800), deviceScaleFactor: 1, mobile: false });
  await sleep(250);
  const r = await cdp("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(OUT, name + ".png"), Buffer.from(r.data, "base64"));
  console.log("screen", name);
}
async function open(url) {
  await cdp("Page.navigate", { url });
  await sleep(2200);
}
async function setAcct(i) {
  await ev(`(()=>{const s=document.getElementById('devAcct');s.value='${i}';s.dispatchEvent(new Event('change'));})()`);
  await sleep(1500);
}
const fill = (id, v) => ev(`(()=>{const e=document.getElementById('${id}');e.value=${JSON.stringify(v)};e.dispatchEvent(new Event('input'));})()`);
const click = (sel) => ev(`document.querySelector(${JSON.stringify(sel)}).click()`);
const clickText = (txt) => ev(`(()=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.includes(${JSON.stringify(txt)})&&!x.disabled);if(!b)throw new Error('no button '+${JSON.stringify(txt)});b.click();})()`);
async function waitTx() {
  for (let i = 0; i < 40; i++) {
    await sleep(500);
    const c = await ev("document.getElementById('txStatus').className");
    if (c !== "tx-pending") break;
  }
  await sleep(900);
  return ev("document.getElementById('txStatus').textContent");
}


const tab = (t) => ev(`document.querySelector('#tabs button[data-tab="${t}"]').click()`);
const act = (a, id) => ev(`document.querySelector('button[data-act="${a}"][data-id="${id}"]').click()`);

(async () => {
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "edge-shoot-"));
  const proc = spawn(EDGE, ["--headless=new", "--remote-debugging-port=9333", `--user-data-dir=${profile}`, "--no-first-run", "--disable-gpu", "about:blank"], { stdio: "ignore" });
  try {
    let targets;
    for (let i = 0; i < 30; i++) {
      try { targets = await (await fetch("http://127.0.0.1:9333/json")).json(); if (targets.length) break; } catch (_) {}
      await sleep(500);
    }
    const page = targets.find((t) => t.type === "page");
    ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((r) => (ws.onopen = r));
    ws.onmessage = (m) => {
      const d = JSON.parse(m.data);
      if (d.id && pending.has(d.id)) { const p = pending.get(d.id); pending.delete(d.id); d.error ? p.rej(new Error(d.error.message)) : p.res(d.result); }
    };
    await cdp("Page.enable");

    await open(BASE + "?mock=1&acct=2&chain=1"); await shot("ui-01-wrong-network");

    // позичальник Аліса: аномальна анкета відхиляється сервером
    await open(BASE + "?mock=1&acct=2"); await shot("ui-02-borrower-form");
    await click("#presetBad"); await click("#btnRequest"); await sleep(1500); await shot("ui-03-error-anomalous-input");

    // надійна заявка: тx + оцінка оракула
    await click("#presetGood"); await click("#btnRequest");
    console.log(await waitTx()); await sleep(4500); await ev("document.getElementById('btnConnect').click()"); await sleep(1500);
    await shot("ui-04-approved-by-model");

    // екран рішення моделі
    await act("view", 1); await sleep(2000); await shot("ui-05-decision-screen");
    await click("#btnVerify"); await sleep(1000); await shot("ui-06-integrity-ok");

    // кредитор Богдан фінансує
    await setAcct(3); await tab("lender"); await sleep(800); await shot("ui-07-lender-approved-list");
    await act("fund", 1); console.log(await waitTx()); await shot("ui-08-funded");

    // Аліса виводить, час, погашає
    await setAcct(2); await tab("borrower"); await sleep(600);
    await click("#btnWithdraw"); console.log(await waitTx());
    await click("#t8d"); await sleep(1500);
    await act("repay", 1); console.log(await waitTx()); await shot("ui-09-repaid");

    // кредитор виводить виплату
    await setAcct(3); await tab("lender"); await click("#btnLWithdraw"); console.log(await waitTx()); await shot("ui-10-lender-withdrawn");

    // ризикований заявник Карина: відмова
    await setAcct(4); await tab("borrower"); await sleep(500);
    await click("#presetRisky"); await fill("fAmt", "0.0005"); await click("#btnRequest");
    console.log(await waitTx()); await sleep(4500); await ev("document.getElementById('btnConnect').click()"); await sleep(1500);
    await act("view", 2); await sleep(2000); await shot("ui-11-rejected-by-model");

    // негативний сценарій: підміна анкети на сервері
    await click("#btnTamper"); await sleep(1500); await shot("ui-12-negative-tampered-file");

    // негативний сценарій: користувач без ролі спробував замінити оракула
    await tab("admin"); await fill("newOracle", "0x90F79bf6EB2c4f870365E785982E1f101E93b906"); await click("#btnOracle");
    console.log(await waitTx()); await shot("ui-13-negative-no-role");

    // аудит і реєстр моделей
    await tab("audit"); await sleep(500); await shot("ui-14-audit");

    // аварійна пауза
    await setAcct(0); await tab("admin"); await click("#btnPause"); console.log(await waitTx());
    await setAcct(2); await tab("borrower"); await click("#presetGood");
    await ev("document.getElementById('btnRequest').disabled=false"); await click("#btnRequest"); console.log(await waitTx()); await shot("ui-15-paused-error");
    await setAcct(0); await tab("admin"); await click("#btnUnpause"); console.log(await waitTx());
  } catch (e) {
    console.error("ПОМИЛКА:", e);
    process.exitCode = 1;
  } finally {
    try { ws.close(); } catch (_) {}
    proc.kill();
  }
})();
