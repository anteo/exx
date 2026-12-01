"""Choose Z80 branch encodings after all procedure bodies have been lowered."""

from dataclasses import replace
import re

from ..ir import Directive, Instruction, StaticData
from ..syntax import AsmBlock


_JR_CONDITIONS = {"nz", "z", "nc", "c"}
INVERSE_CONDITION = {"nz": "z", "z": "nz", "nc": "c", "c": "nc",
                     "m": "p", "p": "m", "pe": "po", "po": "pe"}
_FIXED_SIZES = {"label": 0, "ret": 1, "cpl": 1, "scf": 1, "ccf": 1, "ex": 1,
                "exx": 1, "in": 2, "out": 2, "jp": 3, "call": 3}


def _size(ins):
    return ins.encoded_size if ins.encoded_size is not None else _FIXED_SIZES.get(ins.mnemonic)


def remove_unused_labels(code):
    # Include symbolic operands and raw ASM when looking for label references.
    referenced = {name.lower() for ins in code if ins.mnemonic != "label" for operand in ins.operands
                  for name in re.findall(r"\bexx__\w+", operand, re.IGNORECASE)}
    return tuple(ins for ins in code if ins.mnemonic != "label"
                 or not ins.operands[0].lower().startswith("exx__") or ins.operands[0].lower() in referenced)


def _return_guard(code, start, end):
    if start == 0:
        return None
    guard = code[start - 1]
    if (guard.mnemonic != "jp" or guard.branch_target is None or len(guard.operands) != 2
            or guard.operands[0] not in INVERSE_CONDITION):
        return None
    for index in range(end, len(code)):
        ins = code[index]
        if ins.mnemonic != "label":
            break
        if ins.operands == (guard.branch_target,):
            return guard


def _forward_jr_fits(code, start, target):
    distance = 0
    for index in range(start, target):
        ins = code[index]
        size = 7 if ins.mnemonic == "djnz" else _size(ins)
        if size is None or distance + size > 127:
            return False
        distance += size
    return True


def _share_returns(procedure):
    code = procedure.instructions
    shared = {}
    labels = {}
    edits = {}
    end = len(code)
    while end:
        end -= 1
        last = code[end]
        if last.mnemonic in ("asm", "macro_call"):
            shared.clear()
        if last.mnemonic != "ret" or last.operands:
            continue

        start = end
        size = 1
        while start:
            ins = code[start - 1]
            if (ins.source_offset != last.source_offset or not ins.falls_through
                    or ins.mnemonic in ("asm", "label", "call", "jp", "jr", "djnz", "ret")
                    or _size(ins) is None):
                break
            start -= 1
            size += _size(ins)

        suffix = code[start:end + 1]
        anchor = shared.setdefault(suffix, start)
        if start != anchor:
            guard = _return_guard(code, start, end + 1)
            # JP must be cheaper unless JR is provably in range even at
            # the maximum size of the code between the return and its anchor.
            guard_size = (2 if guard.operands[0] in _JR_CONDITIONS else 3) if guard else 0
            old_size = size + guard_size
            if (old_size > 3 or (old_size == 3 and guard is None
                                 and _forward_jr_fits(code, end + 1, anchor))):
                label = labels.setdefault(anchor, f"exx__{procedure.name}_{anchor}_return")
                if guard:
                    branch = replace(guard, operands=(INVERSE_CONDITION[guard.operands[0]], label), branch_target=label)
                    edits[start - 1] = (end + 1, branch)
                else:
                    branch = Instruction("jp", (label,), branch_target=label, falls_through=False,
                                         source_offset=code[start].source_offset)
                    edits[start] = (end + 1, branch)
        end = start

    if not edits:
        return code
    result = []
    index = 0
    while index < len(code):
        if index in labels:
            result.append(Instruction("label", (labels[index],), source_offset=code[index].source_offset))
        if index in edits:
            index, branch = edits[index]
            result.append(branch)
        else:
            result.append(code[index])
            index += 1
    return remove_unused_labels(result)


def _long_repeat(ins):
    target = ins.branch_target
    again, done = target + "_again", target + "_done"
    return (
        replace(ins, operands=(again,), branch_target=again),
        Instruction("jr", (done,), branch_target=done, falls_through=False),
        Instruction("label", (again,)),
        Instruction("jp", (target,), branch_target=target, falls_through=False),
        Instruction("label", (done,)),
    )


def relax_branches(module):
    code = []
    bodies = []
    for item in sorted([*module, *module.trampolines, *module.assembly, *module.data, *module.directives],
                       key=lambda item: item.start):
        if isinstance(item, (AsmBlock, Directive)):
            # An ORG or raw assembly can change where following code lands.
            if isinstance(item, Directive) and item.name is not None:
                continue
            code.append(Instruction("asm"))
            continue
        if isinstance(item, StaticData):
            code.append(Instruction("data", encoded_size=item.width // 8))
            continue
        code.append(Instruction("label", (item.name,)))
        start = len(code)
        code.extend(_share_returns(item))
        bodies.append((item, start, len(code)))

    labels = {ins.operands[0]: i for i, ins in enumerate(code) if ins.mnemonic == "label"}
    entries = {start - 1 for _, start, _ in bodies}
    fallthrough = set()
    for _, start, end in bodies:
        if start == end or end not in entries:
            continue
        last = code[end - 1]
        if (last.mnemonic in ("jp", "jr") and not last.falls_through and last.branch_target is None
                and last.operands == code[end].operands):
            fallthrough.add(end - 1)

    sizes = [0 if index in fallthrough else _size(ins) for index, ins in enumerate(code)]
    branches = {}
    for i, ins in enumerate(code):
        if i in fallthrough:
            continue
        if ins.mnemonic == "djnz" or (ins.mnemonic in ("jp", "jr") and not ins.operands[-1].startswith("(") and
                (len(ins.operands) == 1 or ins.operands[0] in _JR_CONDITIONS)):
            sizes[i] = 2
            branches[i] = labels.get(ins.operands[-1])

    # Start with short encodings. Widening can push other edges out of
    # range, but cannot bring a previously rejected edge back into range.
    while branches:
        offsets = []
        regions = []
        offset = region = 0
        for size in sizes:
            offsets.append(offset)
            regions.append(region)
            if size is None:  # Raw assembly or an instruction of unknown size.
                region += 1
                offset = 0
            else:
                offset += size
        rejected = [i for i, target in branches.items()
                    if target is None or regions[i] != regions[target]
                    or not -128 <= offsets[target] - (offsets[i] + 2) <= 127]
        if not rejected:
            break
        for i in rejected:
            sizes[i] = 7 if code[i].mnemonic == "djnz" else 3
            del branches[i]

    for procedure, start, end in bodies:
        result = []
        for i in range(start, end):
            if i in fallthrough:
                continue
            ins = code[i]
            if ins.mnemonic == "djnz" and i not in branches:
                result.extend(_long_repeat(ins))
            elif ins.mnemonic in ("jp", "jr"):
                result.append(replace(ins, mnemonic="jr" if i in branches else "jp"))
            else:
                result.append(ins)
        procedure.instructions = tuple(result)
