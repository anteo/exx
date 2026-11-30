import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError
from exxlang.platforms.z80 import FLAGS


def compile_body(signature, body):
    proc, = compile_source(f"{signature} {{ {body} }}", platform="z80")
    return proc.instructions


class BitOperationTests(unittest.TestCase):
    def test_bit_modification_preserves_flags_and_uses_old_byte(self):
        code = compile_body("(B, CF) example(x → B, c → CF)", "x$7 = true; x$0 = false; return (x, c)")
        for ins, mnemonic in zip(code, ("set", "res")):
            self.assertEqual((ins.mnemonic, ins.reads, ins.writes), (mnemonic, {"B"}, {"B"}))
        with self.assertRaisesRegex(ExxError, "B unavailable"):
            compile_body("B example()", "B$0 = 1; return B")

    def test_bit_test_updates_flags_and_preserves_carry(self):
        signature = "CF example(p: HDR → IY, c → CF) clobbers(S, Z, HF, PV, N)"
        plain = compile_body(signature, "if (p->flags$7) return c; return 0")
        self.assertEqual((plain[0].mnemonic, plain[0].reads, plain[0].writes),
                         ("bit", {"IY"}, FLAGS - {"CF"}))
        for condition in ("p->flags$7 == true", "false != p->flags$7", "!(p->flags$7 == 0)"):
            self.assertEqual(compile_body(signature, f"if ({condition}) return c; return 0"), plain)

    def test_mask_precedence_and_complement(self):
        code = compile_body("A example(x → A) clobbers(F)",
                            "x = x & (1 | 2 ^ 7 & 4); x |= 1 << 2 + 1; x = ~x; return x")
        self.assertEqual([(ins.mnemonic, ins.operands) for ins in code],
                         [("and", ("7",)), ("or", ("8",)), ("cpl", ()), ("ret", ())])
        self.assertEqual(code[2].writes, {"A", "HF", "N"})
        masks = compile_body("HL example(x → A) clobbers(A, F)", "x &= ~0x80; return ~0xff")
        self.assertEqual(masks[0].operands, ("127",))
        self.assertEqual(masks[1].operands, ("hl", "65280"))

    def test_shifts_and_rotations(self):
        for operation, mnemonic, needs_carry in (
            ("x <<= 2", "sla", False), ("x >>= 2", "srl", False),
            ("sra(x, 2)", "sra", False),
            ("rlc(x, 2)", "rlc", False), ("rrc(x, 2)", "rrc", False),
            ("rl(x, 2)", "rl", True), ("rr(x, 2)", "rr", True),
        ):
            with self.subTest(operation=operation):
                code = compile_body("D example(x → D, c → CF) clobbers(F)", operation + "; return x")
                self.assertEqual([ins.mnemonic for ins in code], [mnemonic, mnemonic, "ret"])
                self.assertEqual(code[0].reads, {"D", "CF"} if needs_carry else {"D"})
                self.assertEqual(code[0].writes, FLAGS | {"D"})
        zero = compile_body("D example(x → D)", "x >>= 0; return x")
        self.assertEqual([ins.mnemonic for ins in zero], ["ret"])
        word = compile_body("HL example(x → HL) clobbers(CF, HF, N)", "x <<= 1; return x")
        self.assertEqual((word[0].mnemonic, word[0].operands), ("add", ("hl", "hl")))

    def test_word_right_shift_carries_between_bytes(self):
        for pair in ("BC", "DE", "HL"):
            with self.subTest(pair=pair):
                high, low = pair
                signature = f"({pair}, CF) example(x → {pair}) clobbers(S, Z, HF, PV, N)"
                code = compile_body(signature, "x >>= 3; return (x, CF)")
                step = [("srl", (high.lower(),), 2), ("rr", (low.lower(),), 2)]
                self.assertEqual([(ins.mnemonic, ins.operands, ins.encoded_size) for ins in code],
                                 step * 3 + [("ret", (), 1)])
                self.assertEqual(code[0].reads, {high})
                self.assertEqual(code[0].writes, FLAGS | {high})
                self.assertEqual(code[1].reads, {low, "CF"})
                self.assertEqual(code[1].writes, FLAGS | {low})

        alias = compile_body("HL example(x → HL) clobbers(F)", "column → HL; column = x >> 1; return column")
        self.assertEqual([(ins.mnemonic, ins.operands) for ins in alias],
                         [("srl", ("h",)), ("rr", ("l",)), ("ret", ())])
        zero = compile_body("(HL, CF) example(x → HL, carry → CF)", "x >>= 0; return (x, carry)")
        self.assertEqual([ins.mnemonic for ins in zero], ["ret"])

    def test_adc_sbc_effects_and_operands(self):
        for mnemonic in ("adc", "sbc"):
            for dst, src in (("A", "B"), ("HL", "DE")):
                with self.subTest(mnemonic=mnemonic, dst=dst):
                    code = compile_body(f"{dst} example(x → {dst}, y → {src}, c → CF) clobbers(F)",
                                        f"{mnemonic}(x, y); return x")
                    self.assertEqual((code[0].mnemonic, code[0].operands, code[0].reads),
                                     (mnemonic, (dst.lower(), src.lower()), set(dst + src) | {"CF"}))
                    self.assertEqual(code[0].writes, FLAGS | set(dst))
        with self.assertRaisesRegex(ExxError, "CF unavailable"):
            compile_body("A example(x → A) clobbers(F)", "adc(x, 1); return x")

    def test_power_of_two_multiplication(self):
        byte = compile_body("A example(x → A) clobbers(F)", "x *= 4; return x")
        self.assertEqual([(ins.mnemonic, ins.operands, ins.encoded_size) for ins in byte], [
            ("add", ("a", "a"), 1), ("add", ("a", "a"), 1), ("ret", (), 1),
        ])
        self.assertEqual(byte[1].writes, FLAGS | {"A"})

        for product in ("x * (1 << 2)", "4 * x"):
            with self.subTest(product=product):
                code = compile_body("A example(x → B) clobbers(F)", f"A = {product}")
                self.assertEqual([(ins.mnemonic, ins.operands) for ins in code], [
                    ("ld", ("a", "b")), ("add", ("a", "a")), ("add", ("a", "a")), ("ret", ()),
                ])

        word = compile_body("HL example(x → A) clobbers(DE, CF, HF, N)",
                            "HL = (DE = u16(x)) * 4; HL += DE")
        self.assertEqual([ins.operands for ins in word if ins.mnemonic == "add"], [
            ("hl", "hl"), ("hl", "hl"), ("hl", "de"),
        ])
        identity = compile_body("A example(x → A)", "x *= 1; return x")
        self.assertEqual([ins.mnemonic for ins in identity], ["ret"])

    def test_multiplication_constants_and_invalid_runtime_factors(self):
        folded = compile_body("A example()", "return 1 + 3 * 5")
        self.assertEqual((folded[0].mnemonic, folded[0].operands), ("ld", ("a", "16")))
        indirect = compile_body("A example(ptr → HL) clobbers(F)", "A = *ptr * 2")
        self.assertEqual([(ins.mnemonic, ins.operands) for ins in indirect], [
            ("ld", ("a", "(hl)")), ("add", ("a", "a")), ("ret", ()),
        ])
        for factor in ("0", "-4", "3", "B"):
            with self.subTest(factor=factor), self.assertRaisesRegex(ExxError, "known power-of-two factor"):
                compile_body("A example(x → A, y → B) clobbers(F)", f"x *= {factor}")
        with self.assertRaisesRegex(ExxError, "requires A, HL, IX or IY"):
            compile_body("B example(x → B) clobbers(F)", "x *= 2")

    def test_single_byte_accumulator_rotations_keep_status_flags(self):
        for mnemonic in ("rlca", "rrca", "rla", "rra"):
            with self.subTest(mnemonic=mnemonic):
                signature = "(A, CF, S, Z, PV) example(A → A, c → CF, sign → S, zero → Z, parity → PV) clobbers(HF, N)"
                ins, ret = compile_body(signature, f"{mnemonic}()")
                self.assertEqual((ins.mnemonic, ins.operands, ins.encoded_size), (mnemonic, (), 1))
                self.assertEqual(ins.reads, {"A", "CF"} if mnemonic in ("rla", "rra") else {"A"})
                self.assertEqual(ins.writes, {"A", "CF", "HF", "N"})
                self.assertEqual(ret.mnemonic, "ret")
                for count, repeats in (("1", 1), ("1 + 2", 3), ("0", 0)):
                    code = compile_body(signature, f"{mnemonic}({count})")
                    self.assertEqual(code, (ins,) * repeats + (ret,))
                for count in ("A", "-1", "256"):
                    with self.assertRaisesRegex(ExxError, "must be a known integer in 0..255"):
                        compile_body(signature, f"{mnemonic}({count})")
                with self.assertRaisesRegex(ExxError, "expects an optional rotation count"):
                    compile_body(signature, f"{mnemonic}(1, 2)")
        with self.assertRaisesRegex(ExxError, "CF unavailable"):
            compile_body("A example(A → A) clobbers(CF, HF, N)", "rra(3)")
        self.assertEqual([ins.mnemonic for ins in compile_body("example()", "rra(0)")], ["ret"])

    def test_decimal_adjust_reads_arithmetic_flags_and_preserves_n(self):
        signature = "(A, N) example(A → A, carry → CF, half → HF, subtract → N) clobbers(S, Z, PV, CF, HF)"
        ins, _ = compile_body(signature, "daa(); return (A, subtract)")
        self.assertEqual((ins.mnemonic, ins.operands, ins.encoded_size), ("daa", (), 1))
        self.assertEqual(ins.reads, {"A", "CF", "HF", "N"})
        self.assertEqual(ins.writes, {"A"} | (FLAGS - {"N"}))
        with self.assertRaisesRegex(ExxError, "CF, HF, N unavailable"):
            compile_body("A example(A → A) clobbers(F)", "daa()")
        with self.assertRaisesRegex(ExxError, "takes no operands"):
            compile_body(signature, "daa(A)")

    def test_carry_inversion_and_accumulator_negation(self):
        ins, _ = compile_body("CF example(c → CF) clobbers(HF, N)", "CF = !c")
        self.assertEqual((ins.mnemonic, ins.operands, ins.encoded_size), ("ccf", (), 1))
        self.assertEqual(ins.reads, {"CF"})
        self.assertEqual(ins.writes, {"CF", "HF", "N"})
        with self.assertRaisesRegex(ExxError, "CF unavailable"):
            compile_body("CF example() clobbers(HF, N)", "CF = !CF")
        ins, _ = compile_body("A example(value → A) clobbers(F)", "value = -value; return value")
        self.assertEqual((ins.mnemonic, ins.operands, ins.encoded_size), ("neg", (), 2))
        self.assertEqual(ins.reads, {"A"})
        self.assertEqual(ins.writes, FLAGS | {"A"})

    def test_memory_increment_and_decrement(self):
        for address, body, operands, size, reads in (
            ("p → HL", "++*p; (*p)--", "(hl)", 1, {"H", "L"}),
            ("p: HDR → IY", "++p->count; --p->count", "(iy + HDR.count)", 3, {"IY"}),
            ("p → IX", "p[2]++; --p[2]", "(ix + 2)", 3, {"IX"}),
        ):
            with self.subTest(address=address):
                signature = f"CF example({address}, carry → CF) clobbers(S, Z, PV, HF, N)"
                inc, dec, _ = compile_body(signature, body + "; return carry")
                for ins, mnemonic in ((inc, "inc"), (dec, "dec")):
                    self.assertEqual((ins.mnemonic, ins.operands, ins.encoded_size), (mnemonic, (operands,), size))
                    self.assertEqual(ins.reads, reads)
                    self.assertEqual(ins.writes, FLAGS - {"CF"})
        with self.assertRaisesRegex(ExxError, "cannot apply"):
            compile_body("example(p → DE) clobbers(F)", "++*p")
        with self.assertRaisesRegex(ExxError, "cannot apply"):
            compile_source("field HDR.count: u16\nexample(p: HDR → IX) clobbers(F) { --p->count }")
        with self.assertRaisesRegex(ExxError, "read-only"):
            compile_body("example(value: u8) frame(IX) clobbers(F)", "++value")

    def test_rejects_unsupported_forms(self):
        for statement in ("A$8 = 1", "A$B = true", "A$2 = 2", "HL$2 = true",
                          "sra(HL)", "B <<= -1", "B >>= A", "rlc(B, 256)",
                          "B = ~B", "B = -B", "A = !A", "sbc(DE, HL)"):
            with self.subTest(statement=statement), self.assertRaises(ExxError):
                compile_body("example(a → A, b → B, p → HL) clobbers(A, B, HL, F)", statement)
