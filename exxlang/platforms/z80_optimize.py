"""Reduce Z80 instruction sequences after ABI checking and before branch layout."""

from collections import Counter
from dataclasses import replace


def _hoist_branch_loads(code):
    labels = {ins.operands[0]: i for i, ins in enumerate(code) if ins.mnemonic == "label"}
    incoming = Counter(ins.branch_target for ins in code if ins.branch_target is not None)
    hoisted = {}
    removed = set()
    for index, guard in enumerate(code):
        target = guard.branch_target
        if guard.mnemonic != "jp" or not guard.falls_through or incoming[target] != 1:
            continue
        alternate = labels[target]
        if not index + 2 < alternate < len(code) - 1 or code[alternate - 1].falls_through:
            continue
        load = code[index + 1]
        # A one-byte LD with one register read and one register write
        # copies a register without touching flags or memory.
        if (load.mnemonic != "ld" or load.encoded_size != 1
                or len(load.reads) != 1 or len(load.writes) != 1
                or load.writes & guard.reads or load != code[alternate + 1]):
            continue
        hoisted[index] = replace(load, source_offset=guard.source_offset, unroll_iteration=guard.unroll_iteration)
        removed.update((index + 1, alternate + 1))

    result = []
    for index, ins in enumerate(code):
        if index in hoisted:
            result.append(hoisted[index])
        if index not in removed:
            result.append(ins)
    return result


def _live_after(code, tracked, return_live):
    labels = {ins.operands[0]: i for i, ins in enumerate(code) if ins.mnemonic == "label"}
    before = [frozenset()] * (len(code) + 1)
    after = [frozenset()] * len(code)
    # A value is live if any successor can read it before overwriting it.
    while True:
        changed = False
        for index in range(len(code) - 1, -1, -1):
            ins = code[index]
            live = before[index + 1] if ins.falls_through else frozenset()
            if ins.branch_target is not None:
                live |= before[labels[ins.branch_target]]
            elif not ins.falls_through:
                live |= return_live if ins.mnemonic == "ret" else tracked
            after[index] = live
            # Calls and transfers can carry values outside this analysis.
            if ins.transfer is not None or ins.mnemonic == "call":
                incoming = tracked
            else:
                incoming = (ins.reads & tracked) | (live - ins.writes - ins.invalidates)
            if incoming != before[index]:
                before[index] = incoming
                changed = True
        if not changed:
            return after


def _indexed_zero_store(ins):
    return (ins.mnemonic == "ld" and ins.encoded_size == 4 and ins.operands[1] == "0"
            and ins.reads in ({"IX"}, {"IY"}) and not ins.writes)


def optimize(code, writable, outputs, clear_accumulator):
    # Assembler blocks and macros can introduce references absent from the IR.
    if any(ins.mnemonic in ("asm", "macro_call") for ins in code):
        return code
    code = _hoist_branch_loads(code)
    touched = clear_accumulator.writes
    flags = touched - {"A"}
    if flags - writable:
        return code

    live_after = _live_after(code, touched, touched & (outputs | (touched - writable)))
    result = []
    index = 0
    while index < len(code):
        ins = code[index]
        if (ins.mnemonic == "or" and ins.operands == ("a",) and index > 0
                and code[index - 1].mnemonic in ("and", "xor")
                and code[index - 1].source_offset == ins.source_offset and "HF" not in live_after[index]):
            # The preceding logical operation already tested A. Only HF can differ.
            index += 1
            continue
        if ins.mnemonic == "ld" and ins.operands == ("a", "0") and not flags & live_after[index]:
            result.append(replace(clear_accumulator, source_offset=ins.source_offset,
                                  unroll_iteration=ins.unroll_iteration))
        elif ("A" in writable and index + 1 < len(code) and _indexed_zero_store(ins)
              and _indexed_zero_store(code[index + 1]) and not touched & live_after[index + 1]):
            result.append(replace(clear_accumulator, source_offset=ins.source_offset,
                                  unroll_iteration=ins.unroll_iteration))
            for store in code[index:index + 2]:
                result.append(replace(store, operands=(store.operands[0], "a"),
                                      reads=store.reads | {"A"}, encoded_size=3))
            index += 1
        else:
            result.append(ins)
        index += 1
    return result
