"""Join inventory text to the mechanical state index, without target labels."""
import json
from pathlib import Path
import re

here = Path(__file__).resolve().parent
for label in ('A', 'B'):
    answer = (here/f'{label}.md').read_text()
    facts = json.loads((here/f'{label}.static.json').read_text())
    matches = []
    for row in facts:
        name = row['variable']
        if name and re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)',answer):
            matches.append(row)
    (here/f'{label}.joined.json').write_text(json.dumps(matches,indent=2)+'\n')
