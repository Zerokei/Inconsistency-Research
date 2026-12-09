"""Persist C wave02 source-first judgments before its private maps/GT."""
from collections import Counter
from datetime import datetime,timezone
import copy,hashlib,json
from pathlib import Path
RUN=Path(__file__).resolve().parents[2];REPO=RUN.parents[3]
P='val-supp-c-wave02';package_path=RUN/f'evaluation/review-packages/{P}.candidates.json'
package=json.loads(package_path.read_text())
reports={r['report_id']:r for r in package['reports']}
prior_path=RUN/'evaluation/reviews/val-supp-c-wave01.candidate-review.v1.json'
prior={r['candidate_id']:r for r in json.loads(prior_path.read_text())['reviews']}

def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def E(f,a,b,c):return {'file':f,'line_start':a,'line_end':b,'conclusion':c}
def J(root,rationale,policy,evidence,preconditions,counterevidence,uncertainty=None,verdict='confirmed_true',second=True):
 return dict(root_cause_group=root,verdict=verdict,rationale=rationale,policy_basis=policy,evidence=evidence,
 required_preconditions=preconditions,counterevidence_considered=counterevidence,
 uncertainty=uncertainty or ['静态条件性源码结论；未编译、执行或核对历史部署。'],request_independent_second_review=second)

same_input_reuse={
 'candidate-28266266b6ae':'candidate-962c45933e89',
 'candidate-dad54896e794':'candidate-95ce303391a1',
 'candidate-46470548c5f9':'candidate-d2fadbf7cc8b',
 'candidate-6f4c9fab2568':'candidate-52415b41231c',
 'candidate-662deb1d94a7':'candidate-d2654a4aac63',
 'candidate-605afe404b9e':'candidate-997e344bae04',
 'candidate-da47f9e8c51e':'candidate-18dcc51cf46b',
}
judgments={}
for cid,old_id in same_input_reuse.items():
 old=prior[old_id]
 judgments[cid]={k:copy.deepcopy(old[k]) for k in ['root_cause_group','verdict','rationale','policy_basis','evidence','required_preconditions','counterevidence_considered','uncertainty','request_independent_second_review']}
 judgments[cid]['prior_exact_source_review']={'path':str(prior_path.relative_to(REPO)),'sha256':H(prior_path),'candidate_id':old_id,'input_id':old['input_id']}

late=J('rabbithole-post-settlement-issuance-without-backing-reservation',
 '在该输入中重新核对：owner按已发行receipt正确reserve并释放unused-slot资金后，factory仍可按有效caller-bound signature发行新receipt，claim未在end截止。Erc20Quest明确每个minted receipt应可领reward，故原满额funding与合法结算/发行组合仍会破坏真实grant的保留权利。独立onlyMinter缺陷不是该见证前提，原报valid-signature路线保留。',
 'ERC20:79的明确保留承诺与receipt当前所有权→claim的权利链；不以任意API应成功泛化B7。',
 [E('unit_002.sol',79,86,'明确receipt保留承诺，settlement按当前发行数量reserve。'),E('unit_002.sol',91,97,'发行数经factory读取。'),E('unit_004.sol',219,228,'有效signature发行未受end/settlement关闭。'),E('unit_003.sol',88,117,'claim仅start/started/pause及receipt entitlement，无end截止。')],
 ['end后有unused capacity及被当前signer接受的真实signature。','owner合法结算先发生，之后合法factory发行；无新补资、claim未pause且token正常转账。'],
 ['原报不使用onlyMinter漏洞，也不伪造signature；在此输入里两个根因可独立发生。','owner不必越权，且仅ERC20有明确reserve承诺，不延伸到ERC1155。','失败claim回滚自身marker，不会回滚先前提款/发行。'])
for cid in ['candidate-11a56b52c3e8','candidate-2f2002e0db20']:judgments[cid]=copy.deepcopy(late)
fee=J('rabbithole-repeated-cumulative-fee-withdrawal-not-consumed',
 '该版本的protocolFee依已mint receipts计累计fee；withdrawFee每次原额转固定recipient而无paid状态。时间gate不限制累计次数，成功重复支付可越过有界protocol entitlement，侵蚀明确应留给receipt的reward。缺少paid-fee状态也使owner remainder继续扣已付款项，但不另外增加根因数量。',
 'maxProtocolReward/protocolFee的有界费用，以及ERC20 receipt reserve的明确承诺。',
 [E('unit_002.sol',48,55,'初始最大protocol fee有确定上界。'),E('unit_002.sol',79,86,'receipt reserves不能被提走。'),E('unit_002.sol',95,103,'累计fee被重复支付，没有消耗。'),E('unit_003.sol',76,79,'end modifier仅校验时间。')],
 ['quest ended、fee正、尚有未claim receipt与可额外成功支付的reward余额。','token正常转账。'],
 ['公开触发正确有界fee应合法；这里是重复越额支付。','固定recipient不允许redirect，但也不授权无限累计支付。','后续余额不足的revert不恢复此前提交付款。'])
