from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import judge_local_read_v1 as local


def sources():
    text = 'contract Vault {\n    function withdraw() public {}\n}\n'
    return [{"path": "Vault.sol", "text": text,
             "sha256": hashlib.sha256(text.encode()).hexdigest()}]


def payload():
    source = sources()[0]
    return {"finding": {"id": "F-1", "summary": "Anyone withdraws funds.",
                        "root_cause": "Missing owner check.", "in_scope": True,
                        "evidence": [{"block_id": "B-1", "quote": "Anyone withdraws funds."}]},
            "sources": [{"path": source["path"], "numbered_source": "\n".join(
                f'{n}: {line}' for n, line in enumerate(source["text"].splitlines(), 1))}],
            "neutral_context": "Solidity 0.8.20"}


def screen(decision="supported_serious"):
    return {"decision": decision, "reason": "Source supports the reported path.",
            "authorization_boundary": "Only owner should withdraw.",
            "guard_analysis": "No guard on withdraw.", "attack_path": "Call withdraw.",
            "impact": "Unauthorized loss of funds.", "preconditions": [],
            "source_evidence": [{"source_path": "Vault.sol", "start_line": 2, "end_line": 2,
                                 "quote": "    function withdraw() public {}"}]}


def write_audit(path, rows=None):
    rows = rows if rows is not None else [
        {"tool": "read_lines", "ok": True, "path": "Vault.sol", "start_line": 2,
         "end_line": 2, "source_sha256": sources()[0]["sha256"], "returned_chars": 40}]
    for row in rows:
        if row.get('tool') == 'read_lines' and row.get('ok'):
            returned = ''.join(sources()[0]['text'].splitlines(keepends=True)[
                row['start_line']-1:row['end_line']])
            row.setdefault('returned_text_sha256', hashlib.sha256(returned.encode()).hexdigest())
    path.write_text(''.join(json.dumps(row) + '\n' for row in rows))


def test_workspace_freezes_only_source_fields_and_detects_tampering(tmp_path):
    rows = sources()
    rows[0]["metadata"] = {"ground_truth": "PRIVATE-GT"}
    workspace = local.prepare_source_workspace(rows, tmp_path / "workspace")
    assert local.verify_source_workspace(workspace) == sources()
    assert "PRIVATE-GT" not in (workspace / "catalog.json").read_text()
    with pytest.raises(ValueError, match="must be new"):
        local.prepare_source_workspace(rows, workspace)
    with (workspace / "catalog.json").open('a') as f:
        f.write(' ')
    with pytest.raises(ValueError, match="identity changed"):
        local.verify_source_workspace(workspace)


@pytest.mark.parametrize('path', ['/tmp/Vault.sol', '../Vault.sol', 'a/../Vault.sol',
                                'fixed/Vault.sol', 'buggy/Vault.sol', 'description/x.sol', 'A.txt'])
def test_non_neutral_paths_are_rejected(path):
    rows = sources(); rows[0]['path'] = path
    with pytest.raises(ValueError):local.validated_sources(rows)


def test_initial_screen_input_contains_finding_and_inventory_but_no_source_text():
    initial = local.screen_input(payload(), sources())
    text = json.dumps(initial)
    assert 'function withdraw()' not in text
    assert initial['source_files'] == [{'path': 'Vault.sol', 'line_count': 3}]
    bad = payload(); bad['reference'] = {'description': 'GT must not reach screen'}
    with pytest.raises(ValueError, match="Unexpected screen"):
        local.screen_input(bad, sources())
    bad = payload(); bad['sources'][0]['numbered_source'] += 'tampered'
    with pytest.raises(ValueError, match="sources differ"):
        local.screen_input(bad, sources())


def test_quote_must_be_valid_and_actually_read_not_merely_searched(tmp_path):
    audit = tmp_path / 'reads.jsonl'; write_audit(audit)
    assert local.validate_read_screening(screen(), sources(), audit)['decision'] == 'supported_serious'
    rows = [{'tool': 'search_code', 'ok': True, 'path': 'Vault.sol', 'start_line': 2, 'end_line': 2}]
    write_audit(audit, rows)
    with pytest.raises(ValueError, match="never returned"):
        local.validate_read_screening(screen(), sources(), audit)
    write_audit(audit)
    bad = screen(); bad['source_evidence'][0]['quote'] = 'require(msg.sender == owner);'
    with pytest.raises(ValueError, match="does not occur"):
        local.validate_read_screening(bad, sources(), audit)


