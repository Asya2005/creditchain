// Швидка наскрізна перевірка: анкета → API → заявка в ланцюзі → оракул → рішення. (потрібні node, API й оракул)
const hre = require("hardhat");
const { ethers, network } = hre;
const fs = require("fs"), path = require("path");
const API = process.env.API_URL || "http://127.0.0.1:8000";
const APP = { checking_status: "A14", duration: 12, credit_history: "A32", purpose: "A43", credit_amount: 1500, savings: "A62",
  employment: "A74", installment_rate: 2, other_debtors: "A101", residence_since: 3, property: "A121", age: 41,
  other_plans: "A143", housing: "A152", existing_credits: 1, job: "A173", num_dependents: 1, telephone: "A192" };
async function main() {
  const dep = JSON.parse(fs.readFileSync(path.resolve(__dirname, "..", "deployments", `${network.name}.json`), "utf8"));
  const [, , borrower] = await ethers.getSigners();
  const book = await ethers.getContractAt("LoanBook", dep.LoanBook);
  const r = await fetch(`${API}/applications`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(APP) });
  const { hash } = await r.json();
  console.log("хеш анкети:", hash);
  const t0 = Date.now();
  await (await book.connect(borrower).requestLoan(ethers.parseEther("0.0004"), 30, hash)).wait();
  const id = await book.loanCount();
  for (let i = 0; i < 60; i++) {
    const l = await book.getLoan(id);
    if (l.state !== 1n) { console.log(`позика #${id}: стан ${l.state}, pd ${Number(l.pdBps) / 100} %, ставка ${Number(l.rateBps) / 100} %, за ${(Date.now() - t0) / 1000} с`); break; }
    await new Promise((r) => setTimeout(r, 1000));
  }
  console.log(await (await fetch(`${API}/decisions/${id}?chain=${network.name}`)).text());
}
main().catch((e) => { console.error(e); process.exit(1); });
