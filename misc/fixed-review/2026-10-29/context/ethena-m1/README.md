# ethena-m1 review context

All Ethena files below were read from the immutable official repository commit `4f409fb07a433d7ac397417274e1a47737ab92eb` (`ethena-labs/bbp-public-assets`). The three files under `ethena/` are direct local imports of the registered fixed file. The GitHub connector returned the full UTF-8 file bodies; their SHA-256 hashes are recorded in the review JSON.

The fixed snapshot omits its OpenZeppelin dependency, package manifest, and lockfile. For inherited behavior checks only, the review also captured `ERC4626.sol`, `ERC20.sol`, `AccessControl.sol`, `ERC20Permit.sol`, `ReentrancyGuard.sol`, and `SafeERC20.sol` from immutable OpenZeppelin tag `v4.9.3`. This tag is a compatible reference, not a proven dependency pin for the Ethena snapshot. Therefore this is not a complete exact build closure and no compile or runtime claim is made.

Relevant inherited paths read in the OpenZeppelin reference include ERC4626 `deposit`/`mint`/`withdraw`/`redeem` and `_deposit`/`_withdraw`, ERC20 `transfer`/`transferFrom`/`approve`/`_spendAllowance`/`_beforeTokenTransfer`, AccessControl role administration, and ERC20Permit nonce/signature handling. No proxy, factory, deployment initialization, or role assignment configuration for the particular deployed instance is included in the frozen case.
