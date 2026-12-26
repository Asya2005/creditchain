// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {LoanBook} from "../LoanBook.sol";

/// @notice Тестовий атакувальник: під час отримання ETH намагається повторно викликати withdraw().
contract WithdrawAttacker {
    LoanBook public immutable book;
    uint256 public reentries;
    bool public lastReentryFailed;

    constructor(LoanBook b) {
        book = b;
    }

    function request(uint256 amount, bytes32 h) external returns (uint256) {
        return book.requestLoan(amount, 30, h);
    }

    function attack() external {
        book.withdraw();
    }

    receive() external payable {
        ++reentries;
        try book.withdraw() {
            lastReentryFailed = false;
        } catch {
            lastReentryFailed = true;
        }
    }
}
