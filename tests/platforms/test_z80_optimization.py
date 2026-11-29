import unittest

from exxlang.compiler import compile_source


def instructions(source):
    proc = compile_source(source)[-1]
    return [(ins.mnemonic, ins.operands) for ins in proc.instructions if ins.mnemonic != "label"]


class SizeOptimizationTests(unittest.TestCase):
    def test_hoists_load_before_two_tail_calls(self):
        code = instructions("""
            extern first(value → A)
            extern second(value → A)
            f(value → E, choose → Z) clobbers(A) {
                if (choose) return first((A = value))
                return second((A = value))
            }
        """)
        self.assertEqual(code, [("ld", ("a", "e")), ("jp", ("z", "first")), ("jp", ("second",))])

    def test_hoists_load_before_branch_with_shared_continuation(self):
        code = instructions("""
            A f(value → E, choose → Z) clobbers(HF, N) {
                if (choose) {
                    A = value
                    A = ~A
                } else {
                    A = value
                }
            }
        """)
        self.assertEqual(code[0], ("ld", ("a", "e")))
        self.assertEqual(code[1][0], "jr")
        self.assertEqual(code[2:], [("cpl", ()), ("ret", ())])

    def test_keeps_loads_when_another_path_enters_the_alternative(self):
        code = instructions("""
            extern first(value → A)
            extern second(value → A)
            f(value → E, choose → Z, early → CF) clobbers(A) {
                if (early) goto fallback
                if (choose) return first((A = value))
            fallback:
                return second((A = value))
            }
        """)
        self.assertEqual(code.count(("ld", ("a", "e"))), 2)

    def test_zeros_accumulator_only_when_flags_can_change(self):
        self.assertEqual(instructions("A f() clobbers(F) { A = 0 }"), [("xor", ("a",)), ("ret", ())])
        for source in (
            "A f() { A = 0 }",
            "(A, Z) f(flag → Z) clobbers(F) { A = 0; return (A, flag) }",
            "A f(choose → Z) clobbers(F) { A = 0; if (choose) return; return 1 }",
            "f(counter → B, flag → CF) clobbers(AF, B) { repeat (counter) { if (flag) A = 1; A = 0 } }",
            "A f() clobbers(F) { asm { nop }; A = 0 }",
        ):
            with self.subTest(source=source):
                self.assertIn(("ld", ("a", "0")), instructions(source))

    def test_uses_accumulator_to_zero_two_indexed_bytes(self):
        code = instructions("f(ptr → IY) clobbers(AF) { ptr[1] = 0; ptr[2] = 0 }")
        self.assertEqual(code, [("xor", ("a",)), ("ld", ("(iy + 1)", "a")),
                                ("ld", ("(iy + 2)", "a")), ("ret", ())])
        for source in (
            "f(ptr → IY) clobbers(F) { ptr[1] = 0; ptr[2] = 0 }",
            "A f(value → A, ptr → IY) clobbers(F) { ptr[1] = 0; ptr[2] = 0; return value }",
            "CF f(flag → CF, ptr → IY) clobbers(AF) { ptr[1] = 0; ptr[2] = 0; return flag }",
        ):
            with self.subTest(source=source):
                self.assertEqual(instructions(source),
                                 [("ld", ("(iy + 1)", "0")), ("ld", ("(iy + 2)", "0")), ("ret", ())])
