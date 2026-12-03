# EXX quick reference for coding agents

Use EXX for Z80 routines whose register ABI and instruction sequence you can
describe explicitly. Read the existing callers and write down the inputs,
outputs, preserved state and flags before translating a routine. Use the
[syntax manual](MANUAL.md) for detailed rules and assembly listings.

## Procedures and ABI

```text
extern (CF, A) probe(window → B, context: CTX → IX) clobbers(HL, F)

(CF, A) check(window → B, context: CTX → IX) clobbers(HL, F) {
    (CF, A) = probe(window, context)
    if (CF) return
    return (0, 1)
}
```

- Write the result before the procedure name. Use `A read()`, `(CF, A) read()`
  or `clear()` for one result, multiple results or no results.
- `name → REG` binds a register. A local binding can bind several at once,
  as in `(column, row) → (C, B)`. Use `CF` for carry and `C` for the register.
  The modeled flags are `CF`, `Z`, `S`, `PV`, `HF` and `N`.
- `surface: VID_SURFACE → IY` gives a local IX or IY alias a structure layout.
  The name is visible from its declaration through the end of its block.
  Load the actual address before using `surface->field` or passing the alias.
- For an alias of BC, DE or HL, `.lo` and `.hi` name writable byte registers.
  After `addr → HL`, `addr.lo = A` emits `ld l,a`.
- `E ← count` copies the value of an existing register alias into E and
  redirects the name to E through the end of the current block. Subsequent
  reads and writes through `count` use E.
- A write to a register replaces the value of its existing aliases. Write
  through the alias you intend to keep reading. Writing one byte preserves
  the pair alias, and `keep` restores the original aliases.
- EXX checks call locations and clobbers. Prepare inputs explicitly, either
  before the call or with `register = expression` in the argument list.
  For `extern draw(mode → HL, pages → DE)`, use `draw(HL = 0, D = 5, E = 0)`
  to fill DE byte by byte. For `extern pages(first → D, second → E)`, use
  `pages(DE)` to pass both bytes together. These forms apply to BC, DE and HL.
- Use `extern write(buffer → HL, limit → DE = 0)` to give a trailing,
  untyped data register a default. `write(buffer)`
  loads `DE = 0` at the call site. `write(buffer, DE = 80)` supplies another limit.
  An assembler constant such as `limit → DE = DEFAULT_LIMIT` stays symbolic
  in the generated assembly.
- Append `via MACRO` to an `extern` to emit `MACRO procedure_name` at a
  checked call site. `via MACRO(SYMBOL, 8)` supplies explicit assembler
  operands. `return callee(...)` calls the macro and then returns.
- Declare a callback ABI with `type A FILTER(value → A) clobbers(F)`.
  A parameter or alias `handler: FILTER → BC` is callable as `handler(value)`.
  Load the address before calling a local alias. Use `return handler(value)`
  for a tail call. Procedure types take register arguments and may live in an ABI file.
- Use `return` or the closing brace when all required results are defined.
  Mark outputs that may be undefined with `?` in the signature, as in `(CF, A?)`.
  Capture them as `(CF, A)` and document when the caller can use them.
  `return value` and `return (flag, value)` prepare results.
  `return callee(args)` requires matching results. Register-only calls can
  jump directly. Stack calls use `call`, clean up and return.
- `try(CF, A) callee(args)` returns early on carry. The callee must
  guarantee both listed outputs. In `try(CF, A) { … }` only calls matching
  the list get the check. A checked assignment may omit `CF` on the left.
  Early returns run normal `keep` cleanup.
- Add `else return u16(A)` or `else { … }` to either `try` form to handle
  failure explicitly. Cleanup runs for nested `keep` blocks before `else`.
- For a sole `Z` or `CF` output, `return condition` sets the flag when true.
  `return true` and `return false` give explicit flag values. Include the
  other effects in `clobbers`. `return false` into `Z` uses `A` as scratch.
- `clobbers(F)` covers all flags. Include every caller-visible change,
  including changes caused by a comparison or a helper. For a call that
  clobbers a live register, preserve it with `keep` or reload it.
- `clobbers(any)` allows a procedure to modify all modeled registers and
  flags. Declared outputs and a balanced stack are still required.
