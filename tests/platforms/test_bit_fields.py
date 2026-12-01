import unittest

from exxlang.compiler import compile_source
from exxlang.diagnostics import ExxError
from exxlang.emit import emit


class BitFieldTests(unittest.TestCase):
    def test_mixed_layout_keeps_byte_offsets_and_resolves_bit_offsets(self):
        source = """layout CELL: 2 { ch: u8, attr: u8, ink: bits[2:0] }
A read_ink(cell: CELL → IX) clobbers(F) { A = cell->ink }
A read_attr(cell: CELL → IY) { return cell->attr }
"""
        assembly = emit(compile_source(source), "sjasmplus")
        self.assertIn("    ld a, (ix + 1)\n    and 7\n    ret", assembly)
        self.assertIn("    ld a, (iy + CELL.attr)\n    ret", assembly)

    def test_v1_size_uses_only_bc_and_reads_all_three_bytes(self):
        source = """layout CSD: 16 { c_size: bits[73:62] }
BC read(csd: CSD → IX) clobbers(F) { BC = csd->c_size }
"""
        module = compile_source(source)
        for ins in module[0].instructions:
            self.assertFalse((ins.reads | ins.writes) & {"A", "D", "E", "H", "L", "SP", "IY"})
        assembly = emit(module, "sjasmplus")
        for offset in (6, 7, 8):
            self.assertIn(f"(ix + {offset})", assembly)

    def test_v2_size_register_tuple_is_high_to_low(self):
        source = """layout CSD: 16 { c_size: bits[69:48] }
(E, B, C) read(csd: CSD → IX) { (E, B, C) = csd->c_size }
"""
        assembly = emit(compile_source(source), "sjasmplus")
        self.assertIn("    ld c, (ix + 9)\n    ld b, (ix + 8)\n    ld e, (ix + 7)\n"
                      "    res 6, e\n    res 7, e\n    ret", assembly)

    def test_bounds_and_bit_field_destinations_are_checked(self):
        for interval in ("16:0", "0:1"):
            with self.subTest(interval=interval), self.assertRaisesRegex(ExxError, "bit range"):
                compile_source(f"layout CELL: 2 {{ ink: bits[{interval}] }}")
        layout = "layout FIELD_DATA: 2 { value: bits[12:1] }\n"
        for body, message in (
            ("A = data_ptr->value", "does not fit"),
            ("(BC, C) = data_ptr->value", "overlapping destination"),
            ("IX = data_ptr->value", "require byte registers"),
            ("data_ptr->value = BC", "bit fields are read-only"),
        ):
            with self.subTest(body=body), self.assertRaisesRegex(ExxError, message):
                compile_source(layout + f"f(data_ptr: FIELD_DATA → IX) clobbers(AF, BC) {{ {body} }}")
