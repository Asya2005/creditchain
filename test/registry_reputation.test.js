const { expect } = require("chai");
const { ethers } = require("hardhat");
const { deployAll, sha, VERSION, VERSION2, ETH } = require("./helpers");

describe("ModelRegistry", () => {
  let c;
  beforeEach(async () => { c = await deployAll(); });

  it("реєструє версію й зберігає хеші та поріг", async () => {
    const v = await c.registry.getVersion(VERSION);
    expect(v.name).to.equal("rf-v1");
    expect(v.modelHash).to.equal(sha("model-file"));
    expect(v.cardHash).to.equal(sha("model-card"));
    expect(v.thresholdBps).to.equal(4000);
    expect(v.active).to.equal(true);
  });

  it("подає подію ModelRegistered", async () => {
    await expect(c.registry.registerVersion(VERSION2, "mlp-v1", sha("m2"), sha("c2"), 3500))
      .to.emit(c.registry, "ModelRegistered").withArgs(VERSION2, "mlp-v1", sha("m2"), sha("c2"), 3500);
  });

  it("не дає зареєструвати версію без ролі MODEL_ADMIN", async () => {
    await expect(c.registry.connect(c.stranger).registerVersion(VERSION2, "x", sha("a"), sha("b"), 1000))
      .to.be.revertedWithCustomError(c.registry, "AccessControlUnauthorizedAccount");
  });

  it("відхиляє дубль версії", async () => {
    await expect(c.registry.registerVersion(VERSION, "again", sha("a"), sha("b"), 1000))
      .to.be.revertedWithCustomError(c.registry, "VersionExists").withArgs(VERSION);
  });

  it("відхиляє нульовий хеш, порожню назву й поріг понад 100 %", async () => {
    const z = ethers.ZeroHash;
    await expect(c.registry.registerVersion(VERSION2, "x", z, sha("b"), 1000)).to.be.revertedWithCustomError(c.registry, "EmptyHash");
    await expect(c.registry.registerVersion(VERSION2, "x", sha("a"), z, 1000)).to.be.revertedWithCustomError(c.registry, "EmptyHash");
    await expect(c.registry.registerVersion(VERSION2, "", sha("a"), sha("b"), 1000)).to.be.revertedWithCustomError(c.registry, "EmptyName");
    await expect(c.registry.registerVersion(VERSION2, "x", sha("a"), sha("b"), 10001)).to.be.revertedWithCustomError(c.registry, "InvalidThreshold");
  });

  it("вмикає й вимикає версію", async () => {
    await expect(c.registry.setActive(VERSION, false)).to.emit(c.registry, "ModelActiveChanged").withArgs(VERSION, false);
    expect(await c.registry.isActive(VERSION)).to.equal(false);
  });

  it("змінює поріг із подією та перевіряє межі й невідому версію", async () => {
    await expect(c.registry.setThreshold(VERSION, 3000)).to.emit(c.registry, "ThresholdChanged").withArgs(VERSION, 4000, 3000);
    expect(await c.registry.thresholdOf(VERSION)).to.equal(3000);
    await expect(c.registry.setThreshold(VERSION, 10001)).to.be.revertedWithCustomError(c.registry, "InvalidThreshold");
    await expect(c.registry.setThreshold(VERSION2, 1000)).to.be.revertedWithCustomError(c.registry, "UnknownVersion");
    await expect(c.registry.setActive(VERSION2, true)).to.be.revertedWithCustomError(c.registry, "UnknownVersion");
    await expect(c.registry.getVersion(VERSION2)).to.be.revertedWithCustomError(c.registry, "UnknownVersion");
  });

  it("читає версії сторінками", async () => {
    for (let i = 0; i < 7; i++) {
      await c.registry.registerVersion(ethers.id("v" + i), "v" + i, sha("m" + i), sha("c" + i), 2000);
    }
    expect(await c.registry.versionCount()).to.equal(8n);
    expect((await c.registry.getVersionIds(0, 5)).length).to.equal(5);
    expect((await c.registry.getVersionIds(5, 5)).length).to.equal(3);
    expect((await c.registry.getVersionIds(50, 5)).length).to.equal(0);
    expect((await c.registry.getVersionIds(0, 1000)).length).to.equal(8); // обмежено MAX_PAGE
  });
});

describe("BorrowerReputation", () => {
  let c;
  beforeEach(async () => { c = await deployAll(); });

  it("не дозволяє писати без ролі RECORDER", async () => {
    await expect(c.reputation.connect(c.stranger).recordRepaid(c.borrower.address, ETH(1)))
      .to.be.revertedWithCustomError(c.reputation, "AccessControlUnauthorizedAccount");
    await expect(c.reputation.connect(c.stranger).recordDefault(c.borrower.address, ETH(1)))
      .to.be.revertedWithCustomError(c.reputation, "AccessControlUnauthorizedAccount");
  });

  it("веде лічильники з подіями", async () => {
    await c.reputation.grantRole(await c.reputation.RECORDER_ROLE(), c.other.address);
    await expect(c.reputation.connect(c.other).recordRepaid(c.borrower.address, ETH(2)))
      .to.emit(c.reputation, "RepaymentRecorded").withArgs(c.borrower.address, ETH(2), 1);
    await expect(c.reputation.connect(c.other).recordDefault(c.borrower.address, ETH(1)))
      .to.emit(c.reputation, "DefaultRecorded").withArgs(c.borrower.address, ETH(1), 1);
    const r = await c.reputation.getRecord(c.borrower.address);
    expect(r.repaid).to.equal(1n);
    expect(r.defaulted).to.equal(1n);
    expect(r.volumeRepaid).to.equal(ETH(2));
  });
});
