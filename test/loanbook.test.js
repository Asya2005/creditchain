const { expect } = require("chai");
const { ethers } = require("hardhat");
const { time } = require("@nomicfoundation/hardhat-network-helpers");
const { ETH, DAY, S, sha, VERSION, VERSION2, deployAll, request, scored, funded } = require("./helpers");

const interest = (p, rate, days) => (p * BigInt(rate) * BigInt(days)) / (365n * 10000n);

describe("LoanBook: заявка (requestLoan)", () => {
  let c;
  beforeEach(async () => { c = await deployAll(); });

  it("створює заявку у стані Requested і подає подію", async () => {
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 30, sha("a")))
      .to.emit(c.book, "LoanRequested").withArgs(1, c.borrower.address, ETH(1), 30, sha("a"));
    const l = await c.book.getLoan(1);
    expect(l.state).to.equal(S.Requested);
    expect(l.borrower).to.equal(c.borrower.address);
    expect(l.featuresHash).to.equal(sha("a"));
    expect(await c.book.loanCount()).to.equal(1n);
    expect(await c.book.openRequests(c.borrower.address)).to.equal(1n);
  });

  it("відхиляє суму поза межами", async () => {
    await expect(c.book.connect(c.borrower).requestLoan(ETH(0.00001), 30, sha("a"))).to.be.revertedWithCustomError(c.book, "InvalidPrincipal");
    await expect(c.book.connect(c.borrower).requestLoan(ETH(11), 30, sha("a"))).to.be.revertedWithCustomError(c.book, "InvalidPrincipal");
  });

  it("відхиляє строк поза межами", async () => {
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 6, sha("a"))).to.be.revertedWithCustomError(c.book, "InvalidDuration").withArgs(6);
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 181, sha("a"))).to.be.revertedWithCustomError(c.book, "InvalidDuration");
  });

  it("відхиляє нульовий хеш анкети", async () => {
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 30, ethers.ZeroHash)).to.be.revertedWithCustomError(c.book, "EmptyHash");
  });

  it("обмежує кількість відкритих заявок трьома", async () => {
    for (let i = 0; i < 3; i++) await request(c.book, c.borrower, ETH(1), 30, sha("f" + i));
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 30, sha("f4"))).to.be.revertedWithCustomError(c.book, "TooManyOpenRequests");
    // інший користувач не заблокований
    await expect(c.book.connect(c.other).requestLoan(ETH(1), 30, sha("g"))).to.emit(c.book, "LoanRequested");
  });

  it("читання неіснуючої позики дає LoanNotFound", async () => {
    await expect(c.book.getLoan(0)).to.be.revertedWithCustomError(c.book, "LoanNotFound");
    await expect(c.book.getLoan(5)).to.be.revertedWithCustomError(c.book, "LoanNotFound").withArgs(5);
  });
});

