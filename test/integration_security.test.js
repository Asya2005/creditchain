const { expect } = require("chai");
const { ethers } = require("hardhat");
const { time } = require("@nomicfoundation/hardhat-network-helpers");
const { ETH, DAY, S, sha, VERSION, deployAll, request, scored, funded } = require("./helpers");

describe("Інтеграційні сценарії (три контракти разом)", () => {
  it("успішний шлях: заявка → оцінка → фінансування → виведення → погашення → виведення", async () => {
    const c = await deployAll();
    const id = await request(c.book, c.borrower, ETH(2), 60);
    await c.book.connect(c.oracle).submitScore(id, 800, VERSION, sha("vec"));
    await c.book.connect(c.lender).fund(id, { value: ETH(2) });
    await c.book.connect(c.borrower).withdraw();
    await time.increase(40 * DAY);
    const due = await c.book.repayAmountOf(id);
    await c.book.connect(c.borrower).repay(id, { value: due, });
    await c.book.connect(c.lender).withdraw();
    const l = await c.book.getLoan(id);
    expect(l.state).to.equal(S.Repaid);
    expect(due).to.be.gt(ETH(2));
    expect((await c.reputation.getRecord(c.borrower.address)).repaid).to.equal(1n);
  });

  it("шлях дефолту: кредитор не отримує нічого, у репутації дефолт", async () => {
    const c = await deployAll();
    const id = await funded(c);
    await time.increase(34 * DAY);
    await c.book.markDefault(id);
    expect(await c.book.pending(c.lender.address)).to.equal(0n);
    expect((await c.reputation.getRecord(c.borrower.address)).defaulted).to.equal(1n);
  });

  it("шлях відмови: висока ймовірність дефолту → Rejected, гроші не рухаються", async () => {
    const c = await deployAll();
    const id = await request(c.book, c.borrower);
    await c.book.connect(c.oracle).submitScore(id, 7000, VERSION, sha("vec"));
    expect((await c.book.getLoan(id)).state).to.equal(S.Rejected);
    expect(await ethers.provider.getBalance(await c.book.getAddress())).to.equal(0n);
  });

  it("версію моделі й хеш входу можна прочитати з ланцюга через роки (аудит)", async () => {
    const c = await deployAll();
    const id = await scored(c);
    const l = await c.book.getLoan(id);
    const v = await c.registry.getVersion(l.modelVersion);
    expect(v.modelHash).to.equal(sha("model-file"));
    expect(l.inputHash).to.equal(sha("vector-" + id));
  });

  it("менша ймовірність дефолту дає меншу ставку", async () => {
    const c = await deployAll();
    const a = await scored(c, 500);
    const b = await request(c.book, c.other, ETH(1), 30, sha("o"));
    await c.book.connect(c.oracle).submitScore(b, 3500, VERSION, sha("w"));
    expect((await c.book.getLoan(a)).rateBps).to.be.lt((await c.book.getLoan(b)).rateBps);
  });
});

describe("Цілісність позаланцюгових даних", () => {
  const application = { age: 35, duration: 24, amount: 3000, purpose: "A43" };
  const canon = (o) => JSON.stringify(o, Object.keys(o).sort());

  it("справжня анкета проходить перевірку хешу, підмінена ні", async () => {
    const c = await deployAll();
    const h = sha(canon(application));
    await c.book.connect(c.borrower).requestLoan(ETH(1), 30, h);
    const onchain = (await c.book.getLoan(1)).featuresHash;
    expect(sha(canon(application))).to.equal(onchain);
    expect(sha(canon({ ...application, amount: 300 }))).to.not.equal(onchain);
  });
});

