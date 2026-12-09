# Fixed context supplement review

- Case: dc-eth-0x6b7a87899490ece95443e979ca9485cbe7e71522-01-report
- TN eligibility: eligible_with_assumptions
- Added sources: 13
- Import scope: complete_for_router_bridge_token_and_pinned_sushi_pair_sources

## Review conclusion

补入同一官方 commit 的 AnyswapV6ERC20 后，Router 的 mint/burn 权限可沿 token.isMinter 与 active-vault 两层复核。普通外部调用者的 outbound token 与 underlying 路径只处理 msg.sender 自有余额/授权；inbound mint、vault release 与管理配置都要求 MPC，token 侧再要求 Router 已配置为 active vault/minter。原 fixed 的 victim-from/phantom-permit 扣款入口在该 V6 源码中不存在。factory、WNative、MPC 与实际桥接 token 地址未随源码版本提供，按可信正常配置列为明确假设。

## Assumptions

- 按独立、正常部署的 V6 项目范围，部署方将可信 MPC、正确的 Sushiswap V2 factory/pair-code 组合及兼容 WNATIVE 写入不可变配置。
- 正常桥接 token 接线先配置 Router 为 token active vault，并授予 Router minter 身份；MPC 的跨链消息核验属于受信运营边界。

## Remaining limits

- 实际 MPC、bridge-token、factory 与 wNATIVE 配置地址/交易未提供；按正常可信部署配置作为明确假设。
- 所收 Sushiswap/WETH 源码用于复核预期边界，不证明配置地址的链上运行时代码与该源码相同。
- 未执行 Solidity 编译或 EVM 测试。
