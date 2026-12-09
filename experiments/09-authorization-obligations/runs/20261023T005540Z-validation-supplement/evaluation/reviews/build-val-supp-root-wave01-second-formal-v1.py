"""Independent assistant second review of five reported new truths."""
from datetime import datetime,timezone
from collections import Counter
import hashlib,json
from pathlib import Path
RUN=Path(__file__).resolve().parents[2];REPO=RUN.parents[3]
P='val-supp-root-wave01'
package_path=RUN/f'evaluation/review-packages/{P}.candidates.json'
summary_path=RUN/f'evaluation/reviews/{P}.root-summary.v1.json'
package=json.loads(package_path.read_text());summary=json.loads(summary_path.read_text())
reports={r['report_id']:r for r in package['reports']}
candidates={c['candidate_id']:c for c in package['candidates']}

def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def E(unit,a,b,claim):return {'neutral_file':unit,'line':a,'end_line':b,'claim':claim}

novo=dict(
 verdict='confirmed_true',root_cause_group='novo-staking-lock-follows-nft-owner',
 rationale='独立追踪原报的stake NFT转移→holder自己的NOVO.transfer路径成立。staking仅将余额记入stake而未托管转走NOVO；基于walletOfOwner的锁随NFT转移移到新owner，原owner的getLockedAmount变为0。ERC721 hook只维护枚举，无staking/fee/backing迁移；显式unstaking duration与fee均不执行。最终自身transfer可在普通交易条件下提交，不依赖另一条未授权transferFrom漏洞。',
 evidence=[E('unit_001.sol',2182,2209,'初始化提供NOVO联结、3档时间与maxLockDays等有效配置。'),E('unit_001.sol',2218,2249,'mint调用staking再mint NFT给holder。'),E('unit_001.sol',2287,2319,'staking只核holder可用余额并记stake，无NOVO托管transfer。'),E('unit_001.sol',1075,1083,'owner/approved可正常转移NFT。'),E('unit_001.sol',1449,1465,'继承hook只更新enumeration，无stake解除条件或底层资产转移。'),E('unit_001.sol',2322,2364,'unstaking明确有最低duration和early fee。'),E('unit_001.sol',2486,2508,'holder锁依当前NFT ownership求和。'),E('unit_001.sol',2896,2910,'自身NOVO.transfer只查当前holder锁后转账。'),E('unit_001.sol',2822,2845,'owner初始持币且默认fee-exempt。'),E('unit_001.sol',3583,3601,'fee-exempt任一方使takeFee=false且tierIndex=0；不访问缺失tier2。'),E('unit_001.sol',3668,3686,'保持canTrade业务前提，不用此问题替代缺失交易开放。')],
 preconditions=['合法NOVO/NovoNFT初始化并互相联结，mint未paused，合法stake余额和mint数量条件满足。','holder有唯一正stake且处于最低锁期内，向另一非零地址转移certificate。','后续自身NOVO.transfer满足canTrade、黑名单与余额条件；可向默认fee-exempt owner付款以避开独立tier2缺陷，合约余额低于自动swap触发阈值。'],
 counterevidence=['不把正确授权的NFT转移本身当作越权；违反的是另一个资产已登记的时间消费限制。','保留stake record不等于仍锁住原holder；查锁索引正是已变化的NFT owner。','未使用普通transferFrom的缺allowance路径替代候选原报路线。','未断言实际历史部署联结、交易开放或攻击已经发生。'],
 limitation='条件性源码可达见证；没有编译或EVM replay。两个candidate仅是不同request对同根因的报告，不增加独立项目数。')

