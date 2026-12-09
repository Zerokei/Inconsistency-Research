// Evidence excerpts, not a compilable replacement contract.
// BscScan exact-match GymSinglePool implementation, read on 2026-10-21:
// https://bscscan.com/address/0x7df0bc661b6a239ae2f41f9548f6b17f7bd8328b#code
// Source lines 150-153:
    modifier onlyBank() {
        require(msg.sender == vaultContractAddress, "GymFarming:: Only bank");
        _;
    }

// Source lines 286-294:
    function depositFromOtherContract(
        uint256 _depositAmount,
        uint8 _periodId,
        bool isUnlocked,
        address _from
    ) external onlyBank {
        require(isPoolActive,'Contract is not running yet');
        _autoDeposit(_depositAmount,_periodId,isUnlocked,_from);
    }
