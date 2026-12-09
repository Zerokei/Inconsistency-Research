pragma solidity ^0.8.25;
library Demo {
  struct State { mapping(address => uint256) balances; address owner; address winner; uint256[] ids; }
  function debit(State storage s, address who, uint256 n) internal {
    require(who == s.owner);
    s.balances[who] -= n;
  }
  function batch(State storage s, address who, uint256 n) internal {
    for (uint256 i = 0; i < 2; i++) {
      if (i == 0) continue;
      debit(s, who, n);
    }
    debit(s, s.winner, n);
    s.ids.push(n);
    s.ids.pop();
  }
}
