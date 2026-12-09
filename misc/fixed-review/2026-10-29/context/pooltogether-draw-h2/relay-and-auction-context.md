# PoolTogether Draw Auction immutable context excerpts

These excerpts were fetched read-only through the GitHub connector from `GenerationSoftware/pt-v5-draw-auction@3041c7a5ec5c86c794fc7e6ba85d1400c13679ce`. They are excerpts for authorization-path review, not a complete compilation closure. Source URLs are immutable commit URLs.

## `src/abstract/RngAuctionRelayer.sol` (entire 39-line file)

URL: https://github.com/GenerationSoftware/pt-v5-draw-auction/blob/3041c7a5ec5c86c794fc7e6ba85d1400c13679ce/src/abstract/RngAuctionRelayer.sol

```solidity
abstract contract RngAuctionRelayer is AddressRemapper {
    RngAuction public immutable rngAuction;

    constructor(RngAuction _rngAuction) {
        rngAuction = _rngAuction;
    }

    function encodeCalldata(address rewardRecipient) internal returns (bytes memory) {
        if (!rngAuction.isRngComplete()) revert RngNotCompleted();
        (uint256 randomNumber, uint64 rngCompletedAt) = rngAuction.getRngResults();
        AuctionResult memory results = rngAuction.getLastAuctionResult();
        uint32 sequenceId = rngAuction.openSequenceId();
        results.recipient = remappingOf(results.recipient);
        return abi.encodeWithSelector(IRngAuctionRelayListener.rngComplete.selector, randomNumber, rngCompletedAt, rewardRecipient, sequenceId, results);
    }
}
```

## `src/RngAuctionRelayerDirect.sol` (entire 45-line file)

URL: https://github.com/GenerationSoftware/pt-v5-draw-auction/blob/3041c7a5ec5c86c794fc7e6ba85d1400c13679ce/src/RngAuctionRelayerDirect.sol

```solidity
contract RngAuctionRelayerDirect is RngAuctionRelayer {
    function relay(
        IRngAuctionRelayListener _rngAuctionRelayListener,
        address _relayRewardRecipient
    ) external returns (bytes memory) {
        bytes memory data = encodeCalldata(_relayRewardRecipient);
        (bool success, bytes memory returnData) = address(_rngAuctionRelayListener).call(data);
        if (!success) revert DirectRelayFailed(returnData);
        emit DirectRelaySuccess(_relayRewardRecipient, returnData);
        return returnData;
    }
}
```

## `src/abstract/AddressRemapper.sol` (entire 46-line file)

URL: https://github.com/GenerationSoftware/pt-v5-draw-auction/blob/3041c7a5ec5c86c794fc7e6ba85d1400c13679ce/src/abstract/AddressRemapper.sol

Relevant functions: `remappingOf(address)` reads a mapping and falls back to the input address; `remapTo(address)` calls `_remap(msg.sender, destination)`, so a caller can only remap its own address. There is no owner-only setter or arbitrary-address remapping path.

## `src/RngAuction.sol` (selected ranges 140-420)

URL: https://github.com/GenerationSoftware/pt-v5-draw-auction/blob/3041c7a5ec5c86c794fc7e6ba85d1400c13679ce/src/RngAuction.sol

`startRngRequest(address _rewardRecipient)` is public and permissionless. It obtains the configured RNG from `_nextRng`, requests randomness, and stores `_rewardRecipient`, the computed reward fraction, RNG instance, and request ID in `_lastAuction`. Its openness is the auction design; it does not expose a way for the caller to directly submit arbitrary results to `RngRelayAuction`.

`isRngComplete()` delegates to `_isRngComplete()`, which requires the request to be complete for the current sequence. `getRngResults()` reads `randomNumber` and `completedAt` from the RNG instance/request ID saved in `_lastAuction`. `getLastAuctionResult()` returns the saved recipient and reward fraction. The relay helper consumes these values to construct the callback. `setNextRngService(RNGInterface)` is `onlyOwner`; the owner/configuration is a trust assumption for the RNG source.

## Repository submodule boundary

URL: https://github.com/GenerationSoftware/pt-v5-draw-auction/blob/3041c7a5ec5c86c794fc7e6ba85d1400c13679ce/.gitmodules

The pinned repository uses git submodules for `pt-v5-prize-pool`, `pt-v5-rng-contracts`, `owner-manager-contracts`, OpenZeppelin, and other dependencies. The GitHub connector returned 404 when asked for these paths under the draw-auction repository; this pass did not establish their gitlink commit IDs or read the dependency implementation. Therefore the exact `PrizePool.closeDraw`/`withdrawReserve` manager checks and deployed role configuration remain outside this context bundle.
