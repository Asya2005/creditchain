// Головний сценарій теми, пройдений скриптом (без інтерфейсу, з заглушкою оракула):
// заявка → оцінка → фінансування → виведення → погашення → виведення + шлях відмови.
//   npm run scenario:local   (спершу: npm run node, npm run deploy:local)
const hre = require("hardhat");
const { ethers, network } = hre;
const fs = require("fs");
const path = require("path");
const { stubScore, sha } = require("./oracle-stub");

const E = (n) => ethers.parseEther(String(n));
const t = async (label, p) => { const tx = await p; const rc = await tx.wait(); console.log(`  ${label.padEnd(44)} газ ${String(rc.gasUsed).padStart(7)}  tx ${rc.hash.slice(0, 12)}…`); return rc; };

async function main() {
  const dep = JSON.parse(fs.readFileSync(path.resolve(__dirname, "..", "deployments", `${network.name}.json`), "utf8"));
  const [admin, oracle, borrower, lender] = await ethers.getSigners();
  const book = await ethers.getContractAt("LoanBook", dep.LoanBook);
  const registry = await ethers.getContractAt("ModelRegistry", dep.ModelRegistry);
  const reputation = await ethers.getContractAt("BorrowerReputation", dep.BorrowerReputation);
  const VERSION = ethers.id("stub-v0");
  if (!(await registry.isActive(VERSION))) await t("registerVersion(stub-v0)", registry.connect(admin).registerVersion(VERSION, "stub-v0", sha("stub-model"), sha("stub-card"), 4500));

  console.log("\n— Сценарій 1: успішна позика —");
  let rc = await t("requestLoan(0.0005 ETH, 30 днів)", book.connect(borrower).requestLoan(E(0.0005), 30, sha("application-" + Date.now())));
  const id = await book.loanCount();
  const sc = await stubScore(book, oracle, id, VERSION);
  console.log(`  оракул: pd = ${sc.pd / 100} %, стан = ${["", "Requested", "Approved", "Rejected", "Cancelled", "Funded", "Repaid", "Defaulted"][Number((await book.getLoan(id)).state)]}`);
  await t("fund", book.connect(lender).fund(id, { value: E(0.0005) }));
  await t("withdraw (позичальник)", book.connect(borrower).withdraw());
  const due = await book.repayAmountOf(id);
  await t(`repay (${ethers.formatEther(due)} ETH)`, book.connect(borrower).repay(id, { value: due }));
  await t("withdraw (кредитор)", book.connect(lender).withdraw());
  const rec = await reputation.getRecord(borrower.address);
  console.log(`  репутація позичальника: погашено ${rec.repaid}, прострочено ${rec.defaulted}`);

  console.log("\n— Сценарій 2: відмова (занадто великий і довгий кредит) —");
  await t("requestLoan(5 ETH, 180 днів)", book.connect(borrower).requestLoan(E(5), 180, sha("application-big-" + Date.now())));
  const id2 = await book.loanCount();
  const s2 = await stubScore(book, oracle, id2, VERSION);
  console.log(`  оракул: pd = ${s2.pd / 100} %, стан = ${["", "Requested", "Approved", "Rejected"][Number((await book.getLoan(id2)).state)]}`);
}
main().catch((e) => { console.error(e); process.exit(1); });
