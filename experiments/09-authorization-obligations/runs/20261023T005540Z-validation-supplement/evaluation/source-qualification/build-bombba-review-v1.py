"""Save assistant source-qualification evidence; no model, network or compilation."""
from datetime import datetime,timezone
import hashlib,json
from pathlib import Path
RUN=Path(__file__).resolve().parents[2]
REPO=RUN.parents[3]
PARENT=REPO/'experiments/09-authorization-obligations/runs/20261022T143552Z-paired-pilot'
INPUT=PARENT/'inputs/input-fda16e28ade7430d6915'
ORIGIN=INPUT/'origin-v7-04438787effab2f5f0ea.json'

def H(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def record(p):return {'path':str(p.relative_to(REPO)),'sha256':H(p)}

origin=json.loads(ORIGIN.read_text())
assert H(INPUT/'source.txt')==origin['prompt_sha256']=='fda16e28ade7430d691525e575cbb8199a9c6295d12d5a9ac963e752d9a84047'
files={f['neutral_file']:f for f in origin['source_files']}
evidence=[]
for name,contract_line,state_line,function_line,quaker_line in [
 ('unit_001.sol',102,105,175,118),('unit_002.sol',106,109,179,122),
]:
 f=files[name];p=REPO/f['source_path'];lines=p.read_text().splitlines()
 assert H(p)==f['sha256']
 assert 'contract BOMBBA is' in lines[contract_line-1]
 assert 'uint256 public totalSupply;' in lines[state_line-1]
 assert 'function totalSupply()' in lines[function_line-1]
 assert 'function quaker(address wallet) public' in lines[quaker_line-1]
 assert 'owner = msg.sender;' in lines[quaker_line]
 evidence.append({'neutral_file':name,**record(p),'contract_declaration_line':contract_line,
  'public_state_declaration_line':state_line,'same_name_function_line':function_line,
  'unrestricted_quaker_line':quaker_line,'owner_write_line':quaker_line+1,
  'static_conclusion':'Both totalSupply declarations occur directly within the same BOMBBA class; quaker is an ordinary public function that rewrites owner.'})
config_path=REPO/origin['source_root']/'source/config.json'
config=json.loads(config_path.read_text())
source_path=REPO/files['unit_001.sol']['source_path']
normalized=config['SourceCode'].replace('\r\n','\n')
normalization_matches=normalized==source_path.read_text()
compiler_stderr='''dyld[33301]: Library not loaded: /opt/homebrew/opt/z3/lib/libz3.4.14.dylib
  Referenced from: <16C46A33-D751-3EAC-A8C0-4F21F62A6C5C> /opt/homebrew/Cellar/solidity/0.8.28_2/bin/solc
  Reason: tried the configured Homebrew and system library locations; libz3.4.14.dylib was absent.'''
result={
 'schema_version':'bombba-source-qualification-review.v1','created_at':datetime.now(timezone.utc).isoformat(),
 'reviewer':'independent assistant static source review; no human review',
 'case_id':'dc-eth-0x5abc07d28dcc3b60a164d57e4e3981a090c5d6de-01-report',
 'family':'bombba','input_id':origin['input_id'],'input':record(INPUT/'source.txt'),'origin':record(ORIGIN),
 'question':'Does the frozen supplied BOMBBA source close the link from an apparent authorization mechanism to a deployable corresponding implementation?',
 'evidence':evidence,
 'explorer_metadata':{**record(config_path),'claimed_contract':config['ContractName'],
  'claimed_compiler':config['CompilerVersion'],'claimed_optimizer':config['OptimizationUsed'],
  'SourceCode_equals_original_after_CRLF_normalization':normalization_matches,
  'ABI_totalSupply_entry_count':sum(e.get('name')=='totalSupply' for e in json.loads(config['ABI'])),
  'limitation':'A saved explorer metadata compiler/ABI assertion is not an independent successful build or bytecode equivalence proof.'},
 'compiler_check':{'observed_command':'solc --version','observed_executable':'/opt/homebrew/bin/solc',
  'installed_cellar_version':'0.8.28_2','observed_shell_exit_code':134,'observed_failure_summary':compiler_stderr,
  'required_source_version':'0.4.24 (flattened exact pragma and saved metadata); original pragma ^0.4.18',
  'solc_select_available':False,'standard_solcx_or_svm_version_directories_available':False,
  'matching_working_local_compiler_found':False,'source_compilation_performed':False,
  'compiler_diagnostic_of_source_claimed':False,
  'limitation':'The only found executable cannot start because of a missing local dynamic library and is from an incompatible compiler generation. No source compiler rejection was obtained.'},
 'conclusion':{'source_level_authorization_mechanism_visible':True,
  'same_scope_duplicate_identifier_present':True,'input_builder_introduced_conflict':False,
  'deployability_and_source_to_deployment_qualification':'unknown',
  'reason':'The same-class public state/function identifier conflict is present in both saved production representations. Successful compilation and correspondence to the claimed deployment are not established; without the matching compiler, do not claim a fresh compiler-verified rejection or patch an assumed intended source.',
  'both_arms_required_handling':'Record qualification unknown consistently for this original target/input. Preserve the frozen sample, both attempts, original GT and all planned denominators. Do not infer clean/F from non-deployability, and do not silently remove the case.',
  'candidate_semantics':'An apparent unguarded owner-write in quaker is real source text, but a deployable reachable authorization violation cannot be conclusively admitted on the current qualification evidence.'},
 'unchanged_original_plan':True,'original_source_or_classification_modified':False,
 'candidate_detector_contents_read_for_this_qualification':False,
 'network_or_model_called':False,'code_patched_or_downloaded':False,
}
target=RUN/'evaluation/source-qualification/bombba.review.v1.json'
with target.open('x') as f:f.write(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(record(target));print('CRLF-normalized original source matches:',normalization_matches)
