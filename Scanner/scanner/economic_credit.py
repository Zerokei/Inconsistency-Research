from .economy import bindings as credit
from pathlib import Path
QUESTION=(Path(__file__).parent/"config/credit-question.txt").read_text()
LIMITS = "局部表达式按各自函数的调用帧解释。外部同签名实现仅是可能绑定；赋值和调用意图均须核对实际净效果。"
def task(entry,docs,refs,compatible,lines):
    budget,chosen,omitted = 32000,{},[]
    for ref in dict.fromkeys(refs):
        frag = docs[ref]
        if len(frag["code"]) <= budget:
            chosen[ref] = frag
            budget -= len(frag["code"])
        else:
            omitted.append(ref)
    effects = credit.candidates(entry)
    root_doc = docs[refs[0]]
    obs = dict(entry=[root_doc["unit"],entry["line"],entry["signature"]],host=entry["host"],
               candidates=effects,typed_effects=entry["effects"],calls=entry["links"],
               compatible_implementations=compatible,omitted=omitted,analysis_limits=LIMITS)
    return dict(question=QUESTION.strip(),obligations=[credit.obligation(e) for e in effects],
                observations=obs,documents=credit.documents(dict(documents=chosen),lines))


