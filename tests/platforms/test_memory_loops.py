import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError
from exxlang.emit import emit


def instructions(source, **options):
    proc, = compile_source(source, **options)
    return [(ins.mnemonic, ins.operands) for ins in proc.instructions]


class MemoryTests(unittest.TestCase):
    def test_dereference_and_index_limits(self):
        code = instructions("A f(src → DE, dst → HL, idx → IX) clobbers(B) "
                            "{A = *src; *dst = A; B = idx[-128]; idx[126 + 1] = B; return A}")
        self.assertEqual(code, [("ld", ("a", "(de)")), ("ld", ("(hl)", "a")),
                                ("ld", ("b", "(ix - 128)")), ("ld", ("(ix + 127)", "b")), ("ret", ())])
        for statement in ("B = *src", "*src = 1", "A = *A", "A = dst[1]",
                          "A = idx[-129]", "A = idx[128]", "A = idx[B]"):
            with self.subTest(statement=statement), self.assertRaises(ExxError):
                instructions(f"f(src → DE, dst → HL, idx → IX) clobbers(A,B) {{ {statement} }}")
        with self.assertRaisesRegex(ExxError, "D, E unavailable"):
            instructions("A f() {return *DE}")

    def test_word_load_through_hl_preserves_pointer_and_carry(self):
        for pair in ("BC", "DE"):
            with self.subTest(pair=pair):
                high, low = pair.lower()
                code = instructions(f"({pair}, A, CF) f(ptr → HL, carry → CF) "
                                    f"{{ {pair} = *ptr; A = *ptr; return ({pair}, A, carry) }}")
                self.assertEqual(code, [("ld", (low, "(hl)")), ("inc", ("hl",)),
                                        ("ld", (high, "(hl)")), ("dec", ("hl",)),
                                        ("ld", ("a", "(hl)")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "word load through HL needs BC or DE"):
            instructions("HL f(ptr → HL) { HL = *ptr }")
        with self.assertRaisesRegex(ExxError, "H, L unavailable"):
            instructions("BC f() { BC = *HL }")

    def test_indexed_bit_and_address_of(self):
        abi = [("defs.abi", "extern data table_base\nextern data unused\nfield CTX.ptr: u16")]
        procs = compile_source("DE f(ctx: CTX → IY) {ctx[-1]$2 = true; "
                               "DE = &table_base; ctx->ptr = DE; return ctx->ptr}", interfaces=abi)
        self.assertEqual(procs[0].externals, {"table_base"})
        text = emit(procs, "z80asm")
        for line in ("EXTERN table_base", "ld de, table_base", "set 2, (iy - 1)",
                     "ld (iy + CTX_ptr), e", "ld (iy + CTX_ptr + 1), d",
                     "ld e, (iy + CTX_ptr)", "ld d, (iy + CTX_ptr + 1)"):
            self.assertIn(line, text)
        self.assertNotIn("unused", text)

    def test_word_immediate_and_width_checks(self):
        prefix = "field CTX.ptr: u16\n"
        code = instructions(prefix + "f(ctx: CTX → IX) {ctx->ptr = 0x1234}")
        self.assertEqual(code[:2], [("ld", ("(ix + CTX.ptr)", "52")),
                                    ("ld", ("(ix + CTX.ptr + 1)", "18"))])
        for statement in ("A = ctx->ptr", "ctx->ptr = A", "IX = ctx->ptr", "ctx->ptr = 65536",
                          "ctx->byte = DE", "HL = &undeclared"):
            with self.subTest(statement=statement), self.assertRaises(ExxError):
                instructions(prefix + f"f(ctx: CTX → IX, v → DE) clobbers(IX, A, HL) {{ {statement} }}")

    def test_nested_fields_use_the_leaf_type_and_sum_offsets(self):
        abi = [("layout.abi", "field ROOT.sub: NESTED\nfield NESTED.entry: ENTRY\nfield ENTRY.mode: u16")]
        src = "HL f(ctx: ROOT → IX, word → HL) {ctx->sub.entry.mode = word; return ctx->sub.entry.mode}"
        proc, = compile_source(src, interfaces=abi)
        for target, separator in (("asm", "."), ("z80asm", "_")):
            with self.subTest(target=target):
                offset = " + ".join(name.replace(".", separator) for name in
                                    ("ROOT.sub", "NESTED.entry", "ENTRY.mode"))
                output = emit([proc], target)
                self.assertIn(f"    ld (ix + {offset}), l\n    ld (ix + {offset} + 1), h\n", output)
                self.assertIn(f"    ld l, (ix + {offset})\n    ld h, (ix + {offset} + 1)\n", output)

    def test_nested_access_requires_an_embedded_layout(self):
        source = "A f(ctx: ROOT → IY) { return ctx->sub.entry }"
        for prefix in ("", "field ROOT.sub: u16\n"):
            with self.subTest(prefix=prefix), self.assertRaisesRegex(ExxError, "requires a nested layout"):
                instructions(prefix + source)
        with self.assertRaisesRegex(ExxError, "select a member"):
            instructions("field ROOT.sub: ENTRY\nA f(ctx: ROOT → IY) { return ctx->sub }")

    def test_word_field_halves_use_single_byte_loads_and_stores(self):
        source = ("field ROOT.sub: ENTRY\nfield ENTRY.mode: u16\n"
                  "(A, B) f(ctx: ROOT → IX, value → C) {"
                  " A = ctx->sub.mode.lo; B = ctx->sub.mode.hi; ctx->sub.mode.hi = value }")
        proc, = compile_source(source)
        for target, separator in (("asm", "."), ("z80asm", "_")):
            with self.subTest(target=target):
                offset = f"ROOT{separator}sub + ENTRY{separator}mode"
                output = emit([proc], target)
                self.assertIn(f"    ld a, (ix + {offset})\n", output)
                self.assertIn(f"    ld b, (ix + 1 + {offset})\n", output)
                self.assertIn(f"    ld (ix + 1 + {offset}), c\n", output)

    def test_word_field_halves_follow_stack_and_field_types(self):
        layout = "struct ENTRY { lo: u16, hi: u8 }\n"
        code = instructions(layout + "A f(value: ENTRY) frame(IY) clobbers(CF, HF, N) { return value.lo.hi }")
        self.assertIn(("ld", ("a", "(iy + 5)")), code)
        code = instructions(layout + "A f(ptr: ENTRY → IX) { return ptr->hi }")
        self.assertEqual(code, [("ld", ("a", "(ix + 2)")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "read-only"):
            instructions(layout + "f(value: ENTRY) frame(IX) clobbers(CF, HF, N) { value.lo.hi = 0 }")
        with self.assertRaisesRegex(ExxError, "requires a nested layout"):
            instructions(layout + "A f(ptr: ENTRY → IX) { return ptr->hi.lo }")

    def test_zero_extend_byte_into_register_pair(self):
        code = instructions("(HL, CF) f(byte → A, carry → CF) { return (u16(byte), carry) }")
        self.assertEqual(code, [("ld", ("l", "a")), ("ld", ("h", "0")), ("ret", ())])
        code = instructions("HL f(byte → L) { return u16(byte) }")
        self.assertEqual(code, [("ld", ("h", "0")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "L unavailable"):
            instructions("HL f() { HL = u16(L) }")
        with self.assertRaisesRegex(ExxError, "u16 requires a byte register or its alias"):
            instructions("HL f() { HL = u16(1) }")

    def test_zero_extend_byte_in_word_arithmetic(self):
        code = instructions("HL f(byte → A) clobbers(BC, CF, HF, N) "
                            "{ HL = u16(byte) + (BC = OFFSET) }")
        self.assertEqual(code, [("ld", ("bc", "OFFSET")), ("ld", ("l", "a")),
                                ("ld", ("h", "0")), ("add", ("hl", "bc")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "overwrites the left operand"):
            instructions("HL f(byte → B) clobbers(BC, CF, HF, N) "
                         "{ HL = u16(byte) + (BC = OFFSET) }")

    def test_zero_extend_byte_into_word_field(self):
        layout = "struct ENTRY { status: u8, value: u16 }\n"
        code = instructions(layout + "CF f(row: ENTRY → IX, carry → CF, byte → B) "
                            "{ row->value = u16(byte); return carry }")
        self.assertEqual(code, [("ld", ("(ix + 1)", "b")), ("ld", ("(ix + 1 + 1)", "0")),
                                ("ret", ())])
        code = instructions(layout + "A f(row: ENTRY → IX, device: ENTRY → IY) "
                            "{ row->value = u16(A = device->status) }")
        self.assertEqual(code, [("ld", ("a", "(iy + 0)")), ("ld", ("(ix + 1)", "a")),
                                ("ld", ("(ix + 1 + 1)", "0")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "u16 requires a byte register"):
            instructions(layout + "f(row: ENTRY → IX) { row->value = u16(row->status) }")
        with self.assertRaisesRegex(ExxError, "indexed u16 field"):
            instructions(layout + "f(row: ENTRY → IX, byte → A) { row->status = u16(byte) }")

    def test_zero_extend_assignment_checks_register_effects(self):
        layout = "field CTX.word: u16\n"
        with self.assertRaisesRegex(ExxError, "undeclared clobber.*A"):
            instructions(layout + "f(row: CTX → IX) { row->word = u16(A = row->byte) }")
        with self.assertRaisesRegex(ExxError, "overwrites the left operand or destination address"):
            instructions(layout + "extern A read() clobbers(IX)\n"
                         "f(row: CTX → IX) clobbers(A, IX) { row->word = u16(A = read()) }")

    def test_copy_subtract_and_test_register_pairs(self):
        code = instructions("HL f(size → BC, skip → DE) clobbers(A, F) {"
                            "HL = size; HL -= skip; if (!(A = H | L)) return HL; return size }")
        self.assertEqual(code[:7], [
            ("ld", ("h", "b")), ("ld", ("l", "c")), ("or", ("a",)), ("sbc", ("hl", "de")),
            ("ld", ("a", "h")), ("or", ("l",)), ("ret", ("z",)),
        ])
        with self.assertRaisesRegex(ExxError, "undeclared clobber"):
            instructions("HL f(size → HL, skip → DE) { HL -= skip; return HL }")
        with self.assertRaisesRegex(ExxError, "overwrites the right operand"):
            instructions("A f(left → B, right → A) clobbers(F) { A = left | right; return A }")

    def test_copy_index_register_inside_keep(self):
        code = instructions("field DEVICE.kind: u8\nA f(record → HL, current → IY) {"
                            " keep(IY) { device: DEVICE → IY; device = record; A = device->kind } }")
        self.assertEqual(code, [("push", ("iy",)), ("push", ("hl",)), ("pop", ("iy",)),
                                ("ld", ("a", "(iy + DEVICE.kind)")), ("pop", ("iy",)), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "H, L unavailable"):
            instructions("IY f() { IY = HL }")
        with self.assertRaisesRegex(ExxError, "undeclared clobber: IY"):
            instructions("f(record → HL) { IY = record }")

    def test_copy_index_register_in_return_tuple(self):
        code = instructions("(IY, HL, CF) f(src → IX, current → IY, carry → CF) "
                            "{ return (src, current, carry) }")
        self.assertEqual(code, [("push", ("iy",)), ("pop", ("hl",)),
                                ("push", ("ix",)), ("pop", ("iy",)), ("ret", ())])

    def test_interface_conflicts(self):
        for decl in ("field CTX.ptr: u8", "field CTX.ptr: OTHER", "extern data handler",
                     "extern data ix", "extern data exx__reserved"):
            with self.subTest(decl=decl), self.assertRaises(ExxError):
                compile_source(decl, interfaces=[("defs.abi", "extern handler()\nfield CTX.ptr: u16")])


class ForTests(unittest.TestCase):
    def test_initializer_condition_and_step(self):
        code = instructions("""HL f(dst → HL) clobbers(AF, B) {
            for (B = 0; (A = B) < 4; B++) {
                *dst = A
                ++dst
            }
        }""")
        self.assertEqual(code, [
            ("ld", ("b", "0")), ("label", ("exx__f_1",)),
            ("ld", ("a", "b")), ("cp", ("4",)), ("jr", ("nc", "exx__f_2")),
            ("ld", ("(hl)", "a")), ("inc", ("hl",)), ("inc", ("b",)),
            ("jr", ("exx__f_1",)), ("label", ("exx__f_2",)), ("ret", ()),
        ])

    def test_break_restores_kept_registers_and_skips_step(self):
        code = instructions("f() { for (;; ++B) { keep(DE) { E = 3; break } } }")
        self.assertEqual(code, [("push", ("de",)), ("ld", ("e", "3")), ("pop", ("de",)), ("ret", ())])
        self.assertEqual(instructions("f() { for (;;) break }"), [("ret", ())])

    def test_condition_checks_the_first_iteration(self):
        with self.assertRaisesRegex(ExxError, "A unavailable"):
            instructions("A f(ready → Z) { for (; ready;) { A = 1; break } }")


class RepeatTests(unittest.TestCase):
    def test_post_test_loop_preserves_flags(self):
        code = instructions("CF f(c → CF) clobbers(B) {B = 0; repeat (B) {}; return c}")
        self.assertEqual(code, [("ld", ("b", "0")), ("label", ("exx__f_1",)),
                                ("djnz", ("exx__f_1",)), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "B unavailable"):
            instructions("f() clobbers(B) {repeat (B) {}}")
        with self.assertRaisesRegex(ExxError, "undeclared clobber: B"):
            instructions("f(n → B) {repeat (n) {}}")
        with self.assertRaisesRegex(ExxError, "repeat requires B"):
            instructions("f(n → C) {repeat (n) {}}")

    def test_inner_break_and_dataflow(self):
        code = instructions("A f(n → B, ready → Z) clobbers(B) {"
                            "repeat (n) { while (ready) { break }; A = 1; if (ready) break }; return A }")
        loop = next(args[0] for op, args in code if op == "djnz")
        self.assertIn(("label", (loop,)), code)
        self.assertIn(("jr", ("z", "exx__f_2")), code)
        with self.assertRaisesRegex(ExxError, "A unavailable"):
            instructions("A f(n → B, ready → Z) clobbers(B) {repeat (n) {if (ready) break; A = 1}; return A}")
        with self.assertRaisesRegex(ExxError, "enclosing loop"):
            instructions("f() {break}")

    def test_long_repeat_uses_a_local_djnz_and_absolute_back_edge(self):
        body = "HL += 1; " * 130
        code = instructions("f(n → B, p → HL) clobbers(B, HL) {repeat (n) {" + body + "}}")
        self.assertIn(("djnz", ("exx__f_1_again",)), code)
        self.assertIn(("jp", ("exx__f_1",)), code)


class UnrollTests(unittest.TestCase):
    def test_constant_count_and_assembler_directives(self):
        source = """const ROWS = 1 + 2
HL fill(dst → HL, value → A) {
    unroll (ROWS) {
        *dst = value
        ++dst
    }
}"""
        module = compile_source(source)
        self.assertEqual(emit(module, "asm").count("    ld (hl), a\n    inc hl\n"), 3)
        for target, begin, end in (("sjasmplus", "DUP", "EDUP"), ("z80asm", "REPT", "ENDR")):
            with self.subTest(target=target):
                self.assertIn(f"    {begin} 3\n    ld (hl), a\n    inc hl\n    {end}\n", emit(module, target))

    def test_zero_skips_body_and_runtime_or_negative_counts_are_rejected(self):
        self.assertEqual(instructions("f() { unroll (0) { A = 42 } }"), [("ret", ())])
        for count in ("-1", "B", "ASM_COUNT"):
            with self.subTest(count=count), self.assertRaisesRegex(ExxError, "compile-time integer"):
                instructions(f"f(n → B) {{ unroll ({count}) {{}} }}")

    def test_register_flags_and_stack_flow_across_copies(self):
        with self.assertRaisesRegex(ExxError, "A unavailable"):
            compile_source("extern consume(value → A) clobbers(A)\n"
                           "f(value → A) clobbers(A) { unroll (2) { consume(value) } }")
        with self.assertRaisesRegex(ExxError, "Z unavailable"):
            compile_source("extern change_flags() clobbers(F)\n"
                           "f(ready → Z) clobbers(F) { unroll (2) { if (ready) change_flags() } }")
        self.assertEqual(instructions("f(word → BC) { unroll (2) { push(word) } pop(BC); pop(BC) }"),
                         [("push", ("bc",)), ("push", ("bc",)), ("pop", ("bc",)), ("pop", ("bc",)), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "unbalanced stack"):
            instructions("f(word → BC) { unroll (2) { push(word) } pop(BC) }")

    def test_local_labels_are_distinct_and_break_exits_the_expansion(self):
        code = instructions("A f(value → A) clobbers(F) { unroll (2) {"
                            "if (value) goto next; value = 1; next: } }")
        labels = [args[0] for op, args in code if op == "label"]
        self.assertEqual(len(set(labels)), 2)
        code = instructions("A f(value → A, ready → Z) { unroll (2) { if (ready) break; value = 1 } }")
        targets = [args[-1] for op, args in code if op == "jr"]
        self.assertEqual(len(targets), 2)
        self.assertEqual(len(set(targets)), 1)

    def test_branch_size_accounts_for_all_copies(self):
        code = emit(compile_source("f(ptr → HL, ready → Z) clobbers(HL) {"
                                   "if (ready) goto done; unroll (128) { ++ptr }; done: }"), "sjasmplus")
        self.assertIn("    jp z,", code)
        self.assertIn("    DUP 128\n    inc hl\n    EDUP\n", code)
