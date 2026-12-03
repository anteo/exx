"""Instruction selection and physical register effects for the Z80."""

from dataclasses import replace
from typing import Callable

from ..ir import Instruction, Operand, TargetError, Transfer
from ..layouts import offset_expression
from ..registry import platforms
from .z80_branches import INVERSE_CONDITION, relax_branches, remove_unused_labels
from .z80_optimize import optimize


FLAGS = frozenset(("CF", "Z", "S", "PV", "HF", "N"))
CLEAR_ACCUMULATOR = Instruction("xor", ("a",), writes=FLAGS | {"A"}, encoded_size=1)
CARRY_WRITES = frozenset(("CF", "HF", "N"))
BYTE_REGISTERS = frozenset(("A", "B", "C", "D", "E", "H", "L"))
WORD_PARTS = {
    "AF": frozenset(("A",)) | FLAGS,
    "BC": frozenset(("B", "C")),
    "DE": frozenset(("D", "E")),
    "HL": frozenset(("H", "L")),
    "IX": frozenset(("IX",)),
    "IY": frozenset(("IY",)),
    "SP": frozenset(("SP",)),
}
DATA_PAIRS = frozenset(("BC", "DE", "HL"))
INDEX_REGISTERS = frozenset(("IX", "IY"))
COPY_PAIRS = DATA_PAIRS | INDEX_REGISTERS
LOAD_WORDS = COPY_PAIRS | {"SP"}
WORD_ADD_FLAGS = frozenset(("CF", "HF", "N"))
STACK_WORD_SIZE = 2
SHADOW_PAIRS = ("AF", "BC", "DE", "HL")
for _pair in SHADOW_PAIRS:
    WORD_PARTS[_pair + "'"] = frozenset(part + "'" for part in WORD_PARTS[_pair])

# Stack transfers may reinterpret a word as a different pair. Track each bit
# so partial inputs, the six documented flags and index registers survive this.
STORAGE = {name: tuple((name, i) for i in range(width))
           for group, width in ((BYTE_REGISTERS, 8), (FLAGS, 1), (("IX", "IY", "SP"), 16))
           for name in group}
for _part in BYTE_REGISTERS | FLAGS:
    STORAGE[_part + "'"] = tuple((_part + "'", i) for _, i in STORAGE[_part])


def _word_cells(name):
    if name in INDEX_REGISTERS:
        return STORAGE[name]
    pair = name.removesuffix("'")
    suffix = name[len(pair):]
    if pair == "AF":
        # F bits 3 and 5 have no portable value in the EXX ABI.
        flags = ("CF", "N", "PV", None, "HF", None, "Z", "S")
        low = tuple(STORAGE[f + suffix][0] if f else None for f in flags)
    else:
        low = STORAGE[pair[1] + suffix]
    return low + STORAGE[pair[0] + suffix]
UNSUPPORTED_REGISTERS = frozenset({
    "I", "R", "IXH", "IXL", "IYH", "IYL", "IXU", "IYU", "XH", "XL", "YH", "YL",
    "HX", "LX", "HY", "LY",
})
CONDITION_FLAGS = {"c": "CF", "nc": "CF", "z": "Z", "nz": "Z",
                   "m": "S", "p": "S", "pe": "PV", "po": "PV"}
FLAG_CONDITIONS = {"CF": ("c", "nc"), "Z": ("z", "nz"),
                   "S": ("m", "p"), "PV": ("pe", "po")}
COMPARISONS = {
    "==": "z", "!=": "nz", "<": "c", ">=": "nc",
}
REVERSED = {"==": "==", "!=": "!=", "<": ">", ">": "<", "<=": ">=", ">=": "<="}
NEGATED = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", "<=": ">", ">": "<="}


def register(name: str) -> Operand | None:
    if name in BYTE_REGISTERS or name == "F":
        return Operand("reg", name, 8)
    if name in WORD_PARTS:
        return Operand("reg", name, 16)
    if name in FLAGS:
        return Operand("flag", name, 1)
    return None


def register_half(name: str, member: str) -> Operand | None:
    if name in DATA_PAIRS and member in ("hi", "lo"):
        return register(name[0 if member == "hi" else 1])
    return None


def resources(name: str) -> frozenset[str]:
    if name == "F":
        return FLAGS
    if name in WORD_PARTS:
        return WORD_PARTS[name]
    if name in BYTE_REGISTERS or name in FLAGS:
        return frozenset((name,))
    return frozenset()


def supports_layout(reg: str) -> bool:
    return reg in INDEX_REGISTERS


def field_operand(reg: str, offsets, width: int = 8) -> Operand:
    if not supports_layout(reg):
        raise TargetError(f"{reg} cannot address a structure field on Z80")
    displacement = offset_expression(offsets)
    numeric = _literal(displacement)
    if numeric is not None and numeric + width // 8 - 1 > 127:
        raise TargetError(f"invalid Z80 index displacement for {width // 8}-byte field at +{numeric}")
    return Operand("mem", f"{reg} + {displacement}", width)


def indirect_operand(base, offset=None, *, width=8):
    if base.kind != "reg" or base.text not in ("BC", "DE", "HL", "IX", "IY"):
        raise TargetError("byte dereference requires BC, DE, HL, IX or IY")
    if offset is None:
        return Operand("mem", base.text, width if base.text == "HL" else 8)
    if base.text not in INDEX_REGISTERS or offset.kind != "imm":
        raise TargetError("indexed access requires IX or IY and a constant displacement")
    value = _literal(offset.text)
    if value is not None and not -128 <= value <= 127:
        raise TargetError(f"invalid Z80 index displacement {value}")
    displacement = f"- {-value}" if value is not None and value < 0 else f"+ {offset.text}"
    return Operand("mem", f"{base.text} {displacement}", 8)


