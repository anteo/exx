"""Register contracts, structured control flow and platform lowering for EXX."""

from collections import deque
from dataclasses import dataclass, field, replace
import operator

from .abi import AbiImports
from .diagnostics import ExxError, declaration_conflict
from .flow import Flow, GuardBoundary
from .parser import parse
from .ir import BitField, Directive, Instruction, Operand, RegisterAlias, StaticData, TargetError
from .layouts import LayoutTable, SCALAR_WIDTHS as _SCALAR_WIDTHS
from .registry import platforms
from .syntax import BitRange, Expr, Guard, Stmt


_BINARY = {"+": operator.add, "-": operator.sub, "*": operator.mul, "^": operator.xor,
           "&": operator.and_, "|": operator.or_, "<<": operator.lshift, ">>": operator.rshift}
_COMPARISONS = frozenset(("==", "!=", "<", ">", "<=", ">="))
_LOGICAL = frozenset(("&&", "||"))


@dataclass
class Procedure:
    name: str
    instructions: tuple[Instruction, ...]
    externals: set[str]
    platform: str
    start: int = 0
    end: int = 0


class CompiledModule(list[Procedure]):
    """Lowered procedures and other module items in source order."""

    def __init__(self, procedures, comments, assembly, data, structs, directives, abi_dependencies, trampolines):
        super().__init__(procedures)
        self.comments = comments
        self.assembly = assembly
        self.data = data
        self.structs = structs
        self.directives = directives
        self.abi_dependencies = abi_dependencies
        self.trampolines = trampolines


@dataclass
class Step:
    instruction: Instruction
    line: int
    kills: frozenset = frozenset()
    # A generated push and all matching pops share the push step's index.
    keep_slot: int | None = None
    keep_live: frozenset = frozenset()
    stack_delta: int = 0
    alias_read: tuple[RegisterAlias, frozenset[str]] | None = None
    alias_bind: tuple[RegisterAlias, frozenset[str]] | None = None
    alias_relocated: RegisterAlias | None = None
    alias_outputs: tuple[tuple[RegisterAlias, frozenset[str]], ...] = ()
    alias_write_scope: frozenset[str] = frozenset()
    guard_boundary: GuardBoundary | None = None


@dataclass(frozen=True)
class LocalLabel:
    symbol: str
    scope: tuple[int, ...]
    keep_depth: int


@dataclass(frozen=True)
class StackSave:
    slot: int
    register: Operand
    area_size: int = 0


@dataclass(frozen=True)
class GuardSave:
    slot: int
    declaration: Guard
    source: object
    constants: dict[str, Operand]
    buffer: RegisterAlias | None = None
    area_size: int = 0
    pointer_save: StackSave | None = None


@dataclass(frozen=True)
class TryScope:
    results: frozenset[str]
    handler: str | None
    keep_depth: int


def parts(cpu, names):
    return frozenset().union(*(cpu.resources(name) for name in names))


def clobbered_parts(cpu, names):
    if names == ("any",):
        return frozenset(cpu.storage_layout).difference(cpu.reserved_abi)
    return parts(cpu, names)


def elements(expr):
    if expr is None:
        return ()
    return expr.args if expr.kind == "tuple" else (expr,)


def share_checked_cleanup(code, checked_exits):
    if not checked_exits:
        return code
    labels = {ins.operands[0]: index for index, ins in enumerate(code) if ins.mnemonic == "label"}
    result = []
    index = 0
    while index < len(code):
        branch = code[index]
        if branch.branch_target in checked_exits:
            success = labels[branch.branch_target]
            cleanup = code[index + 1:success - 1]
            end = success + 1 + len(cleanup)
            other_cleanup = code[success + 1:end]
            # The error edge has already proved that restoration preserves CF.
            # Share a straight-line prefix before testing the flag on either edge.
            if (cleanup and not code[success - 1].falls_through and cleanup == other_cleanup
                    and all(ins.falls_through and ins.branch_target is None
                            and ins.mnemonic not in ("label", "asm", "macro_call") for ins in cleanup)):
                result.extend(other_cleanup)
                result.extend((branch, code[success - 1], code[success]))
                index = end
                continue
        result.append(branch)
        index += 1
    return result


def constant_operand(expr, width, resolve):
    if expr.kind in ("int", "imm"):
        return Operand("imm", str(expr.value))
    if expr.kind == "unary" and expr.value in ("+", "-", "~"):
        src = resolve(expr.args[0], width)
        if src.kind != "imm":
            return None
        if expr.value == "+":
            return src
        mask = (1 << width) - 1 if width and expr.value == "~" else None
        try:
            value = int(src.text)
        except ValueError:
            text = f"({expr.value}{src.text})"
            if mask is not None:
                text = f"({text} & {mask})"
        else:
            value = ~value if expr.value == "~" else -value
            text = str(value if mask is None else value & mask)
        return Operand("imm", text, src.width)
    if expr.kind == "binary" and expr.value in _BINARY:
        shift = expr.value in ("<<", ">>")
        left = resolve(expr.args[0], width)
        right = resolve(expr.args[1], 0 if shift else width)
        if left.kind != "imm" or right.kind != "imm":
            return None
        if shift and right.text.lstrip("-").isdecimal() and not 0 <= int(right.text) <= 255:
            raise ExxError(expr.line, "constant shift count must be in 0..255")
        try:
            a, b = int(left.text), int(right.text)
        except ValueError:
            text = f"({left.text} {expr.value} {right.text})"
        else:
            text = str(_BINARY[expr.value](a, b))
        return Operand("imm", text)
    return None


def validate_group(cpu, names, line, allow_group=False):
    used = set()
    for name in names:
        locations = cpu.resources(name)
        if name in cpu.reserved_abi:
            raise ExxError(line, cpu.reserved_abi[name])
        if not locations or (not allow_group and cpu.register(name) is None):
            raise ExxError(line, f"unknown ABI register {name}")
        if used & locations:
            raise ExxError(line, f"overlapping ABI locations at {name}")
        used.update(locations)


def abi_key(cpu, proc):
    inputs = tuple((p.register, p.type_name, p.stack_offset) for p in proc.params)
    clobbers = clobbered_parts(cpu, proc.clobbers) - parts(cpu, proc.outputs)
    return inputs, proc.outputs, proc.optional_outputs, clobbers, proc.via


@dataclass
class Declarations:
    procedures: dict = field(default_factory=dict)
    procedure_types: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)
    layouts: LayoutTable = field(default_factory=LayoutTable)
    constants: dict = field(default_factory=dict)
    constant_values: dict = field(default_factory=dict)
    signature_sources: dict = field(default_factory=dict)
    guards: dict = field(default_factory=dict)

    def data_address(self, symbol, externals):
        if symbol.kind != "name" or symbol.value not in self.data:
            raise ExxError(symbol.line, "address-of requires a declared data symbol")
        declaration = self.data[symbol.value]
        if declaration.initializer is None:
            externals.add(symbol.value)
        return Operand("imm", symbol.value, 16)

    def layout_constant(self, name, line):
        struct = self.layouts.definitions.get(name)
        if struct is not None:
            return Operand("imm", str(struct.size))
        offset = self.layouts.native_offset(name, line)
        if offset is not None:
            return Operand("imm", f"({offset})" if " + " in offset else offset)

    def collect_constants(self, cpu, program, source):
        for constant in program.constants:
            name = constant.name
            message = f"invalid or conflicting constant {name}"
            try:
                previous = self.constants.get(name) or self.layouts.structs.get(name)
                if previous is not None:
                    declaration, path = previous
                    raise declaration_conflict(constant.line, message, declaration.line, path)
                if (cpu.register(name.upper()) or name.upper() in cpu.unsupported_registers
                        or name.lower().startswith("exx__")):
                    raise ExxError(constant.line, message)
            except ExxError as error:
                error.source = source
                raise error
            self.constants[name] = (constant, source)

    def declaration_site(self, name):
        signature = self.data.get(name) or self.procedures.get(name) or self.procedure_types.get(name)
        if signature is not None:
            return signature.line, self.signature_sources[name]
        declaration = self.constants.get(name) or self.layouts.structs.get(name)
        if declaration is not None:
            symbol, source = declaration
            return symbol.line, source

    def evaluate_constant(self, name, cpu, parents=()):
        if name not in self.constant_values:
            declaration, source = self.constants[name]
            try:
                if name in parents:
                    raise ExxError(declaration.line, "recursive constant: " + " → ".join((*parents, name)))
                self.constant_values[name] = self.require_constant(declaration.value, cpu, (*parents, name))
            except ExxError as error:
                if error.source is None:
                    error.source = source
                raise
        return self.constant_values[name]

    def require_constant(self, expr, cpu, parents=(), *, bindings=None, uppercase_symbols=False):
        if expr.kind == "name":
            name = expr.value
            if bindings is not None and name in bindings:
                return bindings[name]
            if name in self.constants:
                return self.evaluate_constant(name, cpu, parents)
            layout = self.layout_constant(name, expr.line)
            if layout is not None:
                return layout
            if (not cpu.register(name.upper()) and name.upper() not in cpu.unsupported_registers
                    and (not uppercase_symbols or name.split(".", 1)[0].isupper())):
                return Operand("imm", name)
        value = constant_operand(expr, 0, lambda operand, width: self.require_constant(
            operand, cpu, parents, bindings=bindings, uppercase_symbols=uppercase_symbols))
        if value is None:
            raise ExxError(expr.line, "expected a constant expression")
        return value

    def validate_register_type(self, cpu, type_name, reg, line):
        if type_name in self.procedure_types:
            registers = getattr(cpu, "indirect_registers", ())
            if reg not in registers:
                choices = ", ".join(registers)
                message = (f"a procedure pointer requires one of {choices}" if registers
                           else f"the {cpu.name} platform does not support procedure pointers")
                raise ExxError(line, message)
        elif type_name and reg not in cpu.layout_registers:
            raise ExxError(line, "an EXX structure pointer requires " + " or ".join(cpu.layout_registers))


