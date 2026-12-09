// Evidence excerpt, not a compilable replacement contract.
// BscScan exact-match source, GymVaultsBank implementation:
// https://bscscan.com/address/0x74Fa4cF554b2C9a29FaF043356ceCE250c9d591a#code
// Original source lines 686-711, copied from its source editor on 2026-10-21.
    function claimAndDepositSinglePool(
        uint256 _pid,
        bool _isUnlocked,
        uint8 _periodId
    ) external {
        PoolInfo storage pool = poolInfo[_pid];
        UserInfo storage user = userInfo[_pid][msg.sender];
        updatePool(_pid);
        uint256 pending = (user.shares * pool.accRewardPerShare) / (1e18) - (user.rewardDebt);
        if (pending > 0) {
            uint256 distributeRewardTokenAmt = pending * RELATIONSHIP_REWARD / 100;
            IERC20(rewardPoolInfo.rewardToken).safeTransfer(relationship, distributeRewardTokenAmt);
            _distributeRewards(distributeRewardTokenAmt, rewardPoolInfo.rewardToken);

            IERC20(rewardPoolInfo.rewardToken).approve(singlePoolAddress, (pending - distributeRewardTokenAmt));
            IERC20(rewardPoolInfo.rewardToken).safeTransfer(singlePoolAddress, (pending - distributeRewardTokenAmt));

            IGymSinglePool(singlePoolAddress).depositFromOtherContract(
                (pending - distributeRewardTokenAmt),
                _periodId,
                _isUnlocked,
                msg.sender
            );
        }
        user.rewardDebt = (user.shares * (pool.accRewardPerShare)) / (1e18);
    }