def absolute_operand(address, width):
    return Operand("mem", address.text, width)


def zero_extend(src):
    if src.kind != "reg" or src.text not in BYTE_REGISTERS:
        raise TargetError("u16 requires a byte register or its alias")
    return Operand("zero_extended_byte", src.text, 16)


def _literal(text: str) -> int | None:
    try:
        return int(text, 0)
    except ValueError:
        return None


def _indirect(operand: Operand) -> tuple[str | None, str]:
    text = operand.text.strip()
    for name in ("HL", "BC", "DE", "IX", "IY", "SP"):
        if text.upper() == name:
            return name, name.lower() + (" + 0" if name in INDEX_REGISTERS else "")
        if name in INDEX_REGISTERS and text[:2].upper() == name:
            displacement = text[2:].lstrip()
            if displacement[:1] in ("+", "-"):
                literal = _literal(displacement[1:].strip())
                if literal is not None and displacement[0] == "-":
                    literal = -literal
                if literal is not None and not -128 <= literal <= 127:
                    raise TargetError(f"invalid Z80 index displacement {literal}")
                return name, f"{name.lower()} {displacement[0]} {displacement[1:].strip()}"
    return None, text


def _text(operand: Operand) -> str:
    if operand.kind == "mem":
        return f"({_indirect(operand)[1]})"
    if operand.kind in ("reg", "flag"):
        return operand.text.lower()
    if operand.kind == "imm" and operand.text.startswith("("):
        # Both assemblers interpret LD A,(expression) as a memory read.
        return "0 + " + operand.text
    return operand.text


def _reads(operand: Operand) -> frozenset[str]:
    if operand.kind in ("reg", "flag", "zero_extended_byte"):
        return resources(operand.text)
    if operand.kind == "mem":
        base, _ = _indirect(operand)
        return resources(base) if base else frozenset()
    return frozenset()


def _validate_immediate(operand: Operand, width: int) -> None:
    if operand.width > width:
        raise TargetError(f"{operand.text} does not fit in {width} bits")
    value = _literal(operand.text)
    if value is not None and not -(1 << (width - 1)) <= value < 1 << width:
        raise TargetError(f"immediate {operand.text} does not fit in {width} bits")


def _index_prefix(reg):
    return int(reg in INDEX_REGISTERS)


def _byte_operand_size(operand):
    if operand.kind == "imm":
        return 2
    if operand.kind == "mem" and _indirect(operand)[0] in INDEX_REGISTERS:
        return 3  # Prefix, opcode, displacement.
    return 1


def _load_size(dst, src):
    if dst.kind == "mem" or src.kind == "mem":
        mem, other = (dst, src) if dst.kind == "mem" else (src, dst)
        if _indirect(mem)[0] is None:
            return 3 if other.text in ("A", "HL") else 4
        return _byte_operand_size(mem) + int(other.kind == "imm")
    if src.kind == "imm":
        return 1 + dst.width // 8 + _index_prefix(dst.text)
    return 1 + _index_prefix(src.text)  # Includes LD SP,IX/IY.


def _ld(dst: Operand, src: Operand) -> tuple[Instruction, ...]:
    if src.kind == "imm":
        _validate_immediate(src, dst.width)
    reads = _reads(src) | (_reads(dst) if dst.kind == "mem" else frozenset())
    writes = resources(dst.text) if dst.kind == "reg" else frozenset()
    return (Instruction("ld", (_text(dst), _text(src)), reads, writes, encoded_size=_load_size(dst, src)),)


def _byte_load(dst: Operand, src: Operand) -> bool:
    if any(operand.kind == "reg" and operand.text not in BYTE_REGISTERS for operand in (dst, src)):
        return False
    if dst.kind == "reg" and src.kind in ("reg", "imm"):
        return True
    if dst.kind == "reg" and src.kind == "mem":
        base, _ = _indirect(src)
        return base in ("HL", "IX", "IY") or (dst.text == "A" and base != "SP")
    if dst.kind == "mem" and src.kind in ("reg", "imm"):
        base, _ = _indirect(dst)
        return base in ("HL", "IX", "IY") or (src.text == "A" and base != "SP")
    return False


def _word_load(dst: Operand, src: Operand) -> bool:
    if dst.kind == "reg" and dst.text in LOAD_WORDS:
        if src.kind == "imm":
            return True
        if src.kind == "mem":
            return _indirect(src)[0] is None
        return dst.text == "SP" and src.kind == "reg" and src.text in ("HL", "IX", "IY")
    if dst.kind == "mem" and src.kind == "reg" and src.text in LOAD_WORDS:
        return _indirect(dst)[0] is None
    return False


def _field_word_move(dst, src):
    store = dst.kind == "mem"
    memory, value = (dst, src) if store else (src, dst)
    low = Operand("mem", memory.text, 8)
    high = Operand("mem", memory.text + " + 1", 8)
    if value.kind == "reg" and value.text in DATA_PAIRS:
        lo, hi = register(value.text[1]), register(value.text[0])
    elif store and value.kind == "zero_extended_byte":
        lo, hi = register(value.text), Operand("imm", "0")
    elif store and value.kind == "imm":
        _validate_immediate(value, 16)
        number = _literal(value.text)
        lo = Operand("imm", str(number & 255) if number is not None else f"(({value.text}) & 255)")
        hi = Operand("imm", str((number >> 8) & 255) if number is not None else f"((({value.text}) >> 8) & 255)")
    else:
        raise TargetError("u16 indexed fields require BC, DE or HL, or a constant to store")
    if store:
        return _ld(low, lo) + _ld(high, hi)
    return _ld(lo, low) + _ld(hi, high)


