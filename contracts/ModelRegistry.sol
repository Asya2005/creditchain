// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import {AccessControl} from "@openzeppelin/contracts/access/AccessControl.sol";
import {IModelRegistry} from "./interfaces/IModelRegistry.sol";

/// @title ModelRegistry
/// @notice Реєстр версій ML-моделей: хеш файлу моделі, хеш картки моделі, поріг рішення.
/// @dev Завдяки реєстру через рік можна довести, яка саме модель (за хешем файлу) ухвалила рішення.
contract ModelRegistry is AccessControl, IModelRegistry {
    /// @notice Роль, що реєструє й вимикає версії моделей.
    bytes32 public constant MODEL_ADMIN_ROLE = keccak256("MODEL_ADMIN_ROLE");
    /// @notice Верхня межа порогу: 100 % у базисних пунктах.
    uint16 public constant MAX_THRESHOLD_BPS = 10_000;
    /// @notice Найбільша кількість записів за один виклик сторінкового читання.
    uint256 public constant MAX_PAGE = 50;

    /// @notice Опис версії моделі.
    struct ModelVersion {
        bytes32 modelHash; // SHA-256 файлу навченої моделі
        bytes32 cardHash; // SHA-256 картки моделі (model card)
        uint16 thresholdBps; // макс. ймовірність дефолту для схвалення
        uint40 registeredAt;
        bool active;
        string name;
    }

    mapping(bytes32 => ModelVersion) private _versions;
    bytes32[] private _ids;

    /// @notice Створено запис про версію моделі.
    event ModelRegistered(bytes32 indexed versionId, string name, bytes32 modelHash, bytes32 cardHash, uint16 thresholdBps);
    /// @notice Змінено прапорець активності версії.
    event ModelActiveChanged(bytes32 indexed versionId, bool active);
    /// @notice Змінено поріг рішення версії.
    event ThresholdChanged(bytes32 indexed versionId, uint16 oldBps, uint16 newBps);

    /// @notice Версія з таким ідентифікатором уже є.
    error VersionExists(bytes32 versionId);
    /// @notice Версії з таким ідентифікатором немає.
    error UnknownVersion(bytes32 versionId);
    /// @notice Поріг поза межами 0..10000.
    error InvalidThreshold(uint16 thresholdBps);
    /// @notice Нульовий хеш файлу моделі.
    error EmptyHash();
    /// @notice Порожня назва версії.
    error EmptyName();

    /// @param admin Адміністратор (отримує DEFAULT_ADMIN_ROLE і MODEL_ADMIN_ROLE).
    constructor(address admin) {
        _grantRole(DEFAULT_ADMIN_ROLE, admin);
        _grantRole(MODEL_ADMIN_ROLE, admin);
    }

    /// @notice Зареєструвати нову активну версію моделі.
    /// @param versionId Ідентифікатор версії (наприклад, keccak256("rf-v1")).
    /// @param name Людська назва.
    /// @param modelHash SHA-256 файлу моделі.
    /// @param cardHash SHA-256 картки моделі.
    /// @param thresholdBps Поріг схвалення у базисних пунктах.
    function registerVersion(bytes32 versionId, string calldata name, bytes32 modelHash, bytes32 cardHash, uint16 thresholdBps)
        external
        onlyRole(MODEL_ADMIN_ROLE)
    {
        if (_versions[versionId].registeredAt != 0) revert VersionExists(versionId);
        if (modelHash == bytes32(0) || cardHash == bytes32(0)) revert EmptyHash();
        if (bytes(name).length == 0) revert EmptyName();
        if (thresholdBps > MAX_THRESHOLD_BPS) revert InvalidThreshold(thresholdBps);
        _versions[versionId] = ModelVersion(modelHash, cardHash, thresholdBps, uint40(block.timestamp), true, name);
        _ids.push(versionId);
        emit ModelRegistered(versionId, name, modelHash, cardHash, thresholdBps);
    }

    /// @notice Увімкнути або вимкнути версію (вимкнена версія не може ухвалювати рішення).
    function setActive(bytes32 versionId, bool active) external onlyRole(MODEL_ADMIN_ROLE) {
        ModelVersion storage v = _versions[versionId];
        if (v.registeredAt == 0) revert UnknownVersion(versionId);
        v.active = active;
        emit ModelActiveChanged(versionId, active);
    }

    /// @notice Змінити поріг рішення версії.
    function setThreshold(bytes32 versionId, uint16 thresholdBps) external onlyRole(MODEL_ADMIN_ROLE) {
        ModelVersion storage v = _versions[versionId];
        if (v.registeredAt == 0) revert UnknownVersion(versionId);
        if (thresholdBps > MAX_THRESHOLD_BPS) revert InvalidThreshold(thresholdBps);
        emit ThresholdChanged(versionId, v.thresholdBps, thresholdBps);
        v.thresholdBps = thresholdBps;
    }

    /// @inheritdoc IModelRegistry
    function isActive(bytes32 versionId) external view returns (bool) {
        return _versions[versionId].active;
    }

    /// @inheritdoc IModelRegistry
    function decisionParams(bytes32 versionId) external view returns (bool active, uint16 thresholdBps) {
        ModelVersion storage v = _versions[versionId];
        return (v.active, v.thresholdBps);
    }

    /// @inheritdoc IModelRegistry
    function thresholdOf(bytes32 versionId) external view returns (uint16) {
        return _versions[versionId].thresholdBps;
    }

    /// @notice Прочитати запис про версію.
    function getVersion(bytes32 versionId) external view returns (ModelVersion memory) {
        ModelVersion memory v = _versions[versionId];
        // registeredAt == 0 означає «запису немає» (мітка існування, а не порівняння часу)
        // slither-disable-next-line incorrect-equality,timestamp
        if (v.registeredAt == 0) revert UnknownVersion(versionId);
        return v;
    }

    /// @notice Кількість зареєстрованих версій.
    function versionCount() external view returns (uint256) {
        return _ids.length;
    }

    /// @notice Сторінка ідентифікаторів версій (не більше MAX_PAGE за виклик).
    function getVersionIds(uint256 offset, uint256 limit) external view returns (bytes32[] memory page) {
        uint256 n = _ids.length;
        if (offset >= n) return new bytes32[](0);
        uint256 end = offset + (limit > MAX_PAGE ? MAX_PAGE : limit);
        if (end > n) end = n;
        page = new bytes32[](end - offset);
        for (uint256 i = offset; i < end; ++i) page[i - offset] = _ids[i];
    }
}
