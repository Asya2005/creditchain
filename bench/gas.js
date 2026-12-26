// Точні виміри газу всіх функцій, що змінюють стан, і розгортання (таблиця «до / після»).
//   GAS_TAG=before npx hardhat run bench/gas.js   -> docs/gas-before.json + друк
const { ethers } = require("hardhat");
const { time } = require("@nomicfoundation/hardhat-network-helpers");
const fs = require("fs");
const crypto = require("crypto");

const ETH = (n) => ethers.parseEther(String(n));
const sha = (x) => "0x" + crypto.createHash("sha256").update(x).digest("hex");
const used = async (p) => (await (await p).wait()).gasUsed;
const VERSION = ethers.id("rf-v1");

async function main() {
  const [admin, oracle, borrower, lender, other] = await ethers.getSigners();
  const r = {};
  const dep = async (name, ...args) => { const f = await ethers.getContractFactory(name); const c = await f.deploy(...args); const rc = await c.deploymentTransaction().wait(); r["deploy " + name] = rc.gasUsed; return c; };
  const registry = await dep("ModelRegistry", admin.address);
  const rep = await dep("BorrowerReputation", admin.address);
  const book = await dep("LoanBook", admin.address, oracle.address, await registry.getAddress(), await rep.getAddress());
  await rep.grantRole(await rep.RECORDER_ROLE(), await book.getAddress());
  r["registerVersion"] = await used(registry.registerVersion(VERSION, "rf-v1", sha("m"), sha("c"), 4000));
  r["requestLoan (перша заявка адреси)"] = await used(book.connect(borrower).requestLoan(ETH(1), 30, sha("a1")));
  r["requestLoan (наступна заявка адреси)"] = await used(book.connect(borrower).requestLoan(ETH(1), 30, sha("a2")));
  r["submitScore (схвалення)"] = await used(book.connect(oracle).submitScore(1, 1500, VERSION, sha("v1")));
  r["submitScore (відмова)"] = await used(book.connect(oracle).submitScore(2, 9000, VERSION, sha("v2")));
  r["fund"] = await used(book.connect(lender).fund(1, { value: ETH(1) }));
  r["withdraw (позичальник)"] = await used(book.connect(borrower).withdraw());
  await time.increase(10 * 86400);
  r["repay"] = await used(book.connect(borrower).repay(1, { value: await book.repayAmountOf(1) }));
  r["withdraw (кредитор)"] = await used(book.connect(lender).withdraw());
  await book.connect(borrower).requestLoan(ETH(1), 30, sha("a3"));
  r["cancel"] = await used(book.connect(borrower).cancel(3));
  await book.connect(borrower).requestLoan(ETH(1), 30, sha("a4"));
  await book.connect(oracle).submitScore(4, 1500, VERSION, sha("v4"));
  await book.connect(lender).fund(4, { value: ETH(1) });
  await time.increase(40 * 86400);
  r["markDefault"] = await used(book.markDefault(4));
  // підписаний результат
  await book.connect(other).requestLoan(ETH(1), 30, sha("o1"));
  const id = await book.loanCount();
  const dl = (await time.latest()) + 3600;
  const dom = { name: "CreditChain", version: "1", chainId: (await ethers.provider.getNetwork()).chainId, verifyingContract: await book.getAddress() };
  const types = { Score: [{ name: "loanId", type: "uint256" }, { name: "pdBps", type: "uint256" }, { name: "modelVersion", type: "bytes32" }, { name: "inputHash", type: "bytes32" }, { name: "deadline", type: "uint256" }] };
  const sig = await oracle.signTypedData(dom, types, { loanId: id, pdBps: 1000, modelVersion: VERSION, inputHash: sha("sv"), deadline: dl });
  r["submitScoreSigned"] = await used(book.connect(other).submitScoreSigned(id, 1000, VERSION, sha("sv"), dl, sig));
  r["pause"] = await used(book.pause());
  r["replaceOracle"] = await used(book.replaceOracle(oracle.address, other.address));

  // повний сценарій (заявка → оцінка → фінансування → виведення → погашення → виведення)
  const scen = ["requestLoan (перша заявка адреси)", "submitScore (схвалення)", "fund", "withdraw (позичальник)", "repay", "withdraw (кредитор)"];
  r["СЦЕНАРІЙ: головний сценарій повністю"] = scen.reduce((s, k) => s + r[k], 0n);

  const out = {};
  for (const [k, v] of Object.entries(r)) out[k] = Number(v);
  const tag = process.env.GAS_TAG || "run";
  fs.writeFileSync(`docs/gas-${tag}.json`, JSON.stringify(out, null, 2));
  const w = Math.max(...Object.keys(out).map((k) => k.length));
  for (const [k, v] of Object.entries(out)) console.log(`${k.padEnd(w)}  ${String(v).padStart(9)}`);
}
main().catch((e) => { console.error(e); process.exit(1); });