def move(dst: Operand, src: Operand) -> tuple[Instruction, ...]:
    _require_writable(dst)
    if src.kind == "mem" and src.width == 16 and src.text == "HL":
        if dst.kind != "reg" or dst.text not in ("BC", "DE"):
            raise TargetError("a word load through HL needs BC or DE to preserve the pointer")
        # Analyze the sequence as a single operation. Its internal pointer
        # adjustments cancel out and preserve all flags.
        return (Instruction("load_word_hl", (dst.text,), resources("HL"), resources(dst.text), encoded_size=4),)
    for operand in (dst, src):
        if operand.kind == "mem" and operand.width == 16 and _indirect(operand)[0] in INDEX_REGISTERS:
            return _field_word_move(dst, src)
    if src.kind == "zero_extended_byte":
        if dst.kind != "reg" or dst.text not in DATA_PAIRS:
            raise TargetError("assign a u16 conversion to BC, DE, HL or an indexed u16 field")
        low, high = register(dst.text[1]), register(dst.text[0])
        value = register(src.text)
        clear, = _ld(high, Operand("imm", "0"))
        if low == value:
            return (replace(clear, reads=resources(low.text), writes=resources(dst.text)),)
        return _ld(low, value) + (clear,)
    if dst == src and dst.kind in ("reg", "flag"):
        return ()
    if dst.kind == "flag":
        value = _literal(src.text) if src.kind == "imm" else None
        if dst.text == "CF" and value in (0, 1):
            set_carry = Instruction("scf", writes=CARRY_WRITES)
            if value == 1:
                return (set_carry,)
            return (set_carry, _complement_carry())
    elif src.kind != "flag" and (src.kind == "imm" or dst.width == src.width):
        if dst.width == 8 and _byte_load(dst, src):
            return _ld(dst, src)
        if dst.kind == src.kind == "reg" and dst.text in COPY_PAIRS and src.text in COPY_PAIRS:
            if dst.text in DATA_PAIRS and src.text in DATA_PAIRS:
                return _ld(register(dst.text[0]), register(src.text[0])) + _ld(register(dst.text[1]), register(src.text[1]))
            push, = _transfer("push", (src,))
            pop, = _transfer("pop", (dst,))
            # Expression and return ordering need the register effects of the copy.
            return (replace(push, reads=resources(src.text)), replace(pop, writes=resources(dst.text)))
        if dst.width == 16 and _word_load(dst, src):
            return _ld(dst, src)
    raise TargetError(f"cannot assign {src.text} to {dst.text} on Z80")


def constant_return(
    outputs: tuple[str, ...],
    values: tuple[Operand, ...],
    writable: frozenset[str],
) -> tuple[Instruction, ...] | None:
    affected = FLAGS | {"A"}
    constants = tuple(
        _literal(value.text) if value.kind == "imm" else None for value in values
    )
    increment = Instruction("inc", ("a",), resources("A"), affected - {"CF"}, encoded_size=1)
    if outputs == ("Z",):
        if constants == (1,):
            if "A" in writable:
                return (CLEAR_ACCUMULATOR,)
            return (Instruction("cp", ("a",), writes=FLAGS, encoded_size=1),)
        if constants == (0,):
            return CLEAR_ACCUMULATOR, increment

    if outputs == ("CF", "A") and not affected - writable:
        if constants == (0, 0):
            return (CLEAR_ACCUMULATOR,)
        if constants == (0, 1):
            return CLEAR_ACCUMULATOR, increment
    return None


def _alu_source(src: Operand) -> bool:
    if src.kind == "imm":
        _validate_immediate(src, 8)
        return True
    if src.width != 8:
        return False
    if src.kind == "reg":
        return src.text in BYTE_REGISTERS
    if src.kind == "mem":
        return _indirect(src)[0] in ("HL", "IX", "IY")
    return False


def _inc_dec(dst: Operand, mnemonic: str) -> Instruction | None:
    is_byte = dst.kind in ("reg", "mem") and _alu_source(dst)
    is_word = dst.kind == "reg" and dst.text in LOAD_WORDS
    if not (is_byte or is_word):
        return None
    writes = resources(dst.text) if dst.kind == "reg" else frozenset()
    if is_byte:
        writes |= FLAGS - {"CF"}
    size = _byte_operand_size(dst) if is_byte else 1 + _index_prefix(dst.text)
    return Instruction(mnemonic, (_text(dst),), _reads(dst), writes, encoded_size=size)


def step_location(dst: Operand, op: str) -> Instruction:
    _require_writable(dst)
    instruction = _inc_dec(dst, "inc" if op == "++" else "dec")
    if instruction is None:
        raise TargetError(f"cannot apply {op} to {dst.text} on Z80")
    return instruction


