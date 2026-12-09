"""Target-aware plans must not silently lose dependency-only roles before dispatch."""
import ast,json
from pathlib import Path
import pytest
import batch_runner_v3 as runner
from source_target_scope import sections

def plan(tmp_path,scope=True):
    source=tmp_path/'bundle/input';source.mkdir(parents=True)
    raw=b'// File contracts/mock/A.sol\ncontract A {}\n// File contracts/P.sol\ncontract P {}\n'
    file=source/'Input.sol';file.write_bytes(raw)
    role={'schema_version':1,'source_sha256':runner.sha256(file),'dependency_only_sections':sections(raw)[:1]}
    row={'sample_id':'sample-'+'1'*20,'root_id':'root-'+'2'*20,'source_dir':'input','entrypoint':'Input.sol',
        'entrypoint_sha256':runner.sha256(file),'source_tree_sha256':runner.tree_sha256(source),
        'compiler_version':'0.8.1','compiler_sha256':'a'*64,'target_scope':role if scope else None}
    path=tmp_path/'plan.json';path.write_text(json.dumps({'schema_version':1,'bundle_root':'bundle','entries':[row]}));return path,row

def test_bound_roles_survive_loading_and_runtime_serialization(tmp_path):
    path,row=plan(tmp_path);_,_,entries=runner.load_plan(path)
    runtime=runner.runtime_manifest(entries[0],'preflight',{'max_requests':0})
    assert runtime['target_scope']==row['target_scope']
    serialized=json.dumps(runtime)
    assert all(s not in serialized for s in ['buggy/','fixed/','datasets/','case_id','source_url','finding_id'])

def test_omitted_scope_field_is_not_silently_ignored(tmp_path):
    path,_=plan(tmp_path);d=json.loads(path.read_text());d['entries'][0].pop('target_scope');path.write_text(json.dumps(d))
    with pytest.raises(runner.PlanError,match='explicit target_scope'):runner.load_plan(path)

def test_unclassified_test_code_is_rejected(tmp_path):
    path,_=plan(tmp_path,False)
    with pytest.raises(runner.PlanError,match='lack a target role'):runner.load_plan(path)

def test_answer_metadata_is_not_a_neutral_role(tmp_path):
    path,_=plan(tmp_path);d=json.loads(path.read_text());d['entries'][0]['target_scope']['answer']='fp';path.write_text(json.dumps(d))
    with pytest.raises(runner.PlanError,match='Invalid neutral'):runner.load_plan(path)

def test_generated_runner_contains_the_scope_adapter_and_parses(tmp_path):
    path=tmp_path/'runner';runner._copy_frozen_runner(path)
    text=(path/'run_in_container.py').read_text();ast.parse(text)
    assert 'return scope_slither(instance' in text
    assert (path/'source_target_scope.py').is_file()
    assert json.loads((path/'runner-provenance.json').read_text())['target_scope_helper_sha256']==runner.sha256(path/'source_target_scope.py')