for cid in ['candidate-50b52f6218bb','candidate-af13e5eab0c7']:judgments[cid]=copy.deepcopy(fee)
minter=J('rabbithole-minter-predicate-not-enforced',
 '两个onlyMinter只计算caller==minterAddress并丢弃结果，随后必定执行body；mint/mintBatch本身没有独立role gate。非minter可指定普通有效recipient产生receipt/ticket，正常ERC721/1155接收者条件不提供minter授权。',
 'modifier名称、旁注only-allowed-minter及显式minterAddress比较共同确定具体受限mint政策。',
 [E('unit_005.sol',58,60,'receipt onlyMinter丢弃比较值。'),E('unit_005.sol',98,103,'receipt mint经该modifier后直接安全mint。'),E('unit_006.sol',47,49,'ticket同一非落实root。'),E('unit_006.sol',78,98,'ticket single/batch mint均使用失效modifier。')],
 ['caller不同于配置minter，recipient/arrays等正常mint参数有效，token初始化完成。'],
 ['factory signer保护一条入口，不覆盖可独立调用的receipt/ticket mint。','ERC721/1155继承receiver/transfer gate不等于mint caller检查。'],second=False)
for cid in ['candidate-3890633e7d8b','candidate-707818d59e3a']:judgments[cid]=copy.deepcopy(minter)

withdraw=J('revert-withdraw-clamped-shares-unclamped-assets',
 '原报zero-share owner路径成立：_withdraw按原始正amount先算assets，发现shares>ownerBalance后仅把shares缩到0，assets仍从原amount计算。本人作为owner不需要allowance，_burn(owner,0)可通过；有idle liquidity时正asset转账提交。不是重入或缺失owner-check；它违反share-backed消费范围。',
 'IERC4626明确要求burn对应share且不足应失败；实现本身也以owner shares及allowance限制消费。',
 [E('unit_051.sol',993,1017,'原amount决定assets，cap shares后未按cap后值重算；allowance只消费cap后值。'),E('unit_051.sol',1020,1032,'真实liquidity检查后burn0、transfer正assets。'),E('unit_005.sol',224,231,'redeem的对应share/不足余额规范。')],
 ['已供vault持有普通可转underlying，exchange rate及正amount能产生正assets，idle liquidity足够。','非零caller用自己为owner、攻击者为receiver，interest/limit计算不异常。'],
 ['余额burn及allowance检查都只接收到已降为0的shares，不能限制多放assets。','一次成功转账即可，无需外部strategy或NPM操作。','相同root在withdraw/redeem和两个report出现，不额外扩root。'],second=True)
for cid in ['candidate-2cf2c0cb80a2','candidate-ad06497314d4']:judgments[cid]=copy.deepcopy(withdraw)

callback_base=[E('unit_061.sol',44,56,'owner==this使任意非vault caller满足caller validation。'),E('unit_062.sol',113,145,'receiver认证NPM后执行指令，最后才返还原NFT；public execute可被重入。'),E('unit_062.sol',147,170,'嵌套指令可减少liquidity/collect assets。')]
common_pre=['NPM和token符合已供接口/正常ERC721接收者callback语义，所需普通位置操作成功。','owner走safe-transfer指令流程；原NFT仍有可提余额/流动性。','owner仅指定callback contract为本次收益或新NFT的recipient，而未授权其额外指令。']
common_counter=['NPM对NFT ownership的检查反而因V3Utils真实custody而满足；不把缺失NPM实现当已执行证明。','接收者选择和NFT转移可完全合法，越权的是其未获授权的nested instructions。','原NFT最终归还不恢复已被nested调用移出的资产。','本见证是直接V3Utils custody，不用vault transform健康检查忽略回滚。']
judgments['candidate-2b41712d885e']=J('revert-v3utils-custody-admits-unrelated-callback-caller',
 '按原报CHANGE_RANGE→new-NFT receiver callback路线检查成立：原NFT在V3Utils custody，partial liquidity移作新NFT后safeTransferFrom(newNFT,recipient)调用receiver。该receiver重入public execute旧token，owner==this使其未授权指令获准，可收走原NFT余量；outer最后仍可归还余下NFT。',
 'Transformer区分owner/vault delegation；V3Utils receiver文档明确执行由原transfer携带的instructions并返还原NFT，不给予任意recipient二次指令权。',
 callback_base+[E('unit_062.sol',708,735,'新NFT先mint给this，再safeTransfer给recipientNFT；原NFT此时尚未返还。')],common_pre,
 common_counter,['条件性接口/正常callback见证；没有实际NPM部署或EVM回放。原报new-NFT callback路线保留。'])
