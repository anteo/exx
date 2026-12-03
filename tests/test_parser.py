import unittest

from exxlang.diagnostics import ExxError
from exxlang.parser import parse
from exxlang.syntax import Param, RegisterBinding


class ParserTests(unittest.TestCase):
    def test_extern_and_definition_have_distinct_bodies(self):
        extern, proc, void = parse("extern (CF, A) f(x: T → IX) clobbers(HL)\nA g() {}\nh() {}").procs
        self.assertEqual(extern.params, (Param("x", "IX", "T", 1),))
        self.assertEqual(extern.outputs, ("CF", "A"))
        self.assertEqual(extern.clobbers, ("HL",))
        self.assertIsNone(extern.body)
        self.assertEqual(proc.body, ())
        self.assertEqual(proc.outputs, ("A",))
        self.assertEqual(void.outputs, ())

    def test_legacy_result_suffix_is_rejected(self):
        for arrow in ("→", "->"):
            for source in (f"f() {arrow} A {{ return 0 }}", f"extern f() {arrow} (CF, A)"):
                with self.subTest(source=source), self.assertRaises(ExxError):
                    parse(source)

    def test_result_tuple_requires_multiple_locations(self):
        for source in ("() f() {}", "extern (A) f()"):
            with self.subTest(source=source), self.assertRaisesRegex(ExxError, "at least two"):
                parse(source)

    def test_optional_result_markers_belong_to_procedure_signatures(self):
        extern, proc = parse("extern (CF, Z?, A?) probe()\nHL? read() {}").procs
        self.assertEqual(extern.outputs, ("CF", "Z", "A"))
        self.assertEqual(extern.optional_outputs, {"Z", "A"})
        self.assertEqual(proc.outputs, ("HL",))
        self.assertEqual(proc.optional_outputs, {"HL"})
        for source in ("f(value → A?) {}", "f() clobbers(A?) {}", "f() { A? = read() }"):
            with self.subTest(source=source), self.assertRaises(ExxError):
                parse(source)

    def test_call_capture_and_field_access(self):
        proc, = parse("f(p: T → IX) { (CF, A) = read(p); return p->value }").procs
        capture, result = proc.body
        self.assertEqual(capture.target.kind, "tuple")
        self.assertEqual([x.value for x in capture.target.args], ["CF", "A"])
        self.assertEqual((capture.value.kind, capture.value.value), ("call", "read"))
        self.assertEqual((result.value.kind, result.value.value), ("field", "value"))
        self.assertEqual(result.value.args[0].value, "p")

    def test_nested_control_flow_and_precedence(self):
        proc, = parse("f() { while (A) { if (!Z || A == B && CF) { return } else { A = 0 } } }").procs
        loop, = proc.body
        branch, = loop.body
        self.assertEqual((loop.kind, branch.kind), ("while", "if"))
        self.assertEqual(branch.value.value, "||")
        left, right = branch.value.args
        self.assertEqual((left.value, right.value, right.args[0].value), ("!", "&&", "=="))
        self.assertEqual(branch.otherwise[0].kind, "assign")

    def test_binding_arity_is_a_grammar_error(self):
        with self.assertRaisesRegex(ExxError, "one register per name") as error:
            parse("f() {\n (left, right) → B\n}")
        self.assertEqual(error.exception.line, 2)

    def test_for_header_separators_and_clauses(self):
        proc, = parse("f() { for (\ninit();\nA < 4;\n++A\n) tick() }").procs
        loop, = proc.body
        self.assertEqual((loop.kind, loop.for_init.kind, loop.value.value, loop.for_step.kind),
                         ("for", "call", "<", "prefix_update"))
        with self.assertRaisesRegex(ExxError, "expected ';'"):
            parse("f() { for (A = 0; A < 4) {} }")
        with self.assertRaisesRegex(ExxError, "in the for header"):
            parse("f() { for (A < 4;;) {} }")

    def test_typed_binding_and_labels(self):
        proc, = parse("f() { start: A = 1; next:\n name → IY; surface: VIDEO.SURFACE → IY }").procs
        start, assignment, next_label, ordinary, typed = proc.body
        self.assertEqual((start.kind, assignment.kind, next_label.kind), ("label", "assign", "label"))
        self.assertEqual(ordinary.value, (RegisterBinding("name", "IY"),))
        self.assertEqual(typed.value, (RegisterBinding("surface", "IY", "VIDEO.SURFACE"),))
