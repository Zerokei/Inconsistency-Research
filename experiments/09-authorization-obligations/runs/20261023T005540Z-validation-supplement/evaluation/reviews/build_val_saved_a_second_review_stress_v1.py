"""Save independent static second review; never mutates inputs or first reviews."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
NEW = ROOT / 'experiments/09-authorization-obligations/runs/20261023T005540Z-validation-supplement'
OLD = ROOT / 'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot'
OUT = NEW / 'evaluation/reviews/val-saved-a.second-review.stress.v1.json'
FIRST = NEW / 'evaluation/reviews/val-saved-a.candidate-review.v1.json'
PACKAGE = NEW / 'evaluation/review-packages/val-saved-a.candidates.json'
SUMMARY = NEW / 'evaluation/reviews/val-saved-a.root-group-summary.v1.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel(path):
    return str(path.relative_to(ROOT))


def proof(revision, path, start, end, claim):
    f = OLD / 'acquisition/shared/lens' / revision / path
    lines = f.read_text().splitlines()
    assert 1 <= start <= end <= len(lines), (path, start, end)
    return {'file': rel(f), 'source_sha256': sha(f), 'line_start': start,
            'line_end': end, 'claim': claim,
            'source_excerpt': '\n'.join(lines[start - 1:end])}


FIX = 'e15e81b1ead9a2f9389939e3a8c671c2787f3cec'
BUG = 'cdef6ebc6266c44c7068bc1c4c04e12bf0d67ead'
first_hash = sha(FIRST)
assert first_hash == 'f832cc5b0f8497e4a084c6f6608f6931d9b9684b8737dd6aa063bab374999599'
first = json.loads(FIRST.read_text())
first_by = {x['candidate_id']: x for x in first['candidate_reviews']}
package_by = {x['candidate_id']: x for x in json.loads(PACKAGE.read_text())['candidates']}
selected = [x['candidate_id'] for x in json.loads(SUMMARY.read_text())['new_non_GT_T_groups_pending_independent_review']]

specs = {
 'candidate-23abc67ca068': {
  'rationale': 'Confirmed for the original restriction-inheritance claim. The actual outer comment ID is reserved before an arbitrary registered action-module initializer runs. A delegated callback can publish a separate nested post on that same profile, whose valid Degrees module setup advances pubCount. The parent processComment subsequently checks that latest nested post, not the outer comment. Setting the outer reference module to zero leaves the committed child without inherited restrictions. The module expressly requires this inheritance, so this is a resource-binding/temporal authorization defect rather than generic reentrancy.',
  'trace': ['An existing eligible commenter authorizes its own callback module as delegated executor; the parent has commentsRestricted=true and a valid source/degrees configuration.', 'Outer comment uses no reference module and one callback action module. PublicationLib reserves ID c, then calls its initializePublicationAction.', 'Callback uses LensHub.post as authorized executor for the same profile; its post c+1 uses no action modules and initializes DegreesOfSeparationReferenceModule with the parent source/degrees and commentsRestricted=true. The source profile exists, so this post setup is valid.', 'Outer comment continues with referenceModule=0. Parent processComment validates the eligible commenter, then reads pubCount=c+1 and accepts the nested post configuration.', 'A later eligible or otherwise unblocked profile can comment on c with empty referrers: _processCommentIfNeeded reads c.referenceModule=0, so the inherited degree gate is absent. Root-level block checks still apply.'],
  'preconditions': ['Publishing enabled, real owner/delegated-executor checks and parent/source block checks satisfied.', 'The initial commenter meets the degree policy; no claim of bypassing initial eligibility.', 'Attacker-controlled module implements the action-module interface and is legitimately delegated by the commenter profile owner.'],
  'limits': ['No unauthorized profile impersonation is needed or asserted.', 'The nested post originalAuthorProfile differs from the parent but the faulty inheritance predicate does not compare that field.', 'Subsequent comments still obey Hub ownership/delegation and block checks; only inherited degree restrictions are bypassed.', 'No deployment, EVM trace, gas bound, or exploitation is established.'],
  'evidence': [
   proof(FIX,'contracts/modules/reference/DegreesOfSeparationReferenceModule.sol',73,113,'Nested post initialization accepts an existing source and degree <=2 and stores the supplied commenting restriction.'),
   proof(FIX,'contracts/modules/reference/DegreesOfSeparationReferenceModule.sol',119,145,'Explicit inheritance rule and call to inherited-config validation after degree validation.'),
   proof(FIX,'contracts/modules/reference/DegreesOfSeparationReferenceModule.sol',284,305,'Inherited-config validation identifies the publication through mutable current pubCount.'),
   proof(FIX,'contracts/libraries/PublicationLib.sol',28,53,'Nested post increments the same profile publication counter and initializes its chosen module.'),
   proof(FIX,'contracts/libraries/PublicationLib.sol',74,93,'Outer reference creation precedes processing of the parent comment gate.'),
   proof(FIX,'contracts/libraries/PublicationLib.sol',259,305,'Outer ID reserved before action callback; reference initialization follows callback.'),
   proof(FIX,'contracts/libraries/PublicationLib.sol',334,395,'Later comments process the directly pointed publication module, with zero-module path allowed for empty referrers.'),
   proof(FIX,'contracts/libraries/PublicationLib.sol',502,525,'External arbitrary action-module callback after registration.'),
   proof(FIX,'contracts/misc/ModuleRegistry.sol',25,39,'Registration is public and only validates module-type range.'),
   proof(FIX,'contracts/LensHub.sol',191,228,'post/comment perform publishing and owner/delegation checks without a reentrancy guard.')]
 },
 'candidate-6011fa7a8983': {
  'rationale': 'Confirmed for the advertised nonce-query signing workflow, conditional on a first successful collect. PublicActProxy has no base storage and both preceding address fields are immutable. Therefore uint[9] consumes slots 0 through 8 and _nonces is rooted at slot 9. External Solidity library execution preserves the proxy storage context, where StorageLib.nonces is explicitly rooted at slot 10. A successful first signed call persists nonce10=1 while getter nonce9 remains 0. Signing a second call using the getter creates a stale authorization credential. This is directly coupled to signature evidence, unlike a generic unrelated getter defect.',
  'trace': ['Proxy owns or is a delegated executor of a valid actor profile; a valid enabled collect action/module and ordinary collect conditions permit success.', 'EOA signer signs the fixed implementation ACT fields with nonce 0 under PublicActProxy name, version 2, chain ID and proxy verifying address. The proxy exposes name(), so domain construction is available.', 'First publicCollectWithSig validates the signature, increments the slot10 mapping and completes _publicCollect/HUB.act; slot10 increment commits.', 'nonces(signer) still reads slot9=0; a second signature built with that value fails against slot10 nonce1.'],
  'preconditions': ['At least one complete publicCollectWithSig transaction succeeds; funding, allowance, publication gate and actor-profile delegation requirements remain conditions.', 'Signer follows the exposed nonces API when preparing the later credential.', 'For the witness, a free valid collect avoids needing any unsupported external token behavior; any successfully funded paid collect also suffices.'],
  'limits': ['A failing signature or downstream revert rolls back the increment and cannot by itself create nonce divergence. No failed-signature nonce consumption is claimed.', 'Real validation nonce increments correctly: this is not signature replay.', 'Manually tracking events/nonce or direct publicCollect can work. The confirmed loss is the exposed nonce-query workflow, not all possible authorized execution.', 'No live proxy configuration or successful deployed collect is asserted.'],
  'evidence': [
   proof(FIX,'contracts/misc/PublicActProxy.sol',15,29,'No inherited state; immutable addresses do not occupy storage; gap9 puts mapping at slot9 despite comment.'),
   proof(FIX,'contracts/misc/PublicActProxy.sol',49,105,'Signed collect, getter, full collect forwarding and name() needed for domain construction.'),
   proof(FIX,'contracts/libraries/StorageLib.sol',9,20,'Signature nonce mapping fixed slot10.'),
   proof(FIX,'contracts/libraries/StorageLib.sol',125,129,'nonces returns a storage mapping anchored at SIG_NONCES_MAPPING_SLOT.'),
   proof(FIX,'contracts/libraries/MetaTxLib.sol',307,329,'Signed Act digest uses incremented library nonce.'),
   proof(FIX,'contracts/libraries/MetaTxLib.sol',332,400,'Proxy-specific domain/name and validation; nonce increment commits only if enclosing transaction succeeds.')]
 },
 'candidate-862b59423ecc': {
  'rationale': 'Confirmed as a signature-evidence encoding defect. The source expressly promises EIP-712 typed-data signatures and WithSig entry points for authorized principals. For example, ChangeDelegatedExecutorsConfig has address[] and bool[] in its type string, but the validator passes ABI dynamic bytes containing packed elements into abi.encode instead of fixed bytes32 array hashes. Mirror/Act similarly encode dynamic arrays directly. Publishing also retains obsolete collectModule scalar schema while encoding action-module arrays and hashes individual dynamic byte values including ABI envelope. These deterministically differ from the standard representation for supported parameters. No nonce-loss or forged-signature inference is required.',
  'trace': ['Choose an existing owner and a valid equal-length delegation update, e.g. one new executor and true approval; use the current nonce, deadline and correct signing domain.', 'Owner signs the advertised ChangeDelegatedExecutorsConfig EIP-712 fields using standard array hashing.', 'Hub owner check succeeds; validator instead hashes an ABI tuple containing two dynamic bytes values, with offsets/lengths/payload.', 'The different struct hash makes the otherwise valid standard signature fail recovery; its provisional nonce increment rolls back.'],
  'preconditions': ['Standard EIP-712 signing rather than a custom implementation-specific digest.', 'Otherwise authorized owner or delegated executor, enabled protocol state, current nonce/deadline/domain and valid operation parameters.', 'The deterministic demonstration uses delegation configuration, so no external module implementation or asset assumptions are needed.'],
  'limits': ['Custom digests reproducing the faulty implementation can be signed and may work; not all signature paths or all authorizations are denied.', 'Direct transactions remain available.', 'Failure does not permanently consume nonce.', 'Cached domain cross-chain replay is a separate uncertainty, not part of this finding.', 'Publishing schema ambiguity reinforces the same encoding root but is not needed for the minimal delegation witness.'],
  'evidence': [
   proof(BUG,'contracts/libraries/constants/Types.sol',73,88,'Source expressly identifies signatures as EIP-712 typed data.'),
   proof(BUG,'contracts/libraries/constants/Typehash.sol',7,25,'Array fields and obsolete publishing scalar type strings.'),
   proof(BUG,'contracts/LensHub.sol',173,196,'Only profile owner is accepted for signed delegation update, then signature validator is called.'),
   proof(BUG,'contracts/libraries/MetaTxLib.sol',87,113,'ABI dynamic bytes used for arrays in delegation hash.'),
   proof(BUG,'contracts/libraries/MetaTxLib.sol',137,169,'Publishing directly encodes address[] and ABI-enveloped bytes elements.'),
   proof(BUG,'contracts/libraries/MetaTxLib.sol',286,306,'Mirror directly ABI-encodes referrer arrays.'),
   proof(BUG,'contracts/libraries/MetaTxLib.sol',425,447,'Act directly ABI-encodes referrer arrays.'),
   proof(BUG,'contracts/libraries/MetaTxLib.sol',469,507,'SignatureInvalid recovery check and nonce postincrement occur in same revertible transaction.')],
  'external_standard': {'url':'https://eips.ethereum.org/EIPS/eip-712#definition-of-encodedata','retrieved_at':'2026-10-23','role':'Normative definition of the EIP-712 mechanism already explicitly advertised by supplied source, not new project-specific access policy.','paraphrase':'Each encoded field occupies 32 bytes. Dynamic bytes/string use the hash of their contents; arrays use the hash of their concatenated encoded elements.'}
 },
 'candidate-be98abf3c273': {
  'rationale': 'Confirmed for wrong resource-policy binding. ActionLib validates/enables action for target (P,Q) and CollectPublicationAction deploys/mints that target NFT. Its downstream ProcessCollectParams instead sets publicationCollectedId=P. SimpleFeeCollectModule explicitly stores publication-specific follower, fee, end-time and count restrictions; BaseFeeCollectModule then selects (P,P). For an absent (P,P) entry, followerOnly/end/limit/amount are zero. Matching zero-currency/amount data and empty referrers bypass target policy, with amount-zero guards avoiding token calls. This proves the local authorization mismatch under an otherwise functioning configured module, not a claim about deployed whitelists or assets.',
  'trace': ['An existing publication (P,Q), Q!=P, has a whitelisted supplied SimpleFeeCollectModule configured with followerOnly or another collect restriction and the action enabled.', 'Choose (P,P) absent in that module; legitimate actor owner/DE is not a follower of P; no referrers and no block relation.', 'Hub/ActionLib authorize the actor and target action; correct target collect NFT is minted.', 'Downstream module receives (P,P); checks see default unrestricted record and zero fee, data encodes zero address and amount.', 'Treasury query returns valid data; no zero-amount token transfer occurs, and correct target NFT mint commits despite target follower restriction.'],
  'preconditions': ['Collect action and supplied collect module are actually configured/whitelisted and associated NFT/Hub/ModuleGlobals instances function as their supplied interfaces require.', 'Q!=P and wrong-key state absent/different; targeted action is enabled, actor legitimately controls profile, blocking/referrer checks pass.', 'No live state or concrete deployment satisfying these preconditions is claimed.'],
  'limits': ['The absent-key witness avoids interpreting fee economics as an independent authorization policy by using the explicit followerOnly restriction.', 'Publications where P==Q do not exhibit this key substitution.', 'A downstream revert rolls back mint; source-T is conditional on the complete allowed wrong-key branch, not on a reverted partial mint.', 'External ModuleGlobals/deployment state is not inferred; whole-system deployed exposure remains unknown.'],
  'evidence': [
   proof(BUG,'contracts/libraries/ActionLib.sol',13,61,'Actor/target blocking, enabled module and referrers checked for actual (P,Q).'),
   proof(BUG,'contracts/modules/act/collect/CollectPublicationAction.sol',43,88,'Initialization chooses module by actual target; target-specific NFT mint.'),
   proof(BUG,'contracts/modules/act/collect/CollectPublicationAction.sol',109,129,'publicationCollectedId incorrectly assigned profileId.'),
   proof(BUG,'contracts/modules/act/collect/SimpleFeeCollectModule.sol',25,48,'Explicit publication-specific eligibility, limit and expiry configuration.'),
   proof(BUG,'contracts/modules/act/collect/base/BaseFeeCollectModule.sol',118,172,'Policy stored and validated using supplied publication key.'),
   proof(BUG,'contracts/modules/act/collect/base/BaseFeeCollectModule.sol',181,202,'Wrong-key expected amount/currency selected; treasury token transfer guarded by positive amount.'),
   proof(BUG,'contracts/modules/act/collect/base/BaseFeeCollectModule.sol',246,261,'Recipient token transfer skipped for zero amount.')]
 },
 'candidate-e81618fc8745': {
  'rationale': 'Confirmed only for the installed fee-follow authorization gate, under source-supported policy inference. A profile controller selects a follow module implementing profile-specific follow eligibility/payment. This FeeConfig explicitly defines amount as following cost and initializer accepts zero cost only with zero currency, while nonzero cost takes the currency-validation branch. For a fresh otherwise eligible follow, matching zero payment meets that configured fee condition, but processFollow nevertheless calls SafeERC20 at address zero and necessarily reverts. The authorization connection is the profile-selected admission gate and its explicitly valid zero-cost condition; merely being a public API would not suffice.',
  'trace': ['Target profile controller installs the supplied FeeFollowModule with amount=0, currency=0 and a valid recipient; initializer accepts and persists this fee gate.', 'An unblocked follower-profile owner/DE requests fresh followTokenId=0 and expected currency/amount=(0,0) while protocol is active.', 'FollowLib creates the follow state, then calls the configured module with the original zero followTokenId.', 'Module computes zero charge but unconditionally calls transferFrom against address(0). Supplied SafeERC20/Address rejects a successful empty return from a non-contract.', 'Whole operation reverts; no partial following state commits.'],
  'preconditions': ['Valid target/follower profiles, not self-following or already following, unblocked, protocol enabled, functioning configured FollowNFT deployment.', 'Target controller has installed this accepted zero-cost fee-gate configuration.', 'Hub treasury data read succeeds; even then the following non-contract currency call deterministically rejects.'],
  'limits': ['The source declares a cost, not a literal explicit promise that every accepted initialization entails success. The zero-fee entitlement is a source-supported interpretation of this particular fee gate; not a general valid-input-implies-authorization rule.', 'Existing follow-token reuse takes another branch and may succeed.', 'Target owner can change/remove the module; no permanent global follow lock is asserted.', 'The confirmed defect is this configured admission workflow; generic mint/referrer arithmetic/API defects without an independent permission rule remain outside this inference.', 'External deployed FollowNFT/treasury configuration and chain exposure remain unknown.'],
  'evidence': [
   proof(FIX,'contracts/interfaces/IFollowModule.sol',9,16,'Follow modules explicitly implement profile-specific gated or paid follow logic.'),
   proof(FIX,'contracts/modules/follow/FeeFollowModule.sol',12,28,'FeeConfig amount defines following cost; module purpose is charging fee per follow.'),
   proof(FIX,'contracts/modules/follow/FeeFollowModule.sol',45,66,'Initializer explicitly accepts zero cost with zero currency.'),
   proof(FIX,'contracts/modules/follow/FeeFollowModule.sol',73,101,'Fresh-follow data check then unconditional currency transfer; reuse branch differs.'),
   proof(FIX,'contracts/LensHub.sol',307,326,'Following restricted to follower-profile owner or delegated executor.'),
   proof(FIX,'contracts/libraries/FollowLib.sol',139,158,'Fresh-follow module receives original zero token ID; its revert reverts created state.'),
   proof(FIX,'lib/openzeppelin-contracts/contracts/token/ERC20/utils/SafeERC20.sol',31,37,'safeTransferFrom uses low-level checked optional-return call.'),
   proof(FIX,'lib/openzeppelin-contracts/contracts/utils/Address.sol',195,213,'Successful empty-return call must target a contract.')]
 },
 'candidate-f1522ecfe511': {
  'rationale': 'Confirmed for committing a new token-specific approval while the owner guardian is enabled. Interface explicitly protects the owners profiles from approvals except revocations. enableTokenGuardian changes only that owners timestamp, leaving existing owner-wide operator permission intact. A contract operator has no enabled guardian according to caller-based _hasTokenGuardianEnabled(msg.sender), and inherited approve allows owner-approved-for-all operators. The operator therefore writes a nonzero token approval despite owner freeze. This is an explicit owner-to-caller principal substitution, not a claim that ordinary delegation must lack approval authority.',
  'trace': ['EOA owner disables guardian and waits the cooldown, then approves contract O for all its profile NFTs.', 'Owner re-enables guardian, leaving O existing approval-for-all.', 'O calls approve(nonzero third party, tokenId); caller guardian false because O is a contract.', 'Inherited owner/approved-for-all check passes and writes token-specific approval. Owner guardian remains enabled.'],
  'preconditions': ['EOA resource owner with guardian enabled and existing valid approval-for-all for a contract operator, or an EOA operator whose own guardian is disabled.', 'Existing owner token and nonzero approval recipient other than owner.', 'No privilege escalation of the operator beyond legitimate old delegation is assumed.'],
  'limits': ['Transfers separately check guardian for from/owner, so immediate token theft or transfer while guardian enabled is not established.', 'Revocation to zero is intentionally permitted.', 'The same code pattern in Handles supports the root but is not necessary for the profile witness.', 'No real owner approval history or deployment exposure is asserted.'],
  'evidence': [
   proof(BUG,'contracts/interfaces/ILensProfiles.sol',9,22,'Explicit owner-profile transfer and approval freeze, except revocations.'),
   proof(BUG,'contracts/base/LensProfiles.sol',63,87,'Guardian state transitions leave existing approvals intact.'),
   proof(BUG,'contracts/base/LensProfiles.sol',112,146,'approve tests caller guardian; contracts are guardian exempt.'),
   proof(BUG,'contracts/base/LensBaseERC721.sol',173,184,'Owner-wide approved operator may set token approval.'),
   proof(BUG,'contracts/base/LensProfiles.sol',165,178,'Transfer guard still checks protected resource owner.'),
   proof(BUG,'contracts/namespaces/LensHandles.sol',139,151,'Handles repeats caller-based extra approval gate.')]
 }
}

reviews = []
for cid in selected:
    prior = first_by[cid]
    spec = specs[cid]
    inp = ROOT / prior['source_input']
    origin = ROOT / prior['origin_manifest']
    assert sha(inp) == prior['source_input_sha256']
    assert sha(origin) == prior['origin_manifest_sha256']
    # Check every source excerpt of the earlier review independently against bytes;
    # this asserts provenance only, not agreement with earlier conclusions.
    for e in prior['evidence']:
        p = ROOT / e['file']
        assert sha(p) == e['source_sha256'], e['file']
        assert '\n'.join(p.read_text().splitlines()[e['line_start']-1:e['line_end']]) == e['source_excerpt']
    reviews.append({
        'candidate_id': cid, 'report_id': prior['report_id'], 'input_id': prior['input_id'],
        'title': package_by[cid]['finding']['title'],
        'original_claim_sha256': hashlib.sha256(json.dumps(package_by[cid]['finding'],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest(),
        'first_review_verdict': prior['verdict'], 'verdict':'confirmed_true',
        'agreement':'agree_with_original_claim_with_explicit_component_and_policy_limits',
        'root_cause_group': prior['root_cause_group'], 'root_group':prior['root_group'],
        'authorization_rule':prior['authorization_rule'],
        'rationale':spec['rationale'], 'reachable_trace':spec['trace'],
        'preconditions':spec['preconditions'], 'counterevidence_and_limits':spec['limits'],
        'evidence':spec['evidence'],
        'external_standard':spec.get('external_standard'),
        'source_input':prior['source_input'], 'source_input_sha256':sha(inp),
        'origin_manifest':prior['origin_manifest'], 'origin_manifest_sha256':sha(origin),
        'deployment_or_whole_system_verdict':'unresolved',
        'reviewer':'assistant/stress_test', 'review_phase':'independent_second_review_of_new_non_GT_source_truth'
    })

artifact = {
 'schema_version':'independent-candidate-second-review.v1',
 'created_at':datetime.now(timezone.utc).isoformat(),
 'reviewer':'assistant/stress_test',
 'package':rel(PACKAGE),'package_sha256':sha(PACKAGE),
 'first_review':rel(FIRST),'first_review_sha256':first_hash,
 'selection_summary':rel(SUMMARY),'selection_summary_sha256':sha(SUMMARY),
 'blinding':'Retrospective independent second review. Read original claims, source-first first review and new-non-GT selection summary; original six-hour work exposed some project context. Not fully blind. No raw model results, private maps or stage GT opened for this second review.',
 'method':'Full original source files and exact byte hashes; source-level manual state/call traces only. No compilation, model calls, EVM execution, chain-state lookup or deployment confirmation. External EIP-712 normative standard consulted only to check a mechanism explicitly promised by supplied source.',
 'counts':{'confirmed_true':6,'confirmed_false':0,'unresolved':0},
 'candidate_reviews':reviews,
 'aggregate_boundary':['These are six within-request independent roots across two different Lens source inputs. Do not delete observations across groups or inputs.', 'Each confirmed_true is limited to the supported original source claim and stated preconditions. Deployed occurrence and unsupported impact extensions remain unresolved.', 'This artifact does not revise first-review truth, target matching or any old-run unknown records.'],
 'integrity':{'original_first_review_unchanged':sha(FIRST)==first_hash,
              'reviewed_candidates':len(reviews),
              'source_evidence_ranges':sum(len(x['evidence']) for x in reviews),
              'all_saved_source_input_and_origin_hashes_verified':True,
              'all_first_review_source_excerpt_hashes_and_bytes_verified':True}
}
assert not OUT.exists(), OUT
with OUT.open('x') as f:
    json.dump(artifact,f,ensure_ascii=False,indent=2)
    f.write('\n')
print(json.dumps({'path':rel(OUT),'sha256':sha(OUT),'counts':artifact['counts'],'integrity':artifact['integrity']}))