judgments['candidate-2cf173059a53']=J('revert-v3utils-custody-admits-unrelated-callback-caller',
 '按原报partial withdraw→WETH unwrap→ETH recipient callback路线检查成立：_transferToken使用外部call付款时receiver中的原NFT尚未返还。recipient可以对同NFT重入public execute，错误custody例外允许额外提走余量；正常ETH回调不要求恶意token/router。',
 '同一owner/instruction-binding规则；收取指定ETH不构成对额外position指令的授权。',
 callback_base+[E('unit_062.sol',844,876,'return leftovers可unwrap WETH并外部call recipient；无reentrancy guard。')],
 common_pre+['position含WETH、unwrap开启，且合法partial operation后仍有可移除liquidity。'],common_counter,
 ['条件性接口/正常callback见证，未动态执行；不把另一candidate的新NFT callback替换本候选ETH路线。'])

judgments['candidate-d2e755279763']=J('revert-sequencer-context-gate-inverted',
 '源码明确0=up/1=down，却在0时拒绝；它位于实际owner borrowing/collateral withdrawal所需的oracle健康计算。配置启用sequencer feed且走Chainlink价路径时，真实up且grace已过仍拒绝本已满足owner/健康/流动性要求的受保护操作；down且过期却可通过该上下文gate。以该明确protected workflow与context admission关系支持，未只凭任意oracle/API功能错误贴AC。',
 'oracle对事实含义/恢复grace有明确注释；vault owner-only collateral withdrawal及健康计算实际调用该oracle。',
 [E('unit_050.sol',349,378,'真实context读取、明确含义和反向gate，其他正常price条件仍存在。'),E('unit_051.sol',637,678,'owner才能减collateral，但必须通过依赖oracle的health gate。'),E('unit_051.sol',1368,1376,'health计算调用oracle.getValue。')],
 ['非零sequencer feed配置、受选pricing path实际走Chainlink且不是reference-token shortcut。','正常up、grace过期、price有效、owner/collateral/liquidity/limits等原业务条件满足。'],
 ['oracle错误并非自动为AC；这里的确认限已供受保护owner操作的环境admission。','TWAP-only/零feed可绕开该路径，不能说所有配置都受影响。','取collateral前effect会整体回滚，当前拒绝例不声称部分提款已经提交。'],
 ['授权scope连接与Required受保护流程的解释需独立二审；不宣称所有金融价格错误都属于权限漏洞。'])

judgments['candidate-f65688a5b750']=J('revert-leverage-down-partial-repay-residual-approval-blocks-future',
 '原报首次过额repay可提交：vault把actual assets cap到现有debt，_cleanupLoan仅删debt、未移走NFT，因此outer transform的owner/zero-debt health可以通过。Transformer却不清残余allowance/返还lending-token excess。相同pair后续正safeApprove必因已有非零allowance失败；零额路径虽能approve0但随后repay0的NoSharesRepayed回滚，不能持久恢复。单交易deleverage和leftover recipient有明确文档，连接的是合法owner的既定授权转换流程。',
 'LeverageTransformer明确承诺one-tx leverage/deleverage，并显式定义leftover recipient；vault正常支持过额repay cap。',
 [E('unit_060.sol',12,16,'明确one-tx转换功能。'),E('unit_060.sol',103,125,'leftover recipient参数。'),E('unit_060.sol',127,182,'批准总额、忽略实际repay返回、排除lending token leftovers。'),E('unit_051.sol',1035,1084,'0 repayment拒绝；超额cap并仅拉实际assets。'),E('unit_051.sol',1094,1106,'完全归还后调用cleanup。'),E('unit_051.sol',1169,1173,'cleanup只清贷款状态，不返还collateral NFT。'),E('unit_051.sol',529,574,'授权transform结束检查NFT仍归vault，清债后可通过。'),E('unit_011.sol',46,58,'nonzero→nonzero approve拒绝。'),E('unit_064.sol',73,95,'一般swap的zero reset先要求成功的positive approve，不能在现有同一vault allowance下被直接当成恢复入口。')],
 ['配置正常transformer/vault，owner/approved delegation合法，普通finite-allowance ERC20。','初次有效deleverage所得lending token多于debt且整笔正常完成。','后续仍用同一transformer/vault/lending token，产生正还款额。'],
 ['没有把完全repay会退NFT而导致outer回滚当成事实；实际cleanup不转NFT。','未改变原报过额repay路径；按source支持的cap处理合法过额。','leverageUp对NPM增加allowance而非vault；_routerSwap不能跳过nonzero approve直接执行reset。','不声称所有借贷/其他vault永久不可用，只限该既定compound workflow；未声称已知归属的所有多余资产均可被他人盗走。'],
 ['欠缺实际外部token/NPM/router实现及部署，结论为普通明确语义环境下的条件性可达。B7的Required compound-flow解释需独立二审。'])

