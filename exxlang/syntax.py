"""Abstract syntax tree for EXX source."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Expr:
    kind: str
    value: str | int | None
    args: tuple[Expr, ...]
    line: int


@dataclass(frozen=True)
class AsmBlock:
    text: str
    line: int
    start: int
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()
    clobbers: tuple[str, ...] = ()


@dataclass(frozen=True)
class RegisterBinding:
    name: str
    register: str
    type_name: str | None = None


@dataclass(frozen=True)
class StackAllocation:
    size: Expr
    binding: RegisterBinding


@dataclass(frozen=True)
class Stmt:
    kind: str
    line: int
    value: Expr | AsmBlock | StackAllocation | str | tuple[RegisterBinding, ...] | None = None
    target: Expr | None = None
    body: tuple[Stmt, ...] = ()
    otherwise: tuple[Stmt, ...] | None = ()
    op: str | None = None
    start: int = 0
    end: int = 0
    try_results: tuple[str, ...] = ()
    for_init: Stmt | None = None
    for_step: Stmt | None = None


@dataclass(frozen=True)
class Param:
    name: str
    register: str | None
    type_name: str | None
    line: int
    stack_offset: int | None = None
    default: Expr | None = None


@dataclass(frozen=True)
class MacroCall:
    name: str
    operands: tuple[str, ...]


@dataclass(frozen=True)
class Proc:
    name: str
    params: tuple[Param, ...]
    outputs: tuple[str, ...]
    clobbers: tuple[str, ...]
    body: tuple[Stmt, ...] | None
    line: int
    end_line: int
    start: int = 0
    end: int = 0
    frame: str | None = None
    optional_outputs: frozenset[str] = frozenset()
    via: MacroCall | None = None


@dataclass(frozen=True)
class BitRange:
    high: int
    low: int


@dataclass(frozen=True)
class Field:
    name: str
    type_name: str | BitRange
    line: int


@dataclass(frozen=True)
class Layout:
    name: str
    size: int
    line: int


@dataclass(frozen=True)
class Struct:
    name: str
    members: tuple[Field, ...]
    line: int


@dataclass(frozen=True)
class Constant:
    name: str
    value: Expr
    line: int
    start: int


@dataclass(frozen=True)
class Origin:
    value: Expr
    line: int
    start: int


@dataclass(frozen=True)
class DataSymbol:
    name: str
    line: int
    type_name: str | None
    initializer: Expr | None
    start: int


@dataclass(frozen=True)
class AbiUse:
    path: str
    line: int


@dataclass(frozen=True)
class Guard:
    name: str
    params: tuple[str, ...]
    save: tuple[Stmt, ...]
    restore: tuple[Stmt, ...]
    line: int
    buffer: StackAllocation | None = None


@dataclass(frozen=True)
class Program:
    procs: tuple[Proc, ...]
    data: tuple[DataSymbol, ...] = ()
    fields: tuple[Field, ...] = ()
    assembly: tuple[AsmBlock, ...] = ()
    layouts: tuple[Layout, ...] = ()
    structs: tuple[Struct, ...] = ()
    constants: tuple[Constant, ...] = ()
    origins: tuple[Origin, ...] = ()
    uses: tuple[AbiUse, ...] = ()
    procedure_types: tuple[Proc, ...] = ()
    guards: tuple[Guard, ...] = ()