describe("LoanBook: оцінка оракула (submitScore)", () => {
  let c, id;
  beforeEach(async () => { c = await deployAll(); id = await request(c.book, c.borrower); });

  it("схвалює заявку, якщо ймовірність дефолту не вище порогу", async () => {
    const h = sha("vec");
    await expect(c.book.connect(c.oracle).submitScore(id, 1500, VERSION, h))
      .to.emit(c.book, "LoanScored").withArgs(id, 1500, VERSION, h, true, 3500);
    const l = await c.book.getLoan(id);
    expect(l.state).to.equal(S.Approved);
    expect(l.pdBps).to.equal(1500n);
    expect(l.rateBps).to.equal(3500n);
    expect(l.modelVersion).to.equal(VERSION);
    expect(l.inputHash).to.equal(h);
    expect(await c.book.repayAmountOf(id)).to.equal(ETH(1) + interest(ETH(1), 3500, 30));
  });

  it("межа порогу вмикається: pd = 4000 схвалюється, 4001 відхиляється", async () => {
    await c.book.connect(c.oracle).submitScore(id, 4000, VERSION, sha("v"));
    expect((await c.book.getLoan(id)).state).to.equal(S.Approved);
    const id2 = await request(c.book, c.other, ETH(1), 30, sha("z"));
    await c.book.connect(c.oracle).submitScore(id2, 4001, VERSION, sha("v2"));
    expect((await c.book.getLoan(id2)).state).to.equal(S.Rejected);
  });

  it("відхилена заявка звільняє слот відкритих заявок", async () => {
    await c.book.connect(c.oracle).submitScore(id, 9000, VERSION, sha("v"));
    expect(await c.book.openRequests(c.borrower.address)).to.equal(0n);
  });

  it("не дозволяє викликати без ролі оракула", async () => {
    await expect(c.book.connect(c.stranger).submitScore(id, 100, VERSION, sha("v")))
      .to.be.revertedWithCustomError(c.book, "AccessControlUnauthorizedAccount");
    await expect(c.book.connect(c.borrower).submitScore(id, 100, VERSION, sha("v")))
      .to.be.revertedWithCustomError(c.book, "AccessControlUnauthorizedAccount");
  });

  it("не дозволяє повторну оцінку (недозволений перехід стану)", async () => {
    await c.book.connect(c.oracle).submitScore(id, 1000, VERSION, sha("v"));
    await expect(c.book.connect(c.oracle).submitScore(id, 1000, VERSION, sha("v")))
      .to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id, S.Approved);
  });

  it("відхиляє невідому/вимкнену версію моделі", async () => {
    await expect(c.book.connect(c.oracle).submitScore(id, 1000, VERSION2, sha("v"))).to.be.revertedWithCustomError(c.book, "ModelNotActive");
    await c.registry.setActive(VERSION, false);
    await expect(c.book.connect(c.oracle).submitScore(id, 1000, VERSION, sha("v"))).to.be.revertedWithCustomError(c.book, "ModelNotActive");
  });

  it("відхиляє ймовірність понад 100 % і нульовий хеш входу", async () => {
    await expect(c.book.connect(c.oracle).submitScore(id, 10001, VERSION, sha("v"))).to.be.revertedWithCustomError(c.book, "InvalidProbability");
    await expect(c.book.connect(c.oracle).submitScore(id, 100, VERSION, ethers.ZeroHash)).to.be.revertedWithCustomError(c.book, "EmptyHash");
  });

  it("відхиляє оцінку неіснуючої позики", async () => {
    await expect(c.book.connect(c.oracle).submitScore(99, 100, VERSION, sha("v"))).to.be.revertedWithCustomError(c.book, "LoanNotFound");
  });
});

describe("LoanBook: підписаний результат (EIP-712)", () => {
  let c, id, domain, types;
  beforeEach(async () => {
    c = await deployAll();
    id = await request(c.book, c.borrower);
    domain = { name: "CreditChain", version: "1", chainId: (await ethers.provider.getNetwork()).chainId, verifyingContract: await c.book.getAddress() };
    types = { Score: [
      { name: "loanId", type: "uint256" }, { name: "pdBps", type: "uint256" }, { name: "modelVersion", type: "bytes32" },
      { name: "inputHash", type: "bytes32" }, { name: "deadline", type: "uint256" }] };
  });
  const sign = (signer, v) => signer.signTypedData(domain, types, v);

  it("приймає підпис оракула від будь-якого відправника транзакції", async () => {
    const deadline = (await time.latest()) + 3600;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const sig = await sign(c.oracle, v);
    await expect(c.book.connect(c.stranger).submitScoreSigned(id, 1200, VERSION, sha("v"), deadline, sig)).to.emit(c.book, "LoanScored");
    expect((await c.book.getLoan(id)).state).to.equal(S.Approved);
  });

  it("scoreDigest збігається з підписаними даними", async () => {
    const deadline = (await time.latest()) + 3600;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const digest = await c.book.scoreDigest(id, 1200, VERSION, sha("v"), deadline);
    expect(digest).to.equal(ethers.TypedDataEncoder.hash(domain, types, v));
  });

  it("відхиляє підпис не оракула", async () => {
    const deadline = (await time.latest()) + 3600;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const sig = await sign(c.stranger, v);
    await expect(c.book.submitScoreSigned(id, 1200, VERSION, sha("v"), deadline, sig)).to.be.revertedWithCustomError(c.book, "InvalidSignature");
  });

  it("відхиляє підпис, якщо дані змінено після підпису", async () => {
    const deadline = (await time.latest()) + 3600;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const sig = await sign(c.oracle, v);
    await expect(c.book.submitScoreSigned(id, 100, VERSION, sha("v"), deadline, sig)).to.be.revertedWithCustomError(c.book, "InvalidSignature");
  });

  it("відхиляє прострочений підпис (керування часом)", async () => {
    const deadline = (await time.latest()) + 100;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const sig = await sign(c.oracle, v);
    await time.increase(200);
    await expect(c.book.submitScoreSigned(id, 1200, VERSION, sha("v"), deadline, sig)).to.be.revertedWithCustomError(c.book, "SignatureExpired");
  });

  it("підпис не можна використати двічі (стан уже змінено)", async () => {
    const deadline = (await time.latest()) + 3600;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const sig = await sign(c.oracle, v);
    await c.book.submitScoreSigned(id, 1200, VERSION, sha("v"), deadline, sig);
    await expect(c.book.submitScoreSigned(id, 1200, VERSION, sha("v"), deadline, sig)).to.be.revertedWithCustomError(c.book, "InvalidState");
  });

  it("підпис колишнього оракула перестає діяти після його заміни", async () => {
    const deadline = (await time.latest()) + 3600;
    const v = { loanId: id, pdBps: 1200, modelVersion: VERSION, inputHash: sha("v"), deadline };
    const sig = await sign(c.oracle, v);
    await c.book.replaceOracle(c.oracle.address, c.other.address);
    await expect(c.book.submitScoreSigned(id, 1200, VERSION, sha("v"), deadline, sig)).to.be.revertedWithCustomError(c.book, "InvalidSignature");
  });
});

