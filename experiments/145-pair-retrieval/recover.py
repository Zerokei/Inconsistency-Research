"""One transport recovery for cases that hit the completion length limit."""
import json
import sys
from pathlib import Path
from review import HERE, transport, work

if __name__=='__main__':
    offline=sys.argv[1:] == ['verify']
    transport.HERE=HERE
    for key,(_,body) in work().items():
        old=transport.read(HERE/'receipts'/f'{key}-pairs.json')
        if old['status']!='incomplete' or old['response'].get('incomplete_details',{}).get('reason')!='max_output_tokens':
            continue
        request=json.loads(body)
        request['max_output_tokens']=12000
        result=transport.request(key,'length-recovery',transport.encode(request),offline)
        print(key,result['status'],flush=True)
