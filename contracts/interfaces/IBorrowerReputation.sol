// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title IBorrowerReputation
/// @notice Інтерфейс обліку кредитної історії позичальників на ланцюгу.
interface IBorrowerReputation {
    /// @notice Записати успішне погашення позики.
    function recordRepaid(address borrower, uint256 principal) external;

    /// @notice Записати прострочення (дефолт) позики.
    function recordDefault(address borrower, uint256 principal) external;
}
