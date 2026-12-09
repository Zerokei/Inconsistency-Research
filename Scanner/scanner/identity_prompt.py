"""Instantiate questions for existing, unlabelled static observations."""
QUESTIONS = {
    "external-argument": "哪一实参的具体值来自此前返回值？连续代入中间量，追到这个消费者；该值描述谁的什么权益，还是仅在处理该对象本身？",
    "direct-argument": "所选地址是该操作的哪一实参？谁持有资源，谁获得何种权限或资产，范围来自哪个账户或数量？有约束时检查它认证的对象。",
    "value": "该地址提供的实际读数或属性是什么？描述所选对象本身，还是充当涉及另一主体的证明？把地址作为输入转交给别处本身不是对其说法的采信。",
    "condition": "分支究竟由谁验证哪个主体或事实？沿成功分支检查该条件足以使谁获何种权益，以及是否还独立验证履约。",
    "success-write": "成功返回后实际写入何值，哪项决定使用它？区分普通缓存与有独立效果的资格。",
    "storage-value": "写入的对象与权益属于谁，是本次自选操作的记录，还是有代码依据的独立权利？",
}


def role_questions(template, task):
    lines = [template]
    for p in task["parameters"]:
        lines.append(f'{p["id"]} 文件 {p["file"]}')
        by_kind = {}
        for site in p["sites"]:
            for obs in site["observations"]:
                line = str(site["line"])
                slots = sorted({op["explicit_argument_index"] for op in obs.get("operands", [])
                                if isinstance(op.get("explicit_argument_index"), int)})
                if slots:
                    line += "（实参 " + "、".join(map(str, slots)) + "）"
                by_kind.setdefault(obs["kind"], []).append(line)
        for kind, refs in by_kind.items():
            lines.append("行 " + "、".join(refs) + " " + QUESTIONS.get(kind, "该观察在源码中约束了谁的哪项操作？"))
        if not by_kind:
            lines.append("此参数只有先后关系。核对源码是否存在真正的授权依赖，不从顺序推断因果。")
    return "\n".join(lines)


def render_roles(template, task):
    output = role_questions(template, task)
    for parameter in task["parameters"]:
        observations = {obs["kind"] for site in parameter["sites"] for obs in site["observations"]}
        if observations & {"value", "storage-value"} and observations <= {"value", "condition", "storage-value", "success-write"}:
            output += (
                f'\n只对 {parameter["id"]} 的这些局部事实做反向核账：这个对象陈述的究竟关于谁？'
                '把来源地址、数据对应的对象或账户、被更改记录的键、实际有权支配的主体逐一对齐。'
                '协议正常允许对象表明自己的意愿、描述自己的资产、登记自己的业务或在同一对象内结算。'
                '组件由已获权的主体选定时，请说明哪项具体权利仍归属别人。'
                '不能只凭一条记录存在或还涉及其他地址就推定有独立特权。'
                '若确实把自报数据用于另一主体的既有头寸、授权范围或受限资格，说明这项跨对象的源码关系。'
                '若该结论依赖已配置状态或未显示的后续使用，具体说明能够区分授权与开放业务的条件。')
    return output


SCOPE_QUESTION = '\n审核条件时先确定它比较的对象以及该条件限定的决定。由独立配置决定的“选中指定身份才适用此规则”，只证明规则对这个身份生效。如果两个不同的请求能到达同一后续对象、产生类似结果，这个重合本身不能证明它们本应满足相同条件；要把规则扩展到后续对象，请给出独立于二者结果相同的依据。材料同时容许两种范围时，把范围的歧义写在该条理由中。反方向也要核对：协议决定某个主体自身可享的待遇时，主体获得这项待遇同样涉及协议授予的资格。状态以它自己的地址为键，并不能证明它本来有权为自己授予该资格。请把哪个字段生效、具体如何生效与是否来自独立身份依据对应起来。\n'


def render(template, task):
    kinds = {observation["kind"]
             for parameter in task["parameters"]
             for site in parameter["sites"]
             for observation in site["observations"]}
    if kinds and "direct-argument" not in kinds:
        template += SCOPE_QUESTION
    return render_roles(template, task)
