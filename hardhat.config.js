require("@nomicfoundation/hardhat-toolbox");
require("dotenv").config({ quiet: true });

// Ключі й адреси беруться лише зі змінних середовища (файл .env у репозиторій не потрапляє).
const { SEPOLIA_RPC_URL, DEPLOYER_PRIVATE_KEY, ORACLE_PRIVATE_KEY, BORROWER_PRIVATE_KEY, LENDER_PRIVATE_KEY, ETHERSCAN_API_KEY } = process.env;
// Порядок акаунтів збігається з локальною мережею: [0] адмін, [1] оракул, [2] позичальник, [3] кредитор.
const sepoliaAccounts = [DEPLOYER_PRIVATE_KEY, ORACLE_PRIVATE_KEY, BORROWER_PRIVATE_KEY, LENDER_PRIVATE_KEY].filter(Boolean);

/** @type import('hardhat/config').HardhatUserConfig */
module.exports = {
  solidity: {
    version: "0.8.24",
    settings: { optimizer: { enabled: true, runs: 200 }, evmVersion: "cancun" },
  },
  networks: {
    hardhat: { chainId: 31337 },
    localhost: { url: "http://127.0.0.1:8545", chainId: 31337 },
    sepolia: {
      url: SEPOLIA_RPC_URL || "",
      chainId: 11155111,
      accounts: sepoliaAccounts,
    },
  },
  etherscan: { apiKey: ETHERSCAN_API_KEY || "" },
  gasReporter: {
    enabled: process.env.REPORT_GAS === "true",
    currency: "USD",
    noColors: true,
    outputFile: process.env.GAS_REPORT_FILE || undefined,
  },
};