- `(A, CF) = A - 7` checks that the operation defines the requested flag.
  `(A, borrow → CF) = A - 7` binds that result to `borrow` in the block.
  A later write to CF invalidates the alias, even if a call defines a new CF.

## Choose the Z80 operation explicitly

| Goal | EXX form and constraint |
| --- | --- |
| Branch on a flag | `if (CF) return` or `if (!Z) { … }`. Test the flag directly after its producer. |
| Compare unsigned bytes | `if (A < E) …` or `if ((A = value) == 5) …`. An operand must be A or its alias. `if (!A)` tests zero. |
| Walk a loop | `while (condition) { … }` tests first. `do { … } while (condition)` runs the body first. `repeat(B)` emits DJNZ semantics, including the initial-zero case. `break` exits the innermost loop. A local `name:` can be reached with `goto name`. |
| Initialize, test, and advance a counter | `for (B = 0; (A = B) < 4; ++B) { … }` tests before the first iteration. The step runs after the body. A missing condition is always true. |
| Unroll a block | `unroll (7) { … }` expands a block at translation time. Use a nonnegative constant expression. Matching instruction sequences may be rendered with `DUP`/`EDUP` or `REPT`/`ENDR`. |
| Move or update a value | `A = value`, `++row`, `A = row++`, `HL += DE`, `IY += (DE = OFFSET + BASE)`. Nested assignment makes the scratch register explicit. A postfix result needs a separate destination register. |
| Copy an index register or pointer into it | `IY = HL` and `HL = IX` use a balanced `push` and `pop`, preserving the source and flags. |
| Extend a byte to a word | `HL = u16(A)` clears H and puts A in L. `HL = u16(A) + BC` extends before adding. `row->word = u16(A = source->byte)` stores the byte and zero into an indexed word field, using only the explicitly assigned A. |
| Multiply by a power of two | `A *= 4` or `A = B * 4` uses two `add a,a` instructions. Runtime destinations are A, HL, IX and IY. A constant product such as `3 * 8` is folded. |
| Update a memory byte | `++*ptr`, `--context->field`. Standalone updates address a writable byte through HL, IX or IY and preserve CF. |
| Test or change bits | `if (value$3) …`, `value$3 = 1`, `A &= mask`, `A \|= mask`, `A ^= mask`, `A = ~A`. |
| Shift, rotate or use carry | `B >>= 2`, `sra(D)`, `rl(E)`, `rlc(B)`, `rr(E)`, `rrc(B)`, `adc(HL, DE)`, `sbc(A, E)`. Shift counts are compile-time integers. |
| Shift a word right | `HL >>= 3` emits `srl h` followed by `rr l` for each step. Also works with BC and DE. CF receives the last bit shifted out. S, Z and PV describe the resulting low byte. |
| Rotate A without changing S, Z or PV | `rlca()`, `rrca(3)`, `rla()`, `rra()`. The optional compile-time count defaults to one step. |
| Complement carry or negate A | `CF = !CF` emits `ccf`. `A = -A` emits `neg`. |
| Adjust packed BCD | `daa()` corrects A using CF, HF and N after arithmetic. |
| Save and restore | `keep(BC, AF) { … }`, or balanced `push(BC)` and `pop(BC)`. `keep` restores on every exit from its block. |
| Exchange registers | `ex(DE, HL)`, `ex_sp(IX)`, `ex(AF)` and `exx()`. Name shadow pairs as `AF'`, `BC'`, `DE'` and `HL'` in ABI contracts. |
| Port and block operations | `D = in(BC)`, `out(0xFE, A)`, `ldir(DE, HL, BC)`, `cpir(HL, A, BC)`, `inir(HL, C, B)`, `otir(C, HL, B)`. A block operation also accepts empty parentheses. |

EXX chooses JR when it can prove the displacement fits and the condition
supports it. Equal return sequences can share one exit when that saves bytes.
A tail call to the next procedure can fall through when the code is adjacent.
Check the listing when opcode choice, flags, size or timing matter.

## Memory, stack and declarations

- `stack(7, sample → IX) { … }` binds a local seven-byte stack buffer to
  HL, IX or IY. The block releases the buffer and restores the register
  on every exit. Initialize bytes before reading them.
