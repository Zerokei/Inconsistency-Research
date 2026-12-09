from test_scoped_authorization_bases import scan


def test_gate_depends_only_on_credentials_of_the_effect(tmp_path, monkeypatch):
    code = """pragma solidity ^0.8.0;
    interface Asset {function transfer(address,uint) external returns (bool);
        function transferFrom(address,address,uint) external returns (bool);}
    contract Book {
      address admin; address referenceAccount; Asset asset; mapping(address=>bool) operators;
      constructor(){admin=msg.sender;}
      function rotate(address next) external {require(admin==msg.sender);admin=next;}
      function designate(address who) external {require(admin==msg.sender);operators[who]=true;}
      function configure(address who) external {require(admin==msg.sender);referenceAccount=who;}
      modifier admitted(){require(msg.sender==admin || operators[msg.sender]);_;}
      function pay(address dest) external admitted {referenceAccount=dest;asset.transfer(dest,1);}
      function pull(address src,address dest) external admitted {asset.transferFrom(src,dest,1);}
      function optional(address dest,bool toggle) external {
        require(msg.sender==admin || operators[msg.sender] || toggle);asset.transfer(dest,1);}
      function membership(address dest) external {require(operators[msg.sender]);asset.transfer(dest,1);}
    }
    contract OpenBook is Book {function add(address who) external {operators[who]=true;}}
    """
    rows = scan(tmp_path,monkeypatch,code,'E2',role_answer=lambda _: 'yes')
    def decision(host,name,kind='destination'):
        return next(d for d in rows[host,name] if d['kind']==kind)
    d = decision('Book','pay')
    assert d['risk']==[False] and d['authority_domain']['principal']=='S'
    assert any(c['grantors'] for g in d['policy_guards'] for c in g['credentials'])
    assert decision('Book','membership')['risk']==[False]
    charge = decision('Book','pull','payment source')
    assert charge['risk']==[False] and charge['policy_guards'][0]['review']['choice']=='yes'
    assert charge['authority_domain']['principal']=='A0'
    for host, name, kind in [('Book','optional','destination'),
                             ('OpenBook','pay','destination')]:
        assert decision(host,name,kind)['risk']==[True]


def test_a_signed_grant_binds_the_parameters_that_are_written(tmp_path, monkeypatch):
    schema='Permit(address owner,address spender,uint256 value,uint256 nonce,uint256 deadline)'
    domain='EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)'
    template="""pragma solidity ^0.8.0; contract Permissions {
        mapping(address=>mapping(address=>uint)) public allowance;
        mapping(address=>uint) public serial;
        bytes32 immutable separator;
        constructor(){separator=keccak256(abi.encode(keccak256("DOMAIN"),keccak256("n"),
            keccak256("1"),block.chainid,address(this)));}
        function record(address a,address b,uint q,uint expiry,uint8 v,bytes32 r,bytes32 s,address alternate) external {
            require(block.timestamp<=expiry);
            bytes32 payload=keccak256(abi.encode(keccak256("SCHEMA"),a,b,q,serial[a]++,expiry));
            bytes32 msgHash=keccak256(abi.encodePacked(hex"1901",separator,payload));
            address signer=ecrecover(msgHash,v,r,s);
            require(signer==a && signer!=address(0));
            allowance[a][CHOSEN]=q;
        }
    }"""
    common=template.replace('DOMAIN',domain).replace('SCHEMA',schema)
    controls=[('Applied',common.replace('CHOSEN','b'),False),
              ('Other',common.replace('CHOSEN','alternate'),True),
              ('UnsignedValue',common.replace('CHOSEN','b').replace('][b]=q','][b]=expiry'),True),
              ('OtherDomain',common.replace('CHOSEN','b').replace('block.chainid,address(this)','block.chainid,msg.sender'),True),
              ('Optional',common.replace('CHOSEN','b').replace('signer==a &&','(signer==a || b==a) &&'),True)]
    code='\n'.join(s.replace('contract Permissions','contract '+name) for name,s,_ in controls)
    rows=scan(tmp_path,monkeypatch,code,'E3')
    for name,_,risk in controls:
        d,=[x for x in rows[name,'record'] if x['kind']=='allowance update']
        assert d['risk']==[risk],name
        assert ('signed_instruction' in d)==(not risk),name


def test_role_credential_cannot_grant_another_choice(tmp_path, monkeypatch):
    from scanner.authorization.decider import CreditDecider
    from scanner.authorization.semantic_front import OPERATION_AUTHORITY
    from scanner.__main__ import main
    from scanner.source import canonical, digest
    import json
    import sys

    source = tmp_path/'Book.sol'
    source.write_text("""pragma solidity ^0.8.0;
    interface Asset {function transfer(address,uint) external;}
    contract Book {
        Asset asset; address admin; mapping(address=>bool) members;
        constructor(){admin=msg.sender;}
        function rotate(address a) external {require(admin==msg.sender);admin=a;}
        function enroll(address a) external {require(admin==msg.sender);members[a]=true;}
        function settle(address one,address two) external {
            if (!members[msg.sender]) revert();
            asset.transfer(one,1);
            asset.transfer(two,2);
        }
    }""")

    def run(label, args):
        output = tmp_path/label
        monkeypatch.setattr(sys,'argv',['scanner','scan',str(source),'--detectors','E2',
                                       '--output',str(output),*args])
        status = main()
        result = json.loads((output/'authorization-graphs.json').read_bytes())
        entry, = [r for r in result['entries'] if r['entry']['signature'].startswith('settle(')]
        return status, entry

    _, static = run('static',['--static-only'])
    assert [d['risk'] for d in static['decisions']]==[[True],[True]]
    for label, remaining in [('different', 'no'), ('missing', None)]:
        def answer(self, context, questions):
            choice = 'yes' if questions != OPERATION_AUTHORITY or context['operation']=='asset.transfer(one,1)' else remaining
            return dict(choice=choice,status='fixture' if choice else 'missing_receipt',
                        request_sha256=digest(canonical([questions,context])))
        monkeypatch.setattr(CreditDecider,'binary',answer)
        status, entry = run(label,['--semantic-first'])
        first, second = entry['decisions']
        assert [first['risk'],second['risk']]==[[False],[True]]
        assert first['policy_guards'][0]['site']==second['policy_guards'][0]['site']
        assert first['semantic_admissions'][0]['proposal'] != second['policy_guards'][0]['review']['request_sha256']
        assert 'semantic_admissions' not in second
        assert status==(2 if remaining is None else 0)
