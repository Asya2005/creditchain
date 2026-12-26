// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {IBorrowerReputation} from "./interfaces/IBorrowerReputation.sol";

/// @title BorrowerReputation
/// @notice Лічильники кредитної історії позичальника: скільки позик погашено і скільки прострочено.
/// @dev Пише лише контракт із роллю RECORDER_ROLE (LoanBook). Персональних даних тут немає, лише адреса й числа.
contract BorrowerReputation is AccessControl, IBorrowerReputation {
    /// @notice Роль, що може записувати результат позики (її видають контракту LoanBook).
    bytes32 public constant RECORDER_ROLE = keccak256("RECORDER_ROLE");

    /// @notice Кредитна історія однієї адреси.
    struct Record {
        uint32 repaid;
        uint32 defaulted;
        uint128 volumeRepaid; // сумарна сума погашених основних боргів, wei
        uint40 lastUpdate;
    }

    mapping(address => Record) private _records;

    /// @notice Зафіксовано погашення.
    event RepaymentRecorded(address indexed borrower, uint256 principal, uint32 totalRepaid);
    /// @notice Зафіксовано дефолт.
    event DefaultRecorded(address indexed borrower, uint256 principal, uint32 totalDefaulted);

    /// @param admin Адміністратор, що видає RECORDER_ROLE.
    constructor(address admin) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
    }

    /// @inheritdoc IBorrowerReputation
    function recordRepaid(address borrower, uint256 principal) external onlyRole(RECORDER_ROLE) {
        Record storage r = _records[borrower];
        r.repaid += 1;
        r.volumeRepaid += uint128(principal);
        r.lastUpdate = uint40(block.timestamp);
        emit RepaymentRecorded(borrower, principal, r.repaid);
    }

    /// @inheritdoc IBorrowerReputation
    function recordDefault(address borrower, uint256 principal) external onlyRole(RECORDER_ROLE) {
        Record storage r = _records[borrower];
        r.defaulted += 1;
        r.lastUpdate = uint40(block.timestamp);
        emit DefaultRecorded(borrower, principal, r.defaulted);
    }

    /// @notice Кредитна історія адреси.
    function getRecord(address borrower) external view returns (Record memory) {
        return _records[borrower];
    }
}