- `guard window_map(const window) { save { … } restore { … } }` defines
  a reusable save in an EXX source or `.abi`. `keep(window_map(1), window_map(3))`
  restores in reverse order on every exit. Guard arguments can use assembler
  symbols such as `BUFFER_ADDR`. Use tracked stack operations in the sections
  and preserve any return registers in `restore`.
- `guard map_window(const window) stack(6, snapshot → IX) { … }` reserves
  a separate buffer for each activation. `snapshot` points to the same
  buffer in `save` and `restore`. EXX frees it after `restore`.
  `keep(map_window(1) → saved) { … }` exposes the pointer as `saved`
  in the body, using the guard's buffer register.
- `A = *ptr` loads an indirect byte. `B = ptr[3]` needs IX or IY.
  For a typed register pointer, use `context->field` or `context->outer.inner`.
  A word field loads into BC, DE or HL as two byte operations.
  Use `.lo` or `.hi` on a `u16` field for byte access, as in
  `A = context->draw.mode.lo`. This also works on read-only stack structure fields.
- `BC = *ptr` or `DE = *ptr` with `ptr` in HL reads a little-endian word
  and preserves HL and all flags.
- `value: u8` is an incoming packed stack argument. Use `value: u8 → stack[8]`
  for an explicit byte offset from entry SP. `frame(IX)` or `frame(IY)` is
  required to read incoming arguments. The caller removes them. A stack
  structure uses dot access, as in `surface.page0`.
- For `extern send(tag: u8, size: u16)`, call `send((A = tag), HL)`.
  Stack arguments are evaluated from highest to lowest offset. Put lone
  bytes in A, B, D or H. Adjacent low/high bytes already in BC, DE or HL
  share a `push`. EXX cleans up the arguments and preserves call results.
- For a stack parameter of native `struct` type, pass `CELL { ch: A, attr: H }`.
  Name all fields, using the same notation for a nested structure. To load
  two adjacent bytes, declare `extern data symbol: u16`, assign
  `head = symbol` to a word register alias, and use `head.lo` and `head.hi`
  as the field values.
- `struct CELL { ch: u8, attr: u8 }` defines a packed layout owned by EXX.
  Native structs can contain other sized layouts. For a layout supplied by
  ASM, use `layout CELL: 2` and `field CELL.ch: u8`, or a grouped declaration
  such as `layout CELL: 2 { ch: u8, attr: u8 }`.
- A sized `layout` can also declare `ink: bits[2:0]`. Bit zero is the
  least significant bit of the last byte. Read the field into an explicit
  register or a high-to-low tuple such as `(E, B, C) = csd->c_size`.
- `data mode: u8 = 0` allocates data. `extern data buffer` declares its address.
  With `extern data mode: u8`, `mode` reads the value and `&mode` gives its address.
- `const MASK = 0x80` and `const { MASK = 0x80, BIT = 7 }` emit constant
  definitions. `origin 0x8000` emits `ORG`.
- Put assembler-specific directives or unsupported operations in `asm { … }`.
  Inside a procedure, declare the effects, for example
  `asm(A) → A clobbers(HF, N) { cpl }`.

## Translate and inspect

```sh
./exx --target sjasmplus --abi shared.abi source.exx -o source.asm
./exx --target z80asm --section code_clib --abi shared.abi source.exx -o source.asm
./exx --target sjasmplus --layouts-only shared.abi -o shared.inc
```

Use the assembler target already selected by the project. `asm` emits a
generic assembly fragment. For a shared ABI, keep procedure declarations and
struct definitions in the same `.abi` sources used by every EXX caller.
Import them with `use "abi/video.abi"` or `use { "abi/video.abi", "abi/os.abi" }`.
Paths are relative to the file containing `use`, including inside ABI files.
The `--layouts-only` output lets ordinary ASM include those structures.

When porting an existing routine, compare the generated instructions with the
original and assemble them with the project's assembler. Check early exits,
carry and zero, preserved registers, stack balance, and any size or timing
constraints the routine depends on. Split expressions at register transfers
the Z80 must perform anyway. Use an inline ASM block with a contract when a
required sequence has no direct EXX form.