def binary(dst: Operand, op: str, src: Operand) -> tuple[Instruction, ...]:
    _require_writable(dst)
    op = op.removesuffix("=")
    if op in ("<<", ">>"):
        return shift(dst, op, src)
    if op == "*":
        factor = _literal(src.text) if src.kind == "imm" else None
        if factor is None or factor <= 0 or factor & (factor - 1):
            raise TargetError("multiplication requires a known power-of-two factor")
        if dst.kind != "reg" or dst.text not in ("A", "HL", "IX", "IY"):
            raise TargetError("multiplication by a power of two requires A, HL, IX or IY")
        return binary(dst, "+", dst) * (factor.bit_length() - 1)
    alu = {"+": "add", "-": "sub", "^": "xor", "&": "and", "|": "or"}
    if dst.kind == "reg" and dst.text == "A" and op in alu and _alu_source(src):
        operands = ("a", _text(src)) if op == "+" else (_text(src),)
        reads = _reads(dst) | _reads(src)
        return (Instruction(alu[op], operands, reads, resources("A") | FLAGS, encoded_size=_byte_operand_size(src)),)
    if op in ("+", "-") and src.kind == "imm" and _literal(src.text) == 1:
        instruction = _inc_dec(dst, "inc" if op == "+" else "dec")
        if instruction is not None:
            return (instruction,)
    if op == "+" and dst.kind == src.kind == "reg" and dst.text in ("HL", "IX", "IY"):
        if src.text in ("BC", "DE", "SP", dst.text):
            reads = _reads(dst) | _reads(src)
            writes = resources(dst.text) | WORD_ADD_FLAGS
            return (Instruction("add", (_text(dst), _text(src)), reads, writes,
                                encoded_size=1 + _index_prefix(dst.text)),)
    if op == "-" and dst == register("HL") and src.kind == "reg" and src.text in DATA_PAIRS | {"SP"}:
        # OR A leaves A intact and clears carry for any incoming A.
        # The following SBC replaces all flags, so only carry is live here.
        clear_carry = Instruction("or", ("a",), writes=frozenset(("CF", "HF", "N")),
                                  invalidates=frozenset(("Z", "S", "PV")), encoded_size=1)
        return (clear_carry,) + update_intrinsic("sbc", (dst, src))
    raise TargetError(f"cannot generate {dst.text} {op}= {src.text} on Z80 without a temporary")


def _jump(condition: str, label: str) -> Instruction:
    return Instruction("jp", (condition, label), resources(CONDITION_FLAGS[condition]),
                       branch_target=label)


def _byte_location(operand: Operand) -> bool:
    return operand.kind in ("reg", "mem") and _alu_source(operand)


def bit_instruction(mnemonic, location, index):
    if not _byte_location(location) or index.kind != "imm":
        raise TargetError("bit access requires a byte register or indexed byte and a constant bit index")
    value = _literal(index.text)
    if value is not None and not 0 <= value <= 7:
        raise TargetError("bit index must be in 0..7")
    writes = FLAGS - {"CF"} if mnemonic == "bit" else resources(location.text)
    return Instruction(mnemonic, (_text(index), _text(location)), _reads(location), writes,
                       encoded_size=1 + _byte_operand_size(location))


def bit_branch(location, index, label, truth):
    return bit_instruction("bit", location, index), _jump("nz" if truth else "z", label)


def bit_store(location, index, value):
    _require_writable(location)
    if value.kind != "imm" or value.text not in ("0", "1"):
        raise TargetError("assign true, false, 1 or 0 to a bit")
    return (bit_instruction("set" if value.text == "1" else "res", location, index),)


def read_bit_field(destinations, field, new_label):
    """Zero-extend a packed field into the explicitly selected registers."""
    registers = []
    for dst in destinations:
        if dst.kind == "reg" and dst.text in DATA_PAIRS:
            registers.extend(register(name) for name in dst.text)
        elif dst.kind == "reg" and dst.text in BYTE_REGISTERS:
            registers.append(dst)
        else:
            raise TargetError("bit field reads require byte registers or BC, DE or HL")
    if len(set(registers)) != len(registers):
        raise TargetError("overlapping destination registers in bit field read")
    width = field.high - field.low + 1
    if width > 8 * len(registers):
        raise TargetError(f"{width}-bit field does not fit in the destination registers")

    code = []
    for index, dst in enumerate(reversed(registers)):
        count = min(8, width - index * 8)
        if count <= 0:
            code.extend(move(dst, Operand("imm", "0")))
        else:
            code.extend(_read_bit_field_byte(dst, field, field.low + index * 8, count, new_label))
    return tuple(code)


def _read_bit_field_byte(dst, field, start, width, new_label):
    def immediate(value):
        return Operand("imm", str(value))

    byte, skip = divmod(start, 8)
    lower = min(width, 8 - skip)
    upper = width - lower
    # Load the larger fragment directly. Transfer the remaining bits
    # individually so a second source byte never needs a scratch register.
    use_upper = upper > lower
    displacement = byte + int(use_upper)
    address = field_operand(field.register, (*field.offsets, -displacement))
    code = list(move(dst, address))
    right = 0 if use_upper else skip
    left = lower if use_upper else 0
    boundary = width if use_upper else lower
    if left:
        if dst.text == "A":
            code.extend(binary(dst, "+", dst) * left)
        else:
            code.extend(shift(dst, "<<", immediate(left)))
    elif right:
        if dst.text == "A" and right > 2:
            rotate = "rrca" if right <= 4 else "rlca"
            code.extend(update_intrinsic(rotate, (immediate(min(right, 8 - right)),)))
            right = 0  # Rotations leave bits above the requested fragment.
        else:
            code.extend(shift(dst, ">>", immediate(right)))

    if boundary < 8 - right:
        if dst.text == "A":
            code.extend(binary(dst, "&", immediate((1 << boundary) - 1)))
        else:
            code.extend(bit_instruction("res", dst, immediate(bit))
                        for bit in range(boundary, 8 - right))

    if upper:
        other_byte = byte if use_upper else byte + 1
        other = field_operand(field.register, (*field.offsets, -other_byte))
        first = skip if use_upper else 0
        offset = 0 if use_upper else lower
        for index in range(lower if use_upper else upper):
            done = new_label()
            code.extend(bit_branch(other, immediate(first + index), done, False))
            code.append(bit_instruction("set", dst, immediate(offset + index)))
            code.append(Instruction("label", (done,)))
    return code


