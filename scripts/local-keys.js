// Виводить приватний ключ локального тестового акаунта Hardhat за номером (лише для локальної розробки):
//   node scripts/local-keys.js 1     -> ключ оракула (акаунт №1)
const { ethers } = require("ethers");
const i = Number(process.argv[2] || 0);
const w = ethers.HDNodeWallet.fromPhrase("test test test test test test test test test test test junk", undefined, `m/44'/60'/0'/0/${i}`);
console.log(w.privateKey);
