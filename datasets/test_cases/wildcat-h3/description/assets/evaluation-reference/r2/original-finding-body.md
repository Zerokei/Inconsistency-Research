# Lines of code

https://github.com/code-423n4/2023-10-wildcat/blob/main/src/market/WildcatMarketConfig.sol#L134-L144
https://github.com/code-423n4/2023-10-wildcat/blob/main/src/market/WildcatMarket.sol#L142-L161


# Vulnerability details

## Impact
Without ability to update `maxTotalSupply`, `borrower` has no way to raise more asset in specific market. Even worse, `borrower` has to pay extra interest for unused assets all the time because `borrower` has no way to reduce the max total supply of the market. 

Similarly, `borrower` has to pay extra interest to the no longer used market all the time because there is no way to close it.

## Proof of Concept
There are access controls on function [`setMaxTotalSupply()`](https://github.com/code-423n4/2023-10-wildcat/blob/main/src/market/WildcatMarketConfig.sol#L134-L144) and [`closeMarket()`](https://github.com/code-423n4/2023-10-wildcat/blob/main/src/market/WildcatMarket.sol#L142-L161) Only `WildcatMarketController` is allowed to access them. But there is no any function in `WildcatMarketController`  allowing `borrower` to access them.

## Tools Used
Manual review
## Recommended Mitigation Steps
Add `setMaxTotalSupply()` and `closeMarket()` in [`WildcatMarketController`](https://github.com/code-423n4/2023-10-wildcat/blob/main/src/WildcatMarketController.sol) to allow `borrower` access these functions:
```solidity
  function setMaxTotalSupply(address market, uint256 _maxTotalSupply) external onlyBorrower {
    WildcatMarket(market).setMaxTotalSupply(_maxTotalSupply);
  }
  function closeMarket(address market) external onlyBorrower {
    WildcatMarket(market).closeMarket();
  }
```


## Assessed type

Access Control