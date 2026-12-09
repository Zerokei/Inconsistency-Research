"""Classify a source write only. A missing or invalid receipt is recorded separately."""
import math
from ..review import DEC_MODEL, DEC_VERSION, ask
from ..source import digest
from ..routing_review import request_bytes

QUESTION = {"credit":{"type":"choice","instructions":"只判断 target 写入的账务含义。该写入是否为一个可识别账户新增或增加一项资产、可领取的余额或兑现权利（可稍后、满足条件时兑现）？","criteria":{"yes":"是：记增账户未清偿本金、资产余额，或建立以后据以领取的仓位或奖励记录。转移时收方的余额增加也算。","no":"否：消耗或清除已有权益，或仅更新历史、索引、计数、时间及其他辅助状态。"}}}


DELIVERY = {"beneficiary":{"type":"choice","instructions":"根据给出的局部源码，只判断业务语义：交付的对象是否应当归登记字段所代表的角色？","criteria":{"yes":"源码明确把该登记角色与这次交付关联。","no":"允许独立指定受领人，或现有片段不能确定二者对应。"}}}


CONSUMPTION = {"consumption":{"type":"choice",
    "instructions":"根据 write、use 和 delivery，判断 write 是否消耗该账户在本次领取前已有的资产份额或可兑现额度。只判断字段用途。",
    "criteria":{"yes":"该账户已有的权益在领取中被消耗，额度与交付之间可以换算。",
                "no":"仅为调用频率、系统限流、统计或时间记录，或片段不足以确认账户持有该权益。"}}}


DIFFERENCE = {"difference":{"type":"choice",
    "instructions":"只根据所给 Solidity 实现，对 uint256 实参 a（第一项）、b（第二项），假定 a >= b。问每条正常返回路径的返回值是否都恰好等于 a - b。按返回值的实际计算回答，函数名不作为证据。",
    "criteria":{"yes":"所有正常返回路径在上述前提下均返回确切的差值。",
                "no":"存在返回其他值的路径，或者材料不足以确定上述结论。"}}}


class CreditDecider:
    def __init__(self, cache, live, static):
        self.cache, self.live, self.static = cache, live, static
        self.records = {}

    def choose(self, statement):
        return self.binary({"target":statement}, QUESTION)

    def beneficiary(self, context):
        return self.binary(context, DELIVERY)

    def consumption(self, context):
        return self.binary(context, CONSUMPTION)

    def difference(self, context):
        return self.binary(context, DIFFERENCE)

    def binary(self, context, questions):
        body = dict(model=DEC_MODEL,state=context,questions=questions)
        key = digest(request_bytes("decider",body))
        if key not in self.records:
            choice = None
            status = "static_only"
            if not self.static:
                response, log = ask("decider",body,self.cache,self.live)
                status = log.get("source") or log.get("status")
                if response is not None:
                    try:
                        ans = response["answers"][next(iter(questions))]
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
