import json
import pytest
import run


def test_all_candidates_routed_and_no_prior_verdict():
    tasks = run.jobs()
    assert len(tasks) == 8
    for body, facts, _ in tasks.values():
        packet = json.loads(json.loads(body)['input'])
        assert facts == packet['candidate']
        assert {'verdict','baseline','previous_verdict','reason'}.isdisjoint(facts)
        assert {'instances','bindings','candidate','docs'} <= packet.keys()


def test_missing_incomplete_and_invalid_receipts_do_not_decide(tmp_path, monkeypatch):
    monkeypatch.setattr(run, 'HERE', tmp_path)
    key = 'request'
    assert run.outcome(key,{}, {})['final_verdict'] is None
    receipts = tmp_path/'receipts'
    receipts.mkdir()
    path = receipts/f'{key}-taint.json'
    for response, expected in [({'status':'incomplete','incomplete_details':{'reason':'max_output_tokens'}},
                                'incomplete'), ({'status':'completed','output':[]},'invalid')]:
        path.write_text(json.dumps(dict(request_sha256=key, attempts=[{'state':'received',
                                    'raw_response':json.dumps(response)}])))
        assert run.outcome(key,{}, {})['state'] == expected
        assert run.outcome(key,{}, {})['final_verdict'] is None


def test_contrary_or_missing_evidence_changes_outcome():
    facts = dict(operation='X.f',target='Y.g')
    docs = {'0':'1 contract X {}'}
    claims = {k:dict(status='supported',reason='evidence',citations=[dict(doc=0,line=1)])
              for k in run.CHECKS}
    answer = dict(**facts,**claims,verdict='confirmed',alternative='checked')
    assert run.validate(answer,facts,docs)['verdict'] == 'confirmed'
    for status, expected in [('unknown','unresolved'),('contradicted','refuted')]:
        answer['routes']['status'] = status
        answer['verdict'] = 'confirmed'
        with pytest.raises(ValueError,match='inconsistent'):
            run.validate(answer,facts,docs)
        answer['verdict'] = expected
        assert run.validate(answer,facts,docs)['verdict'] == expected
    answer['routes']['citations'] = [dict(doc=0,line=2)]
    with pytest.raises(ValueError,match='outside source'):
        run.validate(answer,facts,docs)
