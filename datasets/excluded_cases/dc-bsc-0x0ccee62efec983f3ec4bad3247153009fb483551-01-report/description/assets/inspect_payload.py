"""Specialize Panoramix symbolic analysis to the public LaunchZone calldata.

Run with uv run and panoramix-decompiler installed. This does not replay an EVM
transaction. External call responses and caller remain symbolic. Only calldata
and callvalue are fixed. Output is derived pseudocode, never original Solidity.
"""
import contextlib
import io
import json
from pathlib import Path
import re

import panoramix.utils.helpers as helpers

helpers.user_cache_dir = lambda *a, **k: '/private/tmp/launchzone-panoramix-cache'

from panoramix.function import Function
from panoramix.loader import Loader
from panoramix.prettify import pprint_repr
from panoramix.vm import VM
from panoramix.whiles import make_whiles

ROOT = Path(__file__).resolve().parent
payload = bytes.fromhex(re.search(
    r'hex"(4f1f05bc[0-9a-f]+)"',
    (ROOT / 'LaunchZone_exp.sol').read_text(),
).group(1))


class PayloadVM(VM):
    def apply_stack(self, trace, line):
        op = line[1]
        if op == 'calldataload':
            offset = self.stack.pop()
            if isinstance(offset, int):
                self.stack.append(int.from_bytes(payload[offset:offset + 32].ljust(32, b'\0'), 'big'))
            else:
                # Loop abstraction may make a later offset symbolic again.
                self.stack.append(('cd', offset))
        elif op == 'calldatasize':
            self.stack.append(len(payload))
        elif op == 'callvalue':
            self.stack.append(0)
        elif op == 'calldatacopy':
            dest, offset, size = self.stack.pop(), self.stack.pop(), self.stack.pop()
            if not isinstance(offset, int) or not isinstance(size, int):
                self.stack.append(size)
                self.stack.append(offset)
                self.stack.append(dest)
                super().apply_stack(trace, line)
            elif size:
                trace.append(('setmem', ('range', dest, size), int.from_bytes(
                    payload[offset:offset + size].ljust(size, b'\0'), 'big')))
        else:
            super().apply_stack(trace, line)


def clean(text):
    return re.sub(r'\x1b\[[0-9;]*m', '', text)


loader = Loader()
loader.load_binary((ROOT / 'runtime-latest.hex').read_text().strip())
loader.run(VM(loader, just_fdests=True))
selector, name, target, stack = next(f for f in loader.func_list if f[0] == '0x4f1f05bc')
if loader.lines[target][1] == 'jumpdest':
    target += 1
trace = PayloadVM(loader).run(target, stack=stack, timeout=45)
(ROOT / 'payload-symbolic-trace.json').write_text(json.dumps(trace, indent=2, default=str) + '\n')
output = io.StringIO()
with contextlib.redirect_stdout(output):
    pprint_repr(trace)
(ROOT / 'payload-symbolic-trace.txt').write_text(clean(output.getvalue()))
function = Function(selector, make_whiles(trace))
(ROOT / 'payload-specialized.panoramix.txt').write_text(clean(function.print()))
print(json.dumps({'selector': selector, 'formattedLines': len(function.print().splitlines()),
                 'assumptions': 'Known calldata loads specialized; symbolic loop offsets retained; zero msg.value; symbolic caller and external responses; no EVM replay.',
                 'partial': 'Decompilation aborted' in function.print()}))