def _complement_carry():
    return Instruction("ccf", reads=frozenset(("CF",)), writes=CARRY_WRITES, encoded_size=1)


def unary(dst, op, src):
    if op == "!":
        if dst != register("CF") or src != dst:
            raise TargetError("carry inversion requires CF = !CF")
        return (_complement_carry(),)
    if dst != register("A") or src != dst:
        raise TargetError(f"accumulator operation requires A = {op}A")
    if op == "~":
        return (Instruction("cpl", reads=resources("A"), writes=resources("A") | {"HF", "N"}),)
    return (Instruction("neg", reads=resources("A"), writes=resources("A") | FLAGS, encoded_size=2),)


_SHIFT_MNEMONICS = {"sra", "rlc", "rrc", "rl", "rr"}
_ACCUMULATOR_ROTATES = {"rlca", "rrca", "rla", "rra"}


def _require_writable(operand):
    if operand.read_only:
        raise TargetError("stack parameters are read-only")


def _shift_count(count):
    n = _literal(count.text) if count.kind == "imm" else None
    if n is None or not 0 <= n <= 255:
        raise TargetError("shift or rotation count must be a known integer in 0..255")
    return n


def shift(location, operation, count):
    _require_writable(location)
    n = _shift_count(count)
    if operation == ">>" and location.kind == "reg" and location.text in DATA_PAIRS:
        high = register_half(location.text, "hi")
        low = register_half(location.text, "lo")
        one = Operand("imm", "1")
        return (shift(high, ">>", one) + shift(low, "rr", one)) * n
    if operation == "<<" and location == register("HL"):
        instruction, = binary(location, "+", location)
    elif _byte_location(location):
        mnemonic = {"<<": "sla", ">>": "srl"}.get(operation, operation)
        reads = _reads(location)
        if mnemonic in ("rl", "rr"):
            reads |= {"CF"}
        instruction = Instruction(mnemonic, (_text(location),), reads, resources(location.text) | FLAGS,
                                  encoded_size=1 + _byte_operand_size(location))
    else:
        raise TargetError(f"unsupported shift or rotation of {location.text}")
    return (instruction,) * n


def update_intrinsic(name, operands):
    if name in _TRANSFER_NAMES:
        return _transfer(name, operands)
    if name in _BLOCK_OPS:
        required, writes, invalidates = _BLOCK_OPS[name]
        if operands and operands != tuple(register(r) for r in required):
            raise TargetError(f"expected {name}() or {name}({', '.join(required)})")
        reads = frozenset().union(*(resources(r) for r in required))
        return (Instruction(name, reads=reads, writes=writes, invalidates=invalidates, encoded_size=2),)
    if name == "out" and len(operands) == 2:
        port, value = operands
        return _port_instruction(False, value, port)
    if name == "daa":
        if operands:
            raise TargetError(f"{name}() takes no operands")
        return (Instruction("daa", reads=resources("A") | CARRY_WRITES,
                            writes=resources("A") | (FLAGS - {"N"}), encoded_size=1),)
    if name in _ACCUMULATOR_ROTATES:
        if len(operands) > 1:
            raise TargetError(f"{name} expects an optional rotation count")
        n = _shift_count(operands[0]) if operands else 1
        reads = frozenset(("A", "CF")) if name in ("rla", "rra") else resources("A")
        return (Instruction(name, reads=reads, writes=resources("A") | CARRY_WRITES, encoded_size=1),) * n
    if name in _SHIFT_MNEMONICS and len(operands) in (1, 2):
        count = operands[1] if len(operands) == 2 else Operand("imm", "1")
        return shift(operands[0], name, count)
    if name in ("adc", "sbc") and len(operands) == 2:
        dst, src = operands
        if ((dst == register("A") and _alu_source(src))
                or (dst == register("HL") and src.kind == "reg" and src.text in ("BC", "DE", "HL", "SP"))):
            return (Instruction(name, (_text(dst), _text(src)), _reads(dst) | _reads(src) | {"CF"},
                                resources(dst.text) | FLAGS, encoded_size=2 if dst.text == "HL" else _byte_operand_size(src)),)
    raise TargetError(f"invalid operands for {name}")


_TRANSFER_NAMES = {"push", "pop", "ex", "exx", "ex_sp"}
_STACK_PAIRS = COPY_PAIRS | {"AF"}
_STACK_BYTE_PAIRS = {pair[0]: pair for pair in _STACK_PAIRS - INDEX_REGISTERS}


def stack_byte_pair(low, high):
    pair = high.text + low.text
    return register(pair) if pair in DATA_PAIRS else None


def adjust_call_stack(delta):
    # Byte adjustments leave registers and flags intact.
    return (Instruction("inc" if delta > 0 else "dec", ("sp",), encoded_size=1),) * abs(delta)


def push_call_argument(operand):
    name = operand.text
    if operand.width == 8:
        pair = _STACK_BYTE_PAIRS.get(name)
        if pair is None:
            raise TargetError(f"an unpaired stack byte needs A, B, D or H (got {name})")
        # Discard the low byte. Only the high byte is an input to the call.
        return (Instruction("push", (pair.lower(),), resources(name), encoded_size=1),
                *adjust_call_stack(1))
    if name in _STACK_PAIRS - {"AF"}:
        return (Instruction("push", (name.lower(),), resources(name), encoded_size=1 + _index_prefix(name)),)
    raise TargetError(f"a stack word needs BC, DE, HL, IX or IY (got {name})")


