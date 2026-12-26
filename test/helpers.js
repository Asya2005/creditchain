const { ethers } = require("hardhat");
const crypto = require("crypto");

const ETH = (n) => ethers.parseEther(String(n));
const DAY = 24 * 60 * 60;
// Стани позики (дзеркало enum State у LoanBook).
const S = { None: 0n, Requested: 1n, Approved: 2n, Rejected: 3n, Cancelled: 4n, Funded: 5n, Repaid: 6n, Defaulted: 7n };

/** SHA-256 рядка або буфера у вигляді bytes32 (0x...). */
const sha = (x) => "0x" + crypto.createHash("sha256").update(x).digest("hex");
const VERSION = ethers.id("rf-v1"); // ідентифікатор версії моделі
const VERSION2 = ethers.id("mlp-v1");
const THRESHOLD = 4000; // 40 % — поріг схвалення

/** Розгортає ModelRegistry, BorrowerReputation, LoanBook; налаштовує ролі; реєструє версію моделі. */
async function deployAll() {
  const [admin, oracle, borrower, lender, lender2, stranger, other] = await ethers.getSigners();
  const registry = await (await ethers.getContractFactory("ModelRegistry")).deploy(admin.address);
  const reputation = await (await ethers.getContractFactory("BorrowerReputation")).deploy(admin.address);
  const book = await (await ethers.getContractFactory("LoanBook")).deploy(
    admin.address, oracle.address, await registry.getAddress(), await reputation.getAddress());
  await reputation.grantRole(await reputation.RECORDER_ROLE(), await book.getAddress());
  await registry.registerVersion(VERSION, "rf-v1", sha("model-file"), sha("model-card"), THRESHOLD);
  return { admin, oracle, borrower, lender, lender2, stranger, other, registry, reputation, book };
}

/** Подає заявку від позичальника й повертає номер. */
async function request(book, borrower, amount = ETH(1), days = 30, features = sha("application-1")) {
  await book.connect(borrower).requestLoan(amount, days, features);
  return await book.loanCount();
}

/** Заявка + оцінка оракула (за замовчуванням схвалення). */
async function scored(ctx, pd = 1500, amount = ETH(1), days = 30) {
  const id = await request(ctx.book, ctx.borrower, amount, days);
  await ctx.book.connect(ctx.oracle).submitScore(id, pd, VERSION, sha("vector-" + id));
  return id;
}

/** Заявка → схвалення → фінансування. */
async function funded(ctx, pd = 1500, amount = ETH(1), days = 30) {
  const id = await scored(ctx, pd, amount, days);
  await ctx.book.connect(ctx.lender).fund(id, { value: amount });
  return id;
}

module.exports = { ETH, DAY, S, sha, VERSION, VERSION2, THRESHOLD, deployAll, request, scored, funded };
