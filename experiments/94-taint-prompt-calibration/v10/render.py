"""Index already supplied evidence per parameter without changing its content."""


def render(template, task):
    lines = []
    for parameter in task["parameters"]:
        lines.append(f'{parameter["id"]}（文件 {parameter["file"]}）')
        for site in parameter["sites"]:
            observations = []
            for obs in site["observations"]:
                indices = sorted({op["explicit_argument_index"] for op in obs.get("operands", [])
                                  if isinstance(op.get("explicit_argument_index"), int)})
                desc = obs["kind"]
                if indices:
                    desc += " 实参 " + "、".join(map(str, indices))
                observations.append(desc)
            lines.append(f'行 {site["line"]}：' + "；".join(observations))
    return template + "\n" + "\n".join(lines)