def lower_data(symbol, declarations, cpu):
    externals = set()
    data_width = _SCALAR_WIDTHS[symbol.type_name]

    def resolve(expr, width):
        if expr.kind == "unary" and expr.value == "&":
            if data_width != 16:
                raise ExxError(expr.line, "a data address initializer requires u16")
            return declarations.data_address(expr.args[0], externals)
        if expr.kind == "name":
            if expr.value in declarations.constant_values:
                return declarations.constant_values[expr.value]
            offset = declarations.layout_constant(expr.value, expr.line)
            if offset is not None:
                return offset
        if (expr.kind == "name" and expr.value.split(".")[0].isupper()
                and expr.value not in declarations.data and not cpu.register(expr.value)
                and expr.value not in cpu.unsupported_registers):
            return Operand("imm", expr.value)
        value = constant_operand(expr, width, resolve)
        if value is None:
            raise ExxError(expr.line, "a data initializer must be a constant or a data address")
        return value

    operand = resolve(symbol.initializer, data_width)
    value = int(operand.text) if operand.text.lstrip("-").isdecimal() else None
    if value is not None and not -(1 << (data_width - 1)) <= value < (1 << data_width):
        raise ExxError(symbol.line, f"initializer for {symbol.name} does not fit in {data_width} bits")
    return StaticData(symbol.name, data_width, operand.text, frozenset(externals), symbol.start)


def resolve_stack_arguments(cpu, proc, declarations):
    stack = [p for p in proc.params if p.register is None]
    if not stack and proc.frame is None:
        return proc
    frame_registers = getattr(cpu, "frame_registers", ())
    if not frame_registers:
        raise ExxError(proc.line, f"the {cpu.name} platform does not support stack parameters or frames")
    if proc.frame is not None:
        if proc.frame not in frame_registers:
            raise ExxError(proc.line, "frame requires " + " or ".join(frame_registers))
        abi_registers = tuple(p.register for p in proc.params if p.register is not None)
        changed = parts(cpu, abi_registers + proc.outputs) | clobbered_parts(cpu, proc.clobbers)
        if cpu.resources(proc.frame) & changed:
            raise ExxError(proc.line, f"frame register {proc.frame} must be preserved by the procedure ABI")

    cursor = cpu.stack_return_size
    slots = []
    params = []
    for p in proc.params:
        if p.register is not None:
            params.append(p)
            continue
        size = declarations.layouts.size(p.type_name)
        if size is None:
            raise ExxError(p.line, f"unknown size of {p.type_name}; declare a layout for stack arguments")
        start = cursor if p.stack_offset is None else p.stack_offset
        end = start + size
        if start < cpu.stack_return_size:
            raise ExxError(p.line, f"stack parameter {p.name} overlaps the return address")
        for lo, hi, name in slots:
            if start < hi and lo < end:
                raise ExxError(p.line, f"overlapping stack parameters {name} and {p.name}")
        if proc.frame is not None:
            try:
                cpu.frame_displacement(start, size)
            except TargetError as error:
                raise ExxError(p.line, str(error)) from error
        slots.append((start, end, p.name))
        params.append(replace(p, stack_offset=start))
        cursor = max(cursor, end)
    return replace(proc, params=tuple(params))


def validate_signature(cpu, proc, declarations):
    validate_group(cpu, (p.register for p in proc.params if p.register is not None), proc.line)
    validate_group(cpu, proc.outputs, proc.line)
    if "any" in proc.clobbers:
        if proc.clobbers != ("any",):
            raise ExxError(proc.line, "any must stand alone in clobbers(any)")
    else:
        validate_group(cpu, proc.clobbers, proc.line, allow_group=True)
    names = set()
    for p in proc.params:
        if p.name in names or (cpu.resources(p.name) and p.name != p.register):
            raise ExxError(p.line, f"invalid or duplicate parameter name {p.name}")
        if p.register is not None:
            declarations.validate_register_type(cpu, p.type_name, p.register, p.line)
        names.add(p.name)


def resolve_parameter_defaults(cpu, proc, declarations):
    params = []
    optional = False
    for param in proc.params:
        default = param.default
        if default is None:
            if optional:
                raise ExxError(param.line, f"required parameter {param.name} follows a default parameter")
            params.append(param)
            continue

        optional = True
        register = cpu.register(param.register) if param.register is not None else None
        if register is None or register.kind != "reg" or param.type_name is not None:
            raise ExxError(default.line, "parameter defaults require an untyped data register")
        try:
            value = declarations.require_constant(default, cpu, uppercase_symbols=True)
        except ExxError:
            raise ExxError(default.line, "parameter default must be a constant expression") from None
        try:
            cpu.move(register, value)
        except TargetError as error:
            raise ExxError(default.line, str(error)) from None
        # Keep the resolved immediate independent of aliases in the caller.
        params.append(replace(param, default=Expr("imm", value.text, (), default.line)))
    return replace(proc, params=tuple(params)) if optional else proc


def merge_parameter_defaults(proc, previous, previous_site):
    use_definition = proc.body is not None
    params = []
    for param, old in zip(proc.params, previous.params):
        if param.default is not None and old.default is not None and param.default.value != old.default.value:
            raise declaration_conflict(param.default.line, f"conflicting default for {proc.name}.{param.name}",
                                       *previous_site)
        params.append(replace(param if use_definition else old, default=param.default or old.default))
    return replace(proc if use_definition else previous, params=tuple(params))


def collect_procedure_types(cpu, declarations, units):
    for source, program in units:
        for signature in program.procedure_types:
            name = signature.name
            try:
                if (name in _SCALAR_WIDTHS or name in declarations.constants or declarations.layouts.has_layout(name)
                        or cpu.register(name.upper()) or name.upper() in cpu.unsupported_registers
                        or name.lower().startswith("exx__")):
                    raise ExxError(signature.line, f"invalid or conflicting procedure type {name}")
                if name in declarations.procedure_types:
                    raise declaration_conflict(signature.line, f"duplicate procedure type {name}",
                                               *declarations.declaration_site(name))
                if any(param.register is None for param in signature.params):
                    raise ExxError(signature.line, "procedure types require register parameters")
                if any(param.default is not None for param in signature.params):
                    raise ExxError(signature.line, "procedure types cannot declare parameter defaults")
            except ExxError as error:
                error.source = source
                raise
            declarations.procedure_types[name] = signature
            declarations.signature_sources[name] = source
    for signature in declarations.procedure_types.values():
        try:
            validate_signature(cpu, signature, declarations)
        except ExxError as error:
            error.source = declarations.signature_sources[signature.name]
            raise


def collect_signatures(cpu, program, declarations, source, *, interface=False):
    if interface and program.assembly:
        raise ExxError(program.assembly[0].line, "an ABI file may only contain declarations")
    if interface and program.origins:
        raise ExxError(program.origins[0].line, "origin belongs in an assembly source, outside a shared ABI")
    found = declarations.procedures
    for symbol in program.data:
        name = symbol.name
        if name in found or name in declarations.constants or name in declarations.layouts.definitions:
            raise declaration_conflict(symbol.line, f"invalid or conflicting data symbol {name}",
                                       *declarations.declaration_site(name))
        if name in declarations.procedure_types:
            raise declaration_conflict(symbol.line, f"{name} is declared as a procedure type",
                                       *declarations.declaration_site(name))
        if name.lower().startswith("exx__") or cpu.register(name.upper()) or name.upper() in cpu.unsupported_registers:
            raise ExxError(symbol.line, f"invalid or conflicting data symbol {name}")
        if interface and symbol.initializer is not None:
            raise ExxError(symbol.line, "a shared ABI file may only declare external data")
        previous = declarations.data.get(name)
        if previous is not None:
            if previous.type_name and symbol.type_name and previous.type_name != symbol.type_name:
                raise declaration_conflict(symbol.line, f"conflicting data type for {name}",
                                           *declarations.declaration_site(name))
            if previous.initializer is not None and symbol.initializer is not None:
                raise declaration_conflict(symbol.line, f"duplicate definition of data {name}",
                                           *declarations.declaration_site(name))
            if previous.initializer is not None or (previous.type_name and symbol.initializer is None):
                continue
        declarations.data[name] = symbol
        declarations.signature_sources[name] = source
    for proc in program.procs:
        if proc.name in declarations.data:
            raise declaration_conflict(proc.line, f"{proc.name} is declared as data",
                                       *declarations.declaration_site(proc.name))
        if proc.name in declarations.constants or proc.name in declarations.layouts.definitions:
            raise declaration_conflict(proc.line, f"{proc.name} is declared as a constant or struct",
                                       *declarations.declaration_site(proc.name))
        if proc.name in declarations.procedure_types:
            raise declaration_conflict(proc.line, f"{proc.name} is declared as a procedure type",
                                       *declarations.declaration_site(proc.name))
        if interface and proc.body is not None:
            raise ExxError(proc.line, "a shared ABI file may only contain extern, type, struct, layout, field, const and guard declarations")
        if proc.name.lower().startswith("exx__"):
            raise ExxError(proc.line, "the exx__ prefix is reserved for generated labels")
        validate_signature(cpu, proc, declarations)
        proc = resolve_stack_arguments(cpu, proc, declarations)
        proc = resolve_parameter_defaults(cpu, proc, declarations)
        previous = found.get(proc.name)
        effective = proc
        if previous is not None:
            if abi_key(cpu, previous) != abi_key(cpu, proc):
                raise declaration_conflict(proc.line, f"incompatible ABI for {proc.name}",
                                           *declarations.declaration_site(proc.name))
            if previous.body is not None and proc.body is not None:
                raise declaration_conflict(proc.line, f"duplicate definition of {proc.name}",
                                           *declarations.declaration_site(proc.name))
            effective = merge_parameter_defaults(proc, previous, declarations.declaration_site(proc.name))
        found[proc.name] = effective
        if previous is None or proc.body is not None:
            declarations.signature_sources[proc.name] = source


