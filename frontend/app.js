// CreditChain dApp: MetaMask + ethers v6. Блокчейн-стан читаємо з контрактів, анкети й пояснення — з API.
(() => {
  const $ = (id) => document.getElementById(id);
  const API = window.API_URL || "http://127.0.0.1:8000";
  const STATE = ["", "Очікує оцінки", "Схвалено", "Відхилено", "Скасовано", "Профінансовано", "Погашено", "Прострочено"];
  const SUPPORTED = { 31337: "localhost", 11155111: "sepolia" };
  const EXPLORER = { 11155111: "https://sepolia.etherscan.io/tx/" };
  const ERR = {
    InvalidPrincipal: "Сума позики має бути від 0,0001 до 10 ETH.",
    InvalidDuration: "Строк позики має бути від 7 до 180 днів.",
    EmptyHash: "Порожній хеш даних.",
    TooManyOpenRequests: "Забагато відкритих заявок (максимум 3). Дочекайтесь рішення або скасуйте одну.",
    LoanNotFound: "Позики з таким номером немає.",
    InvalidState: "Ця дія недоступна в поточному стані позики.",
    OnlyBorrower: "Цю дію може виконати лише позичальник цієї позики.",
    SelfFunding: "Не можна фінансувати власну позику.",
    WrongAmount: "Надіслано неправильну суму (потрібна точна сума).",
    ApprovalExpired: "Схвалення втратило чинність (минуло 7 днів).",
    RepaymentOverdue: "Строк повернення вже минув.",
    NotYetDefaulted: "Дефолт ще не можна оголосити: триває строк або пільговий період.",
    ModelNotActive: "Версія моделі не зареєстрована або вимкнена.",
    NothingToWithdraw: "На вашому рахунку немає коштів для виведення.",
    TransferFailed: "Переказ ETH не вдався.",
    EnforcedPause: "Система на аварійній паузі: нові заявки й фінансування тимчасово заблоковано.",
    AccessControlUnauthorizedAccount: "У вас немає потрібної ролі для цієї дії.",
    InvalidOracle: "Некоректна адреса оракула.",
  };
  const CAT = {
    checking_status: ["Поточний рахунок", [["A11", "менше 0 DM"], ["A12", "0–200 DM"], ["A13", "понад 200 DM"], ["A14", "рахунку немає"]]],
    credit_history: ["Кредитна історія", [["A30", "кредитів не було / усе погашено"], ["A31", "усе в цьому банку погашено"], ["A32", "наявні кредити погашаються вчасно"], ["A33", "були прострочення"], ["A34", "критичний рахунок / кредити в інших банках"]]],
    purpose: ["Мета кредиту", [["A40", "нове авто"], ["A41", "вживане авто"], ["A42", "меблі"], ["A43", "радіо/ТБ"], ["A44", "побутова техніка"], ["A45", "ремонт"], ["A46", "освіта"], ["A48", "перекваліфікація"], ["A49", "бізнес"], ["A410", "інше"]]],
    savings: ["Заощадження", [["A61", "менше 100 DM"], ["A62", "100–500 DM"], ["A63", "500–1000 DM"], ["A64", "понад 1000 DM"], ["A65", "невідомо / немає"]]],
    employment: ["Стаж на останньому місці", [["A71", "безробітний"], ["A72", "до 1 року"], ["A73", "1–4 роки"], ["A74", "4–7 років"], ["A75", "понад 7 років"]]],
    other_debtors: ["Інші боржники/поручителі", [["A101", "немає"], ["A102", "співпозичальник"], ["A103", "поручитель"]]],
    property: ["Майно", [["A121", "нерухомість"], ["A122", "страхування життя / ощадна угода"], ["A123", "автомобіль чи інше"], ["A124", "майна немає"]]],
    other_plans: ["Інші розстрочки", [["A141", "банк"], ["A142", "магазини"], ["A143", "немає"]]],
    housing: ["Житло", [["A151", "оренда"], ["A152", "власне"], ["A153", "безкоштовне"]]],
    job: ["Робота", [["A171", "безробітний / некваліфікований нерезидент"], ["A172", "некваліфікований резидент"], ["A173", "кваліфікований працівник"], ["A174", "керівник / висококваліфікований"]]],
    telephone: ["Телефон", [["A191", "немає"], ["A192", "є"]]],
  };
  const NUMF = { duration: ["Строк кредиту, міс.", 1, 72], credit_amount: ["Сума кредиту, DM", 100, 60000], installment_rate: ["Частка платежу в доході (1–4)", 1, 4],
    residence_since: ["Років на місці проживання (1–4)", 1, 4], age: ["Вік, років", 18, 100], existing_credits: ["Наявних кредитів", 0, 10], num_dependents: ["Утриманців", 0, 10] };
  const ORDER = ["checking_status", "duration", "credit_history", "purpose", "credit_amount", "savings", "employment", "installment_rate", "other_debtors",
    "residence_since", "property", "age", "other_plans", "housing", "existing_credits", "job", "num_dependents", "telephone"];
  const GOOD = { checking_status: "A14", duration: 12, credit_history: "A32", purpose: "A43", credit_amount: 1500, savings: "A62", employment: "A74", installment_rate: 2,
    other_debtors: "A101", residence_since: 3, property: "A121", age: 41, other_plans: "A143", housing: "A152", existing_credits: 1, job: "A173", num_dependents: 1, telephone: "A192" };
  const RISKY = { ...GOOD, checking_status: "A11", duration: 48, credit_amount: 9000, savings: "A61", employment: "A72", age: 23, property: "A124", housing: "A151" };

  let provider, signer, account, chainId, book, registry, reputation, dep, chainName;
  let myPage = 0, auPage = 0, lastDecisionHash = null; const PAGE = 5;
  const seen = new Set();

  const short = (a) => a ? a.slice(0, 6) + "…" + a.slice(-4) : "";
  const fmtEth = (w) => { const s = ethers.formatEther(w); return s.includes(".") ? s.replace(/0+$/, "").replace(/\.$/, "") : s; };
  const pct = (bps) => (Number(bps) / 100).toFixed(2).replace(".", ",") + " %";
  const when = (ts) => Number(ts) ? new Date(Number(ts) * 1000).toLocaleString("uk-UA") : "—";
  const txLink = (h) => EXPLORER[chainId] ? `<a href="${EXPLORER[chainId]}${h}" target="_blank">${h.slice(0, 12)}…</a>` : `<span class="mono">${h.slice(0, 18)}…</span>`;
  const notice = (html, kind) => { const n = $("notice"); n.classList.toggle("hidden", !html); n.innerHTML = html || ""; n.style.borderColor = kind === "bad" ? "var(--bad)" : "var(--warn)"; };
  const log = (t) => { const d = document.createElement("div"); d.textContent = new Date().toLocaleTimeString("uk-UA") + "  " + t; $("log").prepend(d); };

  function decodeErr(e) {
    const data = e?.data?.data || e?.data || e?.info?.error?.data || e?.error?.data;
    if (typeof data === "string" && data.startsWith("0x") && book) {
      try { const p = book.interface.parseError(data); if (p) { let m = ERR[p.name] || p.name; if (p.name === "WrongAmount") m += ` Потрібно ${fmtEth(p.args[0])} ETH, надіслано ${fmtEth(p.args[1])} ETH.`; return m; } } catch {}
    }
    const msg = e?.shortMessage || e?.reason || e?.message || String(e);
    if (e?.code === "ACTION_REJECTED" || e?.code === 4001) return "Ви відхилили транзакцію у гаманці.";
    for (const k of Object.keys(ERR)) if (String(msg).includes(k)) return ERR[k];
    return msg.slice(0, 240);
  }

  async function send(label, fn) {
    const s = $("txStatus");
    try {
      s.className = "tx-pending"; s.textContent = `${label}: очікуємо підтвердження у гаманці…`;
      const tx = await fn();
      s.textContent = `${label}: надіслано (${tx.hash.slice(0, 12)}…), чекаємо підтвердження в блоці…`;
      const rc = await tx.wait();
      s.className = "tx-ok"; s.innerHTML = `${label}: підтверджено в блоці ${rc.blockNumber}, tx ${rc.hash}`;
      log(`✔ ${label} (блок ${rc.blockNumber})`);
      await refresh();
      return rc;
    } catch (e) {
      s.className = "tx-err"; s.textContent = `${label}: помилка. ${decodeErr(e)}`;
      log(`✖ ${label}: ${decodeErr(e)}`);
    }
  }

  // ------------------------------------------------------------------ підключення
  async function connect() {
    if (!window.ethereum) { notice("MetaMask не знайдено. Встановіть розширення або відкрийте сторінку з параметром ?mock=1 (режим розробки).", "bad"); return; }
    try {
      provider = new ethers.BrowserProvider(window.ethereum);
      const accts = await provider.send("eth_requestAccounts", []);
      account = ethers.getAddress(accts[0]);
      signer = await provider.getSigner(account);
      await setupContracts();
    } catch (e) { notice("Не вдалося підключитись: " + decodeErr(e), "bad"); }
  }

  async function setupContracts() {
    chainId = Number((await provider.getNetwork()).chainId);
    $("acct").textContent = short(account);
    chainName = SUPPORTED[chainId];
    const ok = chainName && window.DEPLOYMENTS && window.DEPLOYMENTS[chainId];
    $("netBadge").className = "badge " + (ok ? "b-net-ok" : "b-net-bad");
    $("netBadge").textContent = ok ? `мережа: ${chainName} (${chainId})` : `невірна мережа (${chainId})`;
    if (!ok) {
      notice(`Підключена мережа з chainId ${chainId} не підтримується. Перемкніться на <b>Sepolia</b> (11155111) або локальну Hardhat (31337).
        <button id="btnSwitch" style="margin-left:10px">Перемкнути на Sepolia</button>`, "bad");
      $("btnSwitch").onclick = async () => { try { await window.ethereum.request({ method: "wallet_switchEthereumChain", params: [{ chainId: "0x" + (11155111).toString(16) }] }); } catch (e) { notice(decodeErr(e), "bad"); } };
      book = registry = reputation = null; render();
      return;
    }
    notice("");
    dep = window.DEPLOYMENTS[chainId];
    book = new ethers.Contract(dep.LoanBook, window.ABI.book, signer);
    registry = new ethers.Contract(dep.ModelRegistry, window.ABI.registry, signer);
    reputation = new ethers.Contract(dep.BorrowerReputation, window.ABI.reputation, signer);
    subscribe();
    await refresh();
  }

  function subscribe() {
    book.removeAllListeners();
    const on = (name, f) => book.on(name, (...args) => {
      const ev = args[args.length - 1]; const key = ev.log.transactionHash + ":" + ev.log.index;
      if (seen.has(key)) return; seen.add(key); f(...args.slice(0, -1)); refresh();
    });
    on("LoanRequested", (id, b, p) => log(`Подія LoanRequested: заявка #${id} від ${short(b)} на ${fmtEth(p)} ETH`));
    on("LoanScored", (id, pd, v, h, ok, rate) => log(`Подія LoanScored: #${id}, pd ${pct(pd)}, ${ok ? "схвалено, ставка " + pct(rate) : "відхилено"}`));
    on("LoanFunded", (id, l) => log(`Подія LoanFunded: #${id} профінансовано ${short(l)}`));
    on("LoanRepaid", (id) => log(`Подія LoanRepaid: #${id} погашено`));
    on("LoanDefaulted", (id) => log(`Подія LoanDefaulted: #${id} прострочено`));
    on("LoanCancelled", (id) => log(`Подія LoanCancelled: #${id} скасовано`));
    on("OracleReplaced", (o, n) => log(`Подія OracleReplaced: ${short(o)} → ${short(n)}`));
  }

  // ------------------------------------------------------------------ читання стану
  async function loansPage(offset, limit) { return book.getLoans(offset, limit); }
  async function allLoans() {
    const n = Number(await book.loanCount()); const out = [];
    for (let o = 0; o < n; o += 50) { const p = await book.getLoans(o, 50); p.forEach((l, i) => out.push({ id: o + i + 1, l })); }
    return out;
  }

  const loanHtml = (id, l, extra = "") => `<div class="loan"><div class="row" style="justify-content:space-between"><div><b>Позика #${id}</b> · ${fmtEth(l.principal)} ETH · ${l.durationDays} дн.
      <span class="badge st-${l.state}">${STATE[Number(l.state)]}</span></div><div class="row">${extra}</div></div>
      <div class="small muted" style="margin-top:3px">позичальник ${short(l.borrower)} · подано ${when(l.requestedAt)}${Number(l.scoredAt) ? ` · pd ${pct(l.pdBps)} · ставка ${pct(l.rateBps)}` : ""}${l.lender !== ethers.ZeroAddress ? ` · кредитор ${short(l.lender)}` : ""}</div></div>`;

  async function refresh() {
    if (!book) { render(); return; }
    try {
      const [paused, isAdmin, isOracle] = await Promise.all([book.paused(), book.hasRole(ethers.ZeroHash, account), book.hasRole(ethers.id("ORACLE_ROLE"), account)]);
      const role = isAdmin ? "адміністратор" : isOracle ? "оракул" : "користувач";
      $("roleBadge").textContent = role;
      const bal = await provider.getBalance(account); const pend = await book.pending(account);
      $("btnRequest").disabled = paused;
      // мої позики (позичальник)
      const cnt = Number(await book.borrowerLoanCount(account));
      $("myCount").textContent = `(${cnt})`;
      const ids = await book.getBorrowerLoans(account, myPage * PAGE, PAGE);
      $("myPage").textContent = cnt ? `сторінка ${myPage + 1} з ${Math.ceil(cnt / PAGE)}` : "";
      let html = `<div class="small muted" style="margin-bottom:8px">Баланс: ${fmtEth(bal)} ETH · до виведення: <b>${fmtEth(pend)} ETH</b> ${paused ? ' · <span class="no">пауза</span>' : ""}</div>`;
      if (!ids.length) html += '<div class="muted small">Заявок ще немає.</div>';
      for (const id of ids) {
        const l = await book.getLoan(id); const b = [];
        if (l.state === 1n || l.state === 2n) b.push(`<button class="sec" data-act="cancel" data-id="${id}">Скасувати</button>`);
        if (l.state === 5n) { const due = await book.repayAmountOf(id); b.push(`<button data-act="repay" data-id="${id}" data-due="${due}">Погасити ${fmtEth(due)} ETH</button>`); }
        b.push(`<button class="sec" data-act="view" data-id="${id}">Рішення моделі</button>`);
        html += loanHtml(id, l, b.join(""));
      }
      $("myLoans").innerHTML = html;
      $("btnWithdraw").disabled = pend === 0n;
      // кредитор
      const all = await allLoans();
      const appr = all.filter((x) => x.l.state === 2n);
      $("approved").innerHTML = appr.length ? (await Promise.all(appr.map(async ({ id, l }) => {
        const due = await book.repayAmountOf(id);
        return loanHtml(id, l, `<span class="small muted">повернуть ${fmtEth(due)} ETH</span><button data-act="fund" data-id="${id}" data-amt="${l.principal}" ${l.borrower === account ? "disabled" : ""}>Профінансувати ${fmtEth(l.principal)} ETH</button><button class="sec" data-act="view" data-id="${id}">Рішення моделі</button>`);
      }))).join("") : '<div class="muted small">Схвалених позик, що чекають, немає.</div>';
      const mine = all.filter((x) => x.l.lender === account);
      $("lent").innerHTML = mine.length ? mine.map(({ id, l }) => loanHtml(id, l, l.state === 5n ? `<button class="sec" data-act="default" data-id="${id}">Оголосити дефолт</button>` : "")).join("") : '<div class="muted small">Ви ще нікого не фінансували.</div>';
      $("btnLWithdraw").disabled = pend === 0n;
      // аудит
      const per = 8, total = all.length; const rows = all.slice().reverse().slice(auPage * per, auPage * per + per);
      $("auCount").textContent = `(${total} позик)`; $("auPage").textContent = total ? `сторінка ${auPage + 1} з ${Math.ceil(total / per)}` : "";
      const names = await modelNames();
      $("audit").innerHTML = `<table><tr><th>#</th><th>Стан</th><th>pd</th><th>Рішення</th><th>Версія моделі</th><th>Хеш вхідних даних</th><th>Час оцінки</th></tr>` +
        rows.map(({ id, l }) => `<tr><td>${id}</td><td><span class="badge st-${l.state}">${STATE[Number(l.state)]}</span></td><td>${Number(l.scoredAt) ? pct(l.pdBps) : "—"}</td>
          <td>${Number(l.scoredAt) ? (l.state === 3n ? "відхилено" : "схвалено, ставка " + pct(l.rateBps)) : "—"}</td><td>${Number(l.scoredAt) ? (names[l.modelVersion] || short(l.modelVersion)) : "—"}</td>
          <td class="mono">${Number(l.scoredAt) ? l.inputHash.slice(0, 18) + "…" : "—"}</td><td>${when(l.scoredAt)}</td></tr>`).join("") + "</table>";
      await renderModels(names);
      // адмін
      $("pauseState").innerHTML = paused ? '<span class="no">Система на паузі</span>' : '<span class="ok">Система працює</span>';
      $("btnPause").disabled = paused || !(await book.hasRole(ethers.id("PAUSER_ROLE"), account));
      $("btnUnpause").disabled = !paused || !(await book.hasRole(ethers.id("PAUSER_ROLE"), account));
      $("roles").innerHTML = `Ваша адреса <span class="mono">${account}</span>: ${isAdmin ? "DEFAULT_ADMIN, " : ""}${isOracle ? "ORACLE" : "без службових ролей"}.<br>Контракти: LoanBook <span class="mono">${dep.LoanBook}</span>`;
    } catch (e) { log("помилка читання: " + decodeErr(e)); }
  }

  let _names = null;
  async function modelNames() {
    const ids = await registry.getVersionIds(0, 50); const out = {};
    for (const id of ids) out[id] = (await registry.getVersion(id)).name;
    _names = out; return out;
  }
  async function renderModels(names) {
    const ids = await registry.getVersionIds(0, 50); let h = "<table><tr><th>Версія</th><th>Поріг схвалення</th><th>Хеш файлу моделі</th><th>Хеш картки</th><th>Активна</th></tr>";
    for (const id of ids) { const v = await registry.getVersion(id); h += `<tr><td>${v.name}</td><td>pd ≤ ${pct(v.thresholdBps)}</td><td class="mono">${v.modelHash.slice(0, 18)}…</td><td class="mono">${v.cardHash.slice(0, 18)}…</td><td>${v.active ? "так" : "ні"}</td></tr>`; }
    $("models").innerHTML = h + "</table>";
  }

  // ------------------------------------------------------------------ екран «Рішення моделі»
  async function showDecision(id) {
    $("dId").value = id; setTab("decision");
    const box = $("decisionBox"); box.innerHTML = "Завантаження…";
    try {
      const l = await book.getLoan(id); const names = await modelNames();
      let h = `<div class="grid2"><div><h2>Позика #${id}</h2>${loanHtml(id, l).replace('class="loan"', 'class="loan" style="border:0;padding:0"')}`;
      if (!Number(l.scoredAt)) h += '<p class="muted">Оракул ще не записав результат моделі.</p>';
      else {
        const th = Number(await registry.thresholdOf(l.modelVersion)); const pd = Number(l.pdBps);
        const conf = l.state === 3n ? pd : 10000 - pd;
        h += `<table><tr><th>Результат</th><td><b class="${l.state === 3n ? "no" : "ok"}">${l.state === 3n ? "ВІДХИЛЕНО" : "СХВАЛЕНО"}</b></td></tr>
          <tr><th>Ймовірність дефолту</th><td>${pct(pd)} (поріг схвалення ${pct(th)})</td></tr>
          <tr><th>Упевненість у рішенні</th><td>${pct(conf)}</td></tr>
          <tr><th>Версія моделі</th><td>${names[l.modelVersion] || short(l.modelVersion)}</td></tr>
          <tr><th>Хеш вхідних даних</th><td class="mono">${l.inputHash}</td></tr>
          <tr><th>Хеш анкети (у ланцюгу)</th><td class="mono">${l.featuresHash}</td></tr></table>`;
      }
      h += "</div><div>";
      const r = await fetch(`${API}/decisions/${id}?chain=${chainName}`);
      if (r.ok) {
        const d = await r.json(); lastDecisionHash = l.featuresHash;
        if (d.status !== "scored") h += `<h2>Рішення не ухвалено</h2><p class="no">${d.note}</p>`;
        else {
          h += `<h2>Головні чинники рішення</h2><div class="small muted" style="margin-bottom:4px">Зміна ймовірності дефолту, п.п., якщо замінити ознаку «типовим» значенням (червоні підвищують ризик).</div>`;
          const mx = Math.max(...d.factors.map((f) => Math.abs(f.effect_pp)), 0.01);
          for (const f of d.factors) { const w = (Math.abs(f.effect_pp) / mx) * 50; const pos = f.effect_pp > 0;
            h += `<div class="fbar"><div class="nm">${f.feature} = ${f.value}</div><div class="bw"><i style="${pos ? "left:50%" : `left:${50 - w}%`};width:${w}%;background:${pos ? "var(--bad)" : "var(--ok)"}"></i></div><div style="width:64px;text-align:right">${f.effect_pp > 0 ? "+" : ""}${f.effect_pp}</div></div>`; }
          h += `<p class="small">Транзакція оцінки: ${txLink(d.tx_hash)}</p>`;
        }
      } else h += '<p class="muted">Пояснення рішення на сервері не знайдено.</p>';
      h += `<h2 style="margin-top:14px">Перевірка цілісності анкети</h2><div class="row"><button id="btnVerify" class="sec">Перевірити хеш анкети</button>${window.ethereum?.isMock ? '<button id="btnTamper" class="sec">[DEV] підмінити анкету на сервері</button>' : ""}</div><div id="verifyOut" class="small" style="margin-top:6px"></div></div></div>`;
      box.innerHTML = h;
      $("btnVerify").onclick = async () => {
        const v = await fetch(`${API}/verify/${l.featuresHash}`);
        if (!v.ok) { $("verifyOut").innerHTML = '<span class="no">Анкету на сервері не знайдено (можливо, видалено на вимогу суб’єкта даних).</span>'; return; }
        const j = await v.json();
        $("verifyOut").innerHTML = `Хеш у ланцюгу: <span class="mono">${l.featuresHash.slice(0, 22)}…</span><br>Хеш збереженої анкети: <span class="mono">${j.recomputed.slice(0, 22)}…</span><br>` +
          (j.match && j.recomputed.toLowerCase() === l.featuresHash.toLowerCase() ? '<span class="ok">✔ Збігаються: анкету не змінено.</span>' : '<span class="no">✖ НЕ збігаються: анкету на сервері підмінено!</span>');
      };
      if ($("btnTamper")) $("btnTamper").onclick = async () => { await fetch(`${API}/dev/tamper/${l.featuresHash}`, { method: "POST" }); log("[DEV] анкету на сервері змінено"); $("btnVerify").click(); };
    } catch (e) { box.innerHTML = `<span class="no">${decodeErr(e)}</span>`; }
  }

  // ------------------------------------------------------------------ форма анкети
  function buildForm() {
    let h = "";
    for (const f of ORDER) {
      if (CAT[f]) h += `<div><label>${CAT[f][0]}</label><select id="f_${f}">${CAT[f][1].map(([c, t]) => `<option value="${c}">${c}: ${t}</option>`).join("")}</select></div>`;
      else h += `<div><label>${NUMF[f][0]}</label><input id="f_${f}" type="number" min="${NUMF[f][1]}" max="${NUMF[f][2]}"></div>`;
    }
    $("form").innerHTML = h;
  }
  const fillForm = (o) => ORDER.forEach((f) => { $("f_" + f).value = o[f]; });
  const readForm = () => Object.fromEntries(ORDER.map((f) => [f, CAT[f] ? $("f_" + f).value : Number($("f_" + f).value)]));

  async function submitRequest() {
    const app = readForm(); const s = $("txStatus");
    s.className = "tx-pending"; s.textContent = "Збереження анкети на сервері…";
    let hash;
    try {
      const r = await fetch(`${API}/applications`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(app) });
      const j = await r.json();
      if (!r.ok) { s.className = "tx-err"; s.textContent = "Анкету відхилено сервером: " + (Array.isArray(j.detail) ? j.detail.join("; ") : j.detail); log("✖ анкету відхилено: " + (Array.isArray(j.detail) ? j.detail.join("; ") : j.detail)); return; }
      hash = j.hash;
    } catch (e) { s.className = "tx-err"; s.textContent = "Сервер API недоступний. Заявку не подано, дані не втрачено."; return; }
    const amt = ethers.parseEther($("fAmt").value || "0"); const days = Number($("fDays").value || 0);
    await send("Подання заявки", () => book.requestLoan(amt, days, hash));
  }

  // ------------------------------------------------------------------ керування інтерфейсом
  function setTab(t) {
    document.querySelectorAll(".tab").forEach((e) => e.classList.add("hidden")); $("tab-" + t).classList.remove("hidden");
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === t));
  }
  function render() { /* до підключення порожньо */ }

  document.addEventListener("click", (ev) => {
    const b = ev.target.closest("button[data-act]"); if (!b) return; const id = Number(b.dataset.id);
    if (b.dataset.act === "cancel") send(`Скасування #${id}`, () => book.cancel(id));
    if (b.dataset.act === "repay") send(`Погашення #${id}`, () => book.repay(id, { value: BigInt(b.dataset.due) }));
    if (b.dataset.act === "fund") send(`Фінансування #${id}`, () => book.fund(id, { value: BigInt(b.dataset.amt) }));
    if (b.dataset.act === "default") send(`Оголошення дефолту #${id}`, () => book.markDefault(id));
    if (b.dataset.act === "view") showDecision(id);
  });
  window.addEventListener("DOMContentLoaded", () => {
    buildForm(); fillForm(GOOD);
    document.querySelectorAll("#tabs button").forEach((b) => (b.onclick = () => setTab(b.dataset.tab)));
    $("btnConnect").onclick = connect;
    $("presetGood").onclick = () => fillForm(GOOD); $("presetRisky").onclick = () => fillForm(RISKY);
    $("presetBad").onclick = () => { fillForm(GOOD); $("f_age").value = 200; };
    $("btnRequest").onclick = submitRequest;
    $("btnWithdraw").onclick = $("btnLWithdraw").onclick = () => send("Виведення коштів", () => book.withdraw());
    $("btnDecision").onclick = () => showDecision(Number($("dId").value));
    $("btnPause").onclick = () => send("Аварійна пауза", () => book.pause());
    $("btnUnpause").onclick = () => send("Зняття паузи", () => book.unpause());
    $("btnOracle").onclick = async () => {
      const n = $("newOracle").value.trim();
      const lg = await book.queryFilter(book.filters.OracleReplaced);
      const old = lg.length ? lg[lg.length - 1].args[1] : dep.oracle;
      send("Заміна оракула", () => book.replaceOracle(old, n));
    };
    $("myPrev").onclick = () => { if (myPage > 0) { myPage--; refresh(); } }; $("myNext").onclick = () => { myPage++; refresh(); };
    $("auPrev").onclick = () => { if (auPage > 0) { auPage--; refresh(); } }; $("auNext").onclick = () => { auPage++; refresh(); };
    if (window.ethereum) {
      window.ethereum.on?.("accountsChanged", async () => { try { await connect(); } catch {} });
      window.ethereum.on?.("chainChanged", () => location.reload());
    }
    window.addEventListener("timeskip", () => refresh());
    if (new URLSearchParams(location.search).get("mock")) setTimeout(connect, 600);
  });
})();
