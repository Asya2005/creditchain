// Наповнює систему демонстраційними даними: версія моделі, кілька позик у різних станах.
//   npm run seed:local
const hre = require("hardhat");
const { ethers, network } = hre;
const fs = require("fs");
const path = require("path");
const { stubScore, sha } = require("./oracle-stub");
const E = (n) => ethers.parseEther(String(n));

async function main() {
  const dep = JSON.parse(fs.readFileSync(path.resolve(__dirname, "..", "deployments", `${network.name}.json`), "utf8"));
  const [admin, oracle, borrower, lender, b2, b3] = await ethers.getSigners();
  const book = await ethers.getContractAt("LoanBook", dep.LoanBook);
  const registry = await ethers.getContractAt("ModelRegistry", dep.ModelRegistry);
  const VERSION = ethers.id("stub-v0");
  if (!(await registry.isActive(VERSION))) await (await registry.connect(admin).registerVersion(VERSION, "stub-v0", sha("stub-model"), sha("stub-card"), 4500)).wait();
  const mk = async (who, amount, days, tag) => { await (await book.connect(who).requestLoan(E(amount), days, sha("seed-" + tag))).wait(); return await book.loanCount(); };
  const a = await mk(borrower, 0.0004, 30, "a"); await stubScore(book, oracle, a, VERSION);          // схвалена
  const b = await mk(b2, 0.0003, 60, "b"); await stubScore(book, oracle, b, VERSION);                // схвалена
  await (await book.connect(lender).fund(b, { value: E(0.0003) })).wait();                          // профінансована
  const c = await mk(b3, 6, 180, "c"); await stubScore(book, oracle, c, VERSION);                    // відмова
  await mk(b3, 0.0002, 14, "d");                                                                      // очікує оцінки
  console.log(`Створено ${await book.loanCount()} позик у мережі ${network.name}.`);
}
main().catch((e) => { console.error(e); process.exit(1); });
