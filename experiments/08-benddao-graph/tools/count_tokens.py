"""Fixed offline tokenizer proxy; provider usage is saved independently."""
from importlib.metadata import version
import json
from pathlib import Path
import tiktoken

ROOT = Path(__file__).resolve().parents[3]
EXP = Path(__file__).resolve().parents[1]

encoding = tiktoken.get_encoding('o200k_base')
facts = json.loads((EXP/'inputs/facts.json').read_text())
variants = {'source_only':(ROOT/facts['source']['path']).read_text()}
for name in ['semantic-graph.json','semantic-graph.compact.json','semantic-graph.model.json']:
    variants[name]=(EXP/'inputs'/name).read_text()
request=json.loads((EXP/'requests/detect-001.json').read_text())
variants['visible_request_instructions_and_data']=request['base_instructions']+'\n'+request['prompt']
rows={k:{'characters':len(t),'tokens':len(encoding.encode(t,disallowed_special=()))} for k,t in variants.items()}
result={'tokenizer':{'package':'tiktoken','version':version('tiktoken'),'encoding':'o200k_base','native_model_tokenizer_claim':False},
        'artifacts':rows,
        'reduction_vs_full_graph_percent':round(100*(1-rows['semantic-graph.model.json']['tokens']/rows['semantic-graph.json']['tokens']),4),
        'model_graph_over_source_ratio':round(rows['semantic-graph.model.json']['tokens']/rows['source_only']['tokens'],4)}
p=EXP/'results/token-counts.offline.json'
text=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
if p.exists() and p.read_text()!=text:
    raise ValueError('Frozen token comparison differs')
p.write_text(text)
print(text)
