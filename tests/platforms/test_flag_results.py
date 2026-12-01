import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError
from exxlang.emit import emit


class FlagResultTests(unittest.TestCase):
    def test_explicit_and_named_flags_emit_the_same_instructions(self):
        body = """A delta(value → A) clobbers(F) {
    {operation}
    if ({flag}) return 0
}"""
        output = emit(compile_source(body.replace("{operation}", "A -= 7").replace("{flag}", "CF")), "asm")
        self.assertIn("    sub 7\n", output)
        for operation, flag in (("(A, CF) = A - 7", "CF"), ("(A, borrow → CF) = value - 7", "borrow")):
            with self.subTest(operation=operation):
                source = body.replace("{operation}", operation).replace("{flag}", flag)
                self.assertEqual(emit(compile_source(source), "asm"), output)

    def test_requested_flags_must_be_written_by_the_operation(self):
        for operation in ("(A, CF) = ~A", "(A, CF) = A * 1", "(A, CF) = 2 - 1"):
            with self.subTest(operation=operation), self.assertRaisesRegex(ExxError, "does not define flag result CF"):
                compile_source(f"A f(value → A) clobbers(F) {{ {operation} }}")

    def test_alias_reads_follow_the_call_contract(self):
        body = """A delta(value → A) clobbers(F) {
    (A, borrow → CF) = value - 7
    change()
    if (borrow) return 0
}"""
        compile_source("extern change() clobbers(Z)\n" + body)
        with self.assertRaisesRegex(ExxError, "CF unavailable"):
            compile_source("extern change() clobbers(F)\n" + body)
        with self.assertRaisesRegex(ExxError, "alias borrow is stale"):
            compile_source("extern CF change()\n" + body)
        compile_source("extern CF change()\n" + body.replace("if (borrow)", "if (CF)"))
        compile_source("extern CF change()\n" + body.replace("    change()", "    keep(AF) { change() }"))

    def test_later_flag_writes_and_control_flow_invalidate_the_alias(self):
        prefix = """A delta(value → A, choose → Z) clobbers(F) {
    if (choose) goto check
    (A, borrow → CF) = value - 7
check:
    if (borrow) return 0
}"""
        with self.assertRaisesRegex(ExxError, "CF unavailable"):
            compile_source(prefix)
        overwrite = """A delta(value → A) clobbers(F) {
    (A, borrow → CF) = value - 7
    A |= A
    if (borrow) return 0
}"""
        with self.assertRaisesRegex(ExxError, "alias borrow is stale"):
            compile_source(overwrite)

    def test_clobbers_still_checks_other_flags_changed_by_subtraction(self):
        with self.assertRaisesRegex(ExxError, "undeclared clobber"):
            compile_source("A delta(value → A) clobbers(Z, CF) { (A, borrow → CF) = value - 7 }")

    def test_return_boolean_constants_in_zero_flag(self):
        for value, clobbers, result in (("true", "AF", "xor a"), ("false", "AF", "xor a\n    inc a"),
                                        ("true", "F", "cp a")):
            with self.subTest(value=value, clobbers=clobbers):
                source = f"Z f() clobbers({clobbers}) {{ return {value} }}"
                self.assertIn(f"    {result}\n    ret\n", emit(compile_source(source), "asm"))
        with self.assertRaisesRegex(ExxError, "undeclared clobber: A"):
            compile_source("Z f() clobbers(F) { return false }")

    def test_return_conditions_directly_in_flags(self):
        for flag, relation, clobbers, result in (
                ("Z", "==", "F", "cp (ix + 0)"), ("CF", "<", "F", "cp (ix + 0)"),
                ("CF", ">=", "F", "cp (ix + 0)\n    ccf"),
                ("Z", ">=", "AF", "cp (ix + 0)\n    sbc a, a")):
            with self.subTest(flag=flag, relation=relation):
                source = f"{flag} f(value → A, args → IX) clobbers({clobbers}) {{ return value {relation} args[0] }}"
                self.assertIn(f"    {result}\n    ret\n", emit(compile_source(source), "asm"))
        with self.assertRaisesRegex(ExxError, "undeclared clobber"):
            compile_source("CF f(a_byte → A) { return a_byte < 7 }")

    def test_return_zero_test_reuses_flags_from_mask(self):
        source = "Z f(value → A) clobbers(AF) { return (A = value & 7) == 0 }"
        self.assertIn("    and 7\n    ret\n", emit(compile_source(source), "asm"))

    def test_return_compound_condition_short_circuits(self):
        source = "CF f(value → A) clobbers(F) { return value$0 || value == 12 }"
        output = emit(compile_source(source), "asm")
        self.assertRegex(output, r"    bit 0, a\n    jr nz, \w+\n    cp 12\n")
        self.assertIn("    scf\n", output)
        self.assertIn("    ccf\n", output)