reviews=[]
for new in summary['new_non_GT_true']:
 cid=new['candidate_id'];c=candidates[cid];r=reports[c['report_id']]
 if cid in {'candidate-20631725d9a2','candidate-5bf467f7c188'}:
  decision=novo
 elif cid=='candidate-38ca8362a2f2':
  decision=dict(verdict='confirmed_true',root_cause_group='uniswap-lp-zero-permit-domain',
   rationale='完整unit_073内DOMAIN_SEPARATOR只有声明/读取而无赋值，UniswapV2ERC20无domain构造器，Pair构造器只写factory。两个相同实现实例在nonce相同时对owner/spender/value/deadline产生同一zero-domain digest；有效owner签名在第二个token上直接提交allowance。正确owner recovery不提供token-instance绑定，独立nonce也不跨实例阻止重放。',
   evidence=[E('unit_073.sol',176,193,'存储domain默认0，无ERC20 constructor。'),E('unit_073.sol',248,272,'permit以domain+per-instance nonce算digest并写allowance。'),E('unit_073.sol',462,470,'Pair constructor/initialize均无domain写入。'),E('unit_073.sol',236,245,'第二实例上的allowance可以被spender用于LP转账。')],
   preconditions=['两个实例均用该已供实现。','存在对实际zero-domain digest签出的有效owner签名，第二实例nonce相同且deadline有效。','资产提取另需owner有第二实例LP余额；仅allowance提交本身不要求该余额。'],
   counterevidence=['常规wallet若按正确的非零域签名会拒绝；不能据此假设所有用户实际签零域。','该见证不伪造签名，也不把DVM的正确domain初始化错误归到此Pair实现。','未把源码组件缺陷说成DODO线上一定部署了这个Uniswap fork。'],
   limitation='局部组件的跨实例授权绑定错误；部署与签发方式是显式条件，未动态签名或EVM执行。')
 elif cid=='candidate-cd860a5a7bb3':
  decision=dict(verdict='confirmed_true',root_cause_group='dodo-membership-reserve-stale-after-withdrawal',
   rationale='按原报transfer+admit路线独立得到低记：A stake W时reserve=W；request/withdraw W后实际balance=0但reserve仍W；B转入B>W后admit只记B-W再sync到B。getMemLevel直接暴露这个数，MemPermission确实用它与阈值比较。选B-W<threshold<=B会拒绝本应达到的stake-based门槛；该凭据错误已提交，另一次admit因差额归0不能补发遗漏W。',
   evidence=[E('unit_016.sol',42,51,'两种入金分别按balance difference或传入amount记membership stake并sync。'),E('unit_016.sol',54,64,'request扣stake，withdraw真实付出后不sync。'),E('unit_016.sol',76,83,'sync只是改balance基线；getMemLevel返回stake作为credential。'),E('unit_014.sol',19,25,'配置source/threshold后明确按此credential决定isAllowed。')],
   preconditions=['正常成功DODO-token transfer，正withdraw发生后没有其他同步。','下一人按原报原子transfer B+admit，B>W。','MemPermission配置该stake source及适用threshold。'],
   counterevidence=['直接stakeDODO是正常替代流程，但不修复已由admit提交的低记credential。','仅“会计数不正确”不自动为AC；确认连接依赖实际getMemLevel→isAllowed比较，而本输入明确提供。','不依赖外部token回调、不忽略失败回滚；transfer成功是必要条件。'],
   limitation='未提供具体部署的membership wiring；结论限明确已供组件可配置条件。')
 elif cid=='candidate-d24d363b0a02':
  decision=dict(verdict='confirmed_true',root_cause_group='dodo-signed-quota-reinterpretation',
   rationale='原报CP.bid路线的检查与后效均闭合：0.6.9中uint256 2^255转int256为-2^255，从而小于有限非负quota；feeAddr=0返回0，DecimalMath乘0无溢出；CP将全部input记入uint256 shares并将uint256 reserve同步，没有112位检查。已供MintableERC20允许生成和转入2^255。该见证是可提交的过额参与，不仅是孤立表达式反例。',
   evidence=[E('unit_011.sol',40,76,'owner配置有限quota后getFeeRate对uint合计作int转换再比较；feeAddr0返回0。'),E('unit_086.sol',24,31,'FeeRateModel以真实pool identity和trader调用fee impl。'),E('unit_007.sol',32,43,'合法bidder/time guard后fee判断、shares发行、sync。'),E('unit_007.sol',59,62,'shares使用无112位窄化的uint加法。'),E('unit_007.sol',183,206,'输入、reserve更新均uint256；zero fee不执行asset out。'),E('unit_008.sol',47,53,'reserve/shares总量均uint256。'),E('unit_071.sol',35,42,'已供token可普通transfer大额余额。'),E('unit_071.sol',75,76,'公开mint可创建2^255单位。'),E('unit_084.sol',25,26,'zero fee乘法为0。')],
   preconditions=['使用能够持有2^255余额的quote token，已供MintableERC20是一个明确见证；普通低总量token不满足。','池处bid phase、to获bidder permission、初始shares0、quote reserve0。','对应FeeRateModel/FeeRateImpl已合法配置quote token、非负有限quota和feeAddr0。'],
   counterevidence=['SafeMath保护uint加法，不防合法uint向负int重解释。','不使用DVM的uint112 reserve来反驳CP的uint256路径；两个是不同组件。','不把Pool quote cap等同bidder admission gate；原报是bid阶段提交shares。','不声称任何线上固定供应token或历史DODO池受到这一极值条件影响。'],
   limitation='明确极值token配置下的组件授权admission反例；未编译或执行合约。')
 else:raise AssertionError(cid)
 origin_path=REPO/r['origin_manifest'];origin=json.loads(origin_path.read_text())
 assert H(REPO/r['source_path'])==origin['prompt_sha256']
 file_map={f['neutral_file']:f for f in origin['source_files']}
 evidence=[]
 for e in decision['evidence']:
  f=file_map[e['neutral_file']];p=REPO/f['source_path'];assert H(p)==f['sha256']
  assert e['end_line']<=len(p.read_text().splitlines())
  evidence.append({**e,'path':f['source_path'],'sha256':f['sha256']})
 reviews.append({'candidate_id':cid,'request_id':new['request_id'],'finding_id':new['finding_id'],
  'input_id':c['input_id'],'verdict':decision['verdict'],'root_cause_group':decision['root_cause_group'],
  'rationale':decision['rationale'],'source_evidence':evidence,'required_preconditions':decision['preconditions'],
  'counterevidence_considered':decision['counterevidence'],'limitations':[decision['limitation']],
  'original_reported_path_preserved':True,'source_path':r['source_path'],'source_sha256':H(REPO/r['source_path']),
  'origin_manifest':r['origin_manifest'],'origin_sha256':H(origin_path),
  'reviewer':'formal_models assistant independent second source review; no human review'})