describe("LoanBook: фінансування (fund)", () => {
  let c, id;
  beforeEach(async () => { c = await deployAll(); id = await scored(c); });

  it("фінансує схвалену позику: ETH іде в pending позичальника", async () => {
    await expect(c.book.connect(c.lender).fund(id, { value: ETH(1) }))
      .to.emit(c.book, "LoanFunded").withArgs(id, c.lender.address, ETH(1));
    const l = await c.book.getLoan(id);
    expect(l.state).to.equal(S.Funded);
    expect(l.lender).to.equal(c.lender.address);
    expect(await c.book.pending(c.borrower.address)).to.equal(ETH(1));
    expect(await ethers.provider.getBalance(await c.book.getAddress())).to.equal(ETH(1));
    expect(await c.book.openRequests(c.borrower.address)).to.equal(0n);
  });

  it("відхиляє неправильну суму", async () => {
    await expect(c.book.connect(c.lender).fund(id, { value: ETH(0.5) })).to.be.revertedWithCustomError(c.book, "WrongAmount").withArgs(ETH(1), ETH(0.5));
  });

  it("не дозволяє позичальнику фінансувати себе", async () => {
    await expect(c.book.connect(c.borrower).fund(id, { value: ETH(1) })).to.be.revertedWithCustomError(c.book, "SelfFunding");
  });

  it("не дозволяє фінансувати заявку, що не схвалена (Requested, Rejected)", async () => {
    const id2 = await request(c.book, c.other, ETH(1), 30, sha("x"));
    await expect(c.book.connect(c.lender).fund(id2, { value: ETH(1) })).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id2, S.Requested);
    await c.book.connect(c.oracle).submitScore(id2, 9000, VERSION, sha("v2"));
    await expect(c.book.connect(c.lender).fund(id2, { value: ETH(1) })).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id2, S.Rejected);
  });

  it("не дозволяє фінансувати двічі", async () => {
    await c.book.connect(c.lender).fund(id, { value: ETH(1) });
    await expect(c.book.connect(c.lender2).fund(id, { value: ETH(1) })).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id, S.Funded);
  });

  it("схвалення втрачає чинність через 7 днів (керування часом)", async () => {
    await time.increase(7 * DAY + 10);
    await expect(c.book.connect(c.lender).fund(id, { value: ETH(1) })).to.be.revertedWithCustomError(c.book, "ApprovalExpired").withArgs(id);
  });

  it("фінансування ще можливе наприкінці строку чинності", async () => {
    await time.increase(7 * DAY - 60);
    await expect(c.book.connect(c.lender).fund(id, { value: ETH(1) })).to.emit(c.book, "LoanFunded");
  });
});