def collect_guards(cpu, declarations, units):
    def validate_hook(statements):
        for stmt in statements:
            if stmt.kind in ("return", "goto", "label", "asm"):
                raise ExxError(stmt.line, f"{stmt.kind} is not allowed in a guard hook")
            if stmt.kind in ("try_block", "try_call"):
                raise ExxError(stmt.line, "try is not allowed in a guard hook")
            if stmt.kind == "keep" and any(arg.kind != "name" for arg in stmt.value.args):
                raise ExxError(stmt.line, "guard hooks can only keep register pairs")
            validate_hook(stmt.body)
            validate_hook(stmt.otherwise)

    for source, program in units:
        for guard in program.guards:
            try:
                previous = declarations.guards.get(guard.name)
                site = (previous[0].line, previous[1]) if previous else declarations.declaration_site(guard.name)
                if site:
                    raise declaration_conflict(guard.line, f"conflicting guard {guard.name}", *site)
                if len(set(guard.params)) != len(guard.params):
                    raise ExxError(guard.line, f"duplicate constant parameter in guard {guard.name}")
                for name in guard.params:
                    if cpu.register(name):
                        raise ExxError(guard.line, f"invalid guard parameter {name}")
                if guard.buffer is not None:
                    name = guard.buffer.binding.name
                    if name in guard.params or cpu.resources(name):
                        raise ExxError(guard.line, f"invalid guard buffer binding {name}")
                validate_hook(guard.save)
                validate_hook(guard.restore)
            except ExxError as error:
                error.source = source
                raise
            declarations.guards[guard.name] = (guard, source)