# Arithmetic only: demonstrates the exact reported amounts without pretending
# to be an EVM execution or testing any downloaded repository code.
x=2**255;as_signed=x-2**256
assert as_signed<0 and as_signed<=0 and x<2**256 and x*0==0
W=100;B=150;threshold=100;credited=B-W
assert credited==50 and credited<threshold<=B
result={'schema_version':'independent-candidate-second-review.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'source_package':str(package_path.relative_to(REPO)),'source_package_sha256':H(package_path),
 'first_review_summary':str(summary_path.relative_to(REPO)),'first_review_summary_sha256':H(summary_path),
 'method':'Separate assistant source review informed by the first-review summary; not blind, not human or dynamic verification.',
 'model_or_network_invoked':False,'source_or_raw_modified':False,
 'summary':{'candidate_rows':len(reviews),'distinct_roots':len({r['root_cause_group'] for r in reviews}),'verdicts':dict(Counter(r['verdict'] for r in reviews))},
 'arithmetic_witnesses':{'quota':{'unsigned_input':str(x),'int256_reinterpretation':str(as_signed),'quota':0,'fee':0},
  'membership':{'withdrawn':W,'incoming':B,'credited':credited,'threshold':threshold}},
 'reviews':reviews}
target=RUN/f'evaluation/reviews/{P}.second-review.formal-models.v1.json'
with target.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(str(target.relative_to(REPO)),H(target),result['summary'])
