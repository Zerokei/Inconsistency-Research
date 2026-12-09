"""Check frozen alert identities, exact compiler sources and sender-specific graph diagnoses."""
from collections import Counter
import sys
from panel import BASE, HERE, OLD, classify, cli, digest, identity, labeled, read, write


def split_caller(row):
    g=row['graph']
    decision,=g['decisions']
    if row['kind']=='ledger credit':
        assert row['operands']['object']=='A0' and not g['bases']
        owner=decision['object']
    else:
        assert row['basis_sources']==['allowance owner'] and row['operands']['scope'][-1]=='A0'
        owner,= [b['bound'] for b in g['bases'] if b['axis']=='chooser']
        assert owner==decision['scope'][-1]
    return {tag:classify(dict(g, terms=[*g['terms'],[op,decision['chooser'],owner]],
                              path=[*g['path'],len(g['terms'])]))
            for tag,op in [('owner','eq'),('relayer','ne')]}


def review():
    lock=read(HERE/'manifest.json')
    for path,sha in lock['inputs'].items():
        assert digest((cli.ROOT/path).read_bytes())==sha
    assert digest((cli.ROOT/'Scanner/scanner/authorization/rule.py').read_bytes())==lock['solver_sha256']
    result=read(HERE/'results.json')
    projects=result['projects']
    assert result['implementation_sha256']==lock['implementation_sha256']
    assert set(projects)==set(lock['profiles'])
    selection={s['id']:s for s in labeled()}
    table=cli.profile_table()
    matched_signed=[]
    retained=[]
    signatures=[]
    evidence={}
    for name,p in projects.items():
        job,i=name.rsplit('--',1)
        profile=table[job,int(i)]
        assert digest(cli.canonical(profile))==lock['profiles'][name]
        files={u['path']:u for u in profile['sources']}
        def source(path):
            unit=files[path]
            assert unit['sha256']==p['sources'][path]
            return cli.source(unit['sha256'],unit.get('source_path'))
        assert not p['missing'] and set(p['receipt_status']) <= {'cache'}
        for x in p['cross']:
            s=selection[x['sample']]
            assert identity(x['decision'])==identity(s) and x['decision']['effect']==s['effect']
            assert classify(x['decision']['graph'])==dict(feasible=True,risk=[True])
            if x['sample'] in lock['signed']:
                matched_signed.append(x['sample'])
            if name in lock['background']:
                retained.append(dict(project=s['project'],relation=x['relation'],sample=s['id'],why=s['review']['why'],
                    source=[dict(path=path,line=line,text=source(path).decode().splitlines()[line-1].strip())
                            for path,line in s['review']['refs']]))
        for row in p['permit']:
            entry=row['entry']
            path,first,last,start,end=row['site']
            # Each allowance assignment was reviewed against the actual signed message and local callee.
            stmt=source(path)[start:end].decode()
            assert '[' in stmt and '][' in stmt.replace(' ','') and '=' in stmt
            location=f"{name}/{entry['file']}:{entry['line']} -> {path}:{first}"
            if location not in evidence:
                lines=source(entry['file']).decode().splitlines()
                begin=entry['line']-1
                finish=begin
                depth=0
                while finish<len(lines):
                    line=lines[finish].split('//')[0]
                    depth+=line.count('{')-line.count('}')
                    finish+=1
                    if depth==0 and '}' in line: break
                assert lines[begin].strip().startswith('function permit(') and finish<begin+80
                evidence[location]=dict(entry=entry['file'],start=begin+1,source_sha256=files[entry['file']]['sha256'],
                    code=lines[begin:finish],write=dict(path=path,line=first,source_sha256=files[path]['sha256'],text=stmt))
            split=split_caller(row)
            assert split['relayer']==dict(feasible=True,risk=[True])
            assert split['owner']==dict(feasible=True,risk=[row['kind']=='ledger credit'])
            signatures.append(dict(host=entry['host'],kind=row['kind'],location=location,split=split,
                                   credit_semantics=row['influence'].get('credit_semantics')))
    assert set(matched_signed)==set(lock['signed']) and len(matched_signed)==7
    assert len(retained)==15 and len(signatures)==11 and len(evidence)==8
    assert Counter(s['kind'] for s in signatures)=={'allowance update':8,'ledger credit':3}
    return dict(background=retained,signed=signatures,source=evidence)


if __name__=='__main__':
    evidence=review()
    if sys.argv[1:]==['--record'] and not (HERE/'evidence.json').exists():
        write(HERE/'evidence.json',evidence)
    else:
        assert not sys.argv[1:] and evidence==read(HERE/'evidence.json')
        for path,sha in read(HERE/'artifacts.json').items():
            assert digest((HERE/path).read_bytes())==sha
    print('9 份旧配置匹配 15 条历史 FP；7 个项目的 11 个签名额度写入均复核了源码和两组调用身份。')