describe("Безпека: повторний вхід і ETH-отримувачі", () => {
  it("атакувальник, що повторно викликає withdraw() у receive(), не виводить більше свого", async () => {
    const c = await deployAll();
    const att = await (await ethers.getContractFactory("WithdrawAttacker")).deploy(await c.book.getAddress());
    // чужий пул: інший позичальник теж має кошти у контракті
    await funded(c, 1500, ETH(3), 30);
    const id = (await (async () => { await att.request(ETH(1), sha("att")); return await c.book.loanCount(); })());
    await c.book.connect(c.oracle).submitScore(id, 1000, VERSION, sha("vv"));
    await c.book.connect(c.lender2).fund(id, { value: ETH(1) });
    const before = await ethers.provider.getBalance(await c.book.getAddress());
    await att.attack(); // receive() пробує зайти повторно
    expect(await att.reentries()).to.equal(1n);
    expect(await att.lastReentryFailed()).to.equal(true); // повторний вхід заблоковано (nonReentrant)
    // вивелась рівно власна сума атакувальника, чужі кошти (3 ETH пулу) не зачеплено
    expect(await ethers.provider.getBalance(await c.book.getAddress())).to.equal(before - ETH(1));
    expect(await ethers.provider.getBalance(await att.getAddress())).to.equal(ETH(1));
    expect(await c.book.pending(await att.getAddress())).to.equal(0n);
  });

  it("позичальник-контракт без receive(): withdraw() відкочується з TransferFailed, борг лишається", async () => {
    const c = await deployAll();
    const rej = await (await ethers.getContractFactory("Rejecter")).deploy();
    await rej.request(await c.book.getAddress(), ETH(1), sha("rej"));
    await c.book.connect(c.oracle).submitScore(1, 1000, VERSION, sha("v"));
    await c.book.connect(c.lender).fund(1, { value: ETH(1) });
    await expect(rej.withdrawFrom(await c.book.getAddress())).to.be.revertedWithCustomError(c.book, "TransferFailed");
    expect(await c.book.pending(await rej.getAddress())).to.equal(ETH(1));
  });

  it("надсилання ETH напряму в контракт відхиляється (немає receive/fallback)", async () => {
    const c = await deployAll();
    await expect(c.stranger.sendTransaction({ to: await c.book.getAddress(), value: 1n })).to.be.reverted;
  });
});

// Інваріанти й випадкове тестування: детермінований генератор, кілька «зерен».
function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 2 ** 32); }

describe("Випадкове тестування з інваріантами (fuzz)", function () {
  this.timeout(240000);
  for (const seed of [1, 7, 42, 2024, 31337]) {
    it(`зерно ${seed}: 80 випадкових дій, 4 інваріанти після кожної`, async () => {
      const c = await deployAll();
      const users = [c.borrower, c.other, c.lender, c.lender2, c.stranger];
      const r = rng(seed);
      const pick = (a) => a[Math.floor(r() * a.length)];
      const bookAddr = await c.book.getAddress();
      let n = 0;
      const checkInvariants = async () => {
        const count = Number(await c.book.loanCount());
        let sumPending = 0n;
        for (const u of users) sumPending += await c.book.pending(u.address);
        // I1: баланс контракту дорівнює сумі зобов'язань (pull payments)
        expect(await ethers.provider.getBalance(bookAddr)).to.equal(await c.book.totalPending());
        // I2: totalPending дорівнює сумі pending усіх акаунтів
        expect(sumPending).to.equal(await c.book.totalPending());
        const rep = {}; const open = {};
        for (let id = 1; id <= count; id++) {
          const l = await c.book.getLoan(id);
          // I3: стан завжди у множині дозволених, а після Requested є borrower
          expect(l.state).to.be.within(1n, 7n);
          if (l.state === S.Repaid) rep[l.borrower] = (rep[l.borrower] || 0) + 1;
          if (l.state === S.Defaulted) rep[l.borrower + "d"] = (rep[l.borrower + "d"] || 0) + 1;
          if (l.state === S.Requested || l.state === S.Approved) open[l.borrower] = (open[l.borrower] || 0) + 1;
        }
        for (const u of users) {
          const rec = await c.reputation.getRecord(u.address);
          // I4: лічильники репутації збігаються з кількістю погашених і прострочених позик; лічильник відкритих заявок точний
          expect(Number(rec.repaid)).to.equal(rep[u.address] || 0);
          expect(Number(rec.defaulted)).to.equal(rep[u.address + "d"] || 0);
          expect(Number(await c.book.openRequests(u.address))).to.equal(open[u.address] || 0);
        }
      };
      for (let step = 0; step < 80; step++) {
        const count = Number(await c.book.loanCount());
        const id = count ? 1 + Math.floor(r() * count) : 1;
        const u = pick(users);
        const action = Math.floor(r() * 9);
        try {
          if (action === 0 || count === 0) await c.book.connect(u).requestLoan(ETH(0.1 + Math.floor(r() * 5) / 10), 7 + Math.floor(r() * 60), sha("f" + seed + "-" + n++));
          else if (action === 1) await c.book.connect(c.oracle).submitScore(id, Math.floor(r() * 8000), VERSION, sha("i" + n++));
          else if (action === 2) { const l = await c.book.getLoan(id); await c.book.connect(u).fund(id, { value: l.principal }); }
          else if (action === 3) await c.book.connect(u).repay(id, { value: await c.book.repayAmountOf(id) });
          else if (action === 4) await c.book.connect(u).withdraw();
          else if (action === 5) await c.book.connect(u).cancel(id);
          else if (action === 6) await c.book.connect(u).markDefault(id);
          else await time.increase(Math.floor(r() * 12 * DAY));
        } catch (e) { /* недозволені дії мають відкочуватися, інваріанти повинні вціліти */ }
        await checkInvariants();
      }
    });
  }
});
