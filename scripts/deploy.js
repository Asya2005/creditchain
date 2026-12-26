// Розгортає ModelRegistry, BorrowerReputation, LoanBook і налаштовує ролі.
//   npm run deploy:local | npm run deploy:sepolia
// Результат: deployments/<мережа>.json та frontend/deployment.js
const hre = require("hardhat");
const fs = require("fs");
const path = require("path");

async function main() {
  const { ethers, network } = hre;
  const signers = await ethers.getSigners();
  const deployer = signers[0];
  const admin = process.env.ADMIN_ADDRESS || deployer.address;
  const oracle = (signers[1] || deployer).address;
  console.log(`Мережа: ${network.name}; розгортає: ${deployer.address}\nАдмін: ${admin}\nОракул: ${oracle}`);
  if (oracle === deployer.address) console.log("УВАГА: оракул збігається з адміном (задайте ORACLE_PRIVATE_KEY для окремого ключа).");

  const registry = await (await ethers.getContractFactory("ModelRegistry")).deploy(admin);
  await registry.waitForDeployment();
  const reputation = await (await ethers.getContractFactory("BorrowerReputation")).deploy(admin);
  await reputation.waitForDeployment();
  const book = await (await ethers.getContractFactory("LoanBook")).deploy(admin, oracle, await registry.getAddress(), await reputation.getAddress());
  await book.waitForDeployment();
  if (admin === deployer.address) {
    await (await reputation.grantRole(await reputation.RECORDER_ROLE(), await book.getAddress())).wait();
  } else {
    console.log("Адмін відмінний від розгортальника: видайте RECORDER_ROLE контракту LoanBook вручну.");
  }

  const info = {
    network: network.name,
    chainId: Number((await ethers.provider.getNetwork()).chainId),
    deployer: deployer.address, admin, oracle,
    ModelRegistry: await registry.getAddress(),
    BorrowerReputation: await reputation.getAddress(),
    LoanBook: await book.getAddress(),
    constructorArgs: {
      ModelRegistry: [admin],
      BorrowerReputation: [admin],
      LoanBook: [admin, oracle, await registry.getAddress(), await reputation.getAddress()],
    },
    deployedAtBlock: await ethers.provider.getBlockNumber(),
  };
  const root = path.resolve(__dirname, "..");
  fs.mkdirSync(path.join(root, "deployments"), { recursive: true });
  fs.writeFileSync(path.join(root, "deployments", `${network.name}.json`), JSON.stringify(info, null, 2));
  // файл для вебзастосунку: адреси за chainId (існуючі записи зберігаємо)
  const fe = path.join(root, "frontend", "deployment.js");
  let all = {};
  if (fs.existsSync(fe)) {
    try { all = JSON.parse(fs.readFileSync(fe, "utf8").replace(/^[^{]*=\s*/, "").replace(/;\s*$/, "")); } catch { all = {}; }
  }
  all[info.chainId] = { network: info.network, oracle: info.oracle, ModelRegistry: info.ModelRegistry, BorrowerReputation: info.BorrowerReputation, LoanBook: info.LoanBook, deployedAtBlock: info.deployedAtBlock };
  fs.writeFileSync(fe, "window.DEPLOYMENTS = " + JSON.stringify(all, null, 2) + ";\n");

  console.log("\nГотово:");
  for (const k of ["ModelRegistry", "BorrowerReputation", "LoanBook"]) console.log(`  ${k.padEnd(20)} ${info[k]}`);
  if (network.name === "sepolia") {
    console.log("\nВерифікація коду на Etherscan:");
    console.log(`  npx hardhat verify --network sepolia ${info.ModelRegistry} ${admin}`);
    console.log(`  npx hardhat verify --network sepolia ${info.BorrowerReputation} ${admin}`);
    console.log(`  npx hardhat verify --network sepolia ${info.LoanBook} ${info.constructorArgs.LoanBook.join(" ")}`);
  }
}
main().catch((e) => { console.error(e); process.exit(1); });
