"""Source roles are byte-bound and cannot remove a production target by name alone."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import hashlib,sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import source_target_scope as scope

def fixture():
    raw=b'// File contracts/mock/A.sol\ncontract A {}\n// File contracts/P.sol\ncontract P {}\n'
    role={'schema_version':1,'source_sha256':hashlib.sha256(raw).hexdigest(),'dependency_only_sections':scope.sections(raw)[:1]}
    return raw,role

def contract(name,start,end,filename='Input.sol'):
    return SimpleNamespace(name=name,source_mapping=SimpleNamespace(filename=SimpleNamespace(short=filename),lines=list(range(start,end+1))))

def test_role_is_a_valid_bound_section():
    raw,role=fixture();assert scope.require_scope_coverage(raw,role)==role

def test_unclassified_test_section_stops_input_preparation():
    raw,_=fixture()
    with pytest.raises(ValueError,match='lack a target role'):scope.require_scope_coverage(raw,None)

@pytest.mark.parametrize('change',['source','line','hash','extra'])
def test_role_tampering_is_rejected(change):
    raw,role=fixture()
    if change=='source':raw+=b'// changed\n'
    if change=='line':role['dependency_only_sections'][0]['end_line']+=1
    if change=='hash':role['dependency_only_sections'][0]['sha256']='0'*64
    if change=='extra':role['answer']='fp'
    with pytest.raises(ValueError):scope.validate_scope(raw,role)

def test_contract_context_is_retained_while_targets_are_filtered():
    _,role=fixture();a=contract('A',2,2);p=contract('P',4,4);foreign=contract('A',2,2,'Other.sol');all_contracts=[a,p,foreign]
    selected,excluded=scope.select_contracts(all_contracts,role,'Input.sol')
    assert selected==[p,foreign] and excluded[0]['contract']=='A'
    assert all_contracts==[a,p,foreign]

def test_missing_compiled_dependency_fails_closed():
    _,role=fixture()
    with pytest.raises(ValueError,match='do not match'):scope.select_contracts([contract('P',4,4)],role,'Input.sol')

def test_contract_crossing_scope_boundary_fails_closed():
    _,role=fixture()
    with pytest.raises(ValueError,match='straddles'):scope.select_contracts([contract('A',2,4)],role,'Input.sol')
