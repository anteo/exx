import unittest

from exxlang.compiler import compile_source


def jumps(source):
    return [ins.mnemonic for proc in compile_source(source) for ins in proc.instructions
            if ins.mnemonic in ("jr", "jp", "djnz")]


class BranchLayoutTests(unittest.TestCase):
    def test_forward_limit_with_prefixed_and_single_byte_instructions(self):
        # LD (IX+d),n is four bytes and INC HL is one.
        body = "p[1] = 3; " * 31 + "HL += 1; " * 3
        for extra, expected in (("", "jr"), ("HL += 1", "jp")):
            src = "f(p → IX, h → HL, flag → CF) clobbers(HL) { if (flag) {" + body + extra + "} }"
            self.assertEqual(jumps(src), [expected])

    def test_backward_limit_and_cascading_widening(self):
        # +126 forward, -128 backward. One extra INC forces the backward JP,
        # which in turn pushes the forward displacement from +127 to +128.
        for count, expected in ((124, ["jr", "jr"]), (125, ["jp", "jp"])):
            src = "f(flag → Z, h → HL) clobbers(HL) { while (flag) {" + "HL += 1; " * count + "} }"
            self.assertEqual(jumps(src), expected)

    def test_repeat_boundary(self):
        for count, expected in ((126, ["djnz"]), (127, ["djnz", "jr", "jp"])):
            src = "f(n → B, h → HL) clobbers(B, HL) { repeat(n) {" + "HL += 1; " * count + "} }"
            self.assertEqual(jumps(src), expected)

    def test_condition_codes(self):
        for flag in ("Z", "CF", "S", "PV"):
            for negate in ("", "!"):
                with self.subTest(flag=flag, negate=negate):
                    src = f"A f(flag → {flag}) {{ if ({negate}flag) return 1; return 2 }}"
                    self.assertEqual(jumps(src), ["jr" if flag in ("Z", "CF") else "jp"])

    def test_module_boundaries_and_opaque_assembly(self):
        caller = "f() { return g() }\n"
        self.assertEqual(jumps(caller + "g() {}"), [])
        self.assertEqual(jumps(caller + "data gap: u8 = 0\ng() {}"), ["jr"])
        self.assertEqual(jumps(caller + "origin 0x8000\ng() {}"), ["jp"])
        self.assertEqual(jumps("g() {}\n" + caller), ["jr"])
        self.assertEqual(jumps(caller + "extern g()"), ["jp"])
        self.assertEqual(jumps(caller + "asm { nop }\ng() {}"), ["jp"])
        self.assertEqual(jumps("f(flag → Z) { if (flag) { asm { nop } }; return g() }\ng() {}"),
                         ["jp"])

    def test_identical_guarded_returns_share_the_lowered_exit(self):
        proc, = compile_source("""
            (CF, A) f(flag → Z, other → S) clobbers(F) {
                if (flag) return (0, 0)
                if (other) return (0, 1)
                return (0, 0)
            }
        """)
        code = proc.instructions
        self.assertEqual(sum(ins.mnemonic == "ret" for ins in code), 2)
        branch = code[0]
        self.assertEqual((branch.mnemonic, branch.operands[0]), ("jr", "z"))
        anchor = next(i for i, ins in enumerate(code)
                      if ins.mnemonic == "label" and ins.operands == (branch.operands[1],))
        self.assertEqual([ins.mnemonic for ins in code[anchor + 1:]], ["xor", "ret"])

    def test_three_byte_exit_is_shared_only_when_a_short_jump_is_proven(self):
        for count, copies in ((1, 1), (128, 2)):
            source = ("A f(flag → Z, p → HL) clobbers(HL) { if (flag) { A = 2; return 1 }; "
                      + "HL += 1; " * count + "return 1 }")
            proc, = compile_source(source)
            self.assertEqual(sum(ins.mnemonic == "ld" and ins.operands == ("a", "1")
                                 for ins in proc.instructions), copies)

    def test_different_restorations_and_opaque_regions_keep_their_returns(self):
        for body in ("keep(BC) { if (flag) return (0, 0) }; return (0, 0)",
                     "if (flag) return (0, 0); asm { nop }; return (0, 0)"):
            with self.subTest(body=body):
                proc, = compile_source(f"(CF, A) f(flag → Z) clobbers(F) {{ {body} }}")
                self.assertEqual(sum(ins.mnemonic == "ret" for ins in proc.instructions), 2)

    def test_short_jump_layout_includes_static_data(self):
        words = "".join(f"data word_{i}: u16 = 0\n" for i in range(63))
        for byte_count, expected in ((1, "jr"), (2, "jp")):
            extra = "".join(f"data byte_{i}: u8 = 0\n" for i in range(byte_count))
            self.assertEqual(jumps("f() { return g() }\n" + words + extra + "g() {}"), [expected])
