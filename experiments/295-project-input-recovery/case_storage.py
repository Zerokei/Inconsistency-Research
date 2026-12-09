"""Read the slots selected by historical compiler layouts and archive their block-end values."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import subprocess

from archive_lookup import fetch, IMPL
from historical import CASES, HERE, ROOT, binding, canonical, digest, read, unpack
from inputs import OLD, installed_compiler, save

FIELDS = {"novo":("explorer","NOVO","_novoNFT","0.8.7"),
          "alp":("stablecoin-vault","StableCoinVault","vaults","0.8.20"),
          "dodo":("explorer","DVM","_MT_FEE_RATE_MODEL_","0.6.9")}


def layout(key):
    label, host, field, version = FIELDS[key]
    job, = (j for j in read(OLD / "deployments/index.json")["jobs"] if j["id"] == CASES[key] + "." + label)
    unit = (OLD / job["scope"]).read_text().strip()
    project = OLD / job["project"]
    files = {p.relative_to(project).as_posix():{"content":p.read_bytes().decode()} for p in project.rglob("*.sol")}
    build = read(OLD / job["build"])
    settings = {**build["compiler_settings"], "remappings": build["remappings"], "outputSelection":{"*":{"*":["storageLayout"]}}}
    query = """const fs=require('fs'),solc=require(process.argv[1]);const result=JSON.parse(solc.compile(fs.readFileSync(0,'utf8')));
const layout=result.contracts[process.argv[2]][process.argv[3]].storageLayout;
const fields=layout.storage.filter(f=>f.label===process.argv[4]); if(fields.length!==1) throw Error('Field identity ambiguous');
const row=fields[0], t=layout.types[row.type], entry={label:row.label,slot:Number(row.slot),offset:row.offset,encoding:t.encoding};
if(t.encoding==='dynamic_array'){
  if(layout.types[t.base].numberOfBytes!=='20') throw Error('Not an address-sized array element');
  const hash=require('./Scanner/node_modules/js-sha3').keccak256;
  entry.element_slot='0x'+hash(Buffer.from(entry.slot.toString(16).padStart(64,'0'),'hex'));
} else if(t.numberOfBytes!=='20') throw Error('Expected a single address');
console.log(JSON.stringify(entry));"""
    proc = subprocess.check_output(["node","-e",query,installed_compiler(version),unit,host,field], cwd=ROOT,
        input=json.dumps(dict(language="Solidity",sources=files,settings=settings)),text=True)
    return dict(**json.loads(proc), compilation_target=unit+":"+host, compiler=version,
                source_sha256=digest(files[unit]["content"].encode()))


def word(number):
    return f"0x{number:064x}"


def collect(key, dest):
    link = binding(key, HERE / "archive")
    field = layout(key)
    slots = [word(field["slot"])]
    if field.get("element_slot"):
        slots.append(field["element_slot"])
    endpoints = ([link["endpoint"],"https://bsc.drpc.org","https://bsc-dataseed.bnbchain.org"] if key != "dodo" else
                 [link["endpoint"],"https://ethereum-rpc.publicnode.com"])
    def observe(endpoint):
        requests = [("eth_chainId", []), ("eth_getBlockByNumber",[hex(link["block_number"]),False])]
        requests.extend(("eth_getStorageAt",[link["host"],s,hex(link["block_number"])]) for s in slots)
        rows = []
        for method, params in requests:
            response = fetch(endpoint, {"jsonrpc":"2.0","id":1,"method":method,"params":params})
            body = response.pop("body", None)
            if body:
                data = json.loads(body)
                if method=="eth_getBlockByNumber" and data.get("result"):
                    data["result"] = {k:data["result"][k] for k in ("number","hash")}
                response.update({k:data[k] for k in ("result","error") if k in data})
            rows.append({"method":method,"params":params,**response})
        return {"endpoint":endpoint,"reads":rows}
    with ThreadPoolExecutor(max_workers=3) as workers:
        data = {"layout":field, "link":link, "attempts":list(workers.map(observe,endpoints))}
    dest.write_bytes(gzip.compress(canonical(data),mtime=0))


def snapshot(key, receipt):
    data = json.loads(gzip.decompress(receipt.read_bytes()))
    field, link = data["layout"], data["link"]
    if field != layout(key) or link != binding(key,HERE / "archive"):
        raise ValueError("归档的字段布局或 getter 与已验证的构建不符")
    slots = [word(field["slot"])] + ([field["element_slot"]] if "element_slot" in field else [])
    confirmed = set()
    for attempt in data["attempts"]:
        chain, header, *reads = attempt["reads"]
        earlier = [r for r in unpack("bindings", HERE / "archive") if r["endpoint"] == attempt["endpoint"]
                   and r["host"].lower() == link["host"] and r["block"] == link["block_number"]]
        prior = earlier[0] if earlier else {}
        chain_id = chain.get("result") or prior.get("chain_id", {}).get("result")
        header_result = header.get("result") or prior.get("header", {}).get("result") or {}
        if chain_id != hex(link["chain_id"]) or header_result.get("hash") != link["block_hash"]:
            continue
        if [r["params"] for r in reads] != [[link["host"],s,hex(link["block_number"])] for s in slots]:
            raise ValueError("存储回执没有绑定预期地址和高度")
        if all(isinstance(r.get("result"),str) and len(r["result"])==66 for r in reads):
            confirmed.add(tuple(r["result"].lower() for r in reads))
    if len(confirmed)!=1:
        raise ValueError("未取得一致的同区块槽值")
    values, = confirmed
    if (len(values)>1 and int(values[0],16)!=1 or
            (int(values[-1],16) >> (8*field["offset"])) % 2**160 != int(link["related"],16)):
        raise ValueError("物理槽解码与 getter 不一致")
    items = [dict(instance="host",slot=k,word=v) for k,v in zip(slots,values)]
    if key!="dodo":
        items.append(dict(instance="host",slot=IMPL,word=link["host_implementation_slot"]))
    return dict(schema_version=2,at=dict(chain_id=link["chain_id"],block_number=link["block_number"],
                block_hash=link["block_hash"],position="block_end"),
                instances={"host":{"address":link["host"]},"component":{"address":link["related"]}},storage=items)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("action",choices=["collect","snapshot"])
    cli.add_argument("key",choices=CASES)
    cli.add_argument("file",type=Path)
    args=cli.parse_args()
    if args.action=="collect":
        collect(args.key,args.file)
    else:
        save(args.file,snapshot(args.key,HERE/"archive"/(args.key+"-storage.json.gz")))
