// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {Pausable} from "@openzeppelin/contracts/utils/Pausable.sol";
import {ReentrancyGuard} from "@openzeppelin/contracts/utils/ReentrancyGuard.sol";
import {EIP712} from "@openzeppelin/contracts/utils/cryptography/EIP712.sol";
import {ECDSA} from "@openzeppelin/contracts/utils/cryptography/ECDSA.sol";
import {IModelRegistry} from "./interfaces/IModelRegistry.sol";
import {IBorrowerReputation} from "./interfaces/IBorrowerReputation.sol";

/// @title LoanBook
/// @notice Книга мікропозик: позичальник подає заявку, оракул (ML-сервіс) оцінює ризик дефолту,
///         кредитор фінансує схвалену позику, позичальник її повертає з відсотками.
/// @dev Головна сутність Loan є скінченним автоматом (див. enum State). Усі виплати за схемою
///      «отримувач забирає сам» (pull payments): contract лише записує борг у pending, гроші виводить withdraw().
///      У ланцюгу лежать тільки суми, хеші й ідентифікатор версії моделі, персональних даних немає.
contract LoanBook is AccessControl, Pausable, ReentrancyGuard, EIP712 {
    // ------------------------------------------------------------------ ролі й константи
    /// @notice Роль оракула: єдина, що може записувати результат моделі.
    bytes32 public constant ORACLE_ROLE = keccak256("ORACLE_ROLE");
    /// @notice Роль, що вмикає й вимикає аварійну паузу.
    bytes32 public constant PAUSER_ROLE = keccak256("PAUSER_ROLE");

    /// @notice Найменша сума позики, wei.
    uint256 public constant MIN_PRINCIPAL = 0.0001 ether;
    /// @notice Найбільша сума позики, wei.
    uint256 public constant MAX_PRINCIPAL = 10 ether;
    /// @notice Мінімальний строк позики, днів.
    uint256 public constant MIN_DURATION_DAYS = 7;
    /// @notice Максимальний строк позики, днів.
    uint256 public constant MAX_DURATION_DAYS = 180;
    /// @notice Скільки заявок одного позичальника можуть бути «в роботі» одночасно.
    uint256 public constant MAX_OPEN_REQUESTS = 3;
    /// @notice Скільки схвалення чекає на кредитора, секунд.
    uint256 public constant APPROVAL_TTL = 7 days;
    /// @notice Пільговий період після строку, поки дефолт ще не можна оголосити, секунд.
    uint256 public constant GRACE_PERIOD = 3 days;
    /// @notice Базова річна ставка, базисні пункти (5 %).
    uint256 public constant BASE_RATE_BPS = 500;
    /// @notice Множник надбавки за ризик: ставка = база + 2 × ймовірність дефолту.
    uint256 public constant RISK_MULTIPLIER = 2;
    /// @notice Найбільша кількість записів за один виклик сторінкового читання.
    uint256 public constant MAX_PAGE = 50;
    /// @dev Тип підпису EIP-712 для результату оцінювання.
    bytes32 public constant SCORE_TYPEHASH =
        keccak256("Score(uint256 loanId,uint256 pdBps,bytes32 modelVersion,bytes32 inputHash,uint256 deadline)");

    // ------------------------------------------------------------------ дані
    /// @notice Стани позики (скінченний автомат).
    enum State {
        None, // 0: запису немає
        Requested, // 1: подано заявку, чекає на оракул
        Approved, // 2: схвалено моделлю, чекає на кредитора
        Rejected, // 3: відхилено моделлю (кінцевий)
        Cancelled, // 4: скасовано позичальником або прострочено (кінцевий)
        Funded, // 5: профінансовано, гроші в pending позичальника
        Repaid, // 6: погашено (кінцевий)
        Defaulted // 7: прострочено (кінцевий)
    }

    /// @notice Позика.
    struct Loan {
        address borrower;
        uint40 requestedAt;
        uint16 pdBps;
        uint16 rateBps;
        uint16 durationDays;
        State state;
        address lender;
        uint40 scoredAt;
        uint40 fundedAt;
        uint128 principal;
        bytes32 featuresHash; // SHA-256 анкети (сама анкета лежить поза ланцюгом)
        bytes32 inputHash; // SHA-256 вектора ознак, поданого в модель
        bytes32 modelVersion; // ідентифікатор версії моделі з ModelRegistry
    }

    IModelRegistry public immutable registry;
    IBorrowerReputation public immutable reputation;

    Loan[] private _loans; // індекс 0 не використовується
    mapping(address => uint256[]) private _borrowerLoans;
    mapping(address => uint256) public openRequests;
    /// @notice Суми, які адреса може забрати (pull payments).
    mapping(address => uint256) public pending;
    /// @notice Сума всіх pending: баланс контракту завжди дорівнює їй.
    uint256 public totalPending;

    // ------------------------------------------------------------------ події
    /// @notice Подано заявку.
    event LoanRequested(uint256 indexed id, address indexed borrower, uint256 principal, uint256 durationDays, bytes32 featuresHash);
    /// @notice Оракул записав результат моделі.
    event LoanScored(
        uint256 indexed id, uint256 pdBps, bytes32 indexed modelVersion, bytes32 inputHash, bool approved, uint256 rateBps
    );
    /// @notice Позику профінансовано.
    event LoanFunded(uint256 indexed id, address indexed lender, uint256 amount);
    /// @notice Позику погашено.
    event LoanRepaid(uint256 indexed id, address indexed borrower, uint256 amount);
    /// @notice Позика прострочена.
    event LoanDefaulted(uint256 indexed id, address indexed lender);
    /// @notice Позику скасовано.
    event LoanCancelled(uint256 indexed id, address indexed by);
    /// @notice Виведено кошти.
    event Withdrawn(address indexed account, uint256 amount);
    /// @notice Замінено адресу оракула.
    event OracleReplaced(address indexed oldOracle, address indexed newOracle);

    // ------------------------------------------------------------------ помилки
    /// @notice Сума позики поза допустимими межами.
    error InvalidPrincipal(uint256 amount);
    /// @notice Строк позики поза допустимими межами.
    error InvalidDuration(uint256 days_);
    /// @notice Нульовий хеш анкети чи вхідних даних.
    error EmptyHash();
    /// @notice Занадто багато відкритих заявок.
    error TooManyOpenRequests();
    /// @notice Позики з таким номером немає.
    error LoanNotFound(uint256 id);
    /// @notice Недозволений перехід стану.
    error InvalidState(uint256 id, State current);
    /// @notice Викликати може лише позичальник цієї позики.
    error OnlyBorrower();
    /// @notice Позичальник не може фінансувати власну позику.
    error SelfFunding();
    /// @notice Надіслано не ту суму.
    error WrongAmount(uint256 expected, uint256 got);
    /// @notice Схвалення втратило чинність.
    error ApprovalExpired(uint256 id);
    /// @notice Строк повернення вже минув.
    error RepaymentOverdue(uint256 id);
    /// @notice Дефолт ще не можна оголосити.
    error NotYetDefaulted(uint256 id);
    /// @notice Версія моделі не зареєстрована або вимкнена.
    error ModelNotActive(bytes32 versionId);
    /// @notice Ймовірність дефолту більша за 100 %.
    error InvalidProbability(uint256 pdBps);
    /// @notice Немає чого виводити.
    error NothingToWithdraw();
    /// @notice Не вдалося переказати ETH.
    error TransferFailed();
    /// @notice Підпис оракула недійсний.
    error InvalidSignature();
    /// @notice Підпис прострочений.
    error SignatureExpired();
    /// @notice Некоректна адреса оракула.
    error InvalidOracle();

    // ------------------------------------------------------------------ конструктор
    /// @param admin Адміністратор.
    /// @param oracle Початковий оракул.
    /// @param registry_ Реєстр версій моделей.
    /// @param reputation_ Облік кредитної історії.
    constructor(address admin, address oracle, IModelRegistry registry_, IBorrowerReputation reputation_) EIP712("CreditChain", "1") {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(PAUSER_ROLE, admin);
        _grantRole(ORACLE_ROLE, oracle);
        registry = registry_;
        reputation = reputation_;
        _loans.push(); // зарезервувати індекс 0
    }

    // ------------------------------------------------------------------ користувачі
    /// @notice Подати заявку на позику.
    /// @param principal Сума, wei.
    /// @param durationDays Строк, днів.
    /// @param featuresHash SHA-256 анкети (анкета зберігається поза ланцюгом).
    /// @return id Номер позики.
    function requestLoan(uint256 principal, uint256 durationDays, bytes32 featuresHash) external whenNotPaused returns (uint256 id) {
        if (principal < MIN_PRINCIPAL || principal > MAX_PRINCIPAL) revert InvalidPrincipal(principal);
        if (durationDays < MIN_DURATION_DAYS || durationDays > MAX_DURATION_DAYS) revert InvalidDuration(durationDays);
        if (featuresHash == bytes32(0)) revert EmptyHash();
        uint256 open = openRequests[msg.sender];
        if (open >= MAX_OPEN_REQUESTS) revert TooManyOpenRequests();
        openRequests[msg.sender] = open + 1;
        id = _loans.length;
        Loan storage l = _loans.push();
        l.borrower = msg.sender;
        l.principal = uint128(principal);
        l.durationDays = uint16(durationDays);
        l.state = State.Requested;
        l.requestedAt = uint40(block.timestamp);
        l.featuresHash = featuresHash;
        _borrowerLoans[msg.sender].push(id);
        emit LoanRequested(id, msg.sender, principal, durationDays, featuresHash);
    }

    /// @notice Скасувати власну заявку або схвалену, але ще не профінансовану позику.
    /// @param id Номер позики.
    function cancel(uint256 id) external {
        Loan storage l = _get(id);
        if (l.borrower != msg.sender) revert OnlyBorrower();
        if (l.state != State.Requested && l.state != State.Approved) revert InvalidState(id, l.state);
        l.state = State.Cancelled;
        unchecked { --openRequests[msg.sender]; } // безпечно: лічильник збільшено при подачі заявки
        emit LoanCancelled(id, msg.sender);
    }

    /// @notice Профінансувати схвалену позику: ETH потрапляє в pending позичальника.
    /// @param id Номер позики.
    function fund(uint256 id) external payable whenNotPaused nonReentrant {
        Loan storage l = _get(id);
        if (l.state != State.Approved) revert InvalidState(id, l.state);
        // slither-disable-next-line timestamp
        if (block.timestamp > l.scoredAt + APPROVAL_TTL) revert ApprovalExpired(id);
        address borrower = l.borrower;
        uint256 amount = l.principal;
        if (msg.sender == borrower) revert SelfFunding();
        if (msg.value != amount) revert WrongAmount(amount, msg.value);
        l.state = State.Funded;
        l.lender = msg.sender;
        l.fundedAt = uint40(block.timestamp);
        unchecked { --openRequests[borrower]; } // безпечно: заявка була відкритою (стан Approved)
        pending[borrower] += amount;
        totalPending += amount;
        emit LoanFunded(id, msg.sender, amount);
    }

    /// @notice Погасити позику точною сумою «основний борг + відсотки» у межах строку.
    /// @param id Номер позики.
    function repay(uint256 id) external payable nonReentrant {
        Loan storage l = _get(id);
        if (l.borrower != msg.sender) revert OnlyBorrower();
        if (l.state != State.Funded) revert InvalidState(id, l.state);
        // slither-disable-next-line timestamp
        if (block.timestamp > l.fundedAt + uint256(l.durationDays) * 1 days) revert RepaymentOverdue(id);
        uint256 due = _repayAmount(l);
        if (msg.value != due) revert WrongAmount(due, msg.value);
        l.state = State.Repaid;
        pending[l.lender] += due;
        totalPending += due;
        reputation.recordRepaid(msg.sender, l.principal);
        emit LoanRepaid(id, msg.sender, due);
    }

    /// @notice Оголосити дефолт, коли строк і пільговий період минули. Може викликати будь-хто.
    /// @param id Номер позики.
    function markDefault(uint256 id) external {
        Loan storage l = _get(id);
        if (l.state != State.Funded) revert InvalidState(id, l.state);
        // slither-disable-next-line timestamp
        if (block.timestamp <= l.fundedAt + uint256(l.durationDays) * 1 days + GRACE_PERIOD) revert NotYetDefaulted(id);
        l.state = State.Defaulted;
        emit LoanDefaulted(id, l.lender);
        reputation.recordDefault(l.borrower, l.principal); // довірений контракт з нашою ж роллю; після зміни стану
    }

    /// @notice Забрати свої кошти (pull payment). Стан обнуляється до переказу.
    function withdraw() external nonReentrant {
        uint256 amount = pending[msg.sender];
        if (amount == 0) revert NothingToWithdraw();
        pending[msg.sender] = 0;
        unchecked { totalPending -= amount; } // безпечно: totalPending ≥ pending[msg.sender] (інваріант, перевіряється тестами)
        // slither-disable-next-line low-level-calls
        (bool ok,) = msg.sender.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit Withdrawn(msg.sender, amount);
    }

    // ------------------------------------------------------------------ оракул
    /// @notice Записати результат моделі (викликає оракул).
    /// @param id Номер позики.
    /// @param pdBps Ймовірність дефолту, базисні пункти (0..10000).
    /// @param modelVersion Версія моделі з ModelRegistry.
    /// @param inputHash SHA-256 вектора ознак, поданого в модель.
    function submitScore(uint256 id, uint256 pdBps, bytes32 modelVersion, bytes32 inputHash) external onlyRole(ORACLE_ROLE) whenNotPaused {
        _applyScore(id, pdBps, modelVersion, inputHash);
    }

    /// @notice Те саме, але оракул підписує результат (EIP-712), а транзакцію може надіслати хто завгодно.
    /// @param id Номер позики.
    /// @param pdBps Ймовірність дефолту, базисні пункти.
    /// @param modelVersion Версія моделі.
    /// @param inputHash Хеш вхідних даних.
    /// @param deadline Момент, після якого підпис недійсний.
    /// @param signature Підпис оракула.
    function submitScoreSigned(
        uint256 id,
        uint256 pdBps,
        bytes32 modelVersion,
        bytes32 inputHash,
        uint256 deadline,
        bytes calldata signature
    ) external whenNotPaused {
        // slither-disable-next-line timestamp
        if (block.timestamp > deadline) revert SignatureExpired();
        bytes32 digest = _hashTypedDataV4(keccak256(abi.encode(SCORE_TYPEHASH, id, pdBps, modelVersion, inputHash, deadline)));
        address signer = ECDSA.recover(digest, signature);
        if (!hasRole(ORACLE_ROLE, signer)) revert InvalidSignature();
        _applyScore(id, pdBps, modelVersion, inputHash);
    }

    function _applyScore(uint256 id, uint256 pdBps, bytes32 modelVersion, bytes32 inputHash) private {
        Loan storage l = _get(id);
        if (l.state != State.Requested) revert InvalidState(id, l.state);
        if (pdBps > 10_000) revert InvalidProbability(pdBps);
        (bool active, uint16 threshold) = registry.decisionParams(modelVersion);
        if (!active) revert ModelNotActive(modelVersion);
        if (inputHash == bytes32(0)) revert EmptyHash();
        bool approved = pdBps <= threshold;
        l.pdBps = uint16(pdBps);
        l.modelVersion = modelVersion;
        l.inputHash = inputHash;
        l.scoredAt = uint40(block.timestamp);
        if (approved) {
            l.state = State.Approved;
            l.rateBps = uint16(BASE_RATE_BPS + RISK_MULTIPLIER * pdBps);
        } else {
            l.state = State.Rejected;
            unchecked { --openRequests[l.borrower]; } // безпечно: заявка була відкритою (стан Requested)
        }
        emit LoanScored(id, pdBps, modelVersion, inputHash, approved, l.rateBps);
    }

    // ------------------------------------------------------------------ адміністрування
    /// @notice Замінити адресу оракула: старий втрачає роль, новий отримує.
    /// @param oldOracle Поточний оракул.
    /// @param newOracle Новий оракул.
    function replaceOracle(address oldOracle, address newOracle) external onlyRole(DEFAULT_ADMIN_ROLE) {
        if (newOracle == address(0) || newOracle == oldOracle || !hasRole(ORACLE_ROLE, oldOracle)) revert InvalidOracle();
        _revokeRole(ORACLE_ROLE, oldOracle);
        _grantRole(ORACLE_ROLE, newOracle);
        emit OracleReplaced(oldOracle, newOracle);
    }

    /// @notice Увімкнути аварійну паузу: нові заявки, оцінки й фінансування блокуються,
    ///         а repay, withdraw і markDefault працюють, щоб користувачі не втратили гроші.
    function pause() external onlyRole(PAUSER_ROLE) {
        _pause();
    }

    /// @notice Вимкнути аварійну паузу.
    function unpause() external onlyRole(PAUSER_ROLE) {
        _unpause();
    }

    // ------------------------------------------------------------------ читання
    /// @notice Прочитати позику.
    function getLoan(uint256 id) external view returns (Loan memory) {
        return _get(id);
    }

    /// @notice Сума повернення (основний борг + відсотки) для схваленої позики.
    function repayAmountOf(uint256 id) external view returns (uint256) {
        return _repayAmount(_get(id));
    }

    /// @notice Кількість позик.
    function loanCount() external view returns (uint256) {
        return _loans.length - 1;
    }

    /// @notice Сторінка позик: номери від offset+1, не більше MAX_PAGE за виклик.
    function getLoans(uint256 offset, uint256 limit) external view returns (Loan[] memory page) {
        uint256 n = _loans.length - 1;
        if (offset >= n) return new Loan[](0);
        uint256 end = offset + (limit > MAX_PAGE ? MAX_PAGE : limit);
        if (end > n) end = n;
        page = new Loan[](end - offset);
        for (uint256 i = offset; i < end; ++i) page[i - offset] = _loans[i + 1];
    }

    /// @notice Кількість позик позичальника.
    function borrowerLoanCount(address borrower) external view returns (uint256) {
        return _borrowerLoans[borrower].length;
    }

    /// @notice Сторінка номерів позик позичальника.
    function getBorrowerLoans(address borrower, uint256 offset, uint256 limit) external view returns (uint256[] memory page) {
        uint256[] storage all = _borrowerLoans[borrower];
        uint256 n = all.length;
        if (offset >= n) return new uint256[](0);
        uint256 end = offset + (limit > MAX_PAGE ? MAX_PAGE : limit);
        if (end > n) end = n;
        page = new uint256[](end - offset);
        for (uint256 i = offset; i < end; ++i) page[i - offset] = all[i];
    }

    /// @notice Хеш EIP-712 для підпису результату (допоміжний для оракула й тестів).
    function scoreDigest(uint256 id, uint256 pdBps, bytes32 modelVersion, bytes32 inputHash, uint256 deadline) external view returns (bytes32) {
        return _hashTypedDataV4(keccak256(abi.encode(SCORE_TYPEHASH, id, pdBps, modelVersion, inputHash, deadline)));
    }

    /// @dev Сума повернення обчислюється, а не зберігається (економить слот сховища на кожну схвалену позику).
    function _repayAmount(Loan storage l) private view returns (uint256) {
        uint256 rate = l.rateBps;
        if (rate == 0) return 0;
        return uint256(l.principal) + (uint256(l.principal) * rate * l.durationDays) / (365 * 10_000);
    }

    function _get(uint256 id) private view returns (Loan storage) {
        if (id == 0 || id >= _loans.length) revert LoanNotFound(id);
        return _loans[id];
    }
}
