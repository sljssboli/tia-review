"""IR 契约（AGENTS.md §4）——冻结。改字段必须：同步 parse/* 与 rules/* → 更新 AGENTS.md → 重跑 verify。

纪律：parse/* 只产出这些对象；rules/* 只消费这些对象；两层之间不传 ElementTree 节点。
"""

from dataclasses import dataclass, field
from typing import Optional

# ---------------- 操作数与引脚 ----------------


@dataclass(frozen=True)
class Operand:
    scope: str  # "global" | "local" | "const" | "address"
    text: str  # '"DB".Member' | '#Local' | '16#FF' | 'DB9999.DBX0.0'
    datatype: Optional[str] = None


@dataclass
class Pin:
    name: str
    section: str  # "Input" | "Output" | "InOut" | "Return"
    connected: bool
    source: Optional[str]
    is_constant: bool = False


@dataclass
class Call:
    callee: str
    callee_type: str  # "FC" | "FB" | "SFB" | "SFC"
    instance_db: Optional[str]
    pins: dict[str, Pin]
    network: int


# ---------------- 网络 / 块 ----------------


@dataclass
class Network:
    index: int
    title: str
    comment: str
    language: str  # "LAD" | "FBD" | "SCL" | "STL"
    statements: list[str]
    calls: list[Call] = field(default_factory=list)
    reads: list[Operand] = field(default_factory=list)
    writes: list[Operand] = field(default_factory=list)
    unsupported_parts: dict[str, int] = field(default_factory=dict)  # 不静默（§1.2）
    facts: dict = field(default_factory=dict)   # 解析期结构事实（如置位语句的上升沿位置）


@dataclass
class Member:
    name: str
    datatype: str
    path: str  # 扁平路径 "a.b[2].c"
    children: list["Member"] = field(default_factory=list)
    start_value: Optional[str] = None
    retain: bool = False
    comment: str = ""


@dataclass
class Block:
    name: str
    number: int
    block_type: str  # OB / FC / FB / DB / F_DB / ProDiag ...
    language: str  # LAD / F_LAD / GRAPH / SCL / STL / DB / F_DB
    is_safety: bool
    group_path: str  # 相对 "Program blocks" 的组路径
    interface: dict[str, list[Member]]  # Input/Output/InOut/Static/Temp/Constant
    networks: list[Network] = field(default_factory=list)
    graph: Optional["Graph"] = None
    source: Optional[str] = None  # SCL/STL 还原文本
    warnings: list[str] = field(default_factory=list)


# ---------------- GRAPH ----------------


@dataclass
class GAction:
    qualifier: str  # 实测只有 "N" 与 ""
    event: Optional[str]
    interlock: bool
    text: str


@dataclass
class GStep:
    number: int
    name: str
    init: bool
    max_time: Optional[str]
    warn_time: Optional[str]
    actions: list[GAction] = field(default_factory=list)
    supervisions: list[str] = field(default_factory=list)
    interlocks: list[str] = field(default_factory=list)
    comment: str = ""


@dataclass
class GTransition:
    number: int
    name: str
    is_missing: bool
    language: str
    condition: Optional[str]


@dataclass
class GBranch:
    number: int
    type: str  # SimBegin | SimEnd | AltBegin | AltEnd
    cardinality: int


@dataclass
class GEdge:
    src_kind: str  # "step" | "transition" | "branch"
    src_no: int
    dst_kind: str
    dst_no: int
    link: str  # "Direct" | "Jump"


@dataclass
class Graph:
    steps: list[GStep] = field(default_factory=list)
    transitions: list[GTransition] = field(default_factory=list)
    branches: list[GBranch] = field(default_factory=list)
    edges: list[GEdge] = field(default_factory=list)
    alarms: dict = field(default_factory=dict)


# ---------------- 项目 ----------------


@dataclass
class Project:
    tia_version: str  # "V17" / "V19"，来自 <Engineering version="...">
    namespaces: dict[str, str]  # {"FlgNet": "v5", ...}
    plcs: list[str] = field(default_factory=list)
    blocks: dict[str, Block] = field(default_factory=dict)
    tags: list[dict] = field(default_factory=list)
    udts: dict[str, list[Member]] = field(default_factory=dict)
    devices: list[dict] = field(default_factory=list)  # 来自 AML
    warnings: list[str] = field(default_factory=list)


# ---------------- 规则与发现（阶段 B 用，契约先定） ----------------


@dataclass
class Finding:
    rule_id: str
    level: str  # error | warn | info
    block: str
    network: Optional[int]
    message: str
    evidence: str = ""
    checkpoints: list[int] = field(default_factory=list)


# 规则可声明的能力依赖（requires）
CAPABILITIES = ("lad", "stl", "scl", "graph", "db", "aml", "tags")
