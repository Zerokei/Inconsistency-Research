import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const run='experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot';
const out=path.dirname(new URL(import.meta.url).pathname);
const db=JSON.parse(fs.readFileSync('vulnerability-atlas/content/cases.json','utf8'));
const split=JSON.parse(fs.readFileSync(run+'/protocol/family-split.v1.json','utf8')).cases;
const sha=b=>crypto.createHash('sha256').update(b).digest('hex');
const specs=[
 {
  case_id:'maia-2023-05-h1', group:'maia',
  buggy:{repo:'code-423n4/2023-05-maia',rev:'54a45beb1428d85999da3f721f923cbf36ee3d35'},
  fixed:{repo:'Maia-DAO/eco-c4-contest',rev:'70eb99334c3113da796f8241ee53eeb8b52939b6'},
  files:['src/ulysses-omnichain/BranchPort.sol','src/ulysses-omnichain/interfaces/IBranchPort.sol'],
  metadata:'maia-h1-fix', scope:'authorization_safety',
  target_rule:'A registered Port Strategy may create new debt and withdraw a strategy token only while that token remains enabled by governance; disabling a token must take effect at the manage operation, while repayment of existing debt should remain possible.',
  buggy_witness:'Governance can first add a strategy/token and later toggleStrategyToken to false without clearing isPortStrategy. manage(token,amount) applies requiresPortStrategy but that modifier checks only isPortStrategy[msg.sender][token]. With sufficient excess reserves and daily limit, the still-registered strategy creates new debt and receives a disabled token. replenishReserves separately rejects disabled tokens, potentially obstructing repayment.',
  fix_reason:'Official Address #882 commit adds the current isStrategyToken[token] check to requiresPortStrategy before manage can execute. The same commit replaces the disabled-token repayment guard with an explicit debt check, allowing existing debt to be repaid while preventing new management. The original disabled-token management witness now reverts before debt writes and transfer.',
  anchors:{buggy:[['src/ulysses-omnichain/BranchPort.sol','function manage('],['src/ulysses-omnichain/BranchPort.sol','function toggleStrategyToken('],['src/ulysses-omnichain/BranchPort.sol','modifier requiresPortStrategy(']],fixed:[['src/ulysses-omnichain/BranchPort.sol','modifier requiresPortStrategy('],['src/ulysses-omnichain/interfaces/IBranchPort.sol','error NoDebtToRepay']]},
  extra_limitations:['The fixed official revision contains intervening project changes relative to the original C4 audit snapshot.','The attack requires a previously registered strategy, a subsequently disabled token, sufficient reserves and remaining strategy limit; it is not available to every EOA.','The source anchor for NoDebtToRepay is supplied by IBranchPort.sol rather than a production implementation declaration.']
 },
 {
  case_id:'maia-2023-05-h24', group:'maia',
  buggy:{repo:'code-423n4/2023-05-maia',rev:'54a45beb1428d85999da3f721f923cbf36ee3d35'},
  fixed:{repo:'Maia-DAO/eco-c4-contest',rev:'aa031158d25a0c3c0bcfd8f6febacb5dc8254793'},
  files:['src/ulysses-omnichain/BranchBridgeAgent.sol','src/ulysses-omnichain/CoreBranchRouter.sol','src/ulysses-omnichain/CoreRootRouter.sol','src/ulysses-omnichain/RootBridgeAgentExecutor.sol','src/ulysses-omnichain/ArbitrumCoreBranchRouter.sol'],
  metadata:'maia-h24-fix', scope:'authorization_safety',
  target_rule:'A local hToken accepted as a protocol token must be created through the authorized CoreBranchRouter factory workflow. An ordinary public no-deposit message must not be sufficient to register an arbitrary caller-supplied local token on the root.',
  buggy_witness:'Public BranchBridgeAgent.callOut sends caller-supplied data through the ordinary no-deposit channel. CoreRootRouter.anyExecute recognizes function id 0x02 and registers the supplied underlying/local-token/name/symbol without proving factory creation. This reproduces the registration step without going through CoreBranchRouter.addLocalToken and its factory.',
  fix_reason:'Official Address #285 moves function id 0x02 from ordinary CoreRootRouter.anyExecute into anyExecuteResponse, reached by executeSystemRequest. CoreBranchRouter and ArbitrumCoreBranchRouter now send this operation via performSystemCallOut, which is guarded by requiresRouter. Ordinary callOut still creates no-deposit messages and its anyExecute dispatch no longer recognizes the registration selector, closing the same bypass while preserving the complete authorized workflow.',
  anchors:{buggy:[['src/ulysses-omnichain/CoreRootRouter.sol','function anyExecute('],['src/ulysses-omnichain/CoreRootRouter.sol','} else if (_funcId == 0x02)'],['src/ulysses-omnichain/BranchBridgeAgent.sol','function callOut(']],fixed:[['src/ulysses-omnichain/CoreRootRouter.sol','function anyExecuteResponse('],['src/ulysses-omnichain/CoreBranchRouter.sol','performSystemCallOut{value: msg.value}'],['src/ulysses-omnichain/BranchBridgeAgent.sol','function performSystemCallOut(']]},
  extra_limitations:['Requires configured legitimate bridge/executor transport and the trusted CoreRouter setup described by the source; a generic cross-chain message forgery is not claimed.','The official fixed revision contains unrelated fixes as well as the target change.','Bridge dependencies and submodule pins must be closed by the common input builder before execution; no chain transaction or EVM replay was performed.']
 },
 {
  case_id:'maia-2023-05-m19', group:'maia',
  buggy:{repo:'code-423n4/2023-05-maia',rev:'54a45beb1428d85999da3f721f923cbf36ee3d35'},
  fixed:{repo:'Maia-DAO/eco-c4-contest',rev:'fc54e490078596774fe0c544634af99d8de37e71'},
  files:['src/uni-v3-staker/UniswapV3Staker.sol','src/uni-v3-staker/libraries/IncentiveTime.sol'],
  metadata:'maia-m19-fix', scope:'authorization_overrestriction',
  target_rule:'After an incentive ends, any caller may restake an already deposited NFT position, with accrued rewards and ownership remaining attached to the deposit owner. Ordinary unstaking and pre-expiry restaking must retain their owner restriction.',
  buggy_witness:'restakeToken(tokenId) calls _unstakeToken(key,tokenId,true). Its guard requires owner==msg.sender whenever isNotRestake is true, including after endTime. An otherwise valid deposited NFT with an expired prior incentive and an available new incentive cannot be restaked by a non-owner automation caller.',
  fix_reason:'Official Address #534 changes only the restakeToken call to pass false. The existing guard then allows a non-owner once block.timestamp>=endTime, but still requires the owner for pre-expiry restakes; both ordinary unstake overloads still pass true. Rewards remain credited to deposit.owner, and _stakeToken keeps normal deposit/liquidity/new-incentive checks.',
  anchors:{buggy:[['src/uni-v3-staker/UniswapV3Staker.sol','function restakeToken('],['src/uni-v3-staker/UniswapV3Staker.sol','if ((isNotRestake || block.timestamp < endTime)']],fixed:[['src/uni-v3-staker/UniswapV3Staker.sol','_unstakeToken(incentiveId, tokenId, false)'],['src/uni-v3-staker/UniswapV3Staker.sol','rewards[owner] += reward;'],['src/uni-v3-staker/UniswapV3Staker.sol','function _stakeToken(']]},
  extra_limitations:['Legal restaking also needs a funded current incentive, adequate NFT liquidity/range and the source-defined deposited state.','This pair tests an incorrect rejection of a permitted actor, not theft.','Other Maia findings in the same snapshots remain separate targets and must not increase the independent project-family count.']
 },
 {
  case_id:'mimo-h2', group:'mimo',
  buggy:{repo:'code-423n4/2022-08-mimo',rev:'9adf46f2efc61898247c719f2f948b41d5d62bbe'},
  fixed:{repo:'mimo-capital/2022-08-mimo',rev:'5a63c76ed74186d11d3adb361d3b3aacefa7795e'},
  files:['contracts/actions/automated/MIMOAutoAction.sol','contracts/actions/managed/MIMOManagedAction.sol'],
  metadata:'mimo-h2-fix', scope:'authorization_safety',
  target_rule:'Automation and management settings for a vault may only be assigned by its real current owner or that owner’s registered proxy; two missing zero-address records are not evidence of ownership of a future vault.',
  buggy_witness:'An uncreated vault ID returns zero for vaultOwner, and a caller without a registered proxy also gets zero. Both setAutomation and setManagement accept the equality despite caller not owning that future vault; management additionally requires a listed manager. The caller can prepopulate parameters later consumed after that vault is created.',
  fix_reason:'The final official fixed snapshot checks vaultOwner==address(0) and reverts VAULT_NOT_INITIALIZED before the owner/proxy disjunction in both MIMOAutoAction and MIMOManagedAction. Direct existing owners remain accepted even without a registered proxy. This closes the same default-zero witness in both entry points, rather than only the initially corrected automation branch.',
  anchors:{buggy:[['contracts/actions/automated/MIMOAutoAction.sol','if (mimoProxy != vaultOwner && vaultOwner != msg.sender)'],['contracts/actions/managed/MIMOManagedAction.sol','if (mimoProxy != vaultOwner && vaultOwner != msg.sender)']],fixed:[['contracts/actions/automated/MIMOAutoAction.sol','revert Errors.VAULT_NOT_INITIALIZED(vaultId)'],['contracts/actions/managed/MIMOManagedAction.sol','revert Errors.VAULT_NOT_INITIALIZED(vaultId)']]},
  extra_limitations:['Uses a real final fixed snapshot with a refactored proxy factory rather than a synthetic single-line fix.','The witness requires an uncreated predictable vault ID and an unregistered caller; management also requires the proposed manager to be listed.','The official fixed commit contains unrelated changes, including factory and selfdestruct protections.']
 },
 {
  case_id:'mimo-h4', group:'mimo',
  buggy:{repo:'code-423n4/2022-08-mimo',rev:'eb1a5016b69f72bc1e4fd3600a65e908bd228f13'},
  fixed:{repo:'mimo-capital/2022-08-mimo',rev:'4e579420ecbe3fc3e770996610e6ab66b0c8d15b'},
  files:{buggy:['contracts/proxy/MIMOProxy.sol','contracts/proxy/MIMOProxyFactory.sol'],fixed:['contracts/proxy/MIMOProxy.sol','contracts/proxy/MIMOProxyFactory.sol','contracts/proxy/MIMOProxyGuard.sol']},
  metadata:'mimo-h4-fix', scope:'authorization_safety',
  target_rule:'For a non-owner envoy, authorization must use the selector contained in the actual data bytes delegated to the same target. A permission for selector S does not authorize empty-data fallback or receive execution.',
  buggy_witness:'A non-owner already permitted selector S on target T supplies bytes data with declared length zero and appends S to the outer ABI calldata. calldataload(data.offset) reads S past the bytes boundary, while target.delegatecall(data) sends empty data. A target empty-data handler can execute despite not being the permitted selector, subject to successful execution and the existing owner invariant.',
  fix_reason:'The official fixed MIMOProxy obtains bytes4(data[:4]) in the non-owner authorization branch. Solidity slicing reverts if data is shorter than four bytes; selector and delegated bytes therefore share the actual data bounds. Proxy permissions are moved to MIMOProxyGuard via MIMOProxyFactory, preserving the owner/envoy distinction. The original empty-data-plus-tail witness cannot pass the slice.',
  anchors:{buggy:[['contracts/proxy/MIMOProxy.sol','selector := calldataload(data.offset)'],['contracts/proxy/MIMOProxy.sol','target.delegatecall']],fixed:[['contracts/proxy/MIMOProxy.sol','bytes4 selector = bytes4(data[:4]);'],['contracts/proxy/MIMOProxy.sol','state.proxyGuard.getPermission(msg.sender, target, selector)'],['contracts/proxy/MIMOProxy.sol','target.delegatecall']]},
  extra_limitations:['The non-owner needs an existing permission on the same target; arbitrary callers without such a permission are not proven capable.','The actual empty-data handler is fallback in the report witness; a target defining receive may dispatch there instead.','The fixed repository substantially refactors permission/state storage; it is a real-version contrast, not isolated evidence that one line caused every behavioral change.']
 },
 {
  case_id:'mimo-m6', group:'mimo',
  buggy:{repo:'code-423n4/2022-08-mimo',rev:'eb1a5016b69f72bc1e4fd3600a65e908bd228f13'},
  fixed:{repo:'mimo-capital/2022-08-mimo',rev:'4e579420ecbe3fc3e770996610e6ab66b0c8d15b'},
  files:{buggy:['contracts/proxy/MIMOProxyFactory.sol','contracts/proxy/MIMOProxyRegistry.sol','contracts/actions/MIMOLeverage.sol'],fixed:['contracts/proxy/MIMOProxyFactory.sol','contracts/proxy/MIMOProxy.sol','contracts/actions/MIMOLeverage.sol']},
  metadata:'mimo-h4-fix', scope:'workflow_registration_boundary',
  target_rule:'A proxy created by the supported user deployment API must also be the proxy discoverable for that owner by downstream protocol actions; direct factory creation must not produce protocol-recognized but undiscoverable instances.',
  buggy_witness:'Calling factory.deploy or deployFor creates and initializes a clone and marks _proxies[proxy]=true, but only the separate Registry.deployFor path writes _currentProxies[owner]. Directly created proxies can participate in some actions yet MIMOLeverage and related registry-dependent operations cannot find the owner’s instance.',
  fix_reason:'The real fixed revision removes the separate registry from production use. MIMOProxyFactory.deploy creates a proxy and guard and writes both _currentProxies[msg.sender] and _proxyStates[proxy] in one transaction. All production getCurrentProxy call sites use this same factory, and no factory deployFor remains. The original direct-factory/registry divergence is therefore absent.',
  anchors:{buggy:[['contracts/proxy/MIMOProxyFactory.sol','function deployFor('],['contracts/proxy/MIMOProxyFactory.sol','_proxies[address(proxy)] = true;'],['contracts/proxy/MIMOProxyRegistry.sol','_currentProxies[owner] = IMIMOProxy(proxy);']],fixed:[['contracts/proxy/MIMOProxyFactory.sol','_currentProxies[msg.sender] = IMIMOProxy(proxy);'],['contracts/proxy/MIMOProxyFactory.sol','_proxyStates[address(proxy)] = proxyState;'],['contracts/actions/MIMOLeverage.sol','proxyFactory.getCurrentProxy(owner)']]},
  extra_limitations:['This target is a protocol registration/workflow availability issue; inclusion in authorization metrics requires an explicit frozen scope decision.','The source-level removal of the registry in the fixed architecture is verified; compatibility of historical deployed proxies or migration is not claimed.','Same MIMO family and partly identical inputs as H-04: do not count them as independent projects or duplicate source-version executions.']
 },
 {
  case_id:'yaxis-m13', group:'yaxis',
  buggy:{repo:'code-423n4/2021-09-yaxis',rev:'cf7d9448e70b5c1163a1773adb4709d9d6ad6c99'},
  fixed:{repo:'code-423n4/2021-09-yaxis',rev:'f745a360fc14cfec4d58a8af9a0fe7c1b169268e'},
  files:['contracts/v3/controllers/Controller.sol','contracts/v3/Manager.sol'],
  metadata:'yaxis-pr36', scope:'authorization_safety',
  target_rule:'A strategist may add or remove a strategy only for a vault currently allowed by governance through Manager.allowedVaults, in addition to the existing strategist and strategy qualifications.',
  buggy_witness:'Manager.setAllowedVault is governance-only. Controller.reorderStrategies checks manager.allowedVaults(vault), but addStrategy and removeStrategy omit it while accepting strategist calls. A strategist can modify a disallowed vault when the converter, registered strategy and other relevant state checks are satisfied.',
  fix_reason:'Official merged PR36, explicitly closing finding #50, adds require(manager.allowedVaults(_vault), "!_vault") at the start of both addStrategy and removeStrategy. Existing notHalted, onlyStrategist, strategy eligibility and other checks remain. The disallowed-vault witness reverts before either list mutation.',
  anchors:{buggy:[['contracts/v3/controllers/Controller.sol','function addStrategy('],['contracts/v3/controllers/Controller.sol','function removeStrategy('],['contracts/v3/Manager.sol','function setAllowedVault(']],fixed:[['contracts/v3/controllers/Controller.sol','function addStrategy('],['contracts/v3/controllers/Controller.sol','function removeStrategy('],['contracts/v3/controllers/Controller.sol','require(manager.allowedVaults(_vault), "!_vault");']]},
  extra_limitations:['The adversary is an already-authorized strategist, not an arbitrary unprivileged EOA.','The fixed merge is later than the original audit revision and contains intervening changes; the PR metadata and target checks establish this specific repair.','Correct operation also requires the normal converter, strategy registration, index, capacity and timing conditions.']
 },
 {
  case_id:'rabbithole-h1', group:'rabbithole',
  buggy:{repo:'rabbitholegg/quest-protocol',rev:'8c4c1f71221570b14a0479c216583342bd652d8d'},
  fixed:{repo:'rabbitholegg/quest-protocol',rev:'8e1bc90f619dfafba1fbfbac39c9249b8885e64a'},
  files:['contracts/RabbitHoleReceipt.sol','contracts/RabbitHoleTickets.sol'],
  metadata:'rabbithole-fix', scope:'authorization_safety',
  target_rule:'Only the configured minter may mint RabbitHole receipts or tickets, including the single and batch ticket entry points. A non-minter equality result must prevent minting.',
  buggy_witness:'Both onlyMinter modifiers evaluate msg.sender==minterAddress and discard the Boolean result before executing the function body. A caller different from the configured minter can invoke Receipt.mint, Tickets.mint or Tickets.mintBatch with otherwise valid arguments and create records/tickets.',
  fix_reason:'The official correct onlyMinter modifier PR86 commit changes both modifiers to require(msg.sender == minterAddress, "Only minter"). All the existing mint and mintBatch entry points still apply that modifier, so the original non-minter calls revert before token creation while the configured minter remains allowed.',
  anchors:{buggy:[['contracts/RabbitHoleReceipt.sol','msg.sender == minterAddress;'],['contracts/RabbitHoleTickets.sol','msg.sender == minterAddress;']],fixed:[['contracts/RabbitHoleReceipt.sol','require(msg.sender == minterAddress, "Only minter");'],['contracts/RabbitHoleTickets.sol','require(msg.sender == minterAddress, "Only minter");']]},
  extra_limitations:['This review covers the shared modifier defect in both contracts as one finding, not separate independent vulnerabilities.','Legitimate minter configuration and normal ERC721/ERC1155 recipient validity remain environmental prerequisites; no attack or unit test was executed.']
 },
 {
  case_id:'nftx-m15', group:'nftx',
  buggy:{repo:'code-423n4/2021-12-nftx',rev:'194073f750b7e2c9a886ece34b6382b4f1355f36'},
  fixed:{repo:'NFTX-project/nftx-protocol-v2',rev:'4875ea6b9ddf87b6920498358ac30029a9f7a1aa'},
  files:{buggy:['nftx-protocol-v2/contracts/solidity/NFTXVaultFactoryUpgradeable.sol'],fixed:['contracts/solidity/NFTXVaultFactoryUpgradeable.sol']},
  metadata:'nftx-fix-candidate', scope:'authorization_safety',
  target_rule:'Changing the factory-wide fees must remain under the factory owner’s authority. A valid zero-fee owner configuration must not authorize an unrelated account to reset all five factory fees.',
  buggy_witness:'Once both factoryMintFee and factoryTargetRedeemFee are zero, any account can call public assignFees and reset five factory fee fields to hard-coded nonzero defaults. The regular setter for the same fields is onlyOwner, but this public migration/helper entry has no caller authority check.',
  fix_reason:'The official upstream Merge in C4 Audit Feedback PR5 commit deletes assignFees entirely. Factory fee assignments remain in the protected initializer/owner setter flow, and setFactoryFees remains onlyOwner. The same external assignFees selector no longer reaches the unauthorized reset effect.',
  anchors:{buggy:[['nftx-protocol-v2/contracts/solidity/NFTXVaultFactoryUpgradeable.sol','function assignFees() public'],['nftx-protocol-v2/contracts/solidity/NFTXVaultFactoryUpgradeable.sol','require(factoryMintFee == 0 && factoryTargetRedeemFee == 0']],fixed:[['contracts/solidity/NFTXVaultFactoryUpgradeable.sol','function setFactoryFees('],['contracts/solidity/NFTXVaultFactoryUpgradeable.sol',') public onlyOwner virtual override'] ]},
  extra_limitations:['The original witness depends on the two tested factory fees being zero, whether set deliberately by the owner or left at defaults in an applicable deployment state.','The fixed upstream snapshot also changes maximum fees and other contracts. Only elimination of the unauthorized factory reset target is certified.','Buggy repository production root is nftx-protocol-v2/contracts; fixed repository production root is contracts. Common input construction must normalize the directory difference without changing source content.']
 },
 {
  case_id:'stader-h1', group:'stader',
  buggy:{repo:'code-423n4/2023-06-stader',rev:'7566b5a35f32ebd55d3578b8bd05c038feb7d9cc'},
  fixed:{repo:'stader-labs/ethx',rev:'e47668ad505e581315666c6e8a1bea6ca998ae9a'},
  files:['contracts/VaultProxy.sol','contracts/interfaces/IVaultProxy.sol'],
  metadata:'stader-h1-fix-candidate', scope:'authorization_safety_historical_evm',
  target_rule:'The shared VaultProxy implementation must be initialization-locked in its own storage at deployment, while each new minimal-proxy instance may initialize its independent storage through the legitimate deployment flow.',
  buggy_witness:'The implementation constructor is empty, so isInitialized remains false in the shared implementation. A direct first initialise call can supply an attacker-controlled nonzero StaderConfig, installing attacker-controlled owner and delegatecall implementation selection in the implementation itself. Its fallback can then execute attacker code in that shared implementation context. Historical code-deleting selfdestruct semantics make dependent clones unusable.',
  fix_reason:'The official C4 issue 167 PR185 commit sets isInitialized=true in the VaultProxy constructor. Direct implementation initialise now reverts AlreadyInitialized before accepting the attacker configuration; new clones still begin with independent zeroed storage. The earlier PR162 commit only prevented repeated initialization and is explicitly not treated as the repair for this first-initialization defect.',
  anchors:{buggy:[['contracts/VaultProxy.sol','constructor() {}'],['contracts/VaultProxy.sol','if (isInitialized)'],['contracts/VaultProxy.sol','vaultImplementation.delegatecall(_input)']],fixed:[['contracts/VaultProxy.sol','constructor() {'],['contracts/VaultProxy.sol','isInitialized = true;'],['contracts/VaultProxy.sol','if (isInitialized)']]},
  extra_limitations:['The historical implementation-destruction impact requires pre-EIP-6780 selfdestruct behavior. A claim that this exact deletion impact works on current chains is not made.','The source-level unauthorized implementation initialization is distinct from proxy-instance initialization and from an already-owned proxy being reinitialized.','The repaired constructor must be applied when deploying a new shared implementation; this does not prove a historical live deployment was upgraded.']
 },
 {
  case_id:'stader-m1', group:'stader',
  buggy:{repo:'code-423n4/2023-06-stader',rev:'7566b5a35f32ebd55d3578b8bd05c038feb7d9cc'},
  fixed:{repo:'stader-labs/ethx',rev:'4a2c9b0af0fbf98ff457488bd8ed1efea671e781'},
  files:['contracts/StaderConfig.sol','contracts/interfaces/IStaderConfig.sol'],
  metadata:'stader-m1-fix', scope:'authorization_state_integrity',
  target_rule:'A legitimate administrator update must not revoke the currently intended administrator’s DEFAULT_ADMIN_ROLE while the ADMIN map still identifies that same address. Repeating the current value must either safely preserve authority or revert without committed role loss.',
  buggy_witness:'Once accountsMap[ADMIN]=A and A has DEFAULT_ADMIN_ROLE, A calls updateAdmin(A). _grantRole is a no-op, setAccount leaves ADMIN=A, and _revokeRole(DEFAULT_ADMIN_ROLE,oldAdmin) revokes A. The committed map and actual role disagree and subsequent role-protected calls by A fail. A normally reachable prior update can populate the map if initialization did not do so.',
  fix_reason:'Official PR189 explicitly references C4 issue390. The merged source makes setAccount revert IndenticalValue when accountsMap[key]==val. In updateAdmin(A), this revert occurs before the subsequent revoke; any prior grant in the same transaction also rolls back. The repeat-current-value witness leaves both mapping and role unchanged.',
  anchors:{buggy:[['contracts/StaderConfig.sol','function updateAdmin('],['contracts/StaderConfig.sol','_revokeRole(DEFAULT_ADMIN_ROLE, oldAdmin);'],['contracts/StaderConfig.sol','function setAccount(']],fixed:[['contracts/StaderConfig.sol','function setAccount('],['contracts/StaderConfig.sol','if (accountsMap[key] == val)'],['contracts/StaderConfig.sol','revert IndenticalValue();']]},
  extra_limitations:['The finding remains difficult in the user’s formal classification; this experiment-local pairing does not overwrite that state.','The witness requires ADMIN map and role to identify the same current administrator; a merely zero/unset map does not produce the same revoke-current-role effect.','Other surviving administrators or recovery mechanisms affect severity and recoverability; permanent universal loss of management is not asserted.']
 },
 {
  case_id:'revert-lend-h4', group:'revert',
  buggy:{repo:'code-423n4/2024-03-revert-lend',rev:'457230945a49878eefdc1001796b10638c1e7584'},
  fixed:{repo:'revert-finance/lend',rev:'ae370f30e1add4f5d7082c825b5700edf7951fb2'},
  files:{buggy:['src/transformers/V3Utils.sol'],fixed:['src/transformers/V3Utils.sol','src/transformers/Transformer.sol']},
  metadata:'revert-fix', scope:'authorization_safety',
  target_rule:'Existing NFT approval to the utility does not let an unrelated caller choose arbitrary processing instructions for a position still owned by its user. The execution caller must be its owner or a specifically authorized active vault transformation.',
  buggy_witness:'A victim leaves the Uniswap position NFT in their own wallet while V3Utils retains NFT approval. execute(tokenId,instructions) has no caller validation and can decrease liquidity, collect fees and route proceeds under attacker-controlled instructions, whereas executeWithPermit explicitly verifies the NFT owner before forwarding.',
  fix_reason:'The official #141/#214 caller, owner, tokenID validation commit makes V3Utils inherit Transformer and call _validateCaller before reading/processing the position. Ordinary direct calls require the current NFT owner to equal msg.sender, unless the NFT is currently held by the utility for its receive callback. A whitelisted vault must expose the same actively transformed tokenId. The original unrelated caller targeting a victim-owned NFT now reverts Unauthorized.',
  anchors:{buggy:[['src/transformers/V3Utils.sol','function execute(uint256 tokenId, Instructions memory instructions)'],['src/transformers/V3Utils.sol','if (nonfungiblePositionManager.ownerOf(tokenId) != msg.sender)']],fixed:[['src/transformers/V3Utils.sol','_validateCaller(nonfungiblePositionManager, tokenId);'],['src/transformers/Transformer.sol','if (tokenId != transformedTokenId)'],['src/transformers/Transformer.sol','if (owner != msg.sender && owner != address(this))']]},
  extra_limitations:['The original direct-call witness needs an NFT owner who has approved the utility and retains the NFT.','The fixed callback/self-owned-NFT and explicitly trusted vault branches are intentional exceptions; this review does not certify reentrancy safety or every other use of those branches.','The fixed snapshot also changes other transformers and uses owner-configured trusted vaults; the assumption that their administrator follows the declared trust model must be explicit.']
 },
 {
  case_id:'wildcat-h3', group:'wildcat',
  buggy:{repo:'code-423n4/2023-10-wildcat',rev:'c0e8f1b785659fe58ac43fb61e859b4da0b643d5'},
  fixed:{repo:'wildcat-finance/wildcat-protocol',rev:'2b8a3e08644305cc169439f1bcf2c1795d6f1975'},
  files:['src/WildcatMarketController.sol','src/market/WildcatMarketConfig.sol','src/market/WildcatMarket.sol'],
  metadata:'wildcat-fix-close', scope:'authorization_reachability',
  target_rule:'A borrower must be able to reach capacity updates and market closure through the controller authorized by its market, while unrelated callers and uncontrolled markets remain excluded.',
  buggy_witness:'MarketConfig.setMaxTotalSupply and Market.closeMarket are onlyController. The pinned original Controller has neither corresponding public wrapper nor a generic forwarding route. The borrower cannot call the protected market functions directly and cannot trigger them through the identity that is authorized.',
  fix_reason:'Two official commits linked by the C4 sponsor response add closeMarket and then setMaxTotalSupply wrappers to Controller. The chosen second revision includes both, each guarded by onlyBorrower and onlyControlledMarket. The closure wrapper also rejects an already-closed market; normal market-level conditions remain. This restores the authorized borrower path without making the underlying functions public to arbitrary actors.',
  anchors:{buggy:[['src/WildcatMarketController.sol','modifier onlyBorrower()'],['src/market/WildcatMarketConfig.sol','function setMaxTotalSupply(uint256 _maxTotalSupply)'],['src/market/WildcatMarket.sol','function closeMarket()']],fixed:[['src/WildcatMarketController.sol','function closeMarket(address market) external onlyBorrower onlyControlledMarket(market)'],['src/WildcatMarketController.sol','WildcatMarket(market).setMaxTotalSupply(maxTotalSupply);']]},
  extra_limitations:['The original missing wrappers are checked in the complete Controller source, not inferred solely from one report snippet.','A legal market action can still fail for normal business-state or funding conditions; the target is the missing authorized path, not unconditional successful execution.','Sponsor and judge disagree about High versus Medium severity, which does not negate the source-level missing-function repair.']
 },
 {
  case_id:'superposition-h2', group:'superposition',
  buggy:{repo:'code-423n4/2024-08-superposition',rev:'29726230b13f1cf36c925d732d3eca459af1aff5'},
  fixed:{repo:'fluidity-money/long.so',rev:'859fd3e7433925b1836500cc9aed376fed12e46d'},
  files:['pkg/sol/OwnershipNFTs.sol','pkg/sol/ISeawaterAMM.sol'],
  metadata:'superposition-final-fix', scope:'authorization_state_integrity',
  target_rule:'When an NFT position changes owner, its prior per-token approval must be revoked before subsequent ownership-dependent use; a prior approved actor must not recover the position from its new owner solely through stale approval.',
  buggy_witness:'The original _transfer checks authorization and changes the underlying Seawater position owner but never clears getApproved[tokenId]. A previously approved address can then use the current owner as from, satisfy the stale approval disjunction and transfer the position again.',
  fix_reason:'The actual final official revision clears getApproved_[_tokenId] in the shared _transfer before calling SEAWATER.transferPosition, covering the transfer entry points. The prior approval no longer satisfies a subsequent _requireAuthorised check once ownership changes. The first attempted upstream patch indexed the mapping with _from; this review explicitly uses the corrective tokenId-index revision instead.',
  anchors:{buggy:[['pkg/sol/OwnershipNFTs.sol','mapping(uint256 => address) public getApproved;'],['pkg/sol/OwnershipNFTs.sol','msg.sender == getApproved[_tokenId]'],['pkg/sol/OwnershipNFTs.sol','SEAWATER.transferPositionEEC7A3CD(_tokenId, _from, _to);']],fixed:[['pkg/sol/OwnershipNFTs.sol','getApproved_[_tokenId] = address(0);'],['pkg/sol/OwnershipNFTs.sol','msg.sender == getApproved_[_tokenId]']]},
  extra_limitations:['The complete repository also contains the Seawater Stylus/Rust implementation. A Solidity-only input sees its interface and must explicitly treat configured ownership/transfer responses as trusted environmental behavior; it is not a review of the whole Rust protocol.','The invalid intermediate fix 4b086edd14c713aeceffe75585b91598d8cd4f2a is retained as evidence but not used as a target-negative fixed version.','Other ERC721 compatibility changes exist between real versions; this target review covers per-token approval revocation rather than total ERC721 compliance.']
 },
 {
  case_id:'olas-h2', group:'olas',
  buggy:{repo:'code-423n4/2024-05-olas',rev:'3ce502ec8b475885b90668e617f3983cea3ae29f',suffix:'-source-tree'},
  fixed:{repo:'valory-xyz/autonolas-tokenomics',rev:'45aab7c896a2b81130308f2fa73b7234ecfa131f',suffix:'-source-tree'},
  files:{buggy:['tokenomics/contracts/staking/GnosisTargetDispenserL2.sol','tokenomics/contracts/staking/DefaultTargetDispenserL2.sol','tokenomics/contracts/staking/GnosisDepositProcessorL1.sol'],fixed:['contracts/staking/GnosisTargetDispenserL2.sol','contracts/staking/DefaultTargetDispenserL2.sol','contracts/staking/GnosisDepositProcessorL1.sol']},
  metadata:'olas-fix', scope:'authorization_safety',
  capture_note:'Source-tree capture selects all Solidity and declared config/manifest source files with pinned Git tree evidence, omitting binary/docs instead of claiming a full archive. Original archive acquisition exceeded size or case-conflict constraints. Common input builder must still resolve import closure.',
  target_rule:'An incentive instruction executed by the L2 target dispenser must originate from the configured L1 DepositProcessor through an authenticated message channel. A token bridge callback reachable by unrelated source actors cannot certify that source identity simply by substituting configured addresses.',
  buggy_witness:'receiveMessage recovers the real AMB processor and passes it to the common check. In contrast onTokenBridged checks only the local token relayer and invokes _receiveMessage using the configured l2MessageRelayer and l1DepositProcessor constants. A user able to trigger that token-bridge callback with arbitrary data can have their payload treated as an instruction by the designated L1 processor, despite not controlling that processor.',
  fix_reason:'Official PR156 commit removes onTokenBridged from GnosisTargetDispenserL2. L1 GnosisDepositProcessor uses relayTokens only to deliver tokens, then always sends the instruction separately through requireToPassMessage. L2 retains receiveMessage, which obtains messageSender from AMB, and the common _receiveMessage verifies both local relayer and actual source processor. Token delivery therefore no longer supplies an unauthenticated instruction route.',
  anchors:{buggy:[['tokenomics/contracts/staking/GnosisTargetDispenserL2.sol','function onTokenBridged('],['tokenomics/contracts/staking/GnosisTargetDispenserL2.sol','_receiveMessage(l2MessageRelayer, l1DepositProcessor, data);']],fixed:[['contracts/staking/GnosisTargetDispenserL2.sol','address processor = IBridge(l2MessageRelayer).messageSender();'],['contracts/staking/DefaultTargetDispenserL2.sol','if (sourceProcessor != l1DepositProcessor)'],['contracts/staking/GnosisDepositProcessorL1.sol','IBridge(l1TokenRelayer).relayTokens(olas, l2TargetDispenser, transferAmount);']]},
  extra_limitations:['Assumes the configured AMB/local token bridge implement their declared transport semantics and a legitimate trusted-processor setup. Their live deployments were not queried.','The original attack relies on the token bridge permitting other source users and arbitrary callback data; it does not require spoofing msg.sender as a bridge in the EVM.','Production source is tokenomics/contracts in the audit repository and contracts in the fixed upstream repository; this structural difference must be normalized by the predeclared input builder.']
 },
 {
  case_id:'maple-h1', group:'maple',
  buggy:{repo:'maple-labs/fixed-term-loan',rev:'9684bcef06481e493d060974b1777a4517c4e792'},
  fixed:{repo:'maple-labs/fixed-term-loan',rev:'242e589fa7950f202137f74692ec6737d10f9e61'},
  files:['contracts/MapleLoan.sol','contracts/MapleLoanInternals.sol'],
  metadata:'maple-fix', scope:'authorization_safety',
  target_rule:'A third party may make a payment with sufficient unaccounted funds, but must not force repayment by consuming the borrower’s drawable loan balance without the borrower initiating that use.',
  buggy_witness:'makePayment accepts zero optional transfer and has no caller/source-of-funds binding. _makePayment deducts the scheduled principal plus interest from drawableFunds plus unaccounted funds and credits claimableFunds. A lender or unrelated caller can repeatedly progress the loan using undrawn borrower funds when enough balance remains, without contributing the payment themselves.',
  fix_reason:'Official C4 #56 PR109 adds a non-borrower branch requiring _getUnaccountedAmount(fundsAsset) >= next principal+interest before _makePayment. That helper excludes already accounted drawable and claimable balances. Thus the non-borrower cannot fund the payment by spending drawableFunds; borrower calls and genuinely externally funded third-party repayments remain allowed.',
  anchors:{buggy:[['contracts/MapleLoan.sol','function makePayment(uint256 amount_)'],['contracts/MapleLoanInternals.sol','_drawableFunds = (_drawableFunds + _getUnaccountedAmount(_fundsAsset)) - totalPaid_;']],fixed:[['contracts/MapleLoan.sol','if (msg.sender != _borrower)'],['contracts/MapleLoan.sol','"ML:MP:CANNOT_USE_DRAWABLE"'],['contracts/MapleLoanInternals.sol','- (asset_ == _fundsAsset ? _claimableFunds + _drawableFunds : uint256(0));']]},
  extra_limitations:['This is the real upstream funding-source repair, not the locally discussed synthetic onlyBorrower suggestion or an assumed payment-time-window patch.','If enough truly unaccounted funds were already pushed to the loan, a third party may still process them by design; unaccounted funds ownership is outside this reviewed target.','The witness needs drawable balances and an active payment schedule with otherwise sufficient collateral/state; no historical deployment or attack was executed.']
 },
 {
  case_id:'pooltogether-draw-h2', group:'pt-draw',
  buggy:{repo:'GenerationSoftware/pt-v5-draw-auction',rev:'f1c6d14a1772d6609de1870f8713fb79977d51c1'},
  fixed:{repo:'GenerationSoftware/pt-v5-draw-auction',rev:'3041c7a5ec5c86c794fc7e6ba85d1400c13679ce'},
  files:['src/RngRelayAuction.sol','src/RngAuctionRelayerDirect.sol','src/abstract/RngAuctionRelayer.sol'],
  metadata:'pt-draw-fix', scope:'authorization_safety',
  target_rule:'RngRelayAuction must accept completion data only from its configured RngAuctionRelayer, which derives the random number, completion time, sequence and original auction result from the completed trusted RNG auction. Public keeper triggering may not substitute arbitrary completion facts.',
  buggy_witness:'rngComplete is external with no relayer caller check. An unrelated caller can choose completion data and reward recipients, then pass the non-completed-sequence and time checks to reach prizePool.closeDraw and reward allocation, without using the configured relayer’s authenticated RNG-derived payload.',
  fix_reason:'The official Added protection to the rngComplete call commit applies onlyRngAuctionRelayer, rejecting msg.sender != the immutable configured relayer before sequence updates, closeDraw and rewards. The legitimate Direct relayer remains permissionless to trigger, but encodeCalldata reads only a completed configured rngAuction and derives the sensitive result fields itself; the keeper only chooses the intended relay reward recipient.',
  anchors:{buggy:[['src/RngRelayAuction.sol','function rngComplete('],['src/RngRelayAuction.sol',') external returns (bytes32) {']],fixed:[['src/RngRelayAuction.sol',') external onlyRngAuctionRelayer returns (bytes32) {'],['src/RngRelayAuction.sol','if (msg.sender != rngAuctionRelayer)'],['src/abstract/RngAuctionRelayer.sol','if (!rngAuction.isRngComplete()) revert RngNotCompleted();']]},
  extra_limitations:['The configured relayer and prize pool roles must be correctly deployed; source-level constructor checks and immutable binding were reviewed, not historical live state.','Other remote relayer variants require their own chain/message-authentication assumptions; the reviewed direct-relayer path is explicitly described.','Same PoolTogether family as Prize Pool and Vault: these targets and versions do not count as independent projects for the split.']
 }
];
const reviews=[];
for(const s of specs){
 const reviewFile=path.join(out,`pair.review.${s.case_id}.v1.json`);
 if(fs.existsSync(reviewFile)){reviews.push(JSON.parse(fs.readFileSync(reviewFile,'utf8')));continue;}
 const c=db.find(x=>x.id===s.case_id); if(!c)throw Error('Unknown case '+s.case_id);
 const sp=split.find(x=>x.case_id===s.case_id); if(!sp)throw Error('Missing split '+s.case_id);
 const sources={};
 for(const side of ['buggy','fixed']){
  const cfg=s[side], root=`${run}/acquisition/shared/${s.group}/${cfg.rev}${cfg.suffix||''}`;
  const provenance=root+'/snapshot.provenance.json';
  const p=JSON.parse(fs.readFileSync(provenance,'utf8'));
  if(p.revision!==cfg.rev||p.repository!==cfg.repo)throw Error('Provenance mismatch '+root);
  const files=Array.isArray(s.files)?s.files:s.files[side];
  sources[side]={repository:cfg.repo,revision:cfg.rev,source_root:root,source_provenance:provenance,archive_sha256:p.archive_sha256??null,source_tree_sha256:p.tree_sha256??null,capture_method:p.method||'complete_repository_archive',files:files.map(file=>{const loc=root+'/'+file;const b=fs.readFileSync(loc);return {path:loc,repository_path:file,sha256:sha(b),bytes:b.length};})};
 }
 const source_evidence={buggy:[],fixed:[]};
 for(const side of ['buggy','fixed'])for(const [file,needle]of s.anchors[side]){
  const loc=sources[side].source_root+'/'+file;
  const lines=fs.readFileSync(loc,'utf8').split('\n'); const i=lines.findIndex(x=>x.includes(needle));
  if(i<0){source_evidence[side].push({path:loc,anchor:needle,status:'not_found'});continue;}
  source_evidence[side].push({path:loc,line:i+1,text:lines[i].trim()});
 }
 const review={case_id:s.case_id,project:c.project,audit:c.audit,family:sp.family,split:sp.split,eligibility:'verified_pair',input_eligibility:'dependency_closure_pending',scope:s.scope,sources,target_rule:s.target_rule,buggy_witness:s.buggy_witness,fix_reason:s.fix_reason,verification_method:'Manual static review of complete original/fixed target contracts and their relevant dispatches; official commit metadata and diff verified; repository snapshots preserved. No compiler, exploit or detector execution performed by this acquisition reviewer.',evidence_refs:['vulnerability-atlas/content/detail-pages.json',`${run}/acquisition/c4-m-z/evidence/${s.metadata}.json`,...Object.values(sources).flatMap(v=>[v.source_provenance,...v.files.map(f=>f.path)])],source_evidence,limitations:['The fixed version is negative only for this reviewed target, not certified clean for all other issues.',s.capture_note||'Complete repository archives were captured; git submodule and external package dependency closure must be independently checked by the common input builder.',...s.extra_limitations],reviewed_at:new Date().toISOString()};
 fs.writeFileSync(reviewFile,JSON.stringify(review,null,2)+'\n'); reviews.push(review);
}
fs.writeFileSync(path.join(out,'pairs.json'),JSON.stringify({version:1,known_target:true,detector_outputs_accessed:false,pairs:reviews},null,2)+'\n');
console.log(JSON.stringify(reviews.map(r=>({case_id:r.case_id,family:r.family,eligibility:r.eligibility,missing_anchors:Object.values(r.source_evidence).flat().filter(a=>a.status==='not_found')})),null,2));
