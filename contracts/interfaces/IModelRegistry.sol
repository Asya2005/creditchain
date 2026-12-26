// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title IModelRegistry
/// @notice Інтерфейс реєстру версій ML-моделей, який використовує LoanBook.
interface IModelRegistry {
    /// @notice Чи зареєстрована версія й чи дозволено нею приймати рішення.
    function isActive(bytes32 versionId) external view returns (bool);

    /// @notice Активність і поріг версії одним викликом (економить газ порівняно з двома зверненнями).
    function decisionParams(bytes32 versionId) external view returns (bool active, uint16 thresholdBps);

    /// @notice Поріг рішення версії: найбільша ймовірність дефолту (у базисних пунктах), за якої заявку схвалюють.
    function thresholdOf(bytes32 versionId) external view returns (uint16);
}