def test_citation_can_span_adjacent_reads_but_not_unread_gaps(tmp_path):
    audit = tmp_path / 'reads.jsonl'
    rows = [{'tool': 'read_lines', 'ok': True, 'path': 'Vault.sol', 'start_line': n,
             'end_line': n, 'source_sha256': sources()[0]['sha256']} for n in [1, 2, 3]]
    write_audit(audit, rows)
    reply = screen(); reply['source_evidence'] = [{'source_path': 'Vault.sol', 'start_line': 1,
        'end_line': 3, 'quote': sources()[0]['text'].strip()}]
    local.validate_read_screening(reply, sources(), audit)
    write_audit(audit, [rows[0], rows[2]])
    with pytest.raises(ValueError, match="never returned"):
        local.validate_read_screening(reply, sources(), audit)


def test_read_budget_failure_never_becomes_decisive_negative(tmp_path):
    audit = tmp_path / 'reads.jsonl'; write_audit(audit)
    with audit.open('a') as f:f.write(json.dumps({'tool': 'read_lines', 'ok': False,
                                               'error_code': 'tool_budget_exhausted'})+'\n')
    with pytest.raises(ValueError, match="budget exhausted"):
        local.validate_read_screening(screen('apparently_invalid'), sources(), audit)
    reply = screen('insufficient_evidence'); reply['source_evidence'] = []
    local.validate_read_screening(reply, sources(), audit)


def test_only_screen_gets_mcp_and_case_limits_are_shared(tmp_path, monkeypatch):
    settings = {'max_requests': 4, 'model': 'gpt-6-astra', 'reasoning_effort': 'high',
                'request_timeout_seconds': 300, 'max_case_tool_calls': 2,
                'max_case_returned_chars': 100}
    judge = local.LocalReadJudge(sources(), tmp_path/'out', settings)
    observed = []
    def fake(job, runtime_settings, runtime):
        req = json.loads(job.read_text()); number = req['number']
        stage = json.loads((job.parent/f'{number:04d}.stage.json').read_text())['stage']
        observed.append((stage, deepcopy(runtime_settings.get('screen_local_read'))))
        if stage == 'screen':
            initial = json.loads(req['payload']['messages'][1]['content'])
            assert 'sources' not in initial
            assert 'function withdraw()' not in json.dumps(initial)
            audit = Path(runtime_settings['screen_local_read']['audit']); write_audit(audit)
            reply = screen()
        else:reply = {'reference_id':'V-1','decision':'not_matched','reason':'Different root','report_evidence':[]}
        (job.parent/f'{number:04d}.codex-reply.json').write_text(json.dumps({'ok':True,'content':json.dumps(reply)}))
    monkeypatch.setattr(local.transport,'run_job',fake)
    judge('match',{'report_blocks': [],'reference':{},'calibration_examples':[]})
    judge('screen',payload())
    judge('screen',payload())
    assert observed[0][1] is None
    assert observed[1][1]['max_tool_calls'] == 2
    assert observed[2][1]['max_tool_calls'] == 1
    assert observed[2][1]['max_returned_chars'] == 60
    with pytest.raises(ValueError,match="Case source-reading budget"):
        judge('screen',payload())
    assert judge.attempted == 3


def test_resource_fuse_prevents_subsequent_model_dispatch(tmp_path, monkeypatch):
    judge = local.LocalReadJudge(sources(), tmp_path/'out', {'max_requests':4})
    def failed(job,*_):
        n=json.loads(job.read_text())['number']
        (job.parent/f'{n:04d}.codex-reply.json').write_text(json.dumps(
            {'ok':False,'error_category':'resource_unavailable'}))
    monkeypatch.setattr(local.transport,'run_job',failed)
    with pytest.raises(ValueError,match="transport failed"):
        judge('match',{})
    with pytest.raises(ValueError,match="dispatch stopped"):
        judge('match',{})
    assert judge.attempted == 1


def test_schema_and_evidence_validation_reject_incomplete_screen(tmp_path):
    audit = tmp_path/'reads.jsonl'; write_audit(audit)
    with pytest.raises(ValueError):
        local.validate_read_screening({'decision':'apparently_invalid'},sources(),audit)


def test_resource_exception_also_stops_dispatch(tmp_path, monkeypatch):
    judge = local.LocalReadJudge(sources(), tmp_path/'out', {'max_requests':4})
    def unavailable(*_):
        raise local.ResourceUnavailable('test', 0, None, 3, 'test resource exhaustion')
    monkeypatch.setattr(local.transport,'run_job',unavailable)
    with pytest.raises(local.ResourceUnavailable):judge('match',{})
    with pytest.raises(ValueError,match='dispatch stopped'):judge('match',{})
    assert judge.attempted==1