class Lowering:
    def __init__(self, proc, declarations, cpu, indirect_calls):
        self.cpu = cpu
        self.proc = proc
        self.declarations = declarations
        self.symbols = declarations.procedures
        self.indirect_calls = indirect_calls
        self.aliases = {p.name: self.register_alias(p.name, p.register, p.type_name)
                        for p in proc.params if p.register is not None}
        self.layouts = {p.register: p.type_name for p in proc.params if p.register and p.type_name}
        self.stack_args = {p.name: p for p in proc.params if p.register is None}
        self.steps = []
        self.externals = set()
        self.counter = 0
        self.position = proc.start
        self.loop_exits = []
        self.unroll_iteration = None
        self.kept_words = []
        self.frame_active = False
        self.local_labels = {}
        self.scope = ()
        self.guard_constants = {}
        self.guard_site = None
        self.try_scope = None
        self.checked_exits = set()
        self.writable = parts(cpu, proc.outputs) | clobbered_parts(cpu, proc.clobbers)

    def label(self):
        self.counter += 1
        return f"exx__{self.proc.name}_{self.counter}"

    def register_alias(self, name, register, type_name):
        operand = self.cpu.register(register)
        resources = self.cpu.resources(register) if operand.kind == "reg" and name != register else frozenset()
        return RegisterAlias(name, register, type_name, resources)

    def emit(self, ins, line, kills=frozenset(), **effects):
        if self.frame_active:
            frame = self.proc.frame
            transfer = ins.transfer
            writes_frame = frame in ins.writes | ins.invalidates | kills
            replaces_frame = (transfer is not None and transfer.kind in ("pop", "swap_stack")
                              and transfer.first == self.cpu.storage_layout[frame]
                              and "keep_slot" not in effects)
            if writes_frame or replaces_frame:
                raise ExxError(line, f"cannot modify active frame register {frame}")
        position, line = self.guard_site or (self.position, line)
        self.steps.append(Step(replace(ins, source_offset=position, unroll_iteration=self.unroll_iteration),
                               line, kills, **effects))

    def read_alias(self, operand, line):
        if operand.alias is not None and operand.alias.resources:
            self.emit(Instruction("alias"), line,
                      alias_read=(operand.alias, self.cpu.operand_reads(operand)))

    def bind_alias(self, alias, resources, line, *, relocated=None):
        if alias.resources:
            self.emit(Instruction("alias"), line, alias_bind=(alias, resources), alias_relocated=relocated)

    def alias_effects(self, outputs, writes=None):
        operands = [(op.alias, self.cpu.resources(op.text)) for op in outputs if op.kind == "reg"]
        if writes is not None:
            operands = [(alias, registers & writes) for alias, registers in operands]
        return dict(alias_outputs=tuple((alias, registers) for alias, registers in operands
                                        if alias is not None and alias.resources),
                    alias_write_scope=frozenset().union(*(registers for _, registers in operands)))

    def mark(self, label, line):
        self.emit(Instruction("label", (label,)), line)

    def collect_labels(self, statements, scope=(), keep_depth=0):
        scope += (id(statements),)
        for stmt in statements:
            if stmt.kind == "label":
                if stmt.value in self.local_labels:
                    raise ExxError(stmt.line, f"duplicate label {stmt.value}")
                self.local_labels[stmt.value] = LocalLabel(self.label(), scope, keep_depth)
            if stmt.body and stmt.kind != "unroll":
                nested_depth = keep_depth
                if stmt.kind == "keep":
                    nested_depth += len(stmt.value.args)
                elif stmt.kind == "stack":
                    nested_depth += 1
                self.collect_labels(stmt.body, scope, nested_depth)
            if stmt.otherwise:
                self.collect_labels(stmt.otherwise, scope, keep_depth)

    def goto(self, stmt):
        label = self.local_labels.get(stmt.value)
        if label is None:
            raise ExxError(stmt.line, f"unknown label {stmt.value}")
        if self.scope[:len(label.scope)] != label.scope:
            raise ExxError(stmt.line, f"goto {stmt.value} cannot enter a nested or sibling block")
        self.restore_kept(label.keep_depth, stmt.line)
        self.emit(self.cpu.jump(label.symbol), stmt.line)

    def unroll(self, stmt):
        operand = self.operand(stmt.value)
        if operand.kind != "imm" or not operand.text.isdecimal():
            raise ExxError(stmt.line, "unroll count must be a nonnegative compile-time integer")
        count = int(operand.text)
        if not count or not stmt.body:
            return

        outer_labels = self.local_labels
        outer_iteration = self.unroll_iteration
        expansion = object()
        end = self.label()
        depth = len(self.kept_words)
        self.loop_exits.append((end, depth))
        for iteration in range(count):
            self.local_labels = outer_labels.copy()
            self.collect_labels(stmt.body, self.scope, depth)
            self.unroll_iteration = (expansion, iteration, count)
            self.block(stmt.body)
        self.local_labels = outer_labels
        self.unroll_iteration = outer_iteration
        self.loop_exits.pop()
        self.position = stmt.end
        self.mark(end, stmt.line)

    def field_operand(self, expr):
        path = []
        base = expr
        while base.kind == "field":
            path.append(base.value)
            base, = base.args
        alias = self.aliases.get(base.value) if base.kind == "name" else None
        if alias is None or alias.type_name is None:
            raise ExxError(expr.line, "field access requires a typed " + " or ".join(self.cpu.layout_registers) + " binding")
        if alias.type_name in self.declarations.procedure_types:
            raise ExxError(expr.line, f"procedure pointer {alias.name} has no structure fields")
        self.read_alias(self.alias_operand(base.value, expr.line), expr.line)
        return self.member_operand(alias.register, alias.type_name, path[::-1], expr.line)

    def member_operand(self, reg, layout, path, line, *, prefix=()):
        type_name, offsets = self.declarations.layouts.member_path(layout, path, line)
        if isinstance(type_name, BitRange):
            return BitField(reg, (*prefix, *offsets), type_name.high, type_name.low)
        if type_name not in _SCALAR_WIDTHS:
            raise ExxError(line, f"{'.'.join((layout, *path))} is a nested layout; select a member")
        return self.cpu.field_operand(reg, (*prefix, *offsets), _SCALAR_WIDTHS[type_name])

    def stack_operand(self, param, path, line):
        frame = self.proc.frame
        if frame is None:
            raise ExxError(line, f"reading stack parameter {param.name} requires a frame")
        width = _SCALAR_WIDTHS.get(param.type_name)
        if path and width:
            raise ExxError(line, f"scalar stack parameter {param.name} has no members")
        if not path and not width:
            raise ExxError(line, f"select a member of stack parameter {param.name}")
        displacement = self.cpu.frame_displacement(param.stack_offset, 1)
        if path:
            operand = self.member_operand(frame, param.type_name, path, line, prefix=(displacement,))
        else:
            address = self.cpu.indirect_operand(self.cpu.register(frame), Operand("imm", str(displacement)))
            operand = replace(address, width=width)
        return operand if isinstance(operand, BitField) else replace(operand, read_only=True)

    def alias_operand(self, name, line):
        base, _, member = name.partition(".")
        alias = self.aliases.get(base)
        if alias is None:
            return None
        register = alias.register
        if not member:
            return replace(self.cpu.register(register), alias=alias)
        if member not in ("lo", "hi"):
            raise ExxError(line, f"unknown register alias member {name}")
        byte = self.cpu.register_half(register, member)
        if byte is None:
            raise ExxError(line, f"{name}: {register} has no addressable .lo or .hi register")
        return replace(byte, alias=alias)

    def operand(self, expr, width=0, *, read_alias=True, allow_bit_field=False):
        operand = self.resolve_operand(expr, width, read_alias=read_alias)
        if isinstance(operand, BitField) and not allow_bit_field:
            raise ExxError(expr.line, "read a bit field with an explicit register assignment")
        return operand

    def resolve_operand(self, expr, width=0, *, read_alias=True):
        if expr.kind == "name":
            if expr.value in self.guard_constants:
                return self.guard_constants[expr.value]
            name, *path = expr.value.split(".")
            if name in self.stack_args:
                return self.stack_operand(self.stack_args[name], path, expr.line)
            alias = self.alias_operand(expr.value, expr.line)
            if alias is not None:
                if alias.kind == "flag" and alias.alias.resources and not read_alias:
                    raise ExxError(expr.line, f"flag result alias {expr.value} is read-only")
                if read_alias:
                    self.read_alias(alias, expr.line)
                return alias
            reg = self.cpu.register(expr.value)
            if reg:
                return reg
            if expr.value in self.cpu.unsupported_registers:
                raise ExxError(expr.line, f"unsupported {self.cpu.name.upper()} register {expr.value}")
            declaration = self.declarations.data.get(expr.value)
            if declaration is not None:
                if declaration.type_name is None:
                    raise ExxError(expr.line, f"declare a type for data {expr.value} to access its value")
                address = self.declarations.data_address(expr, self.externals)
                return self.cpu.absolute_operand(address, _SCALAR_WIDTHS[declaration.type_name])
            if expr.value in self.declarations.constant_values:
                return self.declarations.constant_values[expr.value]
            offset = self.declarations.layout_constant(expr.value, expr.line)
            if offset is not None:
                return offset
            # External constants and assembler structure offsets remain symbolic.
            if name.isupper():
                return Operand("imm", expr.value)
            raise ExxError(expr.line, f"unknown name {expr.value}")
        if expr.kind == "assign":
            raise ExxError(expr.line, "parenthesized assignment requires a condition or arithmetic operand")
        if expr.kind == "postfix_update":
            raise ExxError(expr.line, "assign a postfix update to a separate register to use its old value")
        if expr.kind == "field":
            return self.field_operand(expr)
        if expr.kind == "zero_extend":
            return self.cpu.zero_extend(self.operand(expr.args[0], 8))
        if expr.kind == "unary" and expr.value == "&":
            return self.declarations.data_address(expr.args[0], self.externals)
        if expr.kind == "index":
            base, offset = (self.operand(x) for x in expr.args)
            return self.cpu.indirect_operand(base, offset)
        if expr.kind == "unary" and expr.value == "*":
            address = self.operand(expr.args[0])
            if address.kind == "imm":
                return self.cpu.absolute_operand(address, width or 8)
            return self.cpu.indirect_operand(address, width=width or 8)
        value = constant_operand(expr, width, self.operand)
        if value is not None:
            return value
        raise ExxError(expr.line, "this expression needs an explicit destination register")

    def value_operand(self, expr, width=0, preserve=frozenset()):
        if expr.kind == "zero_extend" and expr.args[0].kind == "assign":
            return self.cpu.zero_extend(self.value_operand(expr.args[0], 8, preserve))
        if expr.kind not in ("assign", "prefix_update"):
            return self.operand(expr, width)
        start = len(self.steps)
        if expr.kind == "prefix_update":
            dst = self.update_location(expr)
            self.target_code((self.cpu.step_location(dst, expr.value),), expr.line, outputs=(dst,))
            operation = "register update"
        else:
            target, rhs = expr.args
            dst = self.operand(target, read_alias=False)
            if dst.kind != "reg":
                raise ExxError(expr.line, "a nested assignment requires a register")
            self.assign(Stmt("assign", expr.line, rhs, target=target, op="="))
            operation = "nested assignment"
        for step in self.steps[start:]:
            if preserve & (step.instruction.writes | step.instruction.invalidates | step.kills):
                raise ExxError(expr.line, f"{operation} overwrites the left operand or destination address")
        return dst

    def update_location(self, expr, *, allow_memory=False):
        location = self.operand(expr.args[0])
        if location.kind != "reg" and not (allow_memory and location.kind == "mem"):
            allowed = "a register or an addressable byte" if allow_memory else "a register when used as a value"
            raise ExxError(expr.line, f"{expr.value} requires {allowed}")
        return location

    def target_code(self, instructions, line, *, outputs=()):
        effects = {}
        if outputs:
            instructions = tuple(instructions)
            writes = None if any(ins.transfer is not None for ins in instructions) else frozenset().union(
                *(ins.writes for ins in instructions))
            effects = self.alias_effects(outputs, writes)
        for ins in instructions:
            self.emit(ins, line, **effects)

    def condition(self, expr, label, truth):
        if expr.kind == "binary" and expr.value in ("==", "!=") and any(arg.kind == "bit" for arg in expr.args):
            bit, other = expr.args if expr.args[0].kind == "bit" else reversed(expr.args)
            value = self.operand(other)
            if value.kind != "imm" or value.text not in ("0", "1"):
                raise ExxError(expr.line, "compare a bit with true, false, 1 or 0")
            matches_set_bit = (value.text == "1") == (expr.value == "==")
            self.condition(bit, label, truth == matches_set_bit)
        elif expr.kind == "bit":
            location, index = (self.operand(x) for x in expr.args)
            self.target_code(self.cpu.bit_branch(location, index, label, truth), expr.line)
        elif expr.kind == "unary" and expr.value == "!":
            self.condition(expr.args[0], label, not truth)
        elif expr.kind == "binary" and expr.value in _LOGICAL:
            left, right = expr.args
            if (expr.value == "||") == truth:
                self.condition(left, label, truth)
                self.condition(right, label, truth)
            else:
                skip = self.label()
                self.condition(left, skip, not truth)
                self.condition(right, label, truth)
                self.mark(skip, expr.line)
        else:
            comparison = expr.kind == "binary" and expr.value in _COMPARISONS
            left = self.value_operand(expr.args[0] if comparison else expr)
            right = self.value_operand(expr.args[1], left.width, self.cpu.operand_reads(left)) if comparison else None
            if comparison and left.kind == "imm" and right.width:
                left = self.operand(expr.args[0], right.width)
            self.target_code(self.cpu.branch(left, expr.value if comparison else None, right,
                                        label, truth, new_label=self.label), expr.line)

    def stack_fragments(self, arg, type_name, offset):
        if type_name in _SCALAR_WIDTHS:
            if arg.kind == "struct":
                raise ExxError(arg.line, f"expected a scalar {type_name} stack argument")
            yield offset, _SCALAR_WIDTHS[type_name] // 8, arg
            return
        struct = self.declarations.layouts.definitions.get(type_name)
        if struct is None:
            raise ExxError(arg.line, f"a by-value stack argument needs a native struct definition for {type_name}")
        if arg.kind != "struct" or arg.value != type_name:
            raise ExxError(arg.line, f"expected a {type_name} {{ ... }} stack argument")
        names = {member.name for member in struct.members}
        fields = {}
        for field in arg.args:
            if field.value not in names:
                raise ExxError(field.line, f"unknown field {type_name}.{field.value}")
            if field.value in fields:
                raise ExxError(field.line, f"duplicate field {type_name}.{field.value}")
            fields[field.value] = field.args[0]
        for member in struct.members:
            if member.name not in fields:
                raise ExxError(arg.line, f"missing field {type_name}.{member.name}")
            yield from self.stack_fragments(fields[member.name], member.type_name, offset + member.offset)

    def argument_value(self, arg, protected, width=0):
        start = len(self.steps)
        value = self.value_operand(arg, width)
        changed = frozenset().union(*(step.kills | step.instruction.writes | step.instruction.invalidates
                                     for step in self.steps[start:]))
        if changed & protected:
            registers = ", ".join(sorted(changed & protected))
            raise ExxError(arg.line, f"argument preparation overwrites a register argument: {registers}")
        return value, changed

    def prepare_stack_call(self, fragments, protected, line):
        cursor = max(offset + size for offset, size, _ in fragments)
        count = cursor - self.cpu.stack_return_size
        if count > self.cpu.max_stack_call_size:
            raise ExxError(line, "outgoing stack arguments exceed the addressable stack size")
        pending = None
        for offset, size, arg in sorted(fragments, key=lambda fragment: fragment[0], reverse=True):
            gap = cursor - offset - size
            if pending is not None and (gap or size != 1):
                high, high_line = pending
                self.target_code(self.cpu.push_call_argument(high), high_line)
                pending = None
            self.target_code(self.cpu.adjust_call_stack(-gap), arg.line)
            cursor = offset

            start = len(self.steps)
            value, changed = self.argument_value(arg, protected, size * 8)
            if value.kind != "reg" or value.width != size * 8:
                raise ExxError(arg.line, f"stack argument needs an explicit {size * 8}-bit register")
            if pending is not None:
                high, high_line = pending
                pair = self.cpu.stack_byte_pair(value, high)
                if pair is not None and not (self.cpu.resources(high.text) & changed):
                    self.target_code(self.cpu.push_call_argument(pair), arg.line)
                    pending = None
                    continue
                # Spill the higher byte before evaluating a lower byte that may overwrite it.
                preparation = self.steps[start:]
                del self.steps[start:]
                self.target_code(self.cpu.push_call_argument(high), high_line)
                self.steps.extend(preparation)
            if size == 1:
                pending = (value, arg.line)
            else:
                self.target_code(self.cpu.push_call_argument(value), arg.line)
        if pending is not None:
            high, high_line = pending
            self.target_code(self.cpu.push_call_argument(high), high_line)
        self.target_code(self.cpu.adjust_call_stack(self.cpu.stack_return_size - cursor), line)
        return count

    def call_argument_location(self, arg):
        target = arg.args[0] if arg.kind == "assign" else arg
        if target.kind == "name" and target.value.split(".", 1)[0] not in self.stack_args:
            return self.alias_operand(target.value, target.line) or self.cpu.register(target.value)
        return None

    def bind_call_arguments(self, expr, callee):
        args = deque(expr.args)
        params = deque(callee.params)
        register_args = []
        stack_fragments = []
        while args and params:
            arg, param = args.popleft(), params.popleft()
            if param.register is None:
                stack_fragments.extend(self.stack_fragments(arg, param.type_name, param.stack_offset))
                continue

            expected = self.cpu.register(param.register)
            location = self.call_argument_location(arg)
            if arg.kind == "assign" and location is not None:
                high = self.cpu.register_half(param.register, "hi")
                low = self.cpu.register_half(param.register, "lo")
                if location in (high, low):
                    other = low if location == high else high
                    if not args or args[0].kind != "assign" or self.call_argument_location(args[0]) != other:
                        raise ExxError(arg.line, f"{expr.value}: {param.name} expects {param.register}; "
                                       f"assignment to {location.text} requires an adjacent assignment to {other.text}")
                    register_args.extend(((arg, param, location), (args.popleft(), param, other)))
                    continue

            if location is not None and location != expected and params:
                high = self.cpu.register_half(location.text, "hi")
                low = self.cpu.register_half(location.text, "lo")
                if high is not None and {param.register, params[0].register} == {high.text, low.text}:
                    params.popleft()
                    expected = location
            register_args.append((arg, param, expected))
        if args or (params and params[0].default is None):
            if callee.params and callee.params[-1].default is not None:
                if args:
                    raise ExxError(expr.line, f"{expr.value} expects at most {len(callee.params)} arguments")
                raise ExxError(expr.line, f"{expr.value}: missing required argument {params[0].name}")
            raise ExxError(expr.line, f"{expr.value} expects {len(callee.params)} arguments")
        for param in params:
            target = Expr("name", param.register, (), expr.line)
            arg = Expr("assign", "=", (target, replace(param.default, line=expr.line)), expr.line)
            register_args.append((arg, param, self.cpu.register(param.register)))
        return register_args, stack_fragments

    def call(self, expr, targets=None, tail=False, *, try_scope=None, require_match=False):
        alias = self.aliases.get(expr.value)
        signature = self.declarations.procedure_types.get(alias.type_name) if alias is not None else None
        address = self.alias_operand(expr.value, expr.line) if signature is not None else None
        callee = signature or self.symbols.get(expr.value)
        checked = False
        if try_scope is not None:
            guaranteed = frozenset(callee.outputs) - callee.optional_outputs if callee else frozenset()
            missing = try_scope.results - guaranteed
            checked = not missing
            if require_match and missing:
                raise ExxError(expr.line, f"{expr.value} does not guarantee try results: {', '.join(sorted(missing))}")
        if callee is None and expr.value in self.cpu.load_names:
            if tail or targets is None or len(targets) != 1:
                raise ExxError(expr.line, f"assign the result of {expr.value} to one register")
            dst = self.operand(targets[0], read_alias=False)
            args = tuple(self.operand(arg) for arg in expr.args)
            self.target_code(self.cpu.load_intrinsic(expr.value, dst, args), expr.line, outputs=(dst,))
            return
        if callee is None and expr.value in self.cpu.update_names:
            if targets is not None or tail:
                raise ExxError(expr.line, f"use {expr.value} as a statement")
            args = tuple(self.operand(arg, read_alias=expr.value != "pop") for arg in expr.args)
            self.target_code(self.cpu.update_intrinsic(expr.value, args), expr.line, outputs=args)
            return
        if callee is None:
            raise ExxError(expr.line, f"undeclared procedure {expr.value}")
        if self.guard_site is not None and callee.via is not None:
            raise ExxError(expr.line, "guard hooks require calls with tracked stack effects")
        name = expr.value
        register_args, stack_fragments = self.bind_call_arguments(expr, callee)
        ready = parts(self.cpu, (location.text for arg, _, location in register_args
                                if arg.kind not in ("assign", "prefix_update")))
        if address is not None:
            ready |= self.cpu.resources(address.text)
        cleanup = self.prepare_stack_call(stack_fragments, ready, expr.line) if stack_fragments else 0
        for arg, param, expected in register_args:
            loc, _ = self.argument_value(arg, ready)
            if loc != expected:
                raise ExxError(arg.line, f"{name}: {param.name} expects {expected.text}, got {loc.text}")
            if param.type_name:
                layout = loc.alias.type_name if loc.alias is not None else self.layouts.get(loc.text)
                if layout != param.type_name:
                    raise ExxError(arg.line, f"{param.name} requires layout {param.type_name}, got {layout or 'untyped register'}")
            ready |= self.cpu.resources(expected.text)
        actual = ()
        if targets is not None:
            actual = tuple(self.operand(t, read_alias=False) for t in targets)
            expected = tuple(self.cpu.register(o) for o in callee.outputs)
            if checked and len(actual) < len(expected):
                expected = tuple(result for result in expected if result.text != "CF")
            if actual != expected:
                raise ExxError(expr.line, f"{name} returns ({', '.join(callee.outputs)}); capture the declared locations")
        if tail and (self.proc.outputs != callee.outputs
                     or not callee.optional_outputs.issubset(self.proc.optional_outputs)):
            raise ExxError(expr.line, f"tail call to {name} has incompatible results")
        if address is not None:
            self.read_alias(address, expr.line)
        elif callee.body is None and callee.via is None:
            self.externals.add(callee.name)
        jump = (tail and callee.via is None and not cleanup
                and not any(isinstance(save, GuardSave) or save.area_size for save in self.kept_words))
        if jump:
            self.restore_kept(0, expr.line, ready)
        outputs = parts(self.cpu, callee.outputs)
        if callee.via is not None:
            macro = callee.via
            instruction = Instruction("macro_call", (macro.name, *macro.operands), reads=ready, writes=outputs)
        elif address is not None and jump:
            instruction = self.cpu.indirect_tail(address.text, ready, outputs)
        else:
            if address is not None:
                label = f"exx__indirect_{self.proc.name}_{address.text.lower()}"
                name = self.indirect_calls.setdefault(address.text, label)
            instruction = self.cpu.call(name, ready, outputs, jump)
        self.emit(instruction, expr.line, clobbered_parts(self.cpu, callee.clobbers), **self.alias_effects(actual))
        if cleanup:
            self.target_code(self.cpu.adjust_call_stack(cleanup), expr.line)
        if checked:
            self.check_failure(try_scope, expr.line)
        if tail and not jump:
            self.returns(Stmt("return", expr.line))

    def check_failure(self, scope, line):
        carry = Expr("name", "CF", (), line)
        if scope.handler is not None and scope.keep_depth == len(self.kept_words):
            self.condition(carry, scope.handler, True)
            return

        success = self.label()
        self.condition(carry, success, False)
        if scope.handler is None:
            self.returns(Stmt("return", line))
            if self.kept_words and "CF" in self.proc.outputs:
                self.checked_exits.add(success)
        else:
            self.restore_kept(scope.keep_depth, line, parts(self.cpu, scope.results))
            self.emit(self.cpu.jump(scope.handler), line)
            self.checked_exits.add(success)
        self.mark(success, line)

    def assign(self, stmt, *, try_scope=None):
        rhs = stmt.value
        if stmt.target.kind == "bit":
            if stmt.op != "=":
                raise ExxError(stmt.line, "bit assignment requires =")
            location, index = (self.operand(x) for x in stmt.target.args)
            self.target_code(self.cpu.bit_store(location, index, self.operand(rhs)), stmt.line, outputs=(location,))
            return
        if rhs.kind == "call" and stmt.op == "=":
            self.call(rhs, elements(stmt.target), try_scope=try_scope)
            return
        if stmt.target.kind == "tuple" and stmt.op == "=" and (
                (rhs.kind == "binary" and rhs.value in _BINARY)
                or (rhs.kind == "unary" and rhs.value in ("-", "~"))):
            self.assign_flag_results(stmt)
            return
        # A typed member can describe an unaligned field spanning several bytes.
        source = None
        if stmt.op == "=" and (rhs.kind == "field" or
                               (rhs.kind == "name" and rhs.value.split(".")[0] in self.stack_args)):
            source = self.operand(rhs, allow_bit_field=True)
        if isinstance(source, BitField):
            destinations = tuple(self.operand(target, read_alias=False) for target in elements(stmt.target))
            load = getattr(self.cpu, "read_bit_field", None)
            if load is None:
                raise ExxError(stmt.line, f"the {self.cpu.name} platform does not support bit field reads")
            self.target_code(load(destinations, source, self.label), stmt.line, outputs=destinations)
            return
        dst = self.operand(stmt.target, read_alias=stmt.op != "=", allow_bit_field=True)
        if isinstance(dst, BitField):
            raise ExxError(stmt.line, "bit fields are read-only")
        if dst.kind not in ("reg", "mem", "flag"):
            raise ExxError(stmt.line, "assignment requires a writable location")
        address_reads = self.cpu.operand_reads(dst) if dst.kind == "mem" else frozenset()
        if stmt.op != "=":
            width = 0 if stmt.op in ("<<=", ">>=") else dst.width
            code = self.cpu.binary(dst, stmt.op, self.value_operand(rhs, width, self.cpu.operand_reads(dst)))
        elif rhs.kind == "postfix_update":
            src = self.update_location(rhs)
            if dst.kind != "reg" or self.cpu.resources(dst.text) & self.cpu.resources(src.text):
                raise ExxError(rhs.line, "a postfix update requires a separate register for its old value")
            self.target_code(self.cpu.move(dst, src), stmt.line, outputs=(dst,))
            self.target_code((self.cpu.step_location(src, rhs.value),), stmt.line, outputs=(src,))
            return
        elif rhs.kind == "unary" and rhs.value in ("~", "-", "!"):
            src = self.value_operand(rhs.args[0], preserve=address_reads)
            code = (self.cpu.move(dst, self.operand(rhs, dst.width)) if src.kind == "imm" and rhs.value != "!"
                    else self.cpu.unary(dst, rhs.value, src))
        elif rhs.kind == "binary" and rhs.value in _BINARY:
            left = self.value_operand(rhs.args[0], dst.width, address_reads)
            right_width = 0 if rhs.value in ("<<", ">>") else dst.width
            right = self.value_operand(rhs.args[1], right_width, address_reads | self.cpu.operand_reads(left))
            if left.kind == right.kind == "imm":
                code = self.cpu.move(dst, self.operand(rhs, dst.width))
            else:
                if rhs.value == "*" and left.kind == "imm":
                    left, right = right, left
                prefix = ()
                if left != dst:
                    if dst.kind != "reg":
                        raise ExxError(stmt.line, "an expression needs an explicit destination register")
                    prefix = self.cpu.move(dst, left)
                    right_reads = self.cpu.operand_reads(right)
                    if any(right_reads & (ins.writes | ins.invalidates) for ins in prefix):
                        raise ExxError(stmt.line, f"loading {dst.text} overwrites the right operand")
                code = prefix + self.cpu.binary(dst, rhs.value, right)
        else:
            code = self.cpu.move(dst, source if source is not None else
                                 self.value_operand(rhs, dst.width, preserve=address_reads))
        if not code and dst.alias is not None:
            self.bind_alias(dst.alias, self.cpu.resources(dst.text), stmt.line)
        self.target_code(code, stmt.line, outputs=(dst,))

    def assign_flag_results(self, stmt):
        targets = stmt.target.args
        if len(targets) < 2 or self.operand(targets[0], read_alias=False).kind != "reg":
            raise ExxError(stmt.line, "an arithmetic result tuple requires a data register followed by flags")

        flags = set()
        aliases = {}
        for result in targets[1:]:
            location = result.args[0] if result.kind == "flag_binding" else result
            flag = self.cpu.register(location.value) if location.kind == "name" else None
            if flag is None or flag.kind != "flag" or flag.text in flags:
                raise ExxError(result.line, "arithmetic result flags must be distinct physical flags")
            flags.add(flag.text)
            if result.kind == "flag_binding":
                name = result.value
                if (name in aliases or name in self.aliases or name in self.stack_args
                        or name in self.guard_constants or self.cpu.resources(name)):
                    raise ExxError(result.line, f"invalid binding {name} → {flag.text}")
                aliases[name] = RegisterAlias(name, flag.text, None, self.cpu.resources(flag.text))

        start = len(self.steps)
        self.assign(replace(stmt, target=targets[0]))
        result = next((step.instruction for step in reversed(self.steps[start:])
                       if step.instruction.mnemonic != "alias"), None)
        missing = flags - (result.writes if result is not None else set())
        if missing:
            raise ExxError(stmt.line, f"expression does not define flag result {', '.join(sorted(missing))}")
        for name, alias in aliases.items():
            self.aliases[name] = alias
            self.bind_alias(alias, alias.resources, stmt.line)

    def returns(self, stmt):
        if stmt.value is not None:
            if stmt.value.kind == "call":
                self.call(stmt.value, tail=True)
                return
            self.prepare_results(stmt)
        outputs = parts(self.cpu, self.proc.outputs)
        self.restore_kept(0, stmt.line, outputs)
        if stmt.value is None and self.proc.optional_outputs:
            outputs -= parts(self.cpu, self.proc.optional_outputs)
        self.emit(self.cpu.ret(outputs), stmt.line)

    def prepare_results(self, stmt):
        values = elements(stmt.value)
        if len(values) != len(self.proc.outputs):
            raise ExxError(stmt.line, f"expected {len(self.proc.outputs)} return values")
        flag = self.proc.outputs[0] if self.proc.outputs in (("Z",), ("CF",)) else None
        if flag is not None:
            value, = values
            if (value.kind in ("bit", "assign", "prefix_update")
                    or value.kind == "binary" and value.value in (_COMPARISONS | _LOGICAL)
                    or value.kind == "unary" and value.value == "!"):
                self.prepare_condition_result(flag, value)
                return
        sources = tuple(self.operand(expr, self.cpu.register(name).width)
                        for expr, name in zip(values, self.proc.outputs))
        if flag is not None and sources[0].kind in ("reg", "flag") and sources[0].text != flag:
            self.prepare_condition_result(flag, value, source=sources[0])
            return
        code = self.cpu.constant_return(self.proc.outputs, sources, self.writable)
        if code is not None:
            self.target_code(code, stmt.line)
            return
        # Evaluate tuple sources in their original locations. Keep later
        # operands and every previously established result live during moves.
        protected = set()
        pending = []
        for name, src in zip(self.proc.outputs, sources):
            code = self.cpu.move(self.cpu.register(name), src)
            if not code:
                protected.update(self.cpu.resources(name))
            else:
                reads, writes = set(), set()
                for ins in code:
                    reads.update(ins.reads - writes)
                    writes.update(ins.writes)
                pending.append((name, code, reads, writes))
        while pending:
            for i, (name, code, reads, writes) in enumerate(pending):
                live = protected.union(*(p[2] for j, p in enumerate(pending) if j != i))
                if not writes & live:
                    self.target_code(code, stmt.line)
                    protected.update(self.cpu.resources(name))
                    pending.pop(i)
                    break
            else:
                raise ExxError(stmt.line, "return values overlap; prepare result registers explicitly")

    def prepare_condition_result(self, flag, expr, *, source=None):
        false = self.label()
        start = len(self.steps)
        if source is None:
            self.condition(expr, false, False)
        else:
            self.target_code(self.cpu.branch(source, None, None, false, False), expr.line)

        steps = self.steps[start:]
        branch = steps[-1].instruction
        if (branch.branch_target == false and len(branch.operands) == 2
                and all(step.instruction.branch_target is None and step.instruction.falls_through
                        and step.instruction.mnemonic != "label" for step in steps[:-1])):
            code = self.cpu.condition_flag_result(flag, branch.operands[0], self.writable)
            if code is not None:
                self.steps.pop()
                self.target_code(code, expr.line)
                return

        done = self.label()
        for value in ("1", "0"):
            operand = Operand("imm", value)
            code = self.cpu.constant_return((flag,), (operand,), self.writable)
            if code is None:
                code = self.cpu.move(self.cpu.register(flag), operand)
            self.target_code(code, expr.line)
            if value == "1":
                self.emit(self.cpu.jump(done), expr.line)
                self.mark(false, expr.line)
        self.mark(done, expr.line)

    def save_word(self, reg, line):
        ins, = self.cpu.update_intrinsic("push", (reg,))
        slot = len(self.steps)
        self.emit(ins, line, keep_slot=slot)
        self.kept_words.append(StackSave(slot, reg))

    def keep(self, stmt):
        depth = len(self.kept_words)
        bindings = {}
        for arg in stmt.value.args:
            if arg.kind == "guard_binding":
                name = arg.value
                if (name in bindings or name in self.aliases or name in self.stack_args
                        or name in self.guard_constants or self.cpu.resources(name)):
                    raise ExxError(arg.line, f"invalid keep buffer binding {name}")
                call, = arg.args
                saved = self.save_guard(call, require_buffer=True)
                reg = saved.buffer.register
                if any(alias.register == reg for alias in bindings.values()):
                    raise ExxError(arg.line, f"keep already binds a buffer to {reg}")
                alias = self.register_alias(name, reg, None)
                self.prepare_stack_pointer(alias, self.cpu.setup_guard_buffer(self.cpu.register(reg)), arg.line)
                pointer_save = self.kept_words.pop()
                self.kept_words[-1] = replace(saved, pointer_save=pointer_save)
                bindings[name] = alias
            elif arg.kind == "call":
                self.save_guard(arg)
            else:
                self.save_word(self.operand(arg, read_alias=False), arg.line)
        self.block(stmt.body, bindings=bindings.values())
        self.position = stmt.end
        self.restore_kept(depth, stmt.line)
        del self.kept_words[depth:]

    def save_guard(self, call, *, require_buffer=False):
        declaration = self.declarations.guards.get(call.value)
        if declaration is None:
            raise ExxError(call.line, f"unknown guard {call.value}")
        guard, source = declaration
        if require_buffer and guard.buffer is None:
            raise ExxError(call.line, f"guard {guard.name} has no stack buffer to bind")
        if len(call.args) != len(guard.params):
            raise ExxError(call.line, f"guard {guard.name} expects {len(guard.params)} arguments")
        constants = {}
        for name, expr in zip(guard.params, call.args):
            operand = self.operand(expr)
            if operand.kind != "imm":
                raise ExxError(expr.line, f"guard argument {name} must be a constant expression")
            constants[name] = operand
        saved = GuardSave(len(self.steps), guard, source, constants)
        if guard.buffer is not None:
            saved = self.guard_buffer(saved)
        self.guard_boundary("save_start", saved, call.line)
        if saved.buffer is not None:
            self.adjust_stack_area(saved.slot, saved.area_size, call.line)
        self.guard_hook(saved, guard.save, call.line)
        self.guard_boundary("save_end", saved, call.line)
        self.kept_words.append(saved)
        return saved

    def guard_buffer(self, save):
        size = save.declaration.buffer.size
        binding = save.declaration.buffer.binding
        try:
            value = self.declarations.require_constant(size, self.cpu, bindings=save.constants)
            if not value.text.lstrip("-").isdecimal():
                raise ExxError(size.line, "guard buffer size must be a compile-time integer")
            count = int(value.text)
            self.cpu.validate_stack_area(self.cpu.register(binding.register), count)
        except TargetError as error:
            diagnostic = ExxError(size.line, str(error))
            diagnostic.source = save.source
            raise diagnostic from error
        except ExxError as error:
            error.source = save.source
            raise
        return replace(save, area_size=count, buffer=self.register_alias(binding.name, binding.register, None))

    def guard_boundary(self, phase, save, line, live=frozenset()):
        self.emit(Instruction("guard_boundary"), line, guard_boundary=GuardBoundary(phase, save.slot, live))

    def guard_hook(self, save, statements, line):
        aliases, stack_args, layouts, loops, position = (
            self.aliases, self.stack_args, self.layouts, self.loop_exits, self.position)
        previous_try = self.try_scope
        self.aliases, self.stack_args, self.layouts, self.loop_exits = {}, {}, {}, []
        self.guard_constants = save.constants
        self.guard_site = (position, line)
        self.try_scope = None
        try:
            depth = len(self.kept_words)
            if save.buffer is not None:
                reg = self.cpu.register(save.buffer.register)
                self.prepare_stack_pointer(save.buffer, self.cpu.setup_guard_buffer(reg), line)
            self.block(statements, bindings=(save.buffer,) if save.buffer is not None else ())
            if save.buffer is not None:
                self.restore_kept(depth, line)
                self.kept_words.pop()
        except ExxError as error:
            error.source = save.source
            raise
        finally:
            self.aliases, self.stack_args, self.layouts, self.loop_exits, self.position = (
                aliases, stack_args, layouts, loops, position)
            self.guard_constants = {}
            self.guard_site = None
            self.try_scope = previous_try

    def restore_kept(self, depth, line, live=frozenset()):
        for save in reversed(self.kept_words[depth:]):
            if isinstance(save, GuardSave):
                if save.pointer_save is not None:
                    self.restore_word(save.pointer_save, line, live)
                self.guard_boundary("restore_start", save, line, live)
                self.guard_hook(save, save.declaration.restore, line)
                if save.buffer is not None:
                    self.adjust_stack_area(save.slot, -save.area_size, line)
                self.guard_boundary("restore_end", save, line, live)
                continue
            self.restore_word(save, line, live)

    def restore_word(self, save, line, live):
        if save.area_size:
            self.adjust_stack_area(save.slot, -save.area_size, line)
        ins, = self.cpu.update_intrinsic("pop", (save.register,))
        self.emit(ins, line, keep_slot=save.slot, keep_live=live & self.cpu.resources(save.register.text))

    def adjust_stack_area(self, slot, size, line):
        *prefix, last = self.cpu.adjust_stack_buffer(-size)
        self.target_code(prefix, line)
        self.emit(last, line, keep_slot=slot, stack_delta=size)

    def prepare_stack_pointer(self, alias, address, line):
        reg = self.cpu.register(alias.register)
        self.save_word(reg, line)
        self.save_word(self.cpu.register(self.cpu.frame_status_register), line)
        self.target_code(address, line, outputs=(replace(reg, alias=alias),))
        self.restore_kept(len(self.kept_words) - 1, line)
        self.kept_words.pop()

    def stack_allocation(self, stmt):
        binding = stmt.value.binding
        if (binding.name in self.aliases or binding.name in self.stack_args
                or binding.name in self.guard_constants or self.cpu.resources(binding.name)):
            raise ExxError(stmt.line, f"invalid binding {binding.name} → {binding.register}")
        operand = self.operand(stmt.value.size)
        if operand.kind != "imm" or not operand.text.lstrip("-").isdecimal():
            raise ExxError(stmt.line, "stack size must be a compile-time integer")
        size = int(operand.text)
        reg = self.cpu.register(binding.register)
        address, install = self.cpu.setup_stack_area(reg, size)
        alias = self.register_alias(binding.name, binding.register, None)

        depth = len(self.kept_words)
        self.prepare_stack_pointer(alias, address, stmt.line)
        save = self.kept_words[depth]
        self.emit(install, stmt.line, keep_slot=save.slot, stack_delta=size)
        self.kept_words[depth] = replace(save, area_size=size)

        self.block(stmt.body, bindings=(alias,))
        self.position = stmt.end
        self.restore_kept(depth, stmt.line)
        self.kept_words.pop()

    def block(self, statements, *, bindings=()):
        outer = self.aliases
        self.aliases = dict(outer)
        self.aliases.update((alias.name, alias) for alias in bindings)
        self.scope += (id(statements),)
        for stmt in statements:
            try:
                self.position = stmt.start
                self.statement(stmt)
            except TargetError as error:
                raise ExxError(stmt.line, str(error)) from error
        self.scope = self.scope[:-1]
        self.aliases = outer

    def relocate_alias(self, stmt):
        dst = self.cpu.register(stmt.target.value) if stmt.target.kind == "name" else None
        src = self.aliases.get(stmt.value)
        if dst is None or dst.kind != "reg":
            raise ExxError(stmt.line, "← requires a physical register on the left")
        if src is None or not src.resources:
            raise ExxError(stmt.line, "← requires an existing register alias on the right")
        self.declarations.validate_register_type(self.cpu, src.type_name, dst.text, stmt.line)
        value = self.alias_operand(src.name, stmt.line)
        self.read_alias(value, stmt.line)
        if dst == value:
            return
        self.target_code(self.cpu.move(dst, value), stmt.line, outputs=(dst,))
        alias = self.register_alias(src.name, dst.text, src.type_name)
        self.bind_alias(alias, alias.resources, stmt.line, relocated=src)
        self.aliases[src.name] = alias

    def assembly(self, block):
        def locations(names, *, allow_group=False):
            operands = tuple(self.alias_operand(name, block.line) or self.cpu.register(name) for name in names)
            registers = [operand.text if operand is not None else name for name, operand in zip(names, operands)]
            validate_group(self.cpu, registers, block.line, allow_group)
            return parts(self.cpu, registers), operands

        self.position = block.start
        inputs, read_operands = locations(block.inputs)
        outputs, written_operands = locations(block.outputs)
        clobbers, _ = locations(block.clobbers, allow_group=True)
        for operand in written_operands:
            if operand.kind == "flag" and operand.alias is not None and operand.alias.resources:
                raise ExxError(block.line, f"flag result alias {operand.alias.name} is read-only")
        for operand in read_operands:
            self.read_alias(operand, block.line)
        self.emit(Instruction("asm", (block.text,), reads=inputs, writes=outputs, invalidates=clobbers),
                  block.line, **self.alias_effects(written_operands))

    def checked_call_scope(self, stmt):
        results = stmt.try_results
        if not results or results[0] != "CF":
            raise ExxError(stmt.line, "try requires CF as its first contract result")
        validate_group(self.cpu, results, stmt.line)
        handler = self.label() if stmt.otherwise is not None else None
        return TryScope(frozenset(results), handler, len(self.kept_words))

    def emit_try(self, stmt):
        scope = self.checked_call_scope(stmt)
        if stmt.kind == "try_call":
            targets = elements(stmt.target) if stmt.target is not None else None
            self.call(stmt.value, targets, try_scope=scope, require_match=True)
        else:
            previous = self.try_scope
            self.try_scope = scope
            self.block(stmt.body)
            self.try_scope = previous

        if scope.handler is not None:
            end = self.label()
            self.emit(self.cpu.jump(end), stmt.line)
            self.mark(scope.handler, stmt.line)
            self.block(stmt.otherwise)
            self.position = stmt.end
            self.mark(end, stmt.line)

    def statement(self, stmt):
        if stmt.kind == "bind":
            for binding in stmt.value:
                name, reg, type_name = binding.name, binding.register, binding.type_name
                if (name in self.aliases or name in self.stack_args or name in self.guard_constants or self.cpu.resources(name)
                        or not self.cpu.register(reg)):
                    raise ExxError(stmt.line, f"invalid binding {name} → {reg}")
                self.declarations.validate_register_type(self.cpu, type_name, reg, stmt.line)
                alias = self.register_alias(name, reg, type_name or self.layouts.get(reg))
                self.aliases[name] = alias
                self.bind_alias(alias, alias.resources, stmt.line)
        elif stmt.kind == "relocate":
            self.relocate_alias(stmt)
        elif stmt.kind == "assign":
            self.assign(stmt, try_scope=self.try_scope)
        elif stmt.kind in ("prefix_update", "postfix_update"):
            dst = self.update_location(stmt.value, allow_memory=True)
            self.target_code((self.cpu.step_location(dst, stmt.value.value),), stmt.line, outputs=(dst,))
        elif stmt.kind == "label":
            self.mark(self.local_labels[stmt.value].symbol, stmt.line)
        elif stmt.kind == "goto":
            self.goto(stmt)
        elif stmt.kind == "asm":
            self.assembly(stmt.value)
        elif stmt.kind == "call":
            self.call(stmt.value, try_scope=self.try_scope)
        elif stmt.kind in ("try_call", "try_block"):
            self.emit_try(stmt)
        elif stmt.kind == "return":
            self.returns(stmt)
        elif stmt.kind == "keep":
            self.keep(stmt)
        elif stmt.kind == "stack":
            self.stack_allocation(stmt)
        elif stmt.kind == "if":
            if (self.loop_exits and self.loop_exits[-1][1] == len(self.kept_words)
                    and not stmt.otherwise and len(stmt.body) == 1
                    and stmt.body[0].kind == "break"):
                self.condition(stmt.value, self.loop_exits[-1][0], True)
                return
            end = self.label()
            alt = self.label() if stmt.otherwise else end
            self.condition(stmt.value, alt, False)
            self.block(stmt.body)
            if stmt.otherwise:
                self.emit(self.cpu.jump(end), stmt.line)
                self.mark(alt, stmt.line)
                self.block(stmt.otherwise)
            self.mark(end, stmt.line)
        elif stmt.kind == "break":
            if not self.loop_exits:
                raise ExxError(stmt.line, "break requires an enclosing loop")
            end, depth = self.loop_exits[-1]
            self.restore_kept(depth, stmt.line)
            self.emit(self.cpu.jump(end), stmt.line)
        elif stmt.kind == "unroll":
            self.unroll(stmt)
        elif stmt.kind in ("while", "do", "repeat", "for"):
            if stmt.for_init is not None:
                self.statement(stmt.for_init)
            start, end = self.label(), self.label()
            self.mark(start, stmt.line)
            if stmt.kind in ("while", "for"):
                if stmt.value is not None:
                    self.condition(stmt.value, end, False)
                back_edge = self.cpu.jump(start)
            elif stmt.kind == "repeat":
                counter = self.operand(stmt.value, read_alias=False)
                back_edge = self.cpu.repeat_branch(counter, start)
            self.loop_exits.append((end, len(self.kept_words)))
            self.block(stmt.body)
            self.loop_exits.pop()
            self.position = stmt.end
            if stmt.kind == "do":
                self.condition(stmt.value, start, True)
            elif stmt.kind == "repeat":
                self.read_alias(counter, stmt.line)
                self.target_code((back_edge,), stmt.line, outputs=(counter,))
            else:
                if stmt.for_step is not None:
                    self.statement(stmt.for_step)
                self.emit(back_edge, stmt.line)
            self.mark(end, stmt.line)
        else:
            raise ExxError(stmt.line, f"unsupported statement {stmt.kind!r}")

    def finish(self):
        inputs = parts(self.cpu, (p.register for p in self.proc.params if p.register is not None))
        if self.proc.frame is not None:
            reg = self.cpu.register(self.proc.frame)
            line = self.proc.line
            self.save_word(reg, line)
            flags = self.cpu.frame_flags
            preserve_status = bool(flags - self.writable or flags & inputs)
            if preserve_status:
                self.save_word(self.cpu.register(self.cpu.frame_status_register), line)
            self.target_code(self.cpu.setup_frame(reg, preserve_status), line)
            if preserve_status:
                self.restore_kept(1, line)
                self.kept_words.pop()
            self.frame_active = True
        self.collect_labels(self.proc.body, keep_depth=len(self.kept_words))
        self.block(self.proc.body)
        self.position = self.proc.end
        self.returns(Stmt("return", self.proc.end_line))
        labels = {s.instruction.operands[0]: i for i, s in enumerate(self.steps)
                  if s.instruction.mnemonic == "label"}
        # Definite assignment at joins is intersection, also on loop back edges.
        layout = self.cpu.storage_layout
        protected = {cell: name for name, cells in layout.items() if name not in self.writable for cell in cells}
        parameter_aliases = tuple(self.aliases.values())
        states = {0: Flow.entry(layout, inputs, parameter_aliases)}
        queue = deque([0])
        while queue:
            index = queue.popleft()
            step = self.steps[index]
            ins = step.instruction
            exit_path = not ins.falls_through and ins.branch_target is None
            after = states[index].advance(step, layout, protected, exit_path)
            successors = [index + 1] if ins.falls_through else []
            if ins.branch_target is not None:
                successors.append(labels[ins.branch_target])
            for dest in successors:
                merged = states[dest].merge(after, self.steps[dest].line) if dest in states else after
                if dest not in states or states[dest] != merged:
                    states[dest] = merged
                    queue.append(dest)
        code = []
        for index, step in enumerate(self.steps):
            if step.instruction.mnemonic in ("alias", "guard_boundary"):
                continue
            # Even unreachable raw assembly may define symbols or assembler directives.
            if index not in states and step.instruction.mnemonic != "asm":
                continue
            code.append(step.instruction)
        outputs = parts(self.cpu, self.proc.outputs)
        code = self.cpu.compact(share_checked_cleanup(code, self.checked_exits),
                                writable=self.writable, outputs=outputs)
        return Procedure(self.proc.name, code, self.externals, self.cpu.name, self.proc.start, self.proc.end)


