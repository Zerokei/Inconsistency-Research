"""Classify a source write only. A missing or invalid receipt is recorded separately."""
import math
from ..review import DEC_MODEL, DEC_VERSION, ask
from ..source import digest
from ..routing_review import request_bytes

QUESTION = {"credit":{"type":"choice","instructions":"只判断 target 写入的账务含义。该写入是否为一个可识别账户新增或增加一项资产、可领取的余额或兑现权利（可稍后、满足条件时兑现）？","criteria":{"yes":"是：记增账户未清偿本金、资产余额，或建立以后据以领取的仓位或奖励记录。转移时收方的余额增加也算。","no":"否：消耗或清除已有权益，或仅更新历史、索引、计数、时间及其他辅助状态。"}}}


class CreditDecider:
    def __init__(self, cache, live, static):
        self.cache, self.live, self.static = cache, live, static
        self.records = {}

    def choose(self, statement):
        body = dict(model=DEC_MODEL,state={"target":statement},questions=QUESTION)
        key = digest(request_bytes("decider",body))
        if key not in self.records:
            choice = None
            status = "static_only"
            if not self.static:
                response, log = ask("decider",body,self.cache,self.live)
                status = log.get("source") or log.get("status")
                if response is not None:
                    try:
                        ans = response["answers"]["credit"]
                        prob = ans["probabilities"]
                        if (response["model"] != DEC_VERSION or ans["type"] != "choice"
                            or set(prob) != {"yes","no"} or ans["choice"] not in prob
                            or not all(type(v) in (float,int) and 0<=v<=1 for v in prob.values())
                            or not math.isclose(sum(prob.values()),1,abs_tol=.001)
                            or prob[ans["choice"]] != max(prob.values())):
                            raise ValueError("Invalid binary choice")
                        choice = ans["choice"]
                    except (KeyError, TypeError, ValueError):
                        status = "invalid_receipt"
            self.records[key] = dict(status=status,choice=choice,request_sha256=key)
        return self.records[key]