describe("LoanBook: скасування, погашення, дефолт", () => {
  let c;
  beforeEach(async () => { c = await deployAll(); });

  it("позичальник скасовує заявку (Requested → Cancelled)", async () => {
    const id = await request(c.book, c.borrower);
    await expect(c.book.connect(c.borrower).cancel(id)).to.emit(c.book, "LoanCancelled").withArgs(id, c.borrower.address);
    expect((await c.book.getLoan(id)).state).to.equal(S.Cancelled);
    expect(await c.book.openRequests(c.borrower.address)).to.equal(0n);
  });

  it("скасування схваленої позики можливе, профінансованої ні", async () => {
    const id = await scored(c);
    await c.book.connect(c.borrower).cancel(id);
    const id2 = await funded(c);
    await expect(c.book.connect(c.borrower).cancel(id2)).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id2, S.Funded);
  });

  it("скасувати може лише позичальник", async () => {
    const id = await request(c.book, c.borrower);
    await expect(c.book.connect(c.stranger).cancel(id)).to.be.revertedWithCustomError(c.book, "OnlyBorrower");
  });

  it("погашення: точна сума, кредитор отримує pending, у репутації +1", async () => {
    const id = await funded(c);
    const due = await c.book.repayAmountOf(id);
    await expect(c.book.connect(c.borrower).repay(id, { value: due })).to.emit(c.book, "LoanRepaid").withArgs(id, c.borrower.address, due);
    expect((await c.book.getLoan(id)).state).to.equal(S.Repaid);
    expect(await c.book.pending(c.lender.address)).to.equal(due);
    const r = await c.reputation.getRecord(c.borrower.address);
    expect(r.repaid).to.equal(1n);
    expect(r.volumeRepaid).to.equal(ETH(1));
  });

  it("погашення: неправильна сума, чужий відправник, повторне погашення", async () => {
    const id = await funded(c);
    const due = await c.book.repayAmountOf(id);
    await expect(c.book.connect(c.borrower).repay(id, { value: due - 1n })).to.be.revertedWithCustomError(c.book, "WrongAmount");
    await expect(c.book.connect(c.stranger).repay(id, { value: due })).to.be.revertedWithCustomError(c.book, "OnlyBorrower");
    await c.book.connect(c.borrower).repay(id, { value: due });
    await expect(c.book.connect(c.borrower).repay(id, { value: due })).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id, S.Repaid);
  });

  it("погашення після строку неможливе (керування часом)", async () => {
    const id = await funded(c);
    const due = await c.book.repayAmountOf(id);
    await time.increase(30 * DAY + 60);
    await expect(c.book.connect(c.borrower).repay(id, { value: due })).to.be.revertedWithCustomError(c.book, "RepaymentOverdue").withArgs(id);
  });

  it("погасити можна в останню мить строку", async () => {
    const id = await funded(c);
    const due = await c.book.repayAmountOf(id);
    const fundedAt = (await c.book.getLoan(id)).fundedAt;
    await time.setNextBlockTimestamp(fundedAt + BigInt(30 * DAY));
    await expect(c.book.connect(c.borrower).repay(id, { value: due })).to.emit(c.book, "LoanRepaid");
  });

  it("дефолт неможливий до кінця пільгового періоду, потім доступний будь-кому", async () => {
    const id = await funded(c);
    await expect(c.book.connect(c.stranger).markDefault(id)).to.be.revertedWithCustomError(c.book, "NotYetDefaulted");
    await time.increase(30 * DAY + 3 * DAY - 120);
    await expect(c.book.connect(c.stranger).markDefault(id)).to.be.revertedWithCustomError(c.book, "NotYetDefaulted");
    await time.increase(240);
    await expect(c.book.connect(c.stranger).markDefault(id)).to.emit(c.book, "LoanDefaulted").withArgs(id, c.lender.address);
    expect((await c.book.getLoan(id)).state).to.equal(S.Defaulted);
    expect((await c.reputation.getRecord(c.borrower.address)).defaulted).to.equal(1n);
  });

  it("дефолт не можна оголосити для непрофінансованої або вже погашеної позики", async () => {
    const id = await scored(c);
    await expect(c.book.markDefault(id)).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id, S.Approved);
    const id2 = await funded(c, 1500, ETH(1), 30);
    await c.book.connect(c.borrower).repay(id2, { value: await c.book.repayAmountOf(id2) });
    await time.increase(60 * DAY);
    await expect(c.book.markDefault(id2)).to.be.revertedWithCustomError(c.book, "InvalidState").withArgs(id2, S.Repaid);
  });
});

describe("LoanBook: виведення коштів (pull payments)", () => {
  let c;
  beforeEach(async () => { c = await deployAll(); });

  it("позичальник забирає основний борг, кредитор забирає погашення", async () => {
    const id = await funded(c);
    await expect(c.book.connect(c.borrower).withdraw()).to.changeEtherBalances([c.borrower, c.book], [ETH(1), -ETH(1)]);
    const due = await c.book.repayAmountOf(id);
    await c.book.connect(c.borrower).repay(id, { value: due });
    await expect(c.book.connect(c.lender).withdraw()).to.emit(c.book, "Withdrawn").withArgs(c.lender.address, due);
    expect(await c.book.totalPending()).to.equal(0n);
    expect(await ethers.provider.getBalance(await c.book.getAddress())).to.equal(0n);
  });

  it("порожній pending: NothingToWithdraw; повторний виклик теж", async () => {
    await expect(c.book.connect(c.stranger).withdraw()).to.be.revertedWithCustomError(c.book, "NothingToWithdraw");
    await funded(c);
    await c.book.connect(c.borrower).withdraw();
    await expect(c.book.connect(c.borrower).withdraw()).to.be.revertedWithCustomError(c.book, "NothingToWithdraw");
  });
});

