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
