"""Definite assignment and preservation of register contents across control flow."""

from dataclasses import dataclass, replace

from .diagnostics import ExxError


@dataclass(frozen=True)
class Value:
    # An opaque caller value can be saved and restored without being a declared input.
    origin: object
    available: bool
    # Saved locations whose bits still equal this value on every incoming path.
    saved: frozenset = frozenset()
    # Source-level names that can still read this value.
    aliases: frozenset = frozenset()

    def meet(self, other):
        return Value(self.origin if self.origin == other.origin else None,
                     self.available and other.available, self.saved & other.saved, self.aliases & other.aliases)


UNKNOWN = Value(None, False)
DEFINED = Value(None, True)


@dataclass(frozen=True)
class StackSlot:
    values: tuple
    keep_slot: int | None
    area_size: int = 0

    def meet(self, other, line):
        if (self.keep_slot, self.area_size) != (other.keep_slot, other.area_size):
            raise ExxError(line, "different keep saves at control-flow join")
        return replace(self, values=tuple(a.meet(b) for a, b in zip(self.values, other.values)))


@dataclass(frozen=True)
class GuardBoundary:
    phase: str
    slot: int
    live: frozenset[str] = frozenset()


@dataclass
class Flow:
    registers: dict
    stack: tuple

    @classmethod
    def entry(cls, layout, inputs, aliases):
        names = {name: frozenset(alias for alias in aliases if name in alias.resources) for name in inputs}
        return cls({cell: Value(cell, name in inputs, aliases=names.get(name, frozenset()))
                    for name, cells in layout.items() for cell in cells}, ())

    def merge(self, other, line):
        if len(self.stack) != len(other.stack):
            raise ExxError(line, "different stack depths at control-flow join")
        stack = tuple(left.meet(right, line) for left, right in zip(self.stack, other.stack))
        registers = {key: value.meet(other.registers[key]) for key, value in self.registers.items()}
        return Flow(registers, stack)

    def advance(self, step, layout, protected, exit_path):
        if step.guard_boundary is not None:
            return self.cross_guard_boundary(step.guard_boundary, layout, step.line)
        ins = step.instruction
        reads = step.alias_read[1] if step.alias_read is not None else ins.reads
        missing = [name for name in reads
                   if not all(self.registers[c].available for c in layout[name])]
        if missing:
            raise ExxError(step.line, f"{', '.join(sorted(missing))} unavailable (uninitialized or clobbered)")
        if step.alias_read is not None:
            alias, resources = step.alias_read
            if any(alias not in self.registers[cell].aliases for name in resources for cell in layout[name]):
                raise ExxError(step.line, f"register alias {alias.name} is stale in {alias.register}")
            return self
        registers = self.registers.copy()
        stack = self.stack
        if step.alias_bind is not None:
            if step.alias_relocated is not None:
                for cell, value in registers.items():
                    if step.alias_relocated in value.aliases:
                        registers[cell] = replace(value, aliases=value.aliases - {step.alias_relocated})
            alias, resources = step.alias_bind
            for name in resources:
                for cell in layout[name]:
                    value = registers[cell]
                    registers[cell] = replace(value, aliases=value.aliases | {alias})
            return Flow(registers, stack)

        owners = {}
        for alias, resources in step.alias_outputs:
            for name in resources:
                for cell in layout[name]:
                    owners.setdefault(cell, set()).add(alias)
        changed = step.alias_write_scope | ins.writes | ins.invalidates | step.kills

        def overwrite(name, value):
            for cell in layout[name]:
                # A byte write updates a pair in place. Replacing the whole
                # pair gives it a new value, along with both component bytes.
                retained = (alias for alias in self.registers[cell].aliases
                            if name in alias.resources and alias.resources - changed)
                registers[cell] = replace(value, aliases=frozenset(retained).union(owners.get(cell, ())))

        for name in step.kills | ins.invalidates:
            overwrite(name, UNKNOWN)
        for name in ins.writes:
            overwrite(name, DEFINED)
        if step.stack_delta > 0:
            stack += (StackSlot((), step.keep_slot, step.stack_delta),)
        elif step.stack_delta < 0:
            if not stack or (stack[-1].keep_slot, stack[-1].area_size) != (step.keep_slot, -step.stack_delta):
                raise ExxError(step.line, "manual stack operations must balance above the stack buffer")
            stack = stack[:-1]
        op = ins.transfer
        if op:
            def read(cells):
                return tuple(self.registers.get(c, UNKNOWN) for c in cells)

            def write(cells, values):
                registers.update((c, replace(v, aliases=v.aliases.union(owners.get(c, ()))))
                                 for c, v in zip(cells, values) if c is not None)

            if op.kind == "swap":
                write(op.first, read(op.second))
                write(op.second, read(op.first))
            elif op.kind == "push":
                stack += (StackSlot(read(op.first), step.keep_slot),)
                if step.keep_slot is not None:
                    for cell in op.first:
                        if cell is not None:
                            v = registers[cell]
                            registers[cell] = replace(v, saved=v.saved | {(step.keep_slot, cell)})
            elif op.kind in ("pop", "swap_stack"):
                if not stack:
                    raise ExxError(step.line, "stack operation requires a saved word")
                word = stack[-1]
                if word.area_size:
                    raise ExxError(step.line, "manual stack operations cannot consume the stack buffer")
                if word.keep_slot != step.keep_slot:
                    raise ExxError(step.line, "manual stack operations must balance above the keep save")
                if step.keep_slot is not None:
                    for name in sorted(step.keep_live):
                        if any((step.keep_slot, c) not in registers[c].saved for c in layout[name]):
                            raise ExxError(step.line, f"keep restoration would overwrite live {name}")
                    # A loop may enter the same keep again. Discard this activation's
                    # identities wherever its body moved them before reusing the slot.
                    for cell, v in registers.items():
                        if v.saved:
                            remaining = frozenset(tag for tag in v.saved if tag[0] != step.keep_slot)
                            registers[cell] = replace(v, saved=remaining)
                write(op.first, word.values)
                stack = stack[:-1]
                if op.kind == "swap_stack":
                    stack += (StackSlot(read(op.first), None),)
            else:
                raise ValueError(f"unknown transfer {op.kind}")
        if exit_path and stack:
            raise ExxError(step.line, "unbalanced stack at procedure exit")
        displaced = {c for c in protected if registers[c].origin != c}
        if displaced and not exit_path:
            displaced.difference_update(v.origin for v in registers.values())
            displaced.difference_update(v.origin for word in stack for v in word.values)
        if displaced:
            names = sorted({protected[c] for c in displaced})
            raise ExxError(step.line, f"undeclared clobber: {', '.join(names)}")
        return Flow(registers, stack)

    def cross_guard_boundary(self, boundary, layout, line):
        phase, slot, live = boundary.phase, boundary.slot, boundary.live
        marker = StackSlot((), slot)
        if phase in ("save_start", "save_end"):
            return Flow(self.registers, self.stack + (marker,))
        if not self.stack or self.stack[-1] != marker:
            raise ExxError(line, "guard restore must consume exactly the words supplied by its save block")
        registers = self.registers.copy()
        if phase == "restore_start":
            for name in live:
                for cell in layout[name]:
                    value = registers[cell]
                    registers[cell] = replace(value, saved=value.saved | {(slot, cell)})
        else:
            for name in sorted(live):
                if any((slot, cell) not in registers[cell].saved for cell in layout[name]):
                    raise ExxError(line, f"guard restoration would overwrite live {name}")
            for cell, value in registers.items():
                remaining = frozenset(tag for tag in value.saved if tag[0] != slot)
                if remaining != value.saved:
                    registers[cell] = replace(value, saved=remaining)
        return Flow(registers, self.stack[:-1])
