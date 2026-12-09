"""Render the paired verdicts and complete final reasons for every changed entry."""
import sys
from experiment import BASE, HERE, read
from comparison import evaluate

WORDS={"confirmed":"报警","refuted":"排除","unresolved":"待核","incomplete":"不完整"}
def render():
    current=read(HERE/"scores.json")
    old=read(BASE/"full-scores.json")
    data=evaluate()
    sources=[(k,r) for k,r in data["entries"].items() if r["note"]]
    lines=["# 变化入口及授权理由", "",
           "顺序为 v28 → 实验 96 通用版。同一入口含多个地址时，逐地址列出最终答复。未标注项的报警仅按冻结 GT 计数。", "",
           "| 入口 | 分组 | v28 → 通用 | 两份答复判断分歧 |","|---|---|---|---|"]
    anchors=[]
    for k,r in sources:
        group="GT "+str(r["gt"]) if r["gt"] else ("合法对照" if r["control"] else "未标注")
        name=r["project"]+" · "+r["entry"]
        transition=WORDS[r["v28"]]+" → "+WORDS[r["generic"]]
        lines.append(f'| [{name}](#e-{k}) | {group} | {transition} | {r["note"]} |')
        anchors.extend(["",f'<a id="e-{k}"></a>',"",f"## {name}","",f'入口 ID `{k}`。{r["note"]}',""])
        for label,row in [("v28",old[k]),("通用版",current[k])]:
            anchors.extend([f"**{label}**",""])
            for p in row["parameters"].values():
                anchors.append(f'- `{p["address"]}`（{WORDS[p["verdict"]]}）。{p["reason"]}')
            if row["incomplete_ids"]:
                anchors.append("缺少有效答复的参数 "+", ".join(row["incomplete_ids"]))
            anchors.append("")
    return "\n".join(lines+anchors).rstrip()+"\n"

if __name__=="__main__":
    path=HERE/"changes.md"
    content=render()
    if sys.argv[1]=="write":
        if path.exists():
            assert path.read_text()==content
        else:
            path.write_text(content)
    else:
        assert path.read_text()==content