def _transfer(name, operands):
    names = tuple(op.text for op in operands if op.kind == "reg")
    if len(names) != len(operands):
        raise TargetError(f"{name} requires register pairs")
    if len(names) == 1 and names[0] in _STACK_PAIRS:
        word, = names
        if name in ("push", "pop"):
            return (Instruction(name, (word.lower(),), transfer=Transfer(name, _word_cells(word)),
                                encoded_size=1 + _index_prefix(word)),)
        if name == "ex_sp" and word in ("HL", "IX", "IY"):
            return (Instruction("ex", ("(sp)", word.lower()), transfer=Transfer("swap_stack", _word_cells(word)),
                                encoded_size=1 + _index_prefix(word)),)
    if name == "ex" and names in (("DE", "HL"), ("HL", "DE")):
        return (Instruction("ex", ("de", "hl"), transfer=Transfer("swap", _word_cells("DE"), _word_cells("HL"))),)
    if (name == "ex" and names == ("AF",)) or (name == "exx" and not names):
        pairs = names or ("BC", "DE", "HL")
        active = tuple(cell for word in pairs for cell in _word_cells(word))
        shadow = tuple(cell for word in pairs for cell in _word_cells(word + "'"))
        op = Transfer("swap", active, shadow)
        return (Instruction(name, ("af", "af'") if name == "ex" else (), transfer=op),)
    raise TargetError(f"unsupported register combination for {name}")


def _port_instruction(read, data, port):
    if data.kind != "reg" or data.text not in BYTE_REGISTERS:
        raise TargetError("port I/O requires a byte register")
    if port == register("BC"):
        address, reads = "(c)", resources("BC")
        flags = FLAGS - {"CF"}
    elif port.kind == "imm" and data == register("A"):
        _validate_immediate(port, 8)
        address, reads = f"({_text(port)})", resources("A")
        flags = frozenset()
    else:
        raise TargetError("port I/O requires BC, or an immediate low port byte with A")
    if read:
        return (Instruction("in", (_text(data), address), reads, resources(data.text) | flags),)
    return (Instruction("out", (address, _text(data)), reads | resources(data.text)),)


def load_intrinsic(name, dst, operands):
    if name == "in" and len(operands) == 1:
        return _port_instruction(True, dst, operands[0])
    raise TargetError(f"invalid operands for {name}")


_BLOCK_OPS = {}
for _arguments, _writes, _unknown, _mnemonics in (
    (("DE", "HL", "BC"), resources("DE") | resources("HL") | resources("BC") | {"HF", "PV", "N"},
     frozenset(), ("ldi", "ldir", "ldd", "lddr")),
    (("HL", "A", "BC"), resources("HL") | resources("BC") | (FLAGS - {"CF"}),
     frozenset(), ("cpi", "cpir", "cpd", "cpdr")),
    (("HL", "C", "B"), resources("HL") | {"B", "Z"},
     FLAGS - {"Z"}, ("ini", "inir", "ind", "indr")),
    (("C", "HL", "B"), resources("HL") | {"B", "Z"},
     FLAGS - {"Z"}, ("outi", "otir", "outd", "otdr")),
):
    for _opcode in _mnemonics:
        _BLOCK_OPS[_opcode] = _arguments, _writes, _unknown


def jump(label: str) -> Instruction:
    return Instruction("jp", (label,), branch_target=label, falls_through=False)


def repeat_branch(counter, label):
    if counter != register("B"):
        raise TargetError("repeat requires B or an alias bound to B")
    return Instruction("djnz", (label,), resources("B"), resources("B"), branch_target=label)


def branch(
    left: Operand,
    relation: str | None,
    right: Operand | None,
    label: str,
    when_true: bool = True,
    *,
    new_label: Callable[[], str] | None = None,
) -> tuple[Instruction, ...]:
    if relation is None:
        if left.kind == "flag":
            if left.text not in FLAG_CONDITIONS:
                raise TargetError(f"Z80 cannot branch directly on {left.text}")
            true_condition, false_condition = FLAG_CONDITIONS[left.text]
            return (_jump(true_condition if when_true else false_condition, label),)
        relation = "!="
        right = Operand("imm", "0")
    if relation not in REVERSED or right is None:
        raise TargetError(f"unsupported Z80 condition {relation}")
    if right == register("A"):
        left, right = right, left
        relation = REVERSED[relation]
    if left != register("A") or not _alu_source(right):
        raise TargetError(f"Z80 comparison requires an accumulator operand: {left.text} {relation} {right.text}")
    if not when_true:
        relation = NEGATED[relation]
    if right.kind == "imm" and _literal(right.text) == 0 and relation in ("==", "!="):
        compare = Instruction("or", ("a",), resources("A"), FLAGS, encoded_size=1)
    else:
        compare = Instruction("cp", (_text(right),), resources("A") | _reads(right), FLAGS,
                              encoded_size=_byte_operand_size(right))
    if relation == "<=":
        return compare, _jump("c", label), _jump("z", label)
    if relation == ">":
        if new_label is None:
            raise TargetError("generating this Z80 condition requires an additional label")
        skip = new_label()
        return compare, _jump("c", skip), _jump("nz", label), Instruction("label", (skip,))
    return compare, _jump(COMPARISONS[relation], label)


