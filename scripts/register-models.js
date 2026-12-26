// Реєструє у ModelRegistry версії навчених моделей (хеші файлу й картки, поріг) з ml/models/registry.json.
//   npx hardhat run scripts/register-models.js --network localhost|sepolia
const hre = require("hardhat");
const { ethers, network } = hre;
const fs = require("fs");
const path = require("path");

async function main() {
  const root = path.resolve(__dirname, "..");
  const dep = JSON.parse(fs.readFileSync(path.join(root, "deployments", `${network.name}.json`), "utf8"));
  const reg = JSON.parse(fs.readFileSync(path.join(root, "ml", "models", "registry.json"), "utf8"));
  const [admin] = await ethers.getSigners();
  const registry = await ethers.getContractAt("ModelRegistry", dep.ModelRegistry, admin);
  for (const [name, v] of Object.entries(reg)) {
    const id = ethers.id(name);
    if ((await registry.getVersionIds(0, 50)).includes(id)) { console.log(`${name}: вже зареєстровано`); continue; }
    const tx = await registry.registerVersion(id, name, v.modelHash, v.cardHash, v.thresholdBps);
    const rc = await tx.wait();
    console.log(`${name}: поріг ${v.thresholdBps / 100} %, modelHash ${v.modelHash.slice(0, 14)}…, газ ${rc.gasUsed}, tx ${rc.hash}`);
  }
}
main().catch((e) => { console.error(e); process.exit(1); });
