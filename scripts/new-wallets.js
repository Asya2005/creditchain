// Створює тестові гаманці оракула, позичальника й кредитора і дописує їхні ключі в .env (на екран ключі не виводяться).
//   node scripts/new-wallets.js
const fs = require("fs"), path = require("path");
const { ethers } = require("ethers");
const envPath = path.resolve(__dirname, "..", ".env");
let env = fs.readFileSync(envPath, "utf8");
for (const k of ["ORACLE_PRIVATE_KEY", "BORROWER_PRIVATE_KEY", "LENDER_PRIVATE_KEY"]) {
  const m = env.match(new RegExp(`^${k}=(.*)$`, "m"));
  let addr;
  if (m && m[1].trim()) addr = new ethers.Wallet(m[1].trim()).address;
  else { const w = ethers.Wallet.createRandom(); env = new RegExp(`^${k}=`, "m").test(env) ? env.replace(new RegExp(`^${k}=.*$`, "m"), `${k}=${w.privateKey}`) : env + `\n${k}=${w.privateKey}\n`; addr = w.address; }
  console.log(k.replace("_PRIVATE_KEY", "").padEnd(10), addr);
}
fs.writeFileSync(envPath, env);
