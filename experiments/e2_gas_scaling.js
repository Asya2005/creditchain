// Е2: залежність газу від кількості записів і розміру вхідних даних (у процесній мережі Hardhat).
//   npx hardhat run experiments/e2_gas_scaling.js
const { ethers } = require("hardhat");
const fs = require("fs");
const crypto = require("crypto");
const sha = (x) => "0x" + crypto.createHash("sha256").update(x).digest("hex");
const E = ethers.parseEther;

async function main() {
  const [admin, oracle] = await ethers.getSigners();
  const registry = await (await ethers.getContractFactory("ModelRegistry")).deploy(admin.address);
  const rep = await (await ethers.getContractFactory("BorrowerReputation")).deploy(admin.address);
  const book = await (await ethers.getContractFactory("LoanBook")).deploy(admin.address, oracle.address, await registry.getAddress(), await rep.getAddress());
  const fresh = async () => { const w = ethers.Wallet.createRandom().connect(ethers.provider); await ethers.provider.send("hardhat_setBalance", [w.address, "0xde0b6b3a7640000"]); return w; };
  const out = { requestLoan_vs_records: {}, registerVersion_vs_name_len: {}, getLoans_view_gas_vs_page: {}, submitScore_vs_records: {} };
  await registry.registerVersion(ethers.id("v"), "v", sha("m"), sha("c"), 4000);

  // (а) requestLoan і submitScore залежно від кількості записів у контракті
  let count = 0;
  for (const target of [0, 50, 100, 200, 400]) {
    while (count < target) { const w = await fresh(); await (await book.connect(w).requestLoan(E("0.001"), 30, sha("f" + count))).wait(); count++; }
    const g = [], gs = [];
    for (let r = 0; r < 5; r++) {
      const w = await fresh();
      const rc = await (await book.connect(w).requestLoan(E("0.001"), 30, sha("x" + target + "-" + r))).wait(); count++;
      g.push(Number(rc.gasUsed));
      const rs = await (await book.connect(oracle).submitScore(count, 1000, ethers.id("v"), sha("i" + count))).wait();
      gs.push(Number(rs.gasUsed));
    }
    out.requestLoan_vs_records[target] = g; out.submitScore_vs_records[target] = gs;
    console.log(`записів ${String(target).padStart(3)}: requestLoan ${g.join("/")}  submitScore ${gs.join("/")}`);
  }
  // (б) registerVersion залежно від довжини назви (рядок у calldata і сховищі)
  for (const len of [1, 16, 32, 64, 128, 256]) {
    const g = [];
    for (let r = 0; r < 5; r++) { const rc = await (await registry.registerVersion(ethers.id(`n${len}-${r}`), "a".repeat(len), sha("m" + r), sha("c" + r), 4000)).wait(); g.push(Number(rc.gasUsed)); }
    out.registerVersion_vs_name_len[len] = g; console.log(`назва ${String(len).padStart(3)} байт: registerVersion ${g.join("/")}`);
  }
  // (в) вартість читання сторінки (оцінка газу виклику view): лінійна за розміром сторінки
  for (const L of [1, 5, 10, 25, 50]) {
    const g = [];
    for (let r = 0; r < 5; r++) g.push(Number(await ethers.provider.estimateGas({ to: await book.getAddress(), data: book.interface.encodeFunctionData("getLoans", [r, L]) })));
    out.getLoans_view_gas_vs_page[L] = g; console.log(`сторінка ${String(L).padStart(2)}: getLoans газ ${g.join("/")}`);
  }
  fs.writeFileSync("experiments/results/e2_gas_scaling.json", JSON.stringify(out, null, 1));
}
main().catch((e) => { console.error(e); process.exit(1); });
