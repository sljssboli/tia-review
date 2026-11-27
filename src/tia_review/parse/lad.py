"""LAD/FBD（FlgNet）解析：元件图 → 布尔表达式 + 语句 + 引脚接线。

关键设计（AGENTS.md §5.2）：
  * **一次建反向索引** `_rev: (uid,pin) -> [src]`，查询 O(1)；禁止每次全表扫描（坑 15）
  * 未知元件**不静默**：计入 `unsupported_parts` 并在语句里留 `// unsupported: NAME`
  * 只产出 ir 对象，不做业务判断

表达式节点：
    ("T", text) | ("NOT", node) | ("AND", [node…]) | ("OR", [node…])
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .. import xmlio
from ..ir import Call, Network, Operand, Pin

# 会「写」到操作数的元件（sink）
SINKS = {"Coil", "SCoil", "RCoil", "Sr", "Rs", "Move", "TON", "TOF", "CALL", "PBox",
         "SvCoil", "IlCoil", "TrCoil", "IlCoil2"}
# 有输出引脚但不是 sink（纯逻辑元件）
LOGIC = {"Contact", "Not", "O", "A", "And", "Or", "Xor", "PContact", "NContact",
         "Eq", "Ne", "Gt", "Ge", "Lt", "Le", "InRange"}
CMP = {"Eq": "=", "Ne": "<>", "Gt": ">", "Ge": ">=", "Lt": "<", "Le": "<="}
# 带数据类型后缀的比较元件（EQ_I / LT_D / GE_R …）
for _base, _op in list(CMP.items()):
    for _suf in ("_I", "_D", "_R", "_B", "_W", "_DW", "_S"):
        CMP.setdefault(_base.upper() + _suf, _op)
# 非逻辑伪元件：不是「未支持」，直接忽略
IGNORE = {"COMMENT", "EMPTY_LINE", "Comment", "Blank", "Label", "NewLine", "Token"}
MAX_DEPTH = 64


def access_text(a) -> tuple[str, str, bool]:
    """<Access> → (scope, text, is_const)。"""
    scope = xmlio.attr(a, "Scope", "") or ""
    const = next(iter(xmlio.children(a, "Constant")), None)
    if const is not None:
        val = ""
        for v in xmlio.children(const, "ConstantValue"):
            val = xmlio.text(v)
            break
        name = xmlio.attr(const, "Name", "") or ""
        if scope in ("TypedConstant", "LiteralConstant"):
            return scope, (val or name or "0"), True
        return scope or "Constant", (val or name), True
    comps = []
    for sym in xmlio.children(a, "Symbol"):
        for comp in xmlio.children(sym, "Component"):
            nm = xmlio.attr(comp, "Name", "") or ""
            idx = []
            if xmlio.attr(comp, "AccessModifier", "") == "Array":
                for cv in xmlio.iter_local(comp, "ConstantValue"):
                    idx.append(xmlio.text(cv))
            comps.append(nm + (f"[{','.join(idx)}]" if idx else ""))
    txt = ".".join(comps)
    if scope == "LocalVariable":
        txt = "#" + txt
    elif scope == "GlobalVariable":
        txt = '"' + txt + '"'
    return scope, txt, False


def render(node, prec: int = 0) -> str:
    if node is None:
        # ★ 绝不能返回 TRUE：那会把“没解析出来”伪装成“恒为真”（曾据此误报安全电常通）
        return "?"
    k = node[0]
    if k == "T":
        return node[1]
    if k == "EDGE":
        return "edge(" + render(node[1], 0) + ")"
    if k == "NOT":
        inner = node[1]
        if inner and inner[0] == "NOT":
            return render(inner[1], prec)
        if inner and inner[0] in ("AND", "OR"):
            return "NOT (" + render(inner, 0) + ")"
        return "NOT " + render(inner, 2)
    if k == "AND":
        s = " AND ".join(render(c, 1) for c in node[1]) or "TRUE"
        return "(" + s + ")" if prec > 1 else s
    if k == "OR":
        s = " OR ".join(render(c, 0) for c in node[1]) or "FALSE"
        return "(" + s + ")" if prec > 0 else s
    return str(node)


def leaves(node, acc: set) -> None:
    if node is None:
        return
    if node[0] == "T":
        acc.add(node[1])
    elif node[0] == "OC":
        return
    elif node[0] in ("NOT", "EDGE"):
        leaves(node[1], acc)
    else:
        for c in node[1]:
            leaves(c, acc)


class Net:
    """一个 FlgNet 的线网模型；构造时建好反向索引。"""

    def __init__(self, flg) -> None:
        self.parts: dict[str, dict] = {}
        self.acc: dict[str, tuple] = {}
        self.calls: dict[str, dict] = {}
        self.drv: dict[tuple, list] = {}
        self.rev: dict[tuple, list] = {}
        self.unknown: dict[str, int] = {}
        self.pin_consts: dict[str, list] = {}

        for p in xmlio.children(flg, "Parts"):
            for el in xmlio.children(p):
                t = xmlio.loc(el.tag)
                uid = xmlio.attr(el, "UId", "") or ""
                if t == "Part":
                    neg = {xmlio.attr(c, "Name", "") for c in xmlio.children(el, "Negated")}
                    tv = {xmlio.attr(c, "Name", ""): xmlio.text(c)
                          for c in xmlio.children(el, "TemplateValue")}
                    inst = ""
                    for c in xmlio.children(el, "Instance"):
                        nm = ".".join(xmlio.attr(s, "Name", "") for s in xmlio.children(c, "Component"))
                        if xmlio.attr(c, "Scope") == "LocalVariable":
                            nm = "#" + nm
                        tv["Instance"] = nm
                        inst = nm
                    self.parts[uid] = dict(name=xmlio.attr(el, "Name", ""), neg=neg, tv=tv,
                                           inst=inst)
                elif t == "Access":
                    self.acc[uid] = access_text(el)
                elif t == "Call":
                    ci = next(iter(xmlio.children(el, "CallInfo")), None)
                    inst, params, cname, btype = "", {}, "", ""
                    if ci is not None:
                        cname = xmlio.attr(ci, "Name", "") or ""
                        btype = xmlio.attr(ci, "BlockType", "") or ""
                        for c in xmlio.children(ci):
                            ct = xmlio.loc(c.tag)
                            if ct == "Instance":
                                inst = ".".join(xmlio.attr(s, "Name", "")
                                                for s in xmlio.children(c, "Component"))
                                if xmlio.attr(c, "Scope") == "LocalVariable":
                                    inst = "#" + inst
                            elif ct == "Parameter":
                                params[xmlio.attr(c, "Name", "")] = xmlio.attr(c, "Section", "")
                    self.calls[uid] = dict(name=cname, bt=btype, inst=inst, params=params)
                    self.parts[uid] = dict(name="CALL", neg=set(), tv={}, inst=inst)

            for w in ():
                pass

        # ---- Wires 是 <Parts> 的兄弟节点（坑：不能在 Parts 里找）----
        wires_el = next(iter(xmlio.children(flg, "Wires")), None)
        for w in xmlio.children(wires_el, "Wire"):
            # ★ 一个 Wire = **同一电位的星形连接**：首点为源，其余全部是汇
            #   POWER -> 29.in / 31.in / 35.in 是四路并联，不是串联。
            #   旧实现按“相邻点串链”，会把这些并联支路渲染成假的 AND 累积
            #   （例：false:=alwaysFalse; true:=alwaysFalse AND alwaysTrue）。
            #   只取前两点又会丢掉后面的汇（坑 28 的原始故障），故取“首点→其余”。
            cps = []
            for c in xmlio.children(w):
                t = xmlio.loc(c.tag)
                if t == "Powerrail":
                    cps.append(("POWER",))
                elif t == "NameCon":
                    cps.append(("PIN", xmlio.attr(c, "UId", ""), xmlio.attr(c, "Name", "")))
                elif t == "IdentCon":
                    cps.append(("ID", xmlio.attr(c, "UId", "")))
                elif t == "OpenCon":
                    continue
            if cps:
                src, sinks = cps[0], cps[1:]
                for b in sinks:
                    self.drv.setdefault(b, []).append(src)
                    self.rev.setdefault(src, []).append(b)

        # 按「引脚」再索引一次，供 pin_facts() 以 O(1) 取某元件全部引脚（坑 15）
        self.pin_src: dict[str, dict[str, list]] = {}
        self.pin_dst: dict[str, dict[str, list]] = {}
        for key, srcs in self.drv.items():
            if len(key) == 3 and key[0] == "PIN":
                self.pin_src.setdefault(key[1], {})[key[2]] = srcs
        for key, dsts in self.rev.items():
            if len(key) == 3 and key[0] == "PIN":
                self.pin_dst.setdefault(key[1], {})[key[2]] = dsts

        # 记录接了常量的命名管脚（供 RobotTechnology / Tool_NO 这类位定义规则使用）
        for key, srcs in self.drv.items():
            if key[0] != "PIN" or not srcs:
                continue
            s0 = srcs[0]
            if s0 and s0[0] == "ID":
                acc = self.acc.get(s0[1])
                if acc and acc[2]:
                    self.pin_consts[key[2]] = self.pin_consts.get(key[2]) or []
                    self.pin_consts[key[2]].append(acc[1])

        for nm in sorted({p["name"] for p in self.parts.values()}):
            if nm not in SINKS and nm not in LOGIC and nm not in CMP and nm not in IGNORE:
                self.unknown[nm] = self.unknown.get(nm, 0) + sum(
                    1 for p in self.parts.values() if p["name"] == nm)

    # ---------- 查询 ----------
    def sources(self, uid: str, pin: str) -> list:
        return self.drv.get(("PIN", uid, pin), [])

    def operand(self, uid: str, pin: str = "operand") -> Optional[str]:
        srcs = self.sources(uid, pin)
        if srcs:
            s = srcs[0]
            if s[0] == "ID":
                return self.acc.get(s[1], ("", None, False))[1]
            if s[0] == "PIN":
                return self.pin_value(s[1], s[2])
        # 反向：某些导出版本把变量作为源、引脚作为目标
        for dst in self.rev.get(("PIN", uid, pin), []):
            if dst[0] == "ID":
                return self.acc.get(dst[1], ("", None, False))[1]
        return None

    def write_target(self, uid: str, pin: str = "operand") -> Optional[str]:
        for s in self.sources(uid, pin):
            if s[0] == "ID":
                return self.acc.get(s[1], ("", None, False))[1]
        for dst in self.rev.get(("PIN", uid, pin), []):
            if dst[0] == "ID":
                return self.acc.get(dst[1], ("", None, False))[1]
        return None

    def pin_text(self, uid: str, pin: str) -> Optional[str]:
        srcs = self.sources(uid, pin)
        if not srcs:
            return None
        s = srcs[0]
        if s[0] == "POWER":
            return "TRUE"
        if s[0] == "ID":
            scope, txt, is_const = self.acc.get(s[1], ("", None, False))
            if is_const:
                return {"0": "FALSE", "1": "TRUE"}.get((txt or "").lower(), txt)
            return txt
        return self.pin_value(s[1], s[2])

    def pin_value(self, uid: str, pin: str) -> str:
        p = self.parts.get(uid)
        if p is None:
            return "?"
        nm = p["name"]
        if nm == "CALL":
            inst = self.calls.get(uid, {}).get("inst") or "?"
            return f"{inst}.{pin}"
        if nm in ("TON", "TOF"):
            return f"{p['tv'].get('Instance', '#T')}.{pin}"
        if nm == "Move":
            return self.pin_text(uid, pin) or "?"
        return render(self.expr(uid, pin))

    def pin_facts(self, uid: str) -> dict[str, dict]:
        """某元件（含未识别的系统块）的引脚图：pin -> {source,is_const,direction}。

        规则只读 `Network.facts["part_pins"]`，不碰 XML（AGENTS.md §1.5）。
        """
        out: dict[str, dict] = {}
        for pin, srcs in self.pin_src.get(uid, {}).items():
            s0 = srcs[0] if srcs else None
            is_const = bool(s0 and s0[0] == "ID" and self.acc.get(s0[1], ("", None, False))[2])
            out[pin] = {"source": self.pin_text(uid, pin), "is_const": is_const,
                        "direction": "in"}
        for pin, dsts in self.pin_dst.get(uid, {}).items():
            if pin in out:
                continue
            for d in dsts:
                if d[0] == "ID":
                    out[pin] = {"source": self.acc.get(d[1], ("", None, False))[1],
                                "is_const": False, "direction": "out"}
                    break
        return out

    # ---------- 表达式 ----------
    def expr(self, uid: str, pin: str, depth: int = 0):
        if depth > MAX_DEPTH:
            return None
        srcs = self.sources(uid, pin)
        if not srcs:
            # 输出引脚没有“上游”：它的值由元件自身决定。
            # 漏掉这一支会让经触点送入的 Call 实参变成 `?`
            # （例：OPModeReset(inpReset := ?)）。
            if pin == "out" or pin.startswith("out"):
                return self.part_out(uid, pin, depth + 1)
            return None
        if len(srcs) > 1:
            vals = [v for v in (self.sig(s, depth + 1) for s in srcs) if v is not None]
            if not vals:
                return None
            return ("OR", vals) if len(vals) > 1 else vals[0]
        return self.sig(srcs[0], depth + 1)

    def sig(self, node, depth: int = 0):
        if node is None or depth > MAX_DEPTH:
            return None   # OpenCon 可能成环，必须有深度闸
        if node[0] == "POWER":
            return ("T", "TRUE")
        if node[0] == "OC":
            srcs = self.drv.get(node, []) or []
            if not srcs:
                return None
            vals = [v for v in (self.sig(x, depth + 1) for x in srcs) if v is not None]
            if not vals:
                return None
            return ("OR", vals) if len(vals) > 1 else vals[0]
        if node[0] == "ID":
            scope, txt, is_const = self.acc.get(node[1], ("", None, False))
            if txt is None:
                return ("T", "?" + str(node[1]))
            if is_const:
                return ("T", {"0": "FALSE", "1": "TRUE"}.get((txt or "").lower(), txt))
            return ("T", txt)
        return self.part_out(node[1], node[2], depth + 1)

    def part_out(self, uid: str, pin: str, depth: int = 0):
        p = self.parts.get(uid)
        if p is None:
            return None
        nm = p["name"]
        if nm == "Contact":
            base = self.expr(uid, "in", depth + 1) or ("T", "TRUE")
            opnd = self.operand(uid)
            if not opnd:
                return base
            term = ("NOT", ("T", opnd)) if "operand" in p["neg"] else ("T", opnd)
            if base == ("T", "TRUE"):
                return term
            return ("AND", [base, term])
        if nm == "Not":
            inner = self.expr(uid, "in", depth + 1) or ("T", "TRUE")
            return ("NOT", inner)
        if nm in ("O", "Or"):
            ins, i = [], 1
            while True:
                v = self.expr(uid, f"in{i}", depth)
                if v is None:
                    break
                ins.append(v)
                i += 1
            if not ins:
                return None
            return ("OR", ins) if len(ins) > 1 else ins[0]
        if nm in CMP:
            a = self.pin_text(uid, "in1")
            b = self.pin_text(uid, "in2")
            if a is None or b is None:
                return None
            node = ("T", f"{a} {CMP[nm]} {b}")
            pre = self.expr(uid, "pre", depth)
            if pre and pre != ("T", "TRUE"):
                return ("AND", [pre, node])
            return node
        if nm == "PBox":
            return ("EDGE", self.expr(uid, "in", depth + 1) or ("T", "TRUE"))
        if nm in ("SvCoil", "IlCoil"):
            return self.expr(uid, "in", depth + 1) or ("T", "TRUE")
        if nm in ("TON", "TOF"):
            return ("T", f"{p['tv'].get('Instance', '#T')}.Q")
        if nm in ("Sr", "Rs"):
            return ("T", self.operand(uid) or "?")
        if nm == "CALL":
            return ("T", f"{self.calls.get(uid, {}).get('inst') or '?'}.{pin}")
        if nm == "Move":
            return ("T", self.pin_text(uid, pin) or "?")
        # 未知元件：保留可解析的直通输入，其余交给 unsupported 统计
        return self.expr(uid, "in", depth + 1)


def parse_network(flg_elem) -> Network:
    """FlgNet → Network（语句 + 调用 + 读写 + 未支持元件计数）。"""
    net = Net(flg_elem)
    out = Network(index=0, title="", comment="", language="LAD", statements=[])
    out.unsupported_parts = dict(net.unknown)
    read_acc: set[str] = set()
    write_acc: set[str] = set()

    for uid in sorted(net.parts, key=lambda x: (len(x), x)):
        p = net.parts[uid]
        nm = p["name"]
        if nm in ("Coil", "SCoil", "RCoil", "SvCoil", "IlCoil", "PBox", "TrCoil"):
            target = net.write_target(uid)
            if not target:
                # GRAPH 的转换/监控/互锁线圈不写变量：把条件单独成行，供 graph._cond 提取。
                # SvCoil/IlCoil 实测只接电源轨 → 条件渲染为 TRUE，正是 G03 要判的“恒 TRUE”。
                if nm in ("TrCoil", "SvCoil", "IlCoil"):
                    e0 = net.expr(uid, "in")
                    leaves(e0, read_acc)
                    tag = {"TrCoil": "TRANSITION_COND", "SvCoil": "SUPERVISION_COND",
                           "IlCoil": "INTERLOCK_COND"}[nm]
                    out.statements.append(f"{tag} := {render(e0)};")
                continue
            e = net.expr(uid, "in")
            leaves(e, read_acc)
            write_acc.add(target)
            if e is None:
                out.unsupported_parts["(unresolved_condition)"] = out.unsupported_parts.get("(unresolved_condition)", 0) + 1
            body = render(e)
            if nm in ("Coil", "SCoil", "RCoil"):
                terms = e[1] if (e and e[0] == "AND") else [e]
                edge_idx = [k for k, x in enumerate(terms) if x is not None and (x[0] == "EDGE" or "EDGE" in str(x))]
                out.facts["set:" + str(target)] = {"edge_count": len(edge_idx), "terms": len(terms), "terms_after_edge": (len(terms) - 1 - edge_idx[-1]) if edge_idx else 0, "kind": nm}
            if nm in ("SCoil", "SvCoil"):
                out.statements.append(f"IF {body} THEN {target} := TRUE; END_IF;")
            elif nm == "RCoil":
                out.statements.append(f"IF {body} THEN {target} := FALSE; END_IF;")
            else:
                out.statements.append(f"{target} := {body};")
        elif nm == "Move":
            card = int(p["tv"].get("Card", "1") or 1)
            en = net.expr(uid, "en")
            for k in range(1, card + 1):
                tgt = net.operand(uid, f"out{k}")
                src = net.pin_text(uid, "in" if card == 1 else f"in{k}")
                if not tgt or src is None:
                    continue
                write_acc.add(tgt)
                if en and en != ("T", "TRUE"):
                    leaves(en, read_acc)
                    out.statements.append(f"IF {render(en)} THEN {tgt} := {src}; END_IF;")
                else:
                    out.statements.append(f"{tgt} := {src};")
        elif nm in ("TON", "TOF"):
            inst = p["tv"].get("Instance") or "#T"
            IN = net.expr(uid, "IN")
            PT = net.pin_text(uid, "PT") or "T#0s"
            leaves(IN, read_acc)
            out.statements.append(f"{inst}(IN := {render(IN)}, PT := {PT});")
        elif nm in ("Sr", "Rs"):
            target = net.write_target(uid)
            if not target:
                continue
            # 实测 V19：Rs 的置位脚是 s1、复位脚是 r；旧代码按 s/r1 取，恒为 None
            s = net.expr(uid, "s")
            if s is None:
                s = net.expr(uid, "s1")
            r = net.expr(uid, "r1")
            if r is None:
                r = net.expr(uid, "r")
            leaves(s, read_acc)
            leaves(r, read_acc)
            write_acc.add(target)
            out.statements.append(f"IF {render(s)} AND NOT ({render(r)}) THEN {target} := TRUE; END_IF;")
            out.statements.append(f"IF {render(r)} THEN {target} := FALSE; END_IF;")
        elif nm == "CALL":
            c = net.calls[uid]
            args, pins = [], {}
            for pname, section in c["params"].items():
                # 输出参数在 XML 里的连线方向是 PIN -> IdentCon（与输入相反），
                # 只查 sources 会漏掉，表现为 "#FB(out => ?)" 且目标变量“从未被写”。
                v = net.write_target(uid, pname) if section == "Output" else net.pin_text(uid, pname)
                pins[pname] = Pin(name=pname, section=section or "Input",
                                  connected=v is not None, source=v, is_constant=False)
                if v is not None:
                    args.append(f"{pname} {'=>' if section == 'Output' else ':='} {v}")
                    if section == "Output":
                        write_acc.add(v)
                    else:
                        read_acc.add(v)
            line = f"{c['inst']}({', '.join(args)});" if c["inst"] else f"{c['name']}({', '.join(args)});"
            out.statements.append(line)
            out.calls.append(Call(callee=c["name"], callee_type=c["bt"] or "FC",
                                  instance_db=c["inst"] or None, pins=pins, network=0))
        elif nm not in LOGIC and nm not in CMP and nm not in ("Contact",):
            out.statements.append(f"// unsupported: {nm} (uid={uid})")

    if net.pin_consts:
        out.facts["pinc"] = {k: list(v) for k, v in net.pin_consts.items()}
    if net.unknown:
        part_pins = {}
        for uid, p in net.parts.items():
            nm = p["name"]
            if nm not in net.unknown:
                continue
            part_pins[f"{nm}#{uid}"] = {
                "name": nm,
                "instance": p.get("inst", ""),
                "pins": net.pin_facts(uid),
            }
        if part_pins:
            out.facts["part_pins"] = part_pins
    out.reads = [Operand(scope="text", text=t) for t in sorted(read_acc) if t not in write_acc]
    out.writes = [Operand(scope="text", text=t) for t in sorted(write_acc)]
    return out