describe("LoanBook: пауза й заміна оракула", () => {
  let c;
  beforeEach(async () => { c = await deployAll(); });

  it("пауза блокує нові заявки, оцінки й фінансування", async () => {
    const id = await scored(c);
    const id2 = await request(c.book, c.other, ETH(1), 30, sha("p"));
    await expect(c.book.pause()).to.emit(c.book, "Paused");
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 30, sha("n"))).to.be.revertedWithCustomError(c.book, "EnforcedPause");
    await expect(c.book.connect(c.oracle).submitScore(id2, 1000, VERSION, sha("v"))).to.be.revertedWithCustomError(c.book, "EnforcedPause");
    await expect(c.book.connect(c.lender).fund(id, { value: ETH(1) })).to.be.revertedWithCustomError(c.book, "EnforcedPause");
    await expect(c.book.submitScoreSigned(id2, 1, VERSION, sha("v"), 9999999999, "0x")).to.be.revertedWithCustomError(c.book, "EnforcedPause");
  });

  it("під час паузи repay, withdraw і markDefault працюють", async () => {
    const id = await funded(c);
    await c.book.pause();
    await c.book.connect(c.borrower).withdraw();
    await c.book.connect(c.borrower).repay(id, { value: await c.book.repayAmountOf(id) });
    await c.book.connect(c.lender).withdraw();
    await c.book.unpause();
    await expect(c.book.connect(c.borrower).requestLoan(ETH(1), 30, sha("after"))).to.emit(c.book, "LoanRequested");
  });

  it("лише PAUSER_ROLE вмикає й вимикає паузу", async () => {
    await expect(c.book.connect(c.stranger).pause()).to.be.revertedWithCustomError(c.book, "AccessControlUnauthorizedAccount");
    await c.book.pause();
    await expect(c.book.connect(c.stranger).unpause()).to.be.revertedWithCustomError(c.book, "AccessControlUnauthorizedAccount");
  });

  it("заміна оракула: старий втрачає роль, новий отримує, є подія", async () => {
    await expect(c.book.replaceOracle(c.oracle.address, c.other.address)).to.emit(c.book, "OracleReplaced").withArgs(c.oracle.address, c.other.address);
    const id = await request(c.book, c.borrower);
    await expect(c.book.connect(c.oracle).submitScore(id, 1000, VERSION, sha("v"))).to.be.revertedWithCustomError(c.book, "AccessControlUnauthorizedAccount");
    await expect(c.book.connect(c.other).submitScore(id, 1000, VERSION, sha("v"))).to.emit(c.book, "LoanScored");
  });

  it("заміна оракула: лише адмін; некоректні адреси відхиляються", async () => {
    await expect(c.book.connect(c.stranger).replaceOracle(c.oracle.address, c.other.address)).to.be.revertedWithCustomError(c.book, "AccessControlUnauthorizedAccount");
    await expect(c.book.replaceOracle(c.oracle.address, ethers.ZeroAddress)).to.be.revertedWithCustomError(c.book, "InvalidOracle");
    await expect(c.book.replaceOracle(c.oracle.address, c.oracle.address)).to.be.revertedWithCustomError(c.book, "InvalidOracle");
    await expect(c.book.replaceOracle(c.stranger.address, c.other.address)).to.be.revertedWithCustomError(c.book, "InvalidOracle");
  });
});

describe("LoanBook: сторінкове читання", () => {
  it("getLoans і getBorrowerLoans повертають дані частинами", async () => {
    const c = await deployAll();
    const signers = await ethers.getSigners();
    for (let i = 0; i < 7; i++) await request(c.book, signers[7 + (i % 3)], ETH(1), 30, sha("p" + i));
    expect((await c.book.getLoans(0, 5)).length).to.equal(5);
    expect((await c.book.getLoans(5, 5)).length).to.equal(2);
    expect((await c.book.getLoans(100, 5)).length).to.equal(0);
    expect((await c.book.getLoans(0, 1000)).length).to.equal(7);
    expect((await c.book.getLoans(2, 1))[0].featuresHash).to.equal(sha("p2"));
    const b = signers[7];
    expect(await c.book.borrowerLoanCount(b.address)).to.equal(3n);
    const ids = await c.book.getBorrowerLoans(b.address, 0, 10);
    expect(ids.map(Number)).to.deep.equal([1, 4, 7]);
    expect((await c.book.getBorrowerLoans(b.address, 2, 10)).length).to.equal(1);
    expect((await c.book.getBorrowerLoans(b.address, 9, 10)).length).to.equal(0);
    expect((await c.book.getBorrowerLoans(b.address, 0, 1000)).length).to.equal(3);
  });
});