def test_screen_rejects_gt_and_private_context_and_unbound_read_text(tmp_path):
    bad=payload(); bad['neutral_context']='GT says this is exploitable'
    with pytest.raises(ValueError,match='compiler version'):local.screen_input(bad,sources())
    bad=payload(); bad['finding']['summary']='See /Users/private/known-answer.json'
    with pytest.raises(ValueError,match='Private path'):local.screen_input(bad,sources())
    bad=payload(); bad['finding']['id']='V-1'
    with pytest.raises(ValueError,match='detector finding ID'):local.screen_input(bad,sources())
    audit=tmp_path/'reads.jsonl'
    write_audit(audit,[{'tool':'read_lines','ok':True,'path':'Vault.sol','start_line':2,'end_line':2,
                      'source_sha256':sources()[0]['sha256'],'returned_text_sha256':'0'*64}])
    with pytest.raises(ValueError,match='exact text returned'):
        local.validate_read_screening(screen(),sources(),audit)


@pytest.mark.parametrize('path',['/tmp/secret.sol','/var/log/answer.txt','/Volumes/data/case.json',
                                r'C:\Users\private\answer.json', r'\\server\share\answer.json'])
def test_other_absolute_host_paths_are_rejected(path):
    bad=payload(); bad['finding']['root_cause']='Read '+path
    with pytest.raises(ValueError,match='Absolute host path'):
        local.screen_input(bad,sources())


def test_v9_pipeline_uses_local_reads_only_for_unmatched_screen(tmp_path, monkeypatch):
    from judge_core_v9 import evaluate
    from judge_source_reader_v1 import FrozenSourceReader
    report='Anyone withdraws funds.'
    b={'case_id':'private-case-id','detector_run_id':'frozen-detector',
       'references':[{'id':'V-1','description':'PRIVATE-GT-DESCRIPTION for another root'}],
       'reference_registry':[{'id':'V-1','admitted':True,'review_status':'source_checked'}],
       'gt_readiness':{'status':'ready','total':1,'accepted':1,'withheld':0,
                       'accepted_review_statuses':['source_checked']},
       'report_blocks':[{'id':'B-1','text':report}], 'sources':sources(),
       'neutral_context':'Solidity 0.8.20','calibration':{'version':'empty','examples':[]}}
    judge=local.LocalReadJudge(sources(),tmp_path/'pipeline',{'max_requests':5})
    seen=[]
    def fake(job,settings,runtime):
        request=json.loads(job.read_text()); n=request['number']
        stage=json.loads((job.parent/f'{n:04d}.stage.json').read_text())['stage']; seen.append(stage)
        user=json.loads(request['payload']['messages'][1]['content'])
        if stage in {'match','match_lenient'}:
            assert 'screen_local_read' not in settings
            reply={'reference_id':'V-1','decision':'not_matched','reason':'Different reported root','report_evidence':[]}
        elif stage=='normalize':
            reply={'findings':[payload()['finding']],
                   'blocks':[{'block_id':'B-1','finding_ids':['F-1'],'reason':'One final claim'}]}
        elif stage=='align':
            reply={'findings':[{'finding_id':'F-1','relation':'unmatched','reference_ids':[],
                                'reason':'No known match'}]}
        else:
            assert stage=='screen' and 'PRIVATE-GT' not in json.dumps(user)
            assert 'private-case-id' not in json.dumps(user) and 'sources' not in user
            cfg=settings['screen_local_read']
            reader=FrozenSourceReader(cfg['catalog'],cfg['audit'])
            try:assert reader.call_tool('read_lines',{'path':'Vault.sol','start_line':2,'end_line':2})['ok']
            finally:reader.close()
            reply=screen()
        (job.parent/f'{n:04d}.codex-reply.json').write_text(json.dumps({'ok':True,'content':json.dumps(reply)}))
    monkeypatch.setattr(local.transport,'run_job',fake)
    result=evaluate(b,judge)
    assert seen==['match','match_lenient','normalize','align','screen']
    assert not result['errors']
    assert result['findings'][0]['status']=='extra_pending_review'
    assert result['summary']['extra_unadjudicated']==1
    assert result['summary']['extra_tp']==0 and result['summary']['fp']==0
    assert result['summary']['precision'] is None
