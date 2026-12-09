"""Post-inference reviewer checks, never a model input or exploit execution."""
from collections import deque
import json
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[3]
EXP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.analysis.compact_graph import unpack_tables

c=json.loads((EXP/'inputs/semantic-graph.compact.json').read_text())
nodes={n['id']:n for n in unpack_tables(c['nodes'])}
edges={e['id']:e for e in unpack_tables(c['edges'])}
ev={r[0]:r for r in c['evidence']['rows']}
checks=[]


def check(candidate,description,condition,refs):
    checks.append({'candidate':candidate,'description':description,'passed':bool(condition),'references':refs})


def binding(candidate,eid,call,callee,formal,actual):
    e=edges[eid]
    check(candidate,'Call-scoped argument binding',e['source']==call and e['context']==call and e['callee_unit']==callee
          and e['actual']['text']==actual and nodes[e['target']]['name']==formal,[eid,call,e['target']])


def write(candidate,fid,target,value):
    n=nodes[fid]
    accesses=[nodes[e['target']] for e in edges.values() if e['source']==fid and e['type']=='writes']
    check(candidate,'Persistent write, subject and assigned value',n['kind']=='set' and n['targets'][0]['text']==target
          and n['value']['text']==value and any(a['storage'] and a['path']==target for a in accesses),[fid,*n['evidence']])


def cfg_path(candidate,startfact,endfact):
    start,end=nodes[startfact]['point'],nodes[endfact]['point']
    todo=deque([(start,[])])
    seen=set()
    found=None
    while todo:
        at,path=todo.popleft()
        if at==end:
            found=path;break
        if at in seen:continue
        seen.add(at)
        for e in edges.values():
            if e['type']=='control_flow' and e['source']==at:
                todo.append((e['target'],path+[e['id']]))
    check(candidate,'Intraprocedural structural path exists; does not prove predicates or numeric feasibility',found is not None,[startfact,endfact,*(found or [])])


write('I1','FS0082','loanData.lastBidder','params.msgSender')
write('I1','FS0083','loanData.bidAmount','params.amounts[vars.nidx]')
check('I1','Auction stores both fields on the same selected loan alias',nodes['FS0082']['unit']==nodes['FS0083']['unit']=='U303'
      and nodes['FB0389']['value']['text']=='poolData.loanLookup[params.nftAsset][params.nftTokenIds[vars.nidx]]',['FB0389','FS0082','FS0083'])
cfg_path('I1','FS0082','FE0500')
check('I1','Loan liquidate validator only has status and asset require facts',
      {n['condition']['text'] for n in nodes.values() if n['type']=='fact' and n.get('kind')=='check' and n.get('unit')=='U295'}==
      {'loanData.loanStatus == Constants.LOAN_STATUS_AUCTION','loanData.reserveAsset == inputParams.asset'},['U295','FC0318','FC0319'])
check('I1','Liquidation requires auction expiry',nodes['FC0363']['condition']['text']=='block.timestamp > vars.auctionEndTimestamp',['FC0363'])
binding('I1','J11361','K392','U226','to','params.msgSender')
write('I1','FS0069','tokenData.owner','to')
binding('I1','J11382','K394','U228','to','params.msgSender')
binding('I1','J6920','K189','U36','to','to')
check('I1','Both collateral receipt branches explicitly retained',nodes['K392']['guards'][0]['outcome'] is True
      and nodes['K394']['guards'][0]['outcome'] is False
      and nodes['K392']['guards'][0]['expression']==nodes['K394']['guards'][0]['expression']=='params.supplyAsCollateral',['K392','K394'])
cfg_path('I1','FC0363','FE0536')
cfg_path('I1','FC0363','FE0538')
binding('I2','J10026','K334','U201','account','params.onBehalf')
check('I2','Borrow establishes NFT ownership before charging the account',nodes['FC0279']['condition']['text']=='tokenData.owner == inputParams.onBehalf',['FC0279'])
check('I2','Repay loan and group selected by token and loan group',nodes['FB0373']['value']['text']=='poolData.loanLookup[params.nftAsset][params.nftTokenIds[vars.nidx]]'
      and nodes['FB0374']['value']['text']=='debtAssetData.groupLookup[loanData.reserveGroup]',['FB0373','FB0374'])
binding('I2','J10282','K345','U204','account','params.onBehalf')
write('I2','FS0033','groupData.userScaledIsolateBorrow[account]','amountScaled')
check('I2','Debt decrement is checked compound subtraction',nodes['FS0033']['operator']=='-=' and not nodes[nodes['FS0033']['point']].get('unchecked',False),['FS0033'])
check('I2','Repay loan validator does not bind onBehalf to owner',all('owner' not in n['condition']['text'] and 'onBehalf' not in n['condition']['text'] for n in nodes.values()
      if n['type']=='fact' and n.get('kind')=='check' and n.get('unit')=='U289'),['U289','FC0299','FC0300'])
cfg_path('I2','FE0485','FE0487')
check('I3','Redeem loan uses the same token-index selector form',nodes['FB0408']['value']['text']==nodes['FB0373']['value']['text'],['FB0408','FB0373'])
binding('I3','J10923','K372','U204','account','params.msgSender')
write('I3','FS0085','loanData.scaledAmount','vars.amountScaled')
check('I3','Redeem validator has no owner binding',all('owner' not in n['condition']['text'] and 'msgSender' not in n['condition']['text'] for n in nodes.values()
      if n['type']=='fact' and n.get('kind')=='check' and n.get('unit')=='U293'),['U293'])
cfg_path('I3','FE0515','FS0085')

raw=(EXP/'results/raw/detect-001.txt').read_text()
refs=set(re.findall(r'\b(?:FS|FC|FE|FB|Adoc|U|P|V|D|T|H|G|Q|Z|X|W|Y|M|K|O|J|L)\d+\b',raw))
known=set(nodes)|set(edges)|set(ev)
check('all','Every explicit citation token resolves (candidate headings I1/I2/I3 excluded)',not refs-known,sorted(refs-known))
result={'all_passed':all(x['passed'] for x in checks),'check_count':len(checks),'explicit_resolved_citations':len(refs),
        'checks':checks,'limits':'Selected posthoc graph-relation checks and source review. CFG reachability ignores numeric/path feasibility. No executable exploit, external wrapper proof, or complete semantic proof. Citation membership alone does not validate meaning.'}
target=EXP/'results/trace-review.json'
text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
if target.exists() and target.read_text()!=text:raise ValueError('Frozen review differs')
target.write_text(text)
print(json.dumps({k:result[k] for k in ['all_passed','check_count','explicit_resolved_citations']}))
if not result['all_passed']:
    print(json.dumps([x for x in checks if not x['passed']],ensure_ascii=False,indent=2))
sys.exit(0 if result['all_passed'] else 1)
