import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError
from exxlang.emit import emit


class IndirectCallTests(unittest.TestCase):
    def test_register_tail_calls(self):
        abi = [("callback.abi", "type A CALLBACK(value → A) clobbers(F)")]
        for register, expected in (
            ("BC", [("push", ("bc",)), ("ret", ())]),
            ("DE", [("push", ("de",)), ("ret", ())]),
            ("HL", [("jp", ("(hl)",))]),
            ("IX", [("jp", ("(ix)",))]),
            ("IY", [("jp", ("(iy)",))]),
        ):
            with self.subTest(register=register):
                source = (f"A run(handler: CALLBACK → {register}, value → A) clobbers(F) "
                          "{ return handler(value) }")
                module = compile_source(source, interfaces=abi)
                self.assertEqual([(ins.mnemonic, ins.operands) for ins in module[0].instructions], expected)
                self.assertFalse(module[0].externals)
                self.assertFalse(module.trampolines)

    def test_tail_call_under_condition_branches_around_indirect_jump(self):
        module = compile_source("type A CALLBACK(value → A)\n"
                                "A run(handler: CALLBACK → IX, value → A, ready → Z) {"
                                " if (ready) return handler(value); return value }")
        branch, jump, label, ret = module[0].instructions
        self.assertEqual(branch.mnemonic, "jr")
        self.assertEqual(branch.operands, ("nz", label.operands[0]))
        self.assertEqual((jump.mnemonic, jump.operands, jump.encoded_size), ("jp", ("(ix)",), 2))
        self.assertEqual(ret.mnemonic, "ret")

    def test_ordinary_calls_share_a_private_trampoline(self):
        abi = [("callback.abi", "type (A, BC?) CALLBACK() clobbers(F)")]
        source = ("""
            (A, BC?) first(handler: CALLBACK → BC) clobbers(F) {
                (A, BC) = handler()
                A += 1
            }
            (A, BC?) second(handler: CALLBACK → BC) clobbers(F) {
                (A, BC) = handler()
            }
        """)
        module = compile_source(source, interfaces=abi)
        stub, = module.trampolines
        for proc in module:
            call = proc.instructions[0]
            self.assertEqual((call.mnemonic, call.operands), ("call", (stub.name,)))
            self.assertFalse(proc.externals)
        self.assertEqual([(ins.mnemonic, ins.operands) for ins in stub.instructions],
                         [("push", ("bc",)), ("ret", ())])
        for target in ("asm", "sjasmplus", "z80asm"):
            with self.subTest(target=target):
                output = emit(module, target)
                self.assertEqual(output.count(f"call {stub.name}"), 2)
                self.assertEqual(output.count(f"{stub.name}:\n"), 1)
                self.assertNotIn(f"PUBLIC {stub.name}", output)
                self.assertNotIn(f"EXTERN {stub.name}", output)

    def test_indirect_call_uses_its_declared_abi(self):
        abi = "type (CF, A, BC?) CALLBACK(value → A) clobbers(DE, F)\n"
        for source, error in (
            ("f(handler: CALLBACK → IX) { handler() }", "expects 1 arguments"),
            ("f(handler: CALLBACK → IX, value → B) { handler(value) }", "expects A, got B"),
            ("A f(handler: CALLBACK → IX, value → A) { A = handler(value) }", "capture the declared locations"),
            ("(CF, A, BC) f(handler: CALLBACK → IX, value → A) clobbers(DE, F) "
             "{ return handler(value) }", "incompatible results"),
            ("(CF, A, BC?) f(handler: CALLBACK → IX, value → A) { return handler(value) }",
             "undeclared clobber"),
            ("f(handler: CALLBACK → A) {}", "a procedure pointer requires"),
            ("A f(handler: CALLBACK → IX) { return handler->field }", "has no structure fields"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, error):
                compile_source(abi + source)
        with self.assertRaisesRegex(ExxError, "procedure types require register parameters"):
            compile_source("type A CALLBACK(value: u8)")

    def test_indirect_address_survives_argument_preparation_and_keep(self):
        with self.assertRaisesRegex(ExxError, "argument preparation overwrites"):
            compile_source("type A CALLBACK(value → B)\n"
                           "A f(handler: CALLBACK → BC) clobbers(BC) { return handler((B = 1)) }")
        with self.assertRaisesRegex(ExxError, "keep restoration would overwrite live IX"):
            compile_source("type A CALLBACK()\n"
                           "A f() { keep(IX) { handler: CALLBACK → IX; handler = ADDRESS; return handler() } }")
        with self.assertRaisesRegex(ExxError, "B, C unavailable"):
            compile_source("type A CALLBACK()\nA f() { handler: CALLBACK → BC; return handler() }")
