from textwrap import dedent
import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError


def compile_text(source):
    return compile_source(dedent(source).lstrip("\n"))


def instructions(procedure):
    return [(item.mnemonic, item.operands) for item in procedure.instructions]


class CompilerTests(unittest.TestCase):
    def test_pair_alias_bytes_are_physical_register_operands(self):
        for pair, high, low in (("BC", "b", "c"), ("DE", "d", "e"), ("HL", "h", "l")):
            with self.subTest(pair=pair):
                proc, = compile_text(f"""
                    (A, {pair}) copy_high(value → {pair}) {{
                        addr → {pair}
                        A = value.hi
                        addr.lo = A
                    }}
                """)
                self.assertEqual(instructions(proc), [
                    ("ld", ("a", high)), ("ld", (low, "a")), ("ret", ()),
                ])

    def test_pairs_without_byte_registers_reject_half_access(self):
        for register in ("A", "AF", "IX", "IY"):
            with self.subTest(register=register), self.assertRaisesRegex(ExxError, "has no addressable"):
                compile_text(f"A read(addr → {register}) {{ return addr.lo }}")

    def test_lo_and_hi_can_still_be_structure_fields(self):
        stack, pointer, offset = compile_text("""
            struct BYTES { lo: u8; hi: u8 }
            A read_stack(value: BYTES) frame(IY) { return value.lo }
            A read_pointer(value: BYTES → IX) { return value->hi }
            A read_offset() { return BYTES.hi }
        """)
        self.assertIn(("ld", ("a", "(iy + 4)")), instructions(stack))
        self.assertIn(("ld", ("a", "(ix + 1)")), instructions(pointer))
        self.assertIn(("ld", ("a", "1")), instructions(offset))

    def test_do_while_branches_directly_on_flags_from_the_body(self):
        proc, = compile_text("""
            extern data __console_x: u8
            extern put_cell(character → A) clobbers(AF, BC, DE, HL)

            tab() clobbers(AF, BC, DE, HL) {
                do {
                    A = 0x20
                    put_cell(A)
                    A = __console_x
                    A &= 7
                } while (!Z)
            }
        """)
        self.assertEqual(instructions(proc), [
            ("label", ("exx__tab_1",)),
            ("ld", ("a", "32")),
            ("call", ("put_cell",)),
            ("ld", ("a", "(__console_x)")),
            ("and", ("7",)),
            ("jr", ("nz", "exx__tab_1")),
            ("ret", ()),
        ])

    def test_break_from_do_while_restores_keep_and_skips_the_condition(self):
        proc, = compile_text("""
            B read(input → B) {
                do {
                    keep(BC) {
                        B = 1
                        break
                    }
                }
                while (!Z);
            }
        """)
        self.assertEqual(instructions(proc), [
            ("push", ("bc",)), ("ld", ("b", "1")), ("pop", ("bc",)), ("ret", ()),
        ])

    def test_unmodelled_registers_cannot_be_used_as_symbolic_immediates(self):
        for name in ("I", "R", "IXH", "IYL"):
            with self.subTest(name=name), self.assertRaisesRegex(ExxError, "unsupported Z80 register"):
                compile_text(f"A read() {{ return {name} }}")

    def test_parenthesized_load_in_condition_matches_explicit_load(self):
        for control in ("if", "while"):
            start = "A pick(ctx: CTX → IX) clobbers(F) { value → A; "
            end = " return 1; return 0 }"
            compact, = compile_text(start + control + " ((value = ctx->action) == ACTION)" + end)
            explicit, = compile_text(start + "value = ctx->action; " + control + " (value == ACTION)" + end)
            self.assertEqual(compact.instructions, explicit.instructions)
        with self.assertRaises(ExxError):
            compile_text("A pick(x → B) clobbers(F) { if (A = x) return 1; return 0 }")

    def test_short_circuit_can_skip_assignment(self):
        for op in ("&&", "||"):
            with self.subTest(op=op), self.assertRaisesRegex(ExxError, "A unavailable"):
                compile_text(f"A pick(flag → Z) clobbers(F) {{ if (flag {op} (A = 1)) {{}}; return A }}")

    def test_comparison_preserves_left_operand(self):
        with self.assertRaisesRegex(ExxError, "overwrites the left operand"):
            compile_text("pick(a → A, b → B) clobbers(A, F) { if (a == (a = b)) return }")

    def test_prefix_and_postfix_updates_order_the_load_in_a_comparison(self):
        for op, mnemonic in (("++", "inc"), ("--", "dec")):
            for expr, prefix in ((f"{op}column", True), (f"column{op}", False)):
                with self.subTest(expr=expr):
                    proc, = compile_text(f"""
                        (CF, BC) next(cursor → BC, columns → E) clobbers(A, F) {{
                            column → C
                            if ((A = {expr}) < columns) return (CF, cursor)
                            column = 0
                            return (CF, cursor)
                        }}
                    """)
                    update = (mnemonic, ("c",))
                    load = ("ld", ("a", "c"))
                    expected = [update, load] if prefix else [load, update]
                    self.assertEqual(instructions(proc)[:4], expected + [("cp", ("e",)), ("ret", ("c",))])

    def test_updates_preserve_carry_and_handle_byte_and_word_registers(self):
        proc, = compile_text("""
            (A, HL, CF) step(byte → A, word → HL, carry → CF) clobbers(S, Z, HF, PV, N) {
                ++byte
                word--
                return (byte, word, carry)
            }
        """)
        self.assertEqual(instructions(proc), [("inc", ("a",)), ("dec", ("hl",)), ("ret", ())])

    def test_updates_require_registers_and_preserve_live_operands(self):
        for source, diagnostic in (
            ("f() { ++1 }", "requires a register or an addressable byte"),
            ("A f(p → HL) clobbers(F) { A = (*p)++ }", "requires a register when used as a value"),
            ("A f(p → HL) clobbers(F) { A = ++*p }", "requires a register when used as a value"),
            ("A f(a → A) clobbers(F) { a = a++; return a }", "requires a separate register"),
            ("f(a → A, b → B) clobbers(B, F) { if (a < b++) return }", "separate register"),
            ("A f(a → A) clobbers(F) { a = a + ++a; return a }", "overwrites the left operand"),
            ("f(a → A) clobbers(F) { ++a }", "clobber"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, diagnostic):
                compile_text(source)

    def test_arithmetic_assignments_use_the_explicit_registers(self):
        proc, = compile_text("""
            (IY, DE) adjust(base → IY) clobbers(CF, HF, N) {
                base += (DE = OFFSET + RST8_DATA_OFF)
                return (base, DE)
            }
        """)
        self.assertEqual(instructions(proc), [
            ("ld", ("de", "0 + (OFFSET + RST8_DATA_OFF)")),
            ("add", ("iy", "de")), ("ret", ()),
        ])
        proc, = compile_text("A f() clobbers(B, F) { A = (A = 1) + (B = 2); return A }")
        self.assertEqual(instructions(proc), [
            ("ld", ("a", "1")), ("ld", ("b", "2")), ("add", ("a", "b")), ("ret", ()),
        ])

    def test_nested_arithmetic_assignment_preserves_inputs_and_addresses(self):
        for source in (
            "HL f(base → HL) clobbers(F) { base += (HL = 2); return HL }",
            "f(base → IX) clobbers(IX) { base[0] = (IX = 1) }",
            "A f(value → A) clobbers(F) { A = value - (A = 1); return A }",
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, "overwrites the left operand"):
                compile_text(source)

    def test_forward_and_backward_goto_use_local_branches(self):
        proc, = compile_text("""
            A f(ready → Z) {
            again:
                if (ready) goto again
                goto done
                A = 2
            done:
                return 1
            }
        """)
        self.assertEqual(instructions(proc), [
            ("label", ("exx__f_1",)), ("jr", ("z", "exx__f_1")),
            ("ld", ("a", "1")), ("ret", ()),
        ])

    def test_goto_unwinds_keep_blocks(self):
        proc, = compile_text("""
            f() {
                keep(BC) {
                    B = 1
                    keep(DE) {
                        D = 2
                        goto done
                    }
                }
            done:
                return
            }
        """)
        self.assertEqual(instructions(proc), [
            ("push", ("bc",)), ("ld", ("b", "1")), ("push", ("de",)), ("ld", ("d", "2")),
            ("pop", ("de",)), ("pop", ("bc",)), ("ret", ()),
        ])

    def test_goto_checks_scope_and_flow_at_its_target(self):
        for source, diagnostic in (
            ("f() { goto absent }\nabsent() {}", "unknown label"),
            ("f() { here: here: return }", "duplicate label"),
            ("f() { goto inside; keep(BC) { inside: B = 1 } }", "cannot enter"),
            ("A f(flag → CF) { if (flag) goto done; A = 1; done: return A }", "A unavailable"),
            ("f(flag → CF) { if (flag) goto done; push(BC); done: return }", "different stack depths"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, diagnostic):
                compile_text(source)

    def test_assembler_expression_remains_an_immediate(self):
        proc, = compile_text("A value() { return OFFSET + 1 }")
        self.assertEqual(instructions(proc)[0], ("ld", ("a", "0 + (OFFSET + 1)")))

    def test_stack_pointer_cannot_be_transferred_by_call_contract(self):
        with self.assertRaisesRegex(ExxError, "SP is reserved"):
            compile_text("extern unsafe() clobbers(SP)")

    def test_capture_uses_physical_locations_without_moves(self):
        procedure, = compile_text("""
            extern (A, HL, DE) read(source → E)
            (A, HL, DE) example(source → E) {
                (status, cursor, remaining) → (A, HL, DE)
                (status, cursor, remaining) = read(source)
                return (status, cursor, remaining)
            }
        """)
        self.assertEqual(instructions(procedure), [("call", ("read",)), ("ret", ())])
        self.assertEqual(procedure.externals, {"read"})

    def test_capture_requires_all_results_in_abi_order(self):
        for capture in ("A", "(A, HL)", "(A, DE, HL)"):
            with self.subTest(capture=capture):
                with self.assertRaisesRegex(ExxError, r"read returns \(A, HL, DE\)"):
                    compile_text(f"""
                        extern (A, HL, DE) read()
                        (A, HL, DE) example() {{
                            {capture} = read()
                            return (A, HL, DE)
                        }}
                    """)

    def test_try_block_filters_calls_by_guaranteed_results(self):
        proc, = compile_text("""
            extern (CF, A) clear()
            extern (CF, A?) probe()
            extern (CF, A, DE) write()
            (CF, A) draw() clobbers(DE) {
                try(CF, A) {
                    A = clear()
                    probe()
                    write()
                }
                A = 7
            }
        """)
        assembly = instructions(proc)
        for name in ("clear", "write"):
            self.assertEqual(assembly[assembly.index(("call", (name,))) + 1], ("ret", ("c",)))
        self.assertEqual(assembly[assembly.index(("call", ("probe",))) + 1], ("call", ("write",)))

    def test_checked_calls_accept_full_capture_or_omit_carry(self):
        for target in ("A", "(CF, A)"):
            with self.subTest(target=target):
                proc, = compile_text("extern (CF, A) clear()\n"
                                     f"(CF, A) draw() {{ {target} = try(CF) clear(); A = 7 }}")
                self.assertIn(("ret", ("c",)), instructions(proc))

    def test_explicit_try_rejects_missing_or_optional_results(self):
        for results in ("CF", "(CF, A?)"):
            with self.subTest(results=results), self.assertRaisesRegex(ExxError, "does not guarantee try results: A"):
                compile_text(f"extern {results} clear()\n(CF, A) draw() {{ try(CF, A) clear() }}")

    def test_try_else_requires_cleanup_to_preserve_the_error_contract(self):
        with self.assertRaisesRegex(ExxError, "keep restoration would overwrite live A"):
            compile_text("""
                extern (CF, A) clear()
                BC draw() clobbers(AF) {
                    try(CF, A) { keep(AF) { clear() } }
                    else return u16(A)
                    return 0
                }
            """)

    def test_empty_try_else_continues_after_the_handler(self):
        proc, = compile_text("""
            extern (CF, A) clear()
            A draw() clobbers(F) {
                try(CF, A) { clear(); A = 7 } else {}
                A |= 0x80
            }
        """)
        self.assertIn(("or", ("128",)), instructions(proc))

    def test_try_inside_keep_unwinds_the_error_path(self):
        proc, = compile_text("""
            extern (CF, A) clear() clobbers(BC, F)
            (CF, A) draw() clobbers(F) {
                keep(BC) { try(CF, A) clear() }
                A = 7
            }
        """)
        assembly = instructions(proc)
        call = assembly.index(("call", ("clear",)))
        self.assertEqual(assembly[call + 1:call + 3], [("pop", ("bc",)), ("ret", ("c",))])
        self.assertEqual(assembly.count(("pop", ("bc",))), 1)
        with self.assertRaisesRegex(ExxError, "keep restoration would overwrite live A"):
            compile_text("extern (CF, A) clear()\n(CF, A) draw() { keep(AF) { try(CF, A) clear() }; return (0, 7) }")

    def test_try_keeps_cleanup_separate_when_success_still_has_work(self):
        proc, = compile_text("""
            extern (CF, A) clear() clobbers(BC, F)
            (CF, A) draw() clobbers(F) {
                try(CF, A) {
                    keep(BC) {
                        clear()
                        B = 7
                    }
                } else return
                A = 5
            }
        """)
        assembly = instructions(proc)
        self.assertEqual(assembly.count(("pop", ("bc",))), 2)
        load_b = assembly.index(("ld", ("b", "7")))
        self.assertEqual(assembly[load_b + 1], ("pop", ("bc",)))

    def test_calls_require_explicit_argument_register_moves(self):
        with self.assertRaisesRegex(ExxError, "source expects E, got D"):
            compile_text("""
                extern advance(source → E)
                example(source → D) {
                    advance(source)
                }
            """)

        procedure, = compile_text("""
            extern advance(source → E)
            example(source → D) clobbers(E) {
                E = source
                advance(E)
            }
        """)
        self.assertEqual(instructions(procedure), [
            ("ld", ("e", "d")), ("call", ("advance",)), ("ret", ()),
        ])

    def test_inline_call_assignments_fill_register_pairs_byte_by_byte(self):
        proc, = compile_text("""
            extern display(mode → HL, pages → DE, windows → BC)
            draw() clobbers(HL, DE, BC) {
                display(HL = 0, D = 5, E = 0, C = 255, B = C)
            }
        """)
        self.assertEqual(instructions(proc), [
            ("ld", ("hl", "0")), ("ld", ("d", "5")), ("ld", ("e", "0")),
            ("ld", ("c", "255")), ("ld", ("b", "c")),
            ("call", ("display",)), ("ret", ()),
        ])

    def test_omitted_register_arguments_load_defaults_and_explicit_arguments_win(self):
        _, caller = compile_text("""
            const DEFAULT_LIMIT = 1 << 8
            sample(buffer → HL, limit → DE = DEFAULT_LIMIT, mode → B = 2) {}
            caller(buffer → HL) clobbers(DE, B) {
                sample(buffer)
                sample(buffer, DE = 3, B = 4)
            }
        """)
        self.assertEqual(instructions(caller), [
            ("ld", ("de", "256")), ("ld", ("b", "2")), ("call", ("sample",)),
            ("ld", ("de", "3")), ("ld", ("b", "4")), ("call", ("sample",)), ("ret", ()),
        ])

    def test_default_invalidates_a_caller_alias_relocated_to_its_register(self):
        with self.assertRaisesRegex(ExxError, "register alias value is stale in DE"):
            compile_text("""
                extern sample(limit → DE = 7)
                HL caller(value → HL) clobbers(DE) {
                    DE ← value
                    sample()
                    return value
                }
            """)

    def test_parameter_default_diagnostics(self):
        for source, diagnostic in (
            ("extern sample(limit → DE = 0, buffer → HL)", "required parameter buffer follows"),
            ("extern sample(limit: u16 = 0)", "require an untyped data register"),
            ("extern sample(limit → DE = HL)", "must be a constant expression"),
            ("extern sample(buffer → HL, limit → DE = buffer)", "must be a constant expression"),
            ("extern sample(limit → D = 256)", "does not fit in 8 bits"),
            ("type HANDLER(limit → DE = 0)", "procedure types cannot declare parameter defaults"),
            ("extern sample(buffer → HL, limit → DE = 0)\nf() { sample() }", "missing required argument buffer"),
            ("extern sample(limit → DE = 0)\nf() { sample(DE, A) }", "expects at most 1 arguments"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, diagnostic):
                compile_text(source)

    def test_register_pair_supplies_two_adjacent_byte_parameters(self):
        proc, = compile_text("""
            extern display(page0 → D, page1 → E, windows → BC, mode → HL)
            draw(pages → DE, mode → HL) clobbers(BC) {
                display(pages, B = 1, C = 255, mode)
            }
        """)
        self.assertEqual(instructions(proc), [
            ("ld", ("b", "1")), ("ld", ("c", "255")),
            ("call", ("display",)), ("ret", ()),
        ])

    def test_call_pair_preparation_requires_both_bytes_and_preserves_ready_bytes(self):
        for arguments, diagnostic in (
            ("D = 1", "requires an adjacent assignment to E"),
            ("D = 1, D = 2", "requires an adjacent assignment to E"),
            ("D = 1, E = ++D", "argument preparation overwrites a register argument: D"),
        ):
            with self.subTest(arguments=arguments), self.assertRaisesRegex(ExxError, diagnostic):
                compile_text(f"extern draw(pages → DE)\nf() clobbers(DE, F) {{ draw({arguments}) }}")

    def test_packed_register_argument_is_protected_from_other_loads(self):
        with self.assertRaisesRegex(ExxError, "argument preparation overwrites a register argument: E"):
            compile_text("""
                extern display(mode → A, page0 → D, page1 → E)
                draw(pages → DE) clobbers(A, E, F) { display(A = ++E, pages) }
            """)

    def test_input_register_and_flag_are_separate_locations(self):
        procedure, = compile_text("""
            (C, CF) example(byte → C, carry → CF) {
                return (byte, carry)
            }
        """)
        self.assertEqual(instructions(procedure), [("ret", ())])

    def test_any_clobber_contract_preserves_declared_call_results(self):
        compile_text("""
            extern BC wrapped() clobbers(any)
            BC entry() clobbers(any) {
                IX = 3
                exx()
                BC = wrapped()
                return BC
            }
        """)
        with self.assertRaisesRegex(ExxError, "A unavailable"):
            compile_text("extern wrapped() clobbers(any)\n"
                         "A entry(value → A) clobbers(any) { wrapped(); return value }")

    def test_any_clobber_contract_still_checks_results_and_stack(self):
        for source, diagnostic in (
            ("BC entry() clobbers(any) {}", "B, C unavailable"),
            ("entry() clobbers(any) { push(BC) }", "unbalanced stack"),
            ("entry() clobbers(any) { SP = 0 }", "undeclared clobber: SP"),
            ("entry() clobbers(any, AF) {}", "any must stand alone"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, diagnostic):
                compile_text(source)

    def test_abi_groups_reject_overlapping_registers(self):
        with self.assertRaisesRegex(ExxError, "overlapping ABI locations at E"):
            compile_text("extern advance(pointer → DE, byte → E)")
        with self.assertRaisesRegex(ExxError, "overlapping ABI locations at Z"):
            compile_text("extern (AF, Z) advance()")

    def test_clobber_invalidates_the_affected_part_of_a_pair(self):
        with self.assertRaisesRegex(ExxError, r"D unavailable"):
            compile_text("""
                extern work() clobbers(D)
                DE example(pointer → DE) {
                    work()
                    return pointer
                }
            """)

        procedure, = compile_text("""
            extern work() clobbers(D)
            DE example(pointer → DE) {
                work()
                D = 0
                return pointer
            }
        """)
        self.assertEqual(instructions(procedure), [
            ("call", ("work",)), ("ld", ("d", "0")), ("ret", ()),
        ])

    def test_undeclared_call_clobber_is_a_source_error(self):
        with self.assertRaisesRegex(ExxError, "undeclared clobber: E") as error:
            compile_text("""
                extern work() clobbers(E)
                example() {
                    work()
                }
            """)
        self.assertEqual(error.exception.line, 3)

    def test_return_schedules_reg_moves_without_destroying_a_source(self):
        procedure, = compile_text("""
            (A, B) shuffle(first → A, second → E) {
                return (second, first)
            }
        """)
        self.assertEqual(instructions(procedure), [
            ("ld", ("b", "a")), ("ld", ("a", "e")), ("ret", ()),
        ])
        with self.assertRaisesRegex(ExxError, "return values overlap"):
            compile_text("""
                (A, B) swap(first → A, second → B) {
                    return (second, first)
                }
            """)

    def test_return_checks_value_count(self):
        with self.assertRaisesRegex(ExxError, "expected 2 return values"):
            compile_text("(A, CF) example(input → A) { return input }")

    def test_bare_return_uses_result_registers_on_both_paths(self):
        source = """
            (CF, BC) wrap(cursor → BC, limit → E) clobbers(A, F) {
                column → C
                if ((A = ++column) < limit) return
                column = 0
                return
            }
        """
        bare, = compile_text(source)
        explicit, = compile_text(source.replace("return", "return (CF, cursor)"))
        body, close = source.rsplit("return", 1)
        implicit, = compile_text(body + close)
        self.assertEqual(instructions(bare), instructions(explicit))
        self.assertEqual(instructions(implicit), instructions(explicit))
        self.assertIn(("ret", ("c",)), instructions(bare))

    def test_bare_return_rejects_results_missing_on_a_path(self):
        for source, missing in (
            ("A f(ready → Z) { if (ready) A = 1; return }", "A"),
            ("BC f(high → B, ready → Z) { if (ready) C = 1; return }", "C"),
            ("extern work() clobbers(CF)\n"
             "CF f(ready → Z, carry → CF) { if (ready) work(); return }", "CF"),
        ):
            for variant in (source, source.replace("; return }", " }")):
                with self.subTest(source=variant), self.assertRaisesRegex(ExxError, f"{missing} unavailable"):
                    compile_text(variant)

    def test_bare_and_implicit_returns_allow_undefined_optional_results(self):
        for ending in ("return", ""):
            with self.subTest(ending=ending):
                proc, = compile_text(f"""
                    (CF, Z?, A?) probe(carry → CF) {{
                        if (!carry) return
                        A = 5
                        {ending}
                    }}
                """)
                self.assertEqual(instructions(proc), [("ret", ("nc",)), ("ld", ("a", "5")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "CF unavailable"):
            compile_text("(CF, Z?, A?) probe() {}")
        with self.assertRaisesRegex(ExxError, "A unavailable"):
            compile_text("A? probe() { return A }")

    def test_optional_results_use_ordinary_capture_locations(self):
        proc, = compile_text("""
            extern (CF, Z?, A?) probe()
            (CF, A?) f() clobbers(Z) {
                (CF, Z, A) = probe()
                if (!Z) return
                A = 5
            }
        """)
        self.assertEqual(instructions(proc), [
            ("call", ("probe",)), ("ret", ("nz",)), ("ld", ("a", "5")), ("ret", ()),
        ])

    def test_tail_call_must_supply_guaranteed_results(self):
        proc, = compile_text("extern A get()\nA? f() { return get() }")
        self.assertEqual(instructions(proc), [("jp", ("get",))])
        with self.assertRaisesRegex(ExxError, "tail call to get has incompatible results"):
            compile_text("extern A? get()\nA f() { return get() }")

    def test_tail_call_checks_output_locations_and_emits_jump(self):
        procedure, = compile_text("""
            extern (A, HL, DE) read(source → E)
            (A, HL, DE) forward(source → E) {
                return read(source)
            }
        """)
        self.assertEqual(instructions(procedure), [("jp", ("read",))])

        with self.assertRaisesRegex(ExxError, "tail call to read has incompatible results"):
            compile_text("""
                extern (A, HL, DE) read(source → E)
                (A, DE, HL) forward(source → E) {
                    return read(source)
                }
            """)

    def test_conditional_calls_keep_register_effects_on_the_taken_path(self):
        proc, = compile_text("""
            extern update() clobbers(B)
            f(flag → Z) clobbers(B) { if (flag) update() }
        """)
        self.assertEqual(instructions(proc), [("call", ("z", "update")), ("ret", ())])
        with self.assertRaisesRegex(ExxError, "B unavailable"):
            compile_text("""
                extern update() clobbers(B)
                A f(flag → Z, value → B) clobbers(B) {
                    if (flag) update()
                    return value
                }
            """)
        with self.assertRaisesRegex(ExxError, "B unavailable"):
            compile_text("""
                extern B get()
                A f(flag → Z) clobbers(B) {
                    if (flag) get()
                    return B
                }
            """)

    def test_conditional_tail_call_participates_in_branch_selection(self):
        for provider, op in (("extern A get()", "jp"), ("A get() { return 2 }", "jr")):
            with self.subTest(provider=provider):
                proc = compile_text(provider + "\nA f(flag → Z) { if (flag) return get(); return 1 }")[-1]
                self.assertEqual(instructions(proc), [(op, ("z", "get")), ("ld", ("a", "1")), ("ret", ())])

    def test_conditional_tail_call_leaves_stack_cleanup_on_the_taken_path(self):
        proc, = compile_text("""
            extern next()
            f(flag → Z) { keep(BC) { if (flag) return next(); B = 3 } }
        """)
        code = instructions(proc)
        self.assertIn(("jr", ("nz", "exx__f_1")), code)
        self.assertEqual(code[2:4], [("pop", ("bc",)), ("jp", ("next",))])

    def test_all_reachable_paths_produce_results(self):
        with self.assertRaisesRegex(ExxError, "A unavailable") as error:
            compile_text("""
                A example(carry → CF) {
                    if (carry) return 1
                }
            """)
        self.assertEqual(error.exception.line, 3)

        procedure, = compile_text("""
            A example(carry → CF) {
                if (carry) return 1
                else return 0
            }
        """)
        result = instructions(procedure)
        self.assertIn(("ld", ("a", "1")), result)
        self.assertIn(("ld", ("a", "0")), result)

    def test_assignment_in_loop_is_not_guaranteed_after_loop(self):
        with self.assertRaisesRegex(ExxError, "H, L unavailable"):
            compile_text("""
                (A, HL) example(count → A) clobbers(F) {
                    while (count) {
                        HL = 0
                        count -= 1
                    }
                    return (count, HL)
                }
            """)

        procedure, = compile_text("""
            (A, HL) example(count → A) clobbers(F) {
                HL = 0
                while (count) {
                    HL += 1
                    count -= 1
                }
                return (count, HL)
            }
        """)
        self.assertIn(("inc", ("hl",)), instructions(procedure))

    def test_field_access_keeps_symbolic_layout(self):
        procedure, = compile_text("""
            A lookup(context: VID_CTX → IY) {
                A = context->config
                return A
            }
        """)
        self.assertEqual(instructions(procedure), [
            ("ld", ("a", "(iy + VID_CTX.config)")), ("ret", ()),
        ])
        with self.assertRaisesRegex(ExxError, "field access requires a typed IX or IY binding"):
            compile_text("A lookup(context → IY) { return context->config }")

    def test_block_binding_does_not_escape_its_scope(self):
        with self.assertRaisesRegex(ExxError, "unknown name result"):
            compile_text("""
                A example(carry → CF, input → A) {
                    if (carry) { result → A }
                    return result
                }
            """)

    def test_raw_register_writes_invalidate_the_previous_alias(self):
        for statement in ("A = 1", "if ((A = 1) == 1) {}", "if (ready) A = 1"):
            with self.subTest(statement=statement), self.assertRaisesRegex(ExxError, "alias operation is stale"):
                compile_text(f"A f(operation → A, ready → Z) clobbers(F) {{ {statement}; return operation }}")

    def test_alias_declaration_keeps_existing_names_until_a_write(self):
        proc, = compile_text("A f(operation → A) { value → A; return operation }")
        self.assertEqual(instructions(proc), [("ret", ())])
        with self.assertRaisesRegex(ExxError, "alias operation is stale"):
            compile_text("A f(operation → A) { value → A; value = 1; return operation }")
        compile_text("A f(operation → A) { value → A; value = 1; return value }")
        compile_text("A f(operation → A) { A = 1; operation = A; return operation }")

    def test_relocate_alias_preserves_source_bits_and_redirects_access(self):
        proc, = compile_text("""
            (A, E) decrement(count → B) clobbers(F) {
                E ← count
                --count
                A = B
                return (A, count)
            }
        """)
        self.assertEqual(instructions(proc), [
            ("ld", ("e", "b")), ("dec", ("e",)), ("ld", ("a", "b")), ("ret", ()),
        ])

    def test_relocating_a_pair_replaces_the_destination_alias(self):
        with self.assertRaisesRegex(ExxError, "register alias previous is stale in DE"):
            compile_text("DE f(value → HL, previous → DE) { DE ← value; return previous }")
        proc, = compile_text("DE f(value → HL) { DE ← value; return value }")
        self.assertEqual(instructions(proc), [
            ("ld", ("d", "h")), ("ld", ("e", "l")), ("ret", ()),
        ])

    def test_relocate_alias_checks_reaching_paths_and_respects_scope(self):
        with self.assertRaisesRegex(ExxError, "register alias count is stale in E"):
            compile_text("""
                A f(count → B, previous → E, ready → Z) clobbers(E) {
                    if (ready) goto read
                    E ← count
                read:
                    return count
                }
            """)
        with self.assertRaisesRegex(ExxError, "register alias count is stale in B"):
            compile_text("""
                A f(count → B, ready → Z) clobbers(E) {
                    if (ready) { E ← count }
                    return count
                }
            """)
        compile_text("""
            A f(count → B) clobbers(E) {
                keep(BC) { E ← count }
                return count
            }
        """)

    def test_keep_restores_register_aliases_and_byte_writes_keep_pair_aliases(self):
        proc, = compile_text("A f(operation → A) { keep(AF) { A = 1 }; return operation }")
        self.assertEqual(instructions(proc), [
            ("push", ("af",)), ("ld", ("a", "1")), ("pop", ("af",)), ("ret", ()),
        ])
        proc, = compile_text("BC f(cursor → BC) clobbers(F) { column → C; ++column; return cursor }")
        self.assertEqual(instructions(proc), [("inc", ("c",)), ("ret", ())])

    def test_a_call_result_uses_the_explicit_capture_name(self):
        source = "extern A get()\nA f(operation → A) {{ value → A; {} = get(); return {} }}"
        compile_text(source.format("value", "value"))
        with self.assertRaisesRegex(ExxError, "alias operation is stale"):
            compile_text(source.format("value", "operation"))

    def test_typed_aliases_can_address_two_layouts_through_the_same_register(self):
        for outer, inner, destination in (
            ("surface: VID_SURFACE → IY", "", "surface"),
            ("", "surface: VID_SURFACE → IY", "IY"),
        ):
            with self.subTest(outer=outer):
                procedure, = compile_text(f"""
                    (A, B) lookup(context: VID_CTX → IY, address → HL) {{
                        {outer}
                        keep(IY) {{
                            push(HL)
                            pop({destination})
                            {inner}
                            B = surface->map_id
                        }}
                        A = context->config
                    }}
                """)
                self.assertEqual(instructions(procedure), [
                    ("push", ("iy",)), ("push", ("hl",)), ("pop", ("iy",)),
                    ("ld", ("b", "(iy + VID_SURFACE.map_id)")), ("pop", ("iy",)),
                    ("ld", ("a", "(iy + VID_CTX.config)")), ("ret", ()),
                ])

    def test_typed_alias_checks_the_named_argument_layout(self):
        source = """
            extern inspect(surface: VID_SURFACE → IY)
            f(context: VID_CTX → IY, address → HL) {
                keep(IY) {
                    push(HL)
                    pop(IY)
                    surface: VID_SURFACE → IY
                    inspect(surface)
                }
            }
        """
        procedure, = compile_text(source)
        self.assertEqual(instructions(procedure), [
            ("push", ("iy",)), ("push", ("hl",)), ("pop", ("iy",)),
            ("call", ("inspect",)), ("pop", ("iy",)), ("ret", ()),
        ])
        with self.assertRaisesRegex(ExxError, "requires layout VID_SURFACE, got VID_CTX"):
            compile_text(source.replace("inspect(surface)", "inspect(context)"))

    def test_typed_alias_uses_existing_scope_and_register_rules(self):
        for source, error in (
            ("f(ptr → IY) { keep(IY) { ptr: SURFACE → IY } }", "invalid binding ptr"),
            ("f(ptr → HL) { view: SURFACE → HL }", "an EXX structure pointer requires IX or IY"),
            ("A f(ptr → IY) { A = view->page; view: SURFACE → IY }", "field access requires a typed"),
            ("A f(ptr → IY) { keep(IY) { view: SURFACE → IY }; return view->page }",
             "field access requires a typed"),
        ):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, error):
                compile_text(source)

    def test_flag_test_does_not_read_or_change_the_accumulator(self):
        procedure, = compile_text("""
            A example(zero → Z) {
                if (zero) return 1
                return 0
            }
        """)
        ops = instructions(procedure)
        self.assertTrue(any(op == "jr" and args[0] in ("z", "nz") for op, args in ops))
        self.assertNotIn(("or", ("a",)), ops)

    def test_accumulator_test_requires_permission_to_change_flags(self):
        with self.assertRaisesRegex(ExxError, "undeclared clobber: CF"):
            compile_text("""
                A example(input → A) {
                    if (!input) return 1
                    return input
                }
            """)


if __name__ == "__main__":
    unittest.main()
