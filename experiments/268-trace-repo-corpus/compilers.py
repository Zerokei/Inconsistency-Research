"""Fetch only requested Solidity release binaries and verify the release digest."""
import fcntl
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import quote
import requests

STORE=Path('/private/tmp/trace179-venv/.solc-select/artifacts')
EXTRA=Path('/private/tmp/trace268-compilers')

def compiler_for(version, install=False):
    if not re.fullmatch(r'\d+\.\d+\.\d+',version):
        raise ValueError('invalid Solidity version')
    local=STORE/('solc-'+version)/('solc-'+version)
    if local.is_file():return local
    target=EXTRA/('solc-'+version)
    if not install:return target
    EXTRA.mkdir(exist_ok=True)
    with target.with_suffix(target.suffix+'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if target.is_file():return target
        builds=json.loads(Path('/private/tmp/trace179-solc-list.json').read_text())['builds']
        build=next((b for b in builds if b['version']==version and not b.get('prerelease')),None)
        if not build:return target
        url='https://raw.githubusercontent.com/ethereum/solc-bin/gh-pages/macosx-amd64/'+quote(build['path'],safe='')
        response=requests.get(url,timeout=(15,70),allow_redirects=False)
        response.raise_for_status()
        raw=response.content
        if hashlib.sha256(raw).hexdigest()!=build['sha256'].removeprefix('0x'):
            raise ValueError('Solidity binary failed checksum')
        tmp=target.with_suffix(target.suffix+'.partial')
        tmp.write_bytes(raw)
        tmp.chmod(0o755)
        tmp.replace(target)
        return target
