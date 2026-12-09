"""Score only fresh, receipt-verified trials. Display signed differences in confirmation rate."""
from collections import Counter
from math import comb
from repeat import ARMS, HERE, base, materials, read, rows

def contrast(by_block, pairs):
    counts=Counter()
    for cell in by_block.values():
        for control,treated in pairs:
            if control not in cell or treated not in cell:
                continue
            counts[cell[treated]-cell[control]]+=1
    n=sum(counts.values())
    down,up=counts[-1],counts[1]
    discordant=down+up
    p=min(1,2*sum(comb(discordant,k) for k in range(min(down,up)+1))/2**discordant)
    return dict(paired=n,up=up,down=down,tied=counts[0],rate_difference=(up-down)/n if n else None,
                exact_two_sided=p if n else None)

def score():
    config,packets,_=materials()
    assert config==read(HERE/"manifest.json")
    trials=rows(config,packets)
    assert trials == read(HERE/"results.json") and len(trials)==32
    counts={a:Counter() for a in ARMS}
    by_block={}
    models=Counter()
    for r in trials:
        counts[r["arm"]][r.get("verdict",r["status"])]+=1
        if r["status"]=="completed":
            by_block.setdefault(r["block"],{})[r["arm"]]=int(r["verdict"]=="confirmed")
            models[r["model"]]+=1
    effects={"question":[("state","question"),("facts","both")],"facts":[("state","facts"),("question","both")]}
    simple={a+"->"+b:contrast(by_block,[(a,b)]) for pairs in effects.values() for a,b in pairs}
    factors={k:contrast(by_block,v) for k,v in effects.items()}
    valid=all(f["paired"]==16 for f in factors.values())
    if valid:
        first,last=sorted(factors,key=lambda key:factors[key]["exact_two_sided"])
        factors[first]["holm_p"]=min(1,2*factors[first]["exact_two_sided"])
        factors[last]["holm_p"]=max(factors[first]["holm_p"],factors[last]["exact_two_sided"])
    return dict(arms=counts,provider_models=models,contrasts=simple,factors=factors,
                historical_endpoint_comparison=contrast(by_block,[("both","state")]),
                interaction_question_effect_difference=(simple["facts->both"]["rate_difference"]-
                    simple["state->question"]["rate_difference"]) if valid else None)

if __name__=="__main__":
    import argparse,json
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--freeze",action="store_true")
    args=cli.parse_args()
    scores=score()
    file=HERE/"scores.json"
    if args.freeze and not file.exists():
        base.transport.write_once(file,scores)
    if file.exists():
        assert read(file)==scores
    print(json.dumps(scores,ensure_ascii=False,indent=2))