def condition_flag_result(flag, false_condition, writable):
    if false_condition == FLAG_CONDITIONS[flag][1]:
        return ()
    if flag == "CF" and false_condition == "c":
        return (_complement_carry(),)
    if flag == "Z" and false_condition in ("c", "nc") and FLAGS | {"A"} <= writable:
        # A - A - CF is zero exactly when carry is clear.
        zero_if_no_carry = Instruction("sbc", ("a", "a"), frozenset(("CF",)), FLAGS | {"A"}, encoded_size=1)
        return (zero_if_no_carry,) if false_condition == "c" else (_complement_carry(), zero_if_no_carry)
    return None


def indirect_transfer(register_name):
    operand = register_name.lower()
    if register_name in ("BC", "DE"):
        return (Instruction("push", (operand,), resources(register_name), encoded_size=1),
                Instruction("ret", falls_through=False, encoded_size=1))
    size = 2 if register_name in INDEX_REGISTERS else 1
    return (Instruction("jp", (f"({operand})",), resources(register_name), falls_through=False, encoded_size=size),)


def compact(code: list[Instruction], *, writable=frozenset(), outputs=frozenset()) -> tuple[Instruction, ...]:
    """Fold short control-flow patterns after the ABI analysis."""
    code = optimize(code, writable, outputs, CLEAR_ACCUMULATOR)
    compacted: list[Instruction] = []
    index = 0
    while index < len(code):
        instruction = code[index]
        # A truth test immediately after an OR in the same expression
        # can use the flags that already describe its accumulator result.
        if (instruction.mnemonic == "or" and instruction.operands == ("a",) and index > 0
                and code[index - 1].mnemonic == "or"
                and code[index - 1].source_offset == instruction.source_offset):
            index += 1
            continue
        index += 1
        if instruction.mnemonic == "indirect_tail":
            *setup, jump = indirect_transfer(instruction.operands[0])
            compacted.extend(replace(ins, source_offset=instruction.source_offset,
                                     unroll_iteration=instruction.unroll_iteration) for ins in setup)
            compacted.append(replace(jump, reads=instruction.reads, writes=instruction.writes,
                                     source_offset=instruction.source_offset,
                                     unroll_iteration=instruction.unroll_iteration))
            continue
        if instruction.mnemonic == "load_word_hl":
            destination, = instruction.operands
            low, high = register(destination[1]), register(destination[0])
            pointer = register("HL")
            memory = Operand("mem", "HL", 8)
            sequence = (*_ld(low, memory), _inc_dec(pointer, "inc"),
                        *_ld(high, memory), _inc_dec(pointer, "dec"))
            compacted.extend(replace(ins, source_offset=instruction.source_offset,
                                     unroll_iteration=instruction.unroll_iteration) for ins in sequence)
            continue
        if instruction.mnemonic == "shift_stack_buffer":
            sequence = _shift_stack_buffer_code(int(instruction.operands[0]))
            compacted.extend(replace(ins, source_offset=instruction.source_offset,
                                     unroll_iteration=instruction.unroll_iteration) for ins in sequence)
            continue
        if instruction.mnemonic != "jp":
            compacted.append(instruction)
            continue

        next_index = index
        action = None
        if len(instruction.operands) == 2 and instruction.operands[0] in INVERSE_CONDITION and index < len(code):
            candidate = code[index]
            if (candidate.mnemonic == "ret" and not candidate.operands
                    or candidate.mnemonic == "call" and len(candidate.operands) == 1
                    or candidate.mnemonic == "jp" and len(candidate.operands) == 1
                    and candidate.operands != instruction.operands[1:] and not candidate.falls_through):
                action = candidate
                next_index += 1

        target = instruction.operands[-1]
        while next_index < len(code) and code[next_index].mnemonic == "label":
            if code[next_index].operands[0] == target:
                break
            next_index += 1
        if next_index == len(code) or code[next_index].mnemonic != "label":
            compacted.append(instruction)
        elif action is not None:
            condition = INVERSE_CONDITION[instruction.operands[0]]
            compacted.append(replace(action, operands=(condition, *action.operands),
                                     reads=instruction.reads | action.reads, falls_through=True,
                                     source_offset=max(instruction.source_offset, action.source_offset)))
            index += 1

    return remove_unused_labels(compacted)


def frame_displacement(offset, size):
    displacement = offset + STACK_WORD_SIZE
    if displacement + size - 1 > 127:
        raise TargetError("stack parameter exceeds the Z80 frame displacement limit (+127)")
    return displacement


def _stack_address(reg, offset):
    load, = move(reg, Operand("imm", str(offset)))
    add, = binary(reg, "+", register("SP"))
    # SP is managed by the procedure ABI. Address arithmetic has no EXX flag result.
    add = replace(add, reads=resources(reg.text), writes=resources(reg.text), invalidates=WORD_ADD_FLAGS)
    return load, add


_STACK_SHIFT_SAVES = ("AF", "BC", "DE", "HL")
_STACK_SHIFT_SAVE_BYTES = len(_STACK_SHIFT_SAVES) * STACK_WORD_SIZE