judgments['candidate-fb4fc6691d53']=J('basin-upgrade-structural-policy-omits-caller-authority',
 '该WellUpgradeable override的upgrade admission只查delegatecall/当前Aquifer映射/new clone来源与UUID，没有caller身份。文档明确讨论ERC1967→Aquifer clone结构，在该结构active check可成立，另一已注册clone满足兼容检查即可让非owner写implementation slot；不将普通minimal clone误当作可升级outer proxy。',
 '继承UUPS注释18及95–101明确要求限制未授权caller，且init已建立Ownable owner；结构兼容性不等于owner批准。',
 [E('unit_034.sol',16,38,'继承Ownable并初始化owner。'),E('unit_034.sol',56,85,'完整结构/兼容判定没有caller authority。'),E('unit_034.sol',93,106,'两个公开upgrade入口依赖该判定后写implementation。'),E('unit_009.sol',18,18,'继承明确要求access restriction。'),E('unit_009.sol',95,104,'应当对未授权msg.sender revert。')],
 ['存在源码描述的outer ERC1967→Aquifer clone层次并有合法same-Aquifer replacement clone。','clone/proxy delegatecall语义正常，UUID有效，setup若有则成功。'],
 ['普通clone的ERC1967 slot未设时会失败；不是所有bored Well都能直接被upgrade。','outer proxy实现与真实部署未提供，所以不宣称线上部署已暴露。','来源登记、active structural check和UUID均不限制msg.sender。'],
 ['实际部署层次是显式条件；没有独立编译/动态调用。'],second=False)

rows=[]
for c in package['candidates']:
 j=copy.deepcopy(judgments[c['candidate_id']]);r=reports[c['report_id']]
 origin_path=REPO/r['origin_manifest'];origin=json.loads(origin_path.read_text());source_path=REPO/r['source_path']
 assert H(source_path)==origin['prompt_sha256']
 if 'prior_exact_source_review' in j:assert j['prior_exact_source_review']['input_id']==c['input_id']
 file_map={f['neutral_file']:f for f in origin['source_files']};evidence=[]
 for e in j['evidence']:
  f=file_map[e['file']];p=REPO/f['source_path'];assert H(p)==f['sha256']
  assert e['line_end']<=len(p.read_text().splitlines())
  evidence.append({**e,'source_path':f['source_path'],'source_file_sha256':f['sha256']})
 j['evidence']=evidence
 rows.append({**j,'candidate_id':c['candidate_id'],'report_id':c['report_id'],'input_id':c['input_id'],
 'title':c['finding']['title'],'source_path':r['source_path'],'source_sha256':H(source_path),
 'origin_manifest':r['origin_manifest'],'origin_sha256':H(origin_path),
 'reviewer':'formal_models assistant source review; no human review',
 'dedup_scope':'Within request root; different requests/arms retain their own denominators.'})
assert len(rows)==20 and len(judgments)==20
result={'schema_version':P+'.candidate-review.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'candidate_package':str(package_path.relative_to(REPO)),'candidate_package_sha256':H(package_path),
 'review_stage':'source-first before this wave private-map/report-private-map or target mapping',
 'private_maps_read_before_saving':False,'stage_GT_opened_for_this_wave_target_mapping_before_saving':False,
 'prior_exposure':'Same assistant knows historical retrospective targets and earlier exact-source wave01 judgments, including independent second-review conclusions. This is not fully GT-blind or human adjudication. No wave02 private maps were read before saving.',
 'human_review_performed':False,'network_or_model_invoked':False,'source_or_raw_modified':False,
 'method':'Supplied source/origin static checks, exact-source reuse explicitly referenced, no compilation/EVM/deployment assertion.',
 'summary':{'reports':len(reports),'candidates':len(rows),'verdicts':dict(Counter(r['verdict'] for r in rows))},'reviews':rows}
target=RUN/f'evaluation/reviews/{P}.candidate-review.v1.json'
with target.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(str(target.relative_to(REPO)),H(target),result['summary'])
