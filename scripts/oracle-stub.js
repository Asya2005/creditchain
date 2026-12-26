// Заглушка оракула (ЛР 2): від імені оракула надсилає в контракт ТЕСТОВІ результати без справжньої моделі.
// У ЛР 3 її замінює справжній сервіс (oracle/service.py).
const { ethers } = require("hardhat");
const crypto = require("crypto");

const sha = (x) => "0x" + crypto.createHash("sha256").update(x).digest("hex");

/** Проста «модель-заглушка»: ризик зростає з сумою і строком. Лише для перевірки блокчейн-частини. */
function fakePd(principalWei, days) {
  const eth = Number(ethers.formatEther(principalWei));
  const pd = 800 + Math.min(eth, 5) * 600 + Math.min(days, 180) * 8;
  return Math.round(Math.min(pd, 9500));
}

async function stubScore(book, oracleSigner, id, versionId) {
  const l = await book.getLoan(id);
  const pd = fakePd(l.principal, Number(l.durationDays));
  const inputHash = sha(`stub|${id}|${l.principal}|${l.durationDays}`);
  const tx = await book.connect(oracleSigner).submitScore(id, pd, versionId, inputHash);
  const rc = await tx.wait();
  return { pd, inputHash, tx: rc.hash, gasUsed: rc.gasUsed };
}

module.exports = { stubScore, fakePd, sha };