def _shift_stack_buffer_code(delta):
    saved = tuple(register(name) for name in _STACK_SHIFT_SAVES)
    _, bc, de, hl = saved
    sp = register("SP")
    push = tuple(_transfer("push", (reg,))[0] for reg in saved)
    pop = tuple(_transfer("pop", (reg,))[0] for reg in reversed(saved))
    exchange, = _transfer("ex", (de, hl))
    exchange = replace(exchange, encoded_size=1)
    install = _ld(sp, hl)
    count = _ld(bc, Operand("imm", str(_STACK_SHIFT_SAVE_BYTES)))

    # Keep both copies of the saved registers at or above SP during the copy.
    # Allocation installs the lower SP first. Release installs the higher SP last.
    if delta < 0:
        offset = delta if delta >= -0x8000 else delta & 0xffff
        return (*push, *_stack_address(hl, offset), *install, exchange,
                *_stack_address(hl, -delta), *count, *update_intrinsic("ldir", ()), *pop)
    last_byte = _STACK_SHIFT_SAVE_BYTES - 1
    return (*push, *_stack_address(hl, delta + last_byte), exchange,
            *_stack_address(hl, last_byte), *count, *update_intrinsic("lddr", ()),
            _inc_dec(de, "inc"), exchange, *install, *pop)


def adjust_stack_buffer(delta):
    distance = abs(delta)
    if _STACK_SHIFT_SAVE_BYTES <= distance <= 0x10000 - _STACK_SHIFT_SAVE_BYTES:
        size = sum(ins.encoded_size for ins in _shift_stack_buffer_code(delta))
        if size < distance:
            # Analyze the entire move as one SP adjustment. Its scratch
            # registers and flags have their original values at either end.
            return (Instruction("shift_stack_buffer", (str(delta),), encoded_size=size),)
    return adjust_call_stack(delta)


def setup_frame(frame, preserve_status):
    # With AF saved, point past it to the saved frame register.
    return _stack_address(frame, STACK_WORD_SIZE if preserve_status else 0)


def validate_stack_area(reg, size):
    if reg is None or reg.text not in INDEX_REGISTERS | {"HL"}:
        raise TargetError("stack buffer pointer requires HL, IX or IY")
    if not 1 <= size <= 0x10000 - 2 * STACK_WORD_SIZE:
        raise TargetError("stack buffer size must be in 1..65532 bytes")


def setup_guard_buffer(reg):
    # The pointer register and AF are saved above the buffer at hook entry.
    return _stack_address(reg, 2 * STACK_WORD_SIZE)


def setup_stack_area(reg, size):
    validate_stack_area(reg, size)
    # Form the address relative to SP after saving AF. Install it after
    # restoring AF, so every incoming flag is preserved.
    offset = STACK_WORD_SIZE - size
    if offset < -0x8000:
        offset &= 0xffff
    install, = _ld(register("SP"), reg)
    return _stack_address(reg, offset), replace(install, writes=frozenset())


@platforms.register
class Z80:
    name = "z80"
    reserved_abi = {"SP": "SP is reserved for balanced procedure calls"}
    unsupported_registers = UNSUPPORTED_REGISTERS
    layout_registers = tuple(sorted(INDEX_REGISTERS))
    frame_registers = layout_registers
    indirect_registers = ("BC", "DE", "HL", "IX", "IY")
    frame_flags = WORD_ADD_FLAGS
    frame_status_register = "AF"
    stack_return_size = STACK_WORD_SIZE
    max_stack_call_size = 0x10000 - 2 * STACK_WORD_SIZE
    stack_byte_pair = staticmethod(stack_byte_pair)
    adjust_call_stack = staticmethod(adjust_call_stack)
    adjust_stack_buffer = staticmethod(adjust_stack_buffer)
    push_call_argument = staticmethod(push_call_argument)
    frame_displacement = staticmethod(frame_displacement)
    setup_frame = staticmethod(setup_frame)
    setup_stack_area = staticmethod(setup_stack_area)
    validate_stack_area = staticmethod(validate_stack_area)
    setup_guard_buffer = staticmethod(setup_guard_buffer)
    storage_layout = STORAGE
    register = staticmethod(register)
    register_half = staticmethod(register_half)
    resources = staticmethod(resources)
    field_operand = staticmethod(field_operand)
    indirect_operand = staticmethod(indirect_operand)
    absolute_operand = staticmethod(absolute_operand)
    zero_extend = staticmethod(zero_extend)
    operand_reads = staticmethod(_reads)
    move = staticmethod(move)
    binary = staticmethod(binary)
    step_location = staticmethod(step_location)
    bit_branch = staticmethod(bit_branch)
    bit_store = staticmethod(bit_store)
    read_bit_field = staticmethod(read_bit_field)
    unary = staticmethod(unary)
    update_names = (_SHIFT_MNEMONICS | _ACCUMULATOR_ROTATES | {"adc", "sbc", "daa", "out"}
                    | _TRANSFER_NAMES | _BLOCK_OPS.keys())
    load_names = {"in"}
    load_intrinsic = staticmethod(load_intrinsic)
    update_intrinsic = staticmethod(update_intrinsic)
    branch = staticmethod(branch)
    condition_flag_result = staticmethod(condition_flag_result)
    jump = staticmethod(jump)
    repeat_branch = staticmethod(repeat_branch)
    constant_return = staticmethod(constant_return)
    compact = staticmethod(compact)
    layout_module = staticmethod(relax_branches)
    indirect_transfer = staticmethod(indirect_transfer)

    def call(self, name, inputs, outputs, tail):
        return Instruction("jp" if tail else "call", (name,), inputs, outputs, falls_through=not tail)

    def indirect_tail(self, register_name, inputs, outputs):
        # Keep the transfer atomic for ABI analysis and conditional JP folding.
        return Instruction("indirect_tail", (register_name,), inputs, outputs, falls_through=False)

    def ret(self, outputs=frozenset()):
        return Instruction("ret", reads=outputs, falls_through=False, encoded_size=1)
