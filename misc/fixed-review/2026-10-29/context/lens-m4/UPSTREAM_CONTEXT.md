# lens-m4 immutable upstream context

All material below was read from the official `lens-protocol/core` repository at commit `4fb7e3a5555ebafb004830b50c265b7501b2886c`. This is the same commit recorded for the fixed `FollowNFT.sol`. The GitHub connector's `sha` values below are Git blob object IDs; the saved excerpt/file SHA-256 values are included separately. No branch head or different version was used.

| Saved file | Upstream path and range | Connector blob ID | Saved SHA-256 |
|---|---|---|---|
| `contracts__libraries__FollowLib.sol` | `contracts/libraries/FollowLib.sol`, full file | `73bf27392e7398a0e48332f80363485dd8389bf9` | `4d1f27a5bec1429d9cdf572709a8966baf5539fe38c7894a52c6a9b7cdac2f89` |
| `contracts__base__HubRestricted.sol` | `contracts/base/HubRestricted.sol`, full file | `028ca0b058fc48740c4e820fb79525ede278448a` | `39c4d8a51aec1696708c14f9f972150b94c8e77add51558734daecb5d738d62d` |
| `contracts__base__upgradeability__FollowNFTProxy.sol` | `contracts/base/upgradeability/FollowNFTProxy.sol`, full file | `acbdd9d2eb4eb1a6f7bfb03e4e7c62ea6e0d0576` | `e3c61b57c7860920ddad959d8bb18f68e302ec67c7fa5d47a46b7d6f0bda586e` |
| `contracts__LensHub.sol__L316-408.txt` | `contracts/LensHub.sol`, lines 316–408 | `d1e9c68e24415ce4ba83f6406e196bc0d94c5b8a` | `a044dba65a8918f574cf56950b8f62b2904d31ba1ef8fea2ba91648fa8545630` |
| `contracts__base__LensBaseERC721.sol__L135-210.txt` | `contracts/base/LensBaseERC721.sol`, lines 135–210 | `464f293d766f67cef54525a2f9240205421de681` | `e84e5007b76a84890dfa61dbc9c3cff2c4b78c5bfad0d4035500646e97c8ed69` |
| `contracts__base__LensBaseERC721.sol__L266-415.txt` | `contracts/base/LensBaseERC721.sol`, lines 266–415 | `464f293d766f67cef54525a2f9240205421de681` | `80db6ce9241fa7efeabc39a91f8e8745d467fecb92aa2164a3ae02cd7bcfdb9e` |
| `contracts__base__LensProfiles.sol__L35-70.txt` | `contracts/base/LensProfiles.sol`, lines 35–70 | `04fc1c8e39a4671cc2e6fd7154894eb1e338746a` | `26385d434ca5cf9e31becafc7916d3b5dd49ec218c5cf0b7445f62578d3c0edd` |

## Authorization trace

- `LensHub.unfollow` and `unfollowWithSig` require `whenNotPaused`; the former validates that the executor controls or is delegated for the unfollower profile. They dispatch through `FollowLib.unfollow` to the profile's `IFollowNFT.unfollow`.
- `FollowNFT.unfollow` is `onlyHub`; `HubRestricted` binds `HUB` immutably. It checks wrapped-token ownership/operator conditions before clearing the follow relation.
- `FollowLib._deployFollowNFT` creates `FollowNFTProxy` with encoded `initialize(profileId)`. The proxy constructor delegate-calls initialization in the same creation transaction and derives `HUB` from its deploying LensHub. This makes the initializer's missing `onlyHub` modifier not externally front-runnable through this official deployment route.
- The inherited ERC721 methods require owner, token approval, or operator approval for transfers and burns. `FollowNFT._beforeTokenTransfer` adds `whenNotPaused` to mint, transfer, and burn hooks.
- `removeFollower` independently requires the wrapped follow-token owner or an approved-for-all operator. `burn` retains inherited ERC721 owner/approval checks. Both now check protocol pause state before the unfollow state transition.

## Context limits

The dataset includes only `FollowNFT.sol`; it does not include a complete local import closure. The saved upstream material covers the original finding's dispatch, proxy initialization, Hub restriction, ERC721 identity checks and pause hook. It does not reproduce every imported definition or all Lens governance/deployment configuration. In particular, `ERC2981CollectionRoyalties.sol`, `Types.sol`, `Errors.sol`, `StorageLib.sol`, `FollowTokenURILib.sol`, the Lens interfaces, and the pinned OpenZeppelin dependency sources were not saved as local context. The focused M-04 fix can be determined; a comprehensive audit of all inherited behavior and governance policy remains bounded by these omissions.
