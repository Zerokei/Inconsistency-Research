"""Read the frozen manifest directly; never regenerate it on replay."""
import sys
from concurrent.futures import ThreadPoolExecutor
from run import HERE, ROOT, collect, digest, json, read, request, send_once
# The historical sender imports its own credential helper under the name run.
sys.modules.pop("run")

def replay(action):
    manifest = read(HERE/"manifest.json")
    for rel,sha in manifest["hashes"].items():
        assert digest((ROOT/rel).read_bytes())==sha, rel
    tasks = read(HERE/"tasks.json")
    jobs = manifest["jobs"]
    base = (HERE/"base.txt").read_text()
    extra = (HERE/"followup.txt").read_text()
    bodies = {}
    for job,m in jobs.items():
        task = tasks[m["case"]]
        p, = task["parameters"]
        coords = [f'{s["line"]}（实参 {s["observations"][0]["operands"][0]["explicit_argument_index"]}）' for s in p["sites"]]
        prompt = base + "\np1 文件 "+p["file"]+" 行 "+"、".join(coords)
        if m["arm"]=="B":
            prompt += "\n"+extra
        settings = {**manifest,"max_output_tokens":manifest["output_limit"]}
        body = json.dumps(request(settings,prompt,task),ensure_ascii=False).encode()
        assert digest(body)==m["sha256"] and digest(body+bytes([m["repeat"]]))[:18]==job
        bodies[job] = body
    if action=="run":
        def dispatch(job):
            path = HERE/"receipts"/(job+".json")
            if not path.exists():
                send_once(path,bodies[job])
            print(job,read(path)["status"],flush=True)
        with ThreadPoolExecutor(max_workers=5) as pool:
            list(pool.map(dispatch,sorted(jobs)))
    elif action=="collect":
        collect(tasks,jobs)
    elif action!="verify":
        raise ValueError(action)
    print(len(jobs),"request hashes verified")

if __name__=="__main__":
    replay(sys.argv[1])
