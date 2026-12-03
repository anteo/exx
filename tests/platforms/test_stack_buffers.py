import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError


def instructions(source):
    proc = compile_source(source)[-1]
    return [(ins.mnemonic, ins.operands) for ins in proc.instructions if ins.mnemonic != "label"]


class StackBufferTests(unittest.TestCase):
    def test_allocates_odd_size_and_preserves_status_from_call(self):
        code = instructions("""
            const SIZE = 4 + 3
            extern (CF, A) collect(buffer → IX) clobbers(IX, F)
            (CF, A) f() clobbers(F) {
                stack(SIZE, sample → IX) {
                    (CF, A) = collect(sample)
                }
            }
        """)
        self.assertEqual(code, [
            ("push", ("ix",)), ("push", ("af",)), ("ld", ("ix", "-5")),
            ("add", ("ix", "sp")), ("pop", ("af",)), ("ld", ("sp", "ix")),
            ("call", ("collect",)),
            *[("inc", ("sp",))] * 7, ("pop", ("ix",)), ("ret", ()),
        ])

    def test_preserves_flags_on_entry_and_restores_nested_pointers(self):
        code = instructions("""
            extern check(outer → IY, inner → HL, carry → CF)
            CF f(carry → CF) {
                stack(2, outer → IY) {
                    stack(1, inner → HL) {
                        *inner = 1
                        check(outer, inner, carry)
                    }
                    outer[0] = 2
                }
                return carry
            }
        """)
        self.assertIn(("ld", ("sp", "iy")), code)
        self.assertIn(("ld", ("sp", "hl")), code)
        self.assertIn(("ld", ("(iy + 0)", "2")), code)
        self.assertEqual(code[-4:], [("inc", ("sp",)), ("inc", ("sp",)),
                                    ("pop", ("iy",)), ("ret", ())])

    def test_return_call_releases_buffer_after_callee(self):
        code = instructions("""
            extern A collect(buffer → IY) clobbers(IY)
            A f() {
                stack(1, sample → IY) {
                    return collect(sample)
                }
            }
        """)
        self.assertEqual(code[-4:], [("call", ("collect",)), ("inc", ("sp",)),
                                    ("pop", ("iy",)), ("ret", ())])

    def test_break_and_goto_release_buffer_on_exit(self):
        for body in ("while (flag) { stack(2, sample → IX) { break } }",
                     "stack(2, sample → IX) { goto done }; done:"):
            with self.subTest(body=body):
                code = instructions(f"f(flag → Z) {{ {body} }}")
                self.assertEqual(code.count(("inc", ("sp",))), 2)
                self.assertEqual(code.count(("pop", ("ix",))), 1)

    def test_large_stack_buffer_moves_sp_and_preserves_return_values(self):
        code = instructions("""
            extern (CF, A, BC, DE, HL) collect(buffer → IY)
            (CF, A, BC, DE, HL) f() {
                stack(48, sample → IY) { return collect(sample) }
            }
        """)
        tail = code[code.index(("call", ("collect",))) + 1:]
        self.assertEqual(tail, [
            ("push", ("af",)), ("push", ("bc",)), ("push", ("de",)), ("push", ("hl",)),
            ("ld", ("hl", "55")), ("add", ("hl", "sp")), ("ex", ("de", "hl")),
            ("ld", ("hl", "7")), ("add", ("hl", "sp")), ("ld", ("bc", "8")),
            ("lddr", ()), ("inc", ("de",)), ("ex", ("de", "hl")), ("ld", ("sp", "hl")),
            ("pop", ("hl",)), ("pop", ("de",)), ("pop", ("bc",)), ("pop", ("af",)),
            ("pop", ("iy",)), ("ret", ()),
        ])

    def test_rejects_invalid_size_register_and_lifetime(self):
        for source, diagnostic in (
            ("f() { stack(0, sample → IX) {} }", "size must be in"),
            ("f() { stack(65533, sample → IX) {} }", "size must be in"),
            ("f() { stack(UNKNOWN, sample → IX) {} }", "compile-time integer"),
            ("f(size → A) { stack(size, sample → IX) {} }", "compile-time integer"),
            ("f() { stack(7, sample → BC) {} }", "requires HL, IX or IY"),
            ("A f() { stack(1, sample → IX) {}; return sample[0] }", "unknown name sample"),
            ("f() { goto nested; stack(2, sample → IX) { nested: } }", "cannot enter a nested"),
            ("f() { stack(2, sample → IX) { pop(BC) } }", "cannot consume"),
            ("f() { stack(2, sample → IX) { push(HL) } }", "must balance above"),
            ("f(value: u8) frame(IX) { stack(2, sample → IX) {} }", "cannot modify active frame"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, diagnostic):
                instructions(source)
