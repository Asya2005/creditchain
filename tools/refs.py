"""Джерела (ДСТУ 8302:2015, скорочено) — спільні для звітів. Усі статті перевірено за текстом: числа в оглядах взято з них."""
REFS = [
 "Qin K., Zhou L., Gamito P., Jovanovic P., Gervais A. An Empirical Study of DeFi Liquidations: Incentives, Risks, and Instabilities. Proceedings of the ACM Internet Measurement Conference (IMC '21). 2021. DOI: 10.1145/3487552.3487811. arXiv:2106.06389.",
 "Pasdar A., Lee Y. C., Dong Z. Connect API with Blockchain: A Survey on Blockchain Oracle Implementation. ACM Computing Surveys. 2023. Vol. 55, No. 10. DOI: 10.1145/3567582 (препринт: Blockchain Oracle Design Patterns, arXiv:2106.09349, 2021).",
 "Kaleem M., Shi W. Demystifying Pythia: A Survey of ChainLink Oracles Usage on Ethereum. Financial Cryptography and Data Security: 1st Workshop on Decentralized Finance (FC DeFi 2021). arXiv:2101.06781.",
 "Conway K. D., So C., Yu X., Wong K. opML: Optimistic Machine Learning on Blockchain. arXiv:2401.17555. 2024.",
 "Azoulay T., Carl U., Rottenstreich O. Allowing Blockchain Loans with Low Collateral. arXiv:2306.11620. 2023.",
 "Schmitt M. Deep Learning vs. Gradient Boosting: Benchmarking state-of-the-art machine learning algorithms for credit scoring. arXiv:2205.10535. 2022.",
 "Koç O., Uğur Ö., Kestel A. S. The Impact of Feature Selection and Transformation on Machine Learning Methods in Determining the Credit Scoring. arXiv:2303.05427. 2023.",
 "Belen-Sağlam R., Altuncu E., Lu Y., Li S. A Systematic Literature Review of the Tension between the GDPR and Public Blockchain Systems. arXiv:2210.04541. 2022.",
 "Hofmann H. Statlog (German Credit Data). UCI Machine Learning Repository. 1994. URL: https://archive.ics.uci.edu/dataset/144/statlog+german+credit+data (ліцензія CC BY 4.0).",
 "European Data Protection Board. Guidelines 02/2025 on processing of personal data through blockchain technologies. 2025. URL: https://www.edpb.europa.eu/.",
 "Ethereum Improvement Proposals. EIP-712: Typed structured data hashing and signing. URL: https://eips.ethereum.org/EIPS/eip-712.",
 "OpenZeppelin Contracts 5.x: AccessControl, Pausable, ReentrancyGuard, EIP712. URL: https://docs.openzeppelin.com/contracts/5.x/.",
 "Pedregosa F. et al. Scikit-learn: Machine Learning in Python. Journal of Machine Learning Research. 2011. Vol. 12. P. 2825–2830.",
 "Platt J. Probabilistic Outputs for Support Vector Machines and Comparisons to Regularized Likelihood Methods. Advances in Large Margin Classifiers. MIT Press, 1999. P. 61–74.",
 "Nadeau C., Bengio Y. Inference for the Generalization Error. Machine Learning. 2003. Vol. 52. P. 239–281.",
 "Feist J., Grieco G., Groce A. Slither: A Static Analysis Framework for Smart Contracts. WETSEB 2019. IEEE/ACM.",
 "Etherscan Sepolia Testnet Explorer. URL: https://sepolia.etherscan.io/ (адреси контрактів: розділ 3.9 звіту ЛР 2).",
]
def ref(*ns): return "[" + ", ".join(str(n) for n in ns) + "]"
