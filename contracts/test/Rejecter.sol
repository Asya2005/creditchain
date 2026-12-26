// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {LoanBook} from "../LoanBook.sol";

/// @notice Тестовий контракт без receive(): імітує позичальника, якому не можна переказати ETH.
contract Rejecter {
    function request(LoanBook book, uint256 amount, bytes32 h) external returns (uint256) {
        return book.requestLoan(amount, 30, h);
    }

    function withdrawFrom(LoanBook book) external {
        book.withdraw();
    }
}
