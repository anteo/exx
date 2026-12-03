import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError
from exxlang.emit import emit


class MacroCallTests(unittest.TestCase):
    def test_imported_macros_use_implicit_and_explicit_operands(self):
        abi = """extern A rom_byte(index → D) clobbers(F) via ROM_FAR_CALL
extern A rtc_byte(index → D) clobbers(F)
    via RST8_CALL(RST8_RTC_READ)
"""
        source = """A read() clobbers(D, F) {
    A = rom_byte((D = 12))
    return rtc_byte(D)
}
"""
        module = compile_source(source, interfaces=[("rtc.abi", abi)])
        for target in ("asm", "sjasmplus", "z80asm"):
            with self.subTest(target=target):
                assembly = emit(module, target)
                self.assertIn("    ROM_FAR_CALL rom_byte\n    RST8_CALL RST8_RTC_READ\n    ret\n", assembly)
                self.assertNotIn("EXTERN rom_byte", assembly)
                self.assertNotIn("EXTERN rtc_byte", assembly)

    def test_macro_size_is_unknown_to_branch_selection(self):
        source = """extern update() via UPDATE()
poll(ready → Z) { if (ready) update() }
"""
        assembly = emit(compile_source(source), "sjasmplus")
        self.assertIn("    jp nz, exx__poll_", assembly)
        self.assertIn("    UPDATE\n", assembly)

    def test_imported_rst8_macro_loads_an_omitted_register_argument(self):
        abi = "extern (CF, A, DE) rst8_con_write(buffer → HL, limit → DE = 0) via RST8_CALL(RST8_CON_WRITE)"
        source = """(CF, A, DE) print_text(buffer → HL) {
    return rst8_con_write(buffer)
}
(CF, A, DE) print_bounded(buffer → HL, length → DE) {
    return rst8_con_write(buffer, length)
}
"""
        assembly = emit(compile_source(source, interfaces=[("console.abi", abi)]), "sjasmplus")
        self.assertIn("print_text:\n    ld de, 0\n    RST8_CALL RST8_CON_WRITE\n    ret\n", assembly)
        self.assertIn("print_bounded:\n    RST8_CALL RST8_CON_WRITE\n    ret\n", assembly)

    def test_imported_macro_uses_assembler_constants_in_defaults(self):
        abi = """extern (CF, A, DE) write_text(buffer → HL, limit → DE = DEFAULT_LIMIT + 1,
    mode → A = DEFAULT_MODE) via WRITE_TEXT()
"""
        source = """(CF, A, DE) print_text(buffer → HL, DEFAULT_MODE → B) {
    return write_text(buffer)
}
(CF, A, DE) print_bounded(buffer → HL, limit → DE, mode → A) {
    return write_text(buffer, limit, mode)
}
"""
        module = compile_source(source, interfaces=[("console.abi", abi)])
        for target in ("asm", "sjasmplus", "z80asm"):
            with self.subTest(target=target):
                assembly = emit(module, target)
                self.assertIn("    ld de, 0 + (DEFAULT_LIMIT + 1)\n    ld a, DEFAULT_MODE\n    WRITE_TEXT\n", assembly)
                self.assertIn("print_bounded:\n    WRITE_TEXT\n    ret\n", assembly)

    def test_macro_calls_check_inputs_outputs_and_clobbers(self):
        declaration = "extern A fetch(index → D) clobbers(BC) via FETCH(rom.target, 8)\n"
        for source, message in (
            ("A read(index → E) clobbers(BC) { A = fetch(index) }", "index expects D"),
            ("E read(index → D) clobbers(BC) { E = fetch(index) }", "capture the declared locations"),
            ("A read(index → D) { A = fetch(index) }", "undeclared clobber"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, message):
                compile_source(declaration + source)
        module = compile_source(declaration + "A read(index → D) clobbers(BC) { return fetch(index) }")
        self.assertIn("    FETCH rom.target, 8\n", emit(module, "z80asm"))

    def test_only_external_declarations_can_bind_macros(self):
        for source in ("read() via MACRO {}", "type read() via MACRO"):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, "via belongs on an extern"):
                compile_source(source)
        with self.assertRaisesRegex(ExxError, "incompatible ABI"):
            compile_source("extern read() via MACRO(1)\nextern read() via MACRO(2)")
