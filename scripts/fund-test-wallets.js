// Переказує трохи тестового ETH з гаманця розгортальника на тестові гаманці оракула, позичальника й кредитора (лише Sepolia).
//   npx hardhat run scripts/fund-test-wallets.js --network sepolia
const { ethers, network } = require("hardhat");
async function main() {
  if (network.name !== "sepolia") throw new Error("лише для Sepolia");
  const [deployer, oracle, borrower, lender] = await ethers.getSigners();
  const plan = [[oracle, "0.004"], [borrower, "0.006"], [lender, "0.012"]];
  for (const [s, v] of plan) {
    const bal = await ethers.provider.getBalance(s.address);
    if (bal >= ethers.parseEther(v) / 2n) { console.log(s.address, "вже має", ethers.formatEther(bal)); continue; }
    const tx = await deployer.sendTransaction({ to: s.address, value: ethers.parseEther(v) });
    await tx.wait(); console.log("переказано", v, "ETH →", s.address);
  }
}
main().catch((e) => { console.error(e.message); process.exit(1); });
