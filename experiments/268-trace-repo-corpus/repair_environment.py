"""Resolve compiler versions observed in archived generated inputs or static logs."""
import re
from compilers import compiler_for
from transport import ARM,read

if __name__=='__main__':
    versions=set()
    for path in (ARM/'generated').glob('*.gz'):
        row=read(path)
        if row.get('compile_version'):versions.add(row['compile_version'])
        match=re.search(r'pragma\s+solidity\s+\^?(\d+\.\d+\.\d+);',row.get('code') or '')
        if match:versions.add(match[1])
    for version in sorted(versions):
        try:
            binary=compiler_for(version,install=True)
            if not binary.exists():print('unavailable',version,flush=True)
        except Exception as error:print('fetch failed',version,type(error).__name__,str(error)[:180],flush=True)