def indirect_trampolines(cpu, procedures, indirect_calls):
    remaining = {name: register for register, name in indirect_calls.items()}
    for procedure in procedures:
        for ins in procedure.instructions:
            if ins.mnemonic != "call":
                continue
            name = ins.operands[-1]
            register = remaining.pop(name, None)
            if register is not None:
                yield Procedure(name, cpu.indirect_transfer(register), set(), cpu.name,
                                procedure.end, procedure.end)


def compile_source(source: str, *, platform=None, interfaces=(), source_path=None, abi_paths=()) -> CompiledModule:
    cpu = platforms.create(platform)
    declared = Declarations()
    comments = []
    program = parse(source, comments=comments)
    imported = AbiImports(source_path)
    for path, declarations in interfaces:
        imported.load(path, declarations)
    for path in abi_paths:
        imported.load(path)
    imported.load_uses(program, source_path)
    parsed_interfaces = imported.units.values()
    for path, unit in parsed_interfaces:
        declared.layouts.collect(unit, path)
    declared.layouts.collect(program, source_path)
    declared.layouts.resolve()
    for path, unit in parsed_interfaces:
        declared.collect_constants(cpu, unit, path)
    declared.collect_constants(cpu, program, source_path)
    collect_procedure_types(cpu, declared, (*parsed_interfaces, (source_path, program)))
    for name in declared.constants:
        declared.evaluate_constant(name, cpu)
    for path, unit in parsed_interfaces:
        try:
            collect_signatures(cpu, unit, declared, path, interface=True)
        except ExxError as error:
            error.source = path
            raise
    collect_signatures(cpu, program, declared, source_path)
    collect_guards(cpu, declared, (*parsed_interfaces, (source_path, program)))
    data = tuple(lower_data(symbol, declared, cpu) for symbol in program.data if symbol.initializer is not None)
    directives = [Directive(c.name, declared.constant_values[c.name].text, c.start) for c in program.constants]
    directives.extend(Directive(None, declared.require_constant(origin.value, cpu).text, origin.start)
                      for origin in program.origins)
    indirect_calls = {}
    procedures = tuple(Lowering(declared.procedures[proc.name], declared, cpu, indirect_calls).finish()
                       for proc in program.procs if proc.body is not None)
    trampolines = tuple(indirect_trampolines(cpu, procedures, indirect_calls))
    module = CompiledModule(procedures, comments, program.assembly, data,
                            tuple(declared.layouts.definitions.values()), tuple(directives), tuple(imported.units),
                            trampolines)
    layout = getattr(cpu, "layout_module", None)
    if layout is not None:
        layout(module)
    return module
