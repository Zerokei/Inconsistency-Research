# init-capital-h1 context

All upstream files below were fetched read-only from the official `init-capital/init-capital-contracts` repository at immutable commit `715c82e053b942b11f84a3c3b29076b2353d7f8b`, the same commit registered for `fixed/MarginTradingHook.sol`.

| Local file | Upstream path | GitHub blob SHA | SHA-256 of saved bytes | Reviewed range |
|---|---|---|---|---|
| `BaseMappingIdHook.sol` | `contracts/hook/BaseMappingIdHook.sol` | `5e360b163f5512ab8e6e4d3bbe2599ec8888ec91` | `1a1ceacd50c2633474073c595b9b1c472451c5bf7e4ab6df4d939d6d5d21aff0` | all lines |
| `UnderACM.sol` | `contracts/common/UnderACM.sol` | `8b61b6a8189fc06f35408616bc3110df8a5672c4` | `41e1d3d3076df7f90f908b743de6ae753a6c92582c9da327fcf76da9e7c83a7f` | all lines |
| `InitCore.sol` | `contracts/core/InitCore.sol` | `6bb01a34733ee310a462116d26714a69380bf8fe` | `b21fe8815bdfca98a563978beeb2002ca666da18961203c2e1ca556520f7274b` | all lines; authorization at 61-64, operations at 118-164, 219-244, callback at 511-520 |
| `PosManager.sol` | `contracts/core/PosManager.sol` | `7ba3a13914fd0b784c4f41a05bf22561bb069226` | `18a9e91555cbfb197cd76d72447040399997fff2fc9da9e85a34e26470be5fba` | all lines; authorization at 48-56, collateral removal at 248-260, ownership query at 336-339 |
| `IMarginTradingHook.sol` | `contracts/interfaces/hook/IMarginTradingHook.sol` | `a8845d0996e2e027eff05fca995775ddb1d83945` | `9ad4287ed73c3c302a3179c8f8010dc97f07bb373ceb610b933b1316a83bcaa6` | all lines |

Source URLs follow the form `https://github.com/init-capital/init-capital-contracts/blob/715c82e053b942b11f84a3c3b29076b2353d7f8b/<upstream-path>`.

The context establishes the hook's position-ID mapping, Core's `onlyAuthorized` checks, PositionManager's owner/approved check, and the callback sender propagation. It does not include all imported OpenZeppelin, lending-pool, swap-helper, oracle, or AccessControlManager implementations, nor a deployed proxy initialization/role configuration. No claim is made about those external implementations or deployment settings.
