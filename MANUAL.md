# EXX Syntax

[![English](https://img.shields.io/badge/lang-en-blue.svg)](MANUAL.md) [![Русский](https://img.shields.io/badge/lang-ru-green.svg)](MANUAL.ru.md)

[EXX overview](README.md)
[Quick reference for coding agents](QUICK_REFERENCE.md)

## Contents

- [1. Reading the examples](#reading-the-examples)
- [2. Procedures and registers](#procedures-and-registers)
  - [2.1 Register ABI](#register-abi)
  - [2.2 Source comments](#source-comments)
  - [2.3 Register parameters](#register-parameters)
    - [2.3.1 Default arguments](#default-arguments)
  - [2.4 Packed stack parameters](#packed-stack-parameters)
  - [2.5 Explicit stack slots](#explicit-stack-slots)
  - [2.6 Stack frames](#stack-frames)
  - [2.7 Calling with stack arguments](#calling-with-stack-arguments)
  - [2.8 Passing a structure by value](#passing-a-structure-by-value)
  - [2.9 Sizes of structures passed on the stack](#sizes-of-structures-passed-on-the-stack)
  - [2.10 Grouped layouts](#grouped-layouts)
  - [2.11 Grouped field types](#grouped-field-types)
  - [2.12 EXX structures](#exx-structures)
  - [2.13 Local register aliases](#local-register-aliases)
  - [2.14 Moving a register alias](#moving-a-register-alias)
  - [2.15 Register aliases after a write](#register-aliases-after-a-write)
  - [2.16 Typed register aliases](#typed-register-aliases)
  - [2.17 Register-pair bytes](#register-pair-bytes)
  - [2.18 Checking call arguments](#checked-calls)
  - [2.19 Multiple return values](#multiple-return-values)
  - [2.20 Returning a condition in Z or CF](#returning-a-condition-in-z-or-cf)
  - [2.21 Returning values already in registers](#returning-values-already-in-registers)
  - [2.22 Returning at the end of a procedure](#returning-at-the-end-of-a-procedure)
  - [2.23 Optional results](#optional-results)
  - [2.24 Capturing call results](#capturing-call-results)
  - [2.25 Explicit arithmetic flags](#explicit-arithmetic-flags)
  - [2.26 Tail calls](#tail-calls)
  - [2.27 Indirect calls](#indirect-calls)
  - [2.28 Calls through assembler macros](#calls-through-assembler-macros)
  - [2.29 Checked calls with `try`](#checked-calls-1)
  - [2.30 Conditional calls](#conditional-calls)
  - [2.31 Conditional tail calls](#conditional-tail-calls)
  - [2.32 Clobber declarations](#clobber-declarations)
  - [2.33 Importing ABI declarations](#importing-abi-declarations)
  - [2.34 Definite assignment](#definite-assignment)
- [3. Conditions and loops](#conditions-and-loops)
  - [3.1 Flag tests](#flag-tests)
  - [3.2 Accumulator tests](#accumulator-tests)
  - [3.3 Unsigned comparisons](#unsigned-comparisons)
  - [3.4 Assignment in a condition](#assignment-in-a-condition)
  - [3.5 Short-circuit conditions](#short-circuit-conditions)
  - [3.6 Conditional branching](#conditional-branching)
  - [3.7 Pre-test loops](#pre-test-loops)
  - [3.8 For loops](#for-loops)
  - [3.9 Post-test loops](#post-test-loops)
  - [3.10 Counted loops](#counted-loops)
  - [3.11 Compile-time unrolling](#compile-time-unrolling)
  - [3.12 Early loop exit](#early-loop-exit)
  - [3.13 Local labels and goto](#local-labels-and-goto)
- [4. Memory and symbols](#memory-and-symbols)
  - [4.1 Byte pointers](#byte-pointers)
  - [4.2 Word loads through HL](#word-loads-through-hl)
  - [4.3 Indexed bytes](#indexed-bytes)
  - [4.4 Incrementing or decrementing a memory byte](#incrementing-or-decrementing-a-memory-byte)
  - [4.5 Typed structure fields](#typed-structure-fields)
  - [4.6 Word fields](#word-fields)
  - [4.7 Packed bit fields](#packed-bit-fields)
  - [4.8 Embedded structure fields](#embedded-structure-fields)
  - [4.9 Bytes of a word field](#bytes-of-a-word-field)
  - [4.10 External data addresses](#external-data-addresses)
  - [4.11 Static data definitions](#static-data-definitions)
  - [4.12 Typed external data](#typed-external-data)
  - [4.13 Assembler constants](#assembler-constants)
  - [4.14 Constants declared in EXX](#constants-declared-in-exx)
  - [4.15 Assembly origin](#assembly-origin)
- [5. Arithmetic and bits](#arithmetic-and-bits)
  - [5.1 Integer literals](#integer-literals)
  - [5.2 Accumulator arithmetic](#accumulator-arithmetic)
  - [5.3 Prefix increment](#prefix-increment)
  - [5.4 Prefix decrement](#prefix-decrement)
  - [5.5 Postfix increment](#postfix-increment)
  - [5.6 Postfix decrement](#postfix-decrement)
  - [5.7 Assignment in arithmetic](#assignment-in-arithmetic)
  - [5.8 Zero extension from byte to word](#zero-extension-from-byte-to-word)
  - [5.9 Register-pair arithmetic](#register-pair-arithmetic)
  - [5.10 Register-pair copies](#register-pair-copies)
  - [5.11 Register-pair subtraction](#register-pair-subtraction)
  - [5.12 Register-pair zero tests](#register-pair-zero-tests)
  - [5.13 Bit tests](#bit-tests)
  - [5.14 Bit writes](#bit-writes)
  - [5.15 AND masks](#and-masks)
  - [5.16 OR masks](#or-masks)
  - [5.17 Exclusive OR](#exclusive-or)
  - [5.18 Byte complement](#byte-complement)
  - [5.19 Accumulator negation](#accumulator-negation)
  - [5.20 Logical byte shifts](#logical-byte-shifts)
  - [5.21 Arithmetic right shift](#arithmetic-right-shift)
  - [5.22 Word left shift](#word-left-shift)
  - [5.23 Logical word right shift](#logical-word-right-shift)
  - [5.24 Multiplication by a power of two](#multiplication-by-a-power-of-two)
  - [5.25 Circular rotations](#circular-rotations)
  - [5.26 Rotations through carry](#rotations-through-carry)
  - [5.27 Single-byte accumulator rotations](#single-byte-accumulator-rotations)
  - [5.28 Carry inversion](#carry-inversion)
  - [5.29 Addition with carry](#addition-with-carry)
  - [5.30 Subtraction with borrow](#subtraction-with-borrow)
  - [5.31 Decimal adjustment](#decimal-adjustment)
- [6. Stack and register banks](#stack-and-register-banks)
  - [6.1 Scoped register saves](#scoped-register-saves)
  - [6.2 User-defined saves](#user-defined-saves)
    - [6.2.1 Stack buffers shared by `save` and `restore`](#stack-buffers-shared-by-save-and-restore)
  - [6.3 Local stack buffers](#local-stack-buffers)
  - [6.4 Stack saves](#stack-saves)
  - [6.5 Register-pair exchange](#register-pair-exchange)
  - [6.6 Exchange with the stack](#exchange-with-the-stack)
  - [6.7 Shadow registers](#shadow-registers)
- [7. Ports and block operations](#ports-and-block-operations)
  - [7.1 Port input](#port-input)
  - [7.2 Port output](#port-output)
  - [7.3 Block copy](#block-copy)
  - [7.4 Block search](#block-search)
  - [7.5 Block input](#block-input)
  - [7.6 Block output](#block-output)
- [8. Assembly blocks](#assembly-blocks)
  - [8.1 File-scope assembly](#file-scope-assembly)
  - [8.2 Inline assembly with a register contract](#inline-assembly-with-a-register-contract)

<a name="reading-the-examples"></a>

## 1. Reading the examples

Each EXX example is followed by output from the `asm` target unless another target is named.
For procedure-body fragments, the listing shows the corresponding instructions and branch
labels. The enclosing procedure’s entry label and implicit final `ret` are omitted.
In these fragments `session` is a `VID_SESSION` pointer in IX and `packet` is a `PACKET` pointer in IY.

<a name="procedures-and-registers"></a>

## 2. Procedures and registers

<a name="register-abi"></a>

### 2.1 Register ABI

Write the result before the procedure name in definitions and `extern`
declarations. Use a register or flag name for one result, as in `A read_byte()`,
and a parenthesized list for multiple results, as in `(CF, A) probe()`. Start
with the procedure name when it has no result, as in `reset()`. Parameter
arrows bind arguments to registers. `clobbers(...)` describes the procedure's
register and flag effects and follows the parameter list.

Use `clobbers(any)` for a procedure whose caller can treat every modeled
register and flag as mutable. The stack must still balance and declared
results must still be defined. Use `any` on its own. A procedure with an
automatic `frame` uses an explicit list so the frame register stays preserved.

```text
extern (CF, A) video_stack_safe(window → B, session: VID_SESSION → IX) clobbers(C, HL, F)

(CF, A) check_window(window → B, session: VID_SESSION → IX) clobbers(C, HL, F) {
    (CF, A) = video_stack_safe(window, session)
    if (CF) return (CF, A)
    return (0, 1)
}
```

```asm
check_window:
    call video_stack_safe
    ret c
    xor a
    inc a
    ret
```

The arguments already occupy B and IX. The call and the error check compile to
`call video_stack_safe` and `ret c`. The success return uses `xor a`,
`inc a`, `ret`, yielding A=1 and a clear carry.

<a name="source-comments"></a>

### 2.2 Source comments

All targets copy `//` and `/* … */` comments into the assembly as semicolon-prefixed lines.
Procedure descriptions appear above their labels. A comment on a statement that emits no
code stays in source order alongside the remaining instructions.

```text
// Return the page number supplied by the caller.
A read_page(page → E) {
    /* The caller expects the result in A. */
    return page
}
```

```asm
; Return the page number supplied by the caller.
read_page:
    ; The caller expects the result in A.
    ld a, e
    ret
```

<a name="register-parameters"></a>

### 2.3 Register parameters

An arrow binds a parameter name to the register that holds it on entry. Here `page` already occupies E.

```text
A read_page(page → E) { return page }
```

```asm
read_page:
    ld a, e
    ret
```

At a call site, write `register = expression` directly in the argument list.
A parameter in BC, DE or HL can be prepared with two adjacent assignments,
one to each byte. Both assignments fill the same parameter and execute in
the order written. A whole pair also supplies two adjacent parameters that
use its two byte registers.

```text
extern set_display(mode → HL, pages → DE, windows → BC)
extern set_windows(first → B, second → C)

prepare() clobbers(HL, DE, BC) {
    set_display(HL = 0, D = 5, E = 0, B = 1, C = 0xff)
    set_windows(BC)
}
```

<a name="default-arguments"></a>

#### 2.3.1 Default arguments

Write `name → REG = constant` for a trailing parameter in an untyped data
register. EXX checks that a known integer fits the register. A default can
also use an assembler constant, as in `mode → A = DEFAULT_MODE`. EXX emits
the symbol or constant expression as an immediate operand and the assembler
resolves it. Include the definitions when assembling the output. Every
parameter after the first default must also supply a default.

```text
extern (CF, A, DE) rst8_con_write(buffer → HL, limit → DE = 0)
    clobbers(F, AF', BC', DE', HL') via RST8_CALL(RST8_CON_WRITE)

(CF, A, DE) print_text(buffer → HL) clobbers(F, AF', BC', DE', HL') {
    return rst8_con_write(buffer)
}
```

The caller emits `ld de, 0` before the macro call. An explicit argument such
as `rst8_con_write(buffer, DE = 80)` supplies its own limit. Defaults can be
declared in a procedure definition, an `extern` or a shared `.abi` file.
Declarations of the same procedure share their defaults and must agree on
any default they both specify.

<a name="packed-stack-parameters"></a>

### 2.4 Packed stack parameters

A typed parameter without a register binding occupies a stack slot. EXX starts
at offset 2 from SP on entry, just past the return address. It lays out stack
parameters in declaration order without padding. A `u8` occupies one byte, a
`u16` occupies two bytes in little-endian order, and register parameters take
no stack space. Use `frame(IX)` or `frame(IY)` to read the argument slots.

```text
A read_character(mode: u8, pointer: u16, character: u8)
    frame(IX) clobbers(CF, HF, N) {
    return character
}
```

```asm
read_character:
    push ix
    ld ix, 0
    add ix, sp
    ld a, (ix + 7)
    pop ix
    ret
```

<a name="explicit-stack-slots"></a>

### 2.5 Explicit stack slots

`name: type → stack[n]` sets the byte offset from entry SP. Offsets 0 and 1 hold
the return address. Slots must be disjoint. An implicit slot starts after all
stack slots declared so far, including any explicitly placed ones. An `extern`
declaration may express the same offsets in either form.

```text
HL read_length(length: u16 → stack[6]) frame(IY) {
    return length
}
```

```asm
read_length:
    push iy
    push af
    ld iy, 2
    add iy, sp
    pop af
    ld l, (iy + 8)
    ld h, (iy + 8 + 1)
    pop iy
    ret
```

<a name="stack-frames"></a>

### 2.6 Stack frames

`frame(IX)` or `frame(IY)` follows the parameter list and precedes
`clobbers(...)`. The selected register points to its saved caller value.
Arguments are therefore two bytes farther from the frame register than from
entry SP. All bytes of a declared slot must fit the Z80 index displacement
range. The frame register is available to the body and to register-ABI helpers
that preserve it. EXX restores it on early returns, fallthrough, and tail jumps.

```text
extern inspect(frame_pointer → IY)
A read_byte(value: u8) frame(IY) clobbers(CF, HF, N) {
    inspect(IY)
    A = value
}
```

```asm
read_byte:
    push iy
    ld iy, 0
    add iy, sp
    call inspect
    ld a, (iy + 4)
    pop iy
    ret
```

If any of CF, HF, and N is an input or must be preserved, the prologue saves and
restores AF around the address calculation, as in `read_length`. The frame
register must be preserved by the procedure's ABI. A definition with unused
stack parameters can omit the frame. Stack parameters are read-only. The
caller removes the argument bytes after the return.

<a name="calling-with-stack-arguments"></a>

### 2.7 Calling with stack arguments

Write arguments in the order of the callee's signature. EXX lays the stack
arguments out by their declared offsets and evaluates them from the highest
address to the lowest. Pass a register of the required width, or prepare it
in place with `(register = expression)`. An unpaired byte must be in A, B, D,
or H. A word can use BC, DE, HL, IX, or IY. Explicit stack slots can leave
padding bytes, whose values are unspecified.

```text
extern (CF, A) probe(word: u16, tag: u8)
(CF, A) relay(word → HL, tag → A) { return probe(word, tag) }
```

```asm
relay:
    push af
    inc sp
    push hl
    call probe
    inc sp
    inc sp
    inc sp
    ret
```

EXX merges two adjacent bytes into a single `push` when the lower-addressed
byte is already in the low register of BC, DE, or HL and the other byte is
in its high register. Inline assignments keep their named registers and
evaluation order. Register arguments are delivered after preparing the stack.
Any explicit register-argument assignments run in signature order and must
preserve the arguments already set up, including ones passed as bare registers.

The generated call removes its outgoing bytes with `inc sp`, preserving the
returned registers and flags. `return callee(...)` with stack arguments emits
the call, cleanup and return in that order.

<a name="passing-a-structure-by-value"></a>

### 2.8 Passing a structure by value

Use `TYPE { field: value, … }` for a stack parameter whose layout is defined
by `struct`. Name every field once. Separate fields with newlines, commas,
or semicolons. Field evaluation follows stack offset order, regardless of
how the fields are listed. Nested structures use the same notation.

```text
struct SURFACE { mode: u8, page0: u8, page1: u8 }
extern paint(surface: SURFACE, x: u8)
extern data draw: u16

forward(page1 → C, x → B) clobbers(HL) {
    head → HL
    head = draw
    paint(SURFACE { mode: head.lo, page0: head.hi, page1: page1 }, x)
}
```

```asm
forward:
    ld hl, (draw)
    push bc
    push hl
    call paint
    inc sp
    inc sp
    inc sp
    inc sp
    ret
```

With `draw` declared as `u16`, `head = draw` loads its first two bytes as a
word. The two pushes carry `page1, x` and `mode, page0` respectively. An
assembler-owned layout declared with `layout` and `field` can be read in a
callee. Use an `asm` block to pass it by value when EXX lacks its field offsets.

<a name="sizes-of-structures-passed-on-the-stack"></a>

### 2.9 Sizes of structures passed on the stack

`layout NAME: size` gives EXX the byte size it needs to place a by-value
argument on the stack. `field` declares the type of a member selected with a
dot, such as `surface.page0`. A member without a `field` declaration defaults
to `u8`. The `layout` and `field` declarations can go in a shared EXX ABI file.

```text
layout DRAW_SURFACE: 3
field DRAW_SURFACE.page0: u8

A read_page(mode: u8, surface: DRAW_SURFACE) frame(IX) clobbers(CF, HF, N) {
    return surface.page0
}
```

The assembler also needs the member's byte offset. For this example, the
assembler input or an included file supplies the following definition:

```asm
DRAW_SURFACE.page0 equ 1
```

For z88dk-z80asm, write `DEFC DRAW_SURFACE_page0 = 1`.

```asm
read_page:
    push ix
    ld ix, 0
    add ix, sp
    ld a, (ix + 5 + DRAW_SURFACE.page0)
    pop ix
    ret
```

<a name="grouped-layouts"></a>

### 2.10 Grouped layouts

Use `layout { … }` to declare several ASM-owned sizes. A size declaration
can include the types of the fields used by EXX. The assembler still supplies
each field's byte offset. This example makes `address` a word at the existing
symbol `EXTERNAL_CELL.address`.

```text
layout {
    EXTERNAL_CELL: 5 { address: u16 }
    DRAW_SURFACE: 3
}

HL read_address(cell: EXTERNAL_CELL → IY) { return cell->address }
```

```asm
read_address:
    ld l, (iy + EXTERNAL_CELL.address)
    ld h, (iy + EXTERNAL_CELL.address + 1)
    ret
```

<a name="grouped-field-types"></a>

### 2.11 Grouped field types

`field LAYOUT { … }` describes several members without repeating the layout
name. An outer `field { … }` accepts both grouped and qualified entries.
A field of a structure type provides the type for the next step of a member
path. Newlines, commas or semicolons separate entries in declaration blocks.

```text
field {
    VID_SESSION { candidate: DRAW_SURFACE }
    DRAW_SURFACE.page0: u8
}

A read_page(session: VID_SESSION → IX) { return session->candidate.page0 }
```

```asm
read_page:
    ld a, (ix + VID_SESSION.candidate + DRAW_SURFACE.page0)
    ret
```

<a name="exx-structures"></a>

### 2.12 EXX structures

`struct` lays out `u8`, little-endian `u16` and other sized types in declaration
order without padding. A sized ASM-owned layout can be embedded as an opaque
field. The name of an EXX structure is its size, and paths such as
`DRAW_SURFACE.page0` are its field offsets in constant expressions.

```text
struct DRAW_SURFACE {
    mode: u8
    page0: u8
    page1: u8
}

A read_first_page(surface: DRAW_SURFACE → IX) { return surface->page0 }
```

Output for `sjasmplus`, with the generated include guard omitted from the listing.

```asm
    STRUCT @DRAW_SURFACE
mode BYTE
page0 BYTE
page1 BYTE
    ENDS

read_first_page:
    ld a, (ix + 1)
    ret
```

`z80asm` emits a `DEFVARS` block for the members and a `DEFC` for the size.
Use dotted field names in sjasmplus and underscore-separated names in
z88dk-z80asm. For the portable `asm` target, EXX uses numeric offsets in its
own instructions. See [sharing structures with ASM](README.md#sharing-structures-with-asm).

<a name="local-register-aliases"></a>

### 2.13 Local register aliases

A local binding gives one register or a tuple of registers a name. Reading an alias reads the
register’s current value. The name is visible from its declaration through
the end of its block, including nested blocks. Names already in scope cannot
be redeclared.

```text
(cursor, remaining) → (HL, DE)
cursor += 1
```

```asm
    inc hl
```

<a name="moving-a-register-alias"></a>

### 2.14 Moving a register alias

`REGISTER ← name` copies the value of an existing register alias to a
physical register of the same width using an EXX register assignment. From
that statement through the end of the block, including nested blocks,
reads and writes through the name use the destination register.

```text
E decrement(count → B) clobbers(F) {
    E ← count
    --count
}
```

```asm
decrement:
    ld e, b
    dec e
    ret
```

The source register retains its bits. The name's previous binding becomes
stale on paths that execute the move. The enclosing block still refers to
its own binding, which can be read when every reaching path has preserved
or restored it through `keep`.

<a name="register-aliases-after-a-write"></a>

### 2.15 Register aliases after a write

A register alias remains readable while the register holds a value for that
name. A write through the physical register or another alias replaces the
value. Declaring a second alias leaves the existing name readable. Write
through the name you intend to use afterward.

```text
A read_config(operation → A, context: VID_CTX → IY) {
    config → A
    config = context->config
    return config
}
```

```asm
read_config:
    ld a, (iy + VID_CTX.config)
    ret
```

After the assignment, reading `operation` is an error on every path that
executes it. The analysis also covers assignments nested in expressions,
call result captures and declared inline assembly outputs. A `keep` block
restores the names associated with the saved value. Updating one byte of a
pair preserves the pair alias, so `++column` with `column → C` updates
`cursor → BC` in place. Flag aliases follow the current flag value.

<a name="typed-register-aliases"></a>

### 2.16 Typed register aliases

Use `name: Layout → IX` or `name: Layout → IY` to give an alias a structure
layout. The declaration emits no instructions. Use the alias to select fields
and pass it to parameters with that layout. Aliases of the same register can
have different layouts. The programmer puts the address of the right
structure in the register before using an alias.
Use a newline or semicolon between a label and an untyped alias declaration
to distinguish it from `name: Layout → IY`.

```text
(A, B) read_video(context: VID_CTX → IY, address → HL) {
    keep(IY) {
        push(HL)
        pop(IY)
        surface: VID_SURFACE → IY
        B = surface->map_id
    }
    A = context->config
}
```

```asm
read_video:
    push iy
    push hl
    pop iy
    ld b, (iy + VID_SURFACE.map_id)
    pop iy
    ld a, (iy + VID_CTX.config)
    ret
```

<a name="register-pair-bytes"></a>

### 2.17 Register-pair bytes

An alias for BC, DE or HL exposes its low byte as `.lo` and its high byte as
`.hi`. These operands read and write the underlying byte registers. The same
notation works for register parameters and in an inline `asm` contract.

```text
(A, HL) copy_high(addr → HL) {
    A = addr.hi
    addr.lo = A
}
```

```asm
copy_high:
    ld a, h
    ld l, a
    ret
```

A stack structure can still contain fields named `lo` or `hi`. For example,
`surface.lo` reads the field when `surface` is passed by value on the stack.

<a name="checked-calls"></a>

### 2.18 Checked calls

EXX checks the number and location of arguments. This caller explicitly moves D into the
required register E.

```text
extern select_page(page → E)
select_from_d(page → D) clobbers(E) {
    E = page
    select_page(E)
}
```

```asm
select_from_d:
    ld e, d
    call select_page
    ret
```

<a name="multiple-return-values"></a>

### 2.19 Multiple return values

Return values in signature order. Here CF keeps its current value and A receives 5. A
permutation that needs a temporary register requires explicit moves.

```text
(CF, A) status(carry → CF) { return (carry, 5) }
```

```asm
status:
    ld a, 5
    ret
```

<a name="returning-a-condition-in-z-or-cf"></a>

### 2.20 Returning a condition in Z or CF

A procedure with the sole result `Z` or `CF` can return a condition using
the same expressions as `if`. The flag is set when the condition is true.
`return true` and `return false` set and clear the result flag explicitly.
The procedure's ABI must cover all side effects. Clearing `Z` with
`return false` uses `A` as scratch.

```exx
Z matches(value → A, expected → E) clobbers(F) {
    return value == expected
}

CF below_limit(value → A) clobbers(F) {
    return value < 32
}
```

Both examples use `cp` and `ret`. The first returns the equality flag and
the second returns the unsigned borrow flag.

<a name="returning-values-already-in-registers"></a>

### 2.21 Returning values already in registers

`return` by itself returns the current values in the registers and flags named
in the procedure signature. EXX checks that every required result is available
on every path to that statement. Here both results come from the caller.

```text
(CF, BC) relay(carry → CF, cursor → BC) { return }
```

```asm
relay:
    ret
```

<a name="returning-at-the-end-of-a-procedure"></a>

### 2.22 Returning at the end of a procedure

Reaching the closing `}` returns the current values in the declared result
registers and flags. EXX checks that the required results are available on every path
that reaches the closing brace. Use `return` to leave the procedure early.

```text
A read_byte(byte → E) {
    A = byte
}
```

```asm
read_byte:
    ld a, e
    ret
```

<a name="optional-results"></a>

### 2.23 Optional results

Add `?` to a result location in a definition or an `extern` declaration when
its value can be undefined on some exits. EXX requires only the unmarked
results at a bare `return` or the closing brace. A `return` with explicit
values still supplies every result in signature order.

Here CF is always valid. A holds 5 when CF is set and has an unspecified
value when CF is clear. The caller follows this convention when reading A.

```text
(CF, A?) read_status(ready → CF) {
    if (!ready) return
    A = 5
}
```

```asm
read_status:
    ret nc
    ld a, 5
    ret
```

<a name="capturing-call-results"></a>

### 2.24 Capturing call results

List all result locations in declaration order. Include optional locations without
their markers, as in `(CF, A) = read_status(CF)`. Document when each optional
result is valid. A standalone call discards the results.

```text
extern (A, HL, DE) query()
HL inspect() clobbers(A, DE) {
    (A, HL, DE) = query()
    return HL
}
```

```asm
inspect:
    call query
    ret
```

<a name="explicit-arithmetic-flags"></a>

### 2.25 Explicit arithmetic flags

The left side of an arithmetic or bitwise assignment can name a data
register followed by the flags expected from the operation. For example,
`(A, CF) = A - 7` requests the subtraction result and the borrow flag.
EXX checks that the operation defines every named flag. The procedure's
outputs and `clobbers` cover all registers and flags actually changed.
`clobbers(F)` covers every flag.

Use `name → FLAG` in the tuple to give a particular result a read-only
name. It is visible after the assignment through the end of the block.

```exx
A delta(value → A) clobbers(F) {
    (A, borrow → CF) = value - 7
    if (borrow) A = 7
}
```

```asm
delta:
    sub 7
    jr nc, exx__delta_1
    ld a, 7
exx__delta_1:
    ret
```

A later instruction or call that writes CF invalidates `borrow`, including
a call that returns a new CF. A call that preserves CF preserves the alias.
Restoring AF with `keep(AF)` restores the saved alias with it. Reading
the physical name `CF` uses its current value.

<a name="tail-calls"></a>

### 2.26 Tail calls

Returning a register-only call with a matching result ABI transfers control to
the target. EXX omits the jump when that procedure immediately follows in the
same assembly output. The destination must be reachable in the active memory map.
The callee must guarantee every required result of the caller.

```text
extern A read_byte()
A fetch() { return read_byte() }
```

```asm
fetch:
    jp read_byte
```

<a name="indirect-calls"></a>

### 2.27 Indirect calls

`type` declares a procedure pointer's register ABI and can be shared in an
ABI file. Bind the pointer to BC, DE, HL, IX or IY as a parameter or local
alias. A word address assigned to the pointer must name code in the current
memory map that implements the declared ABI.

```text
type A FILTER(value → A) clobbers(F)

A apply_filter(handler: FILTER → BC, value → A) clobbers(F) {
    return handler(value)
}

A apply_and_step(handler: FILTER → IX, value → A) clobbers(F) {
    A = handler(value)
    ++A
}
```

```asm
apply_filter:
    push bc
    ret

apply_and_step:
    call exx__indirect_apply_and_step_ix
    inc a
    ret

exx__indirect_apply_and_step_ix:
    jp (ix)
```

Tail calls through HL, IX or IY use indirect `jp`. Ordinary calls share a
private trampoline for each address register in the translation unit.
Procedure types require register parameters. The usual checks for arguments,
results and clobbers apply. EXX also keeps the address live through argument
preparation and tail-call register restoration. The target can use the
address register as a result or clobber once control has transferred.

<a name="calls-through-assembler-macros"></a>

### 2.28 Calls through assembler macros

Add `via MACRO` after the register contract of an `extern`. EXX emits
`MACRO procedure_name` at each call site. With `via MACRO(operand, ...)`,
the operands replace the procedure name. Operands are assembler symbols
or integer literals. An explicit empty list emits a macro with no operands.

```exx
extern (CF, A, E) rst8_rtc_read(index → D)
    clobbers(BC, F, AF', BC', DE', HL') via ROM_FAR_CALL
extern (CF, A, E) rtc_read(index → D)
    clobbers(BC, F, AF', BC', DE', HL') via RST8_CALL(RST8_RTC_READ)

A read_contacts() clobbers(BC, DE, F, AF', BC', DE', HL') {
    (CF, A, E) = rst8_rtc_read((D = ZX_GLUK_STATUS))
    return E
}

(CF, A, E) shell_read_status() clobbers(BC, D, F, AF', BC', DE', HL') {
    return rtc_read((D = ZX_GLUK_STATUS))
}
```

```asm
read_contacts:
    ld d, ZX_GLUK_STATUS
    ROM_FAR_CALL rst8_rtc_read
    ld a, e
    ret

shell_read_status:
    ld d, ZX_GLUK_STATUS
    RST8_CALL RST8_RTC_READ
    ret
```

An `extern` with `via` can live in a shared ABI file. EXX checks the
arguments, results and clobbers as for a regular call. The assembler
resolves the macro and its operands. The expansion must obey the
declared ABI and return to the following instruction. In
`return callee(...)`, EXX emits the macro call followed by the
procedure's return sequence. Branches spanning the expansion use the
long form because its size is unknown.

<a name="checked-calls-1"></a>

### 2.29 Checked calls

`try(CF, A)` selects calls that guarantee both `CF` and `A` in their ABI.
Additional results are allowed. A selected call that sets `CF` triggers
an early return by default, including restoration of active `keep` blocks.

```text
extern (CF, A) clear()
extern (CF, A, DE) write(buffer → HL)

(CF, A) draw(buffer → HL) clobbers(DE) {
    try(CF, A) {
        A = clear()
        write(buffer)
    }
}
```

In a `try` block, ordinary calls and result assignments are checked when
their ABI matches the listed results. Other calls execute as usual. An
inner `try` block uses its own list. `try(CF, A) clear()` checks one call
and reports an error if its ABI does not match. `try(CF)` requires only
carry. Results marked `?` do not satisfy the list.

In an assignment for a checked call, the left side can omit `CF` because
`try` uses it directly. Both `(CF, A, DE) = try(CF, A) write(buffer)` and
`(A, DE) = try(CF, A) write(buffer)` capture the same register values.

Add `else` to handle the error explicitly. It accepts a statement or block
after either form of `try`. Execution leaves the `try` at the first matching
call with carry set. EXX restores nested `keep` blocks and checks that cleanup
preserves the listed status registers before entering `else`. If the handler
finishes normally, execution resumes after the whole `try` statement.

```text
try(CF, A) read_config(config) else return u16(A)
```

[Complete example](examples/checked_calls.exx)

<a name="conditional-calls"></a>

### 2.30 Conditional calls

When a branch only calls a procedure, EXX can emit a conditional `call`.
Register results and clobbers apply on the path that makes the call.

```text
extern update()
refresh(ready → Z) { if (ready) update() }
```

```asm
refresh:
    call z, update
    ret
```

<a name="conditional-tail-calls"></a>

### 2.31 Conditional tail calls

When the call can be made with the current register and stack state, EXX
can fold a guarded tail call into a conditional jump. A nearby procedure
in the same module can use `jr` under the usual branch selection rules.

```text
extern A read_byte()
A fetch(ready → Z) {
    if (ready) return read_byte()
    return 0
}
```

```asm
fetch:
    jp z, read_byte
    ld a, 0
    ret
```

<a name="clobber-declarations"></a>

### 2.32 Clobber declarations

`clobbers` permits changes visible to the caller. A result keeps its declared guarantee
even if its register also appears in `clobbers`. F covers the six documented flags. AF, BC, DE and HL
overlap their components.

```text
extern (CF, A) probe() clobbers(HL, F)
```

An `extern` declaration emits no instructions. Calling `probe` from a `z80asm` module adds `EXTERN probe` to its header.

<a name="importing-abi-declarations"></a>

### 2.33 Importing ABI declarations

Use `use "path.abi"` at file scope in an EXX source or ABI file. A relative
path starts at the directory of the file containing the `use`. The same ABI
file is loaded once even if it is reached through several imports or also
passed with `--abi`. Cycles and conflicting declarations are errors.

```text
// abi/video.abi
extern A read_page(page → E)
```

```text
// caller.exx
use "abi/video.abi"
A fetch_page(page → E) { return read_page(page) }
```

```asm
fetch_page:
    jp read_page
```

To import several files together, separate the paths with newlines, commas,
or semicolons.

```text
use {
    "abi/video.abi"
    "abi/console.abi"
}
```

An ABI file can contain `extern` procedure and data declarations, `struct`,
`layout`, `field`, `const`, and `use`. Assemble or link the implementation
separately. The `use` directive itself emits no assembler `INCLUDE`.

<a name="definite-assignment"></a>

### 2.34 Definite assignment

A read requires a value on every incoming path, including loop back edges. After `work()` the
caller must initialize D before returning DE.

```text
extern work() clobbers(D)
DE reset_high(word → DE) {
    work()
    D = 0
    return word
}
```

```asm
reset_high:
    call work
    ld d, 0
    ret
```

<a name="conditions-and-loops"></a>

## 3. Conditions and loops

<a name="flag-tests"></a>

### 3.1 Flag tests

`if (CF)` and `if (Z)` read the current flag. Immediately after a call this tests the flag
supplied by the callee.

```text
(CF, A) = probe()
if (CF) return (CF, A)
return (0, 1)
```

```asm
    call probe
    ret c
    xor a
    inc a
    ret
```

<a name="accumulator-tests"></a>

### 3.2 Accumulator tests

`if (A)` tests for a nonzero byte and `if (!A)` tests for zero. Both emit `or a`, which updates F.

```text
if (!A) return A
return 1
```

```asm
    or a
    ret z
    ld a, 1
    ret
```

<a name="unsigned-comparisons"></a>

### 3.3 Unsigned comparisons

Compare bytes with A as one operand. `else` selects the other branch. The comparison updates flags.

```text
if (A < C) return A
else return C
```

```asm
    cp c
    ret c
    ld a, c
    ret
```

<a name="assignment-in-a-condition"></a>

### 3.4 Assignment in a condition

Parenthesize the assignment to load a register exactly where its value is tested. The
destination may be a register alias.

```text
if ((A = session->action) == RST8_VID_PREP_DRAW) return 1
return 0
```

```asm
    ld a, (ix + VID_SESSION.action)
    cp RST8_VID_PREP_DRAW
    jr nz, exx__example_1
    ld a, 1
    ret
exx__example_1:
    ld a, 0
    ret
```

<a name="short-circuit-conditions"></a>

### 3.5 Short-circuit conditions

`&&` and `||` evaluate the right operand only when needed. Here A receives the field value only
on the path where Z is set.

```text
if (Z && (A = session->action) == 1) return A
return 0
```

```asm
    jr nz, exx__example_1
    ld a, (ix + VID_SESSION.action)
    cp 1
    ret z
exx__example_1:
    ld a, 0
    ret
```

<a name="conditional-branching"></a>

### 3.6 Conditional branching

`if` executes its body when the condition is true. In this example the body
returns 1 when Z is set. Execution continues after the body when Z is clear.

```text
A choose(flag → Z) {
    if (flag) return 1
    return 2
}
```

```asm
choose:
    jr nz, exx__choose_1
    ld a, 1
    ret
exx__choose_1:
    ld a, 2
    ret
```

For both `asm` and `z80asm`, EXX emits `jr` for unconditional jumps and jumps
on `Z`, `NZ`, `C`, or `NC` when the destination is −128 to +127 bytes from
the end of the instruction. The same rule applies to tail jumps within a
module. EXX emits `jp` for longer jumps, other conditions, external
destinations, and jumps across raw assembly blocks. Instructions inside
`asm` pass through verbatim.

<a name="pre-test-loops"></a>

### 3.7 Pre-test loops

`while` tests before each iteration. A zero in A skips this loop entirely.

```text
while (A) {
    HL += 1
    A -= 1
}
```

```asm
exx__example_1:
    or a
    jr z, exx__example_2
    inc hl
    sub 1
    jr exx__example_1
exx__example_2:
```

<a name="for-loops"></a>

### 3.8 For loops

`for (initializer; condition; step)` runs the initializer once, tests the
condition before each iteration, and runs the step after the body. The
initializer and step each accept one assignment, increment, decrement, or
call. Any clause can be empty. An empty condition is always true, and
`break` exits the loop immediately.

```exx
HL fill(dst → HL) clobbers(AF, B) {
    for (B = 0; (A = B) < 4; ++B) {
        *dst = A
        ++dst
    }
}
```

```asm
fill:
    ld b, 0
exx__fill_1:
    ld a, b
    cp 4
    jr nc, exx__fill_2
    ld (hl), a
    inc hl
    inc b
    jr exx__fill_1
exx__fill_2:
    ret
```

<a name="post-test-loops"></a>

### 3.9 Post-test loops

`do { … } while (condition)` executes the body once before testing. The
condition can use flags produced at the end of the body. Here each iteration
writes a space, then tests whether the updated cursor reached a tab stop.

```text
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
```

```asm
tab:
exx__tab_1:
    ld a, 32
    call put_cell
    ld a, (__console_x)
    and 7
    jr nz, exx__tab_1
    ret
```

<a name="counted-loops"></a>

### 3.10 Counted loops

`repeat` runs the body, then decrements B using `djnz`, preserving flags for the loop test. An
initial zero gives 256 iterations if the body leaves B alone. If the loop head is out of
range or its distance is unknown, `djnz` branches to a nearby `jp` back to the loop head.
When B reaches zero, a short `jr` skips that `jp`.

```text
count → B
count = 16
repeat (count) {
    *HL = A
    HL += 1
}
```

```asm
    ld b, 16
exx__example_1:
    ld (hl), a
    inc hl
    djnz exx__example_1
```

<a name="compile-time-unrolling"></a>

### 3.11 Compile-time unrolling

`unroll (count) { … }` expands a block at translation time. The count is a
nonnegative integer expression known to EXX. Zero skips the block. Each
copy gets its own local bindings and labels. Register, flag, and stack
analysis follows the resulting instructions across copies. `break` exits
the expansion, and `return` exits the procedure as usual.

```exx
unroll (7) {
    *HL = A
    ++HL
}
```

```asm
    DUP 7
    ld (hl), a
    inc hl
    EDUP
```

SjASMPlus uses `DUP` and `EDUP` for matching copies, and z88dk-z80asm uses
`REPT` and `ENDR`. The generic `asm` target emits separate instructions.
Copies with labels, inline assembly, macro calls, or different instructions
also appear separately. The expansion needs no counter or loop branch.

<a name="early-loop-exit"></a>

### 3.12 Early loop exit

`break` exits the innermost loop. Here a zero byte exits before either HL or B changes.

```text
repeat (B) {
    if (!(A = *HL)) break
    HL += 1
}
```

```asm
exx__example_1:
    ld a, (hl)
    or a
    jr z, exx__example_2
    inc hl
    djnz exx__example_1
exx__example_2:
```

<a name="local-labels-and-goto"></a>

### 3.13 Local labels and goto

Use a label and `goto` for a shared exit or a local back edge. A jump can
stay in its block or go to an enclosing block in the same procedure.
An exit restores the pairs in any `keep` blocks it leaves. EXX checks
register availability and stack state at the destination.

The `sjasmplus` target emits procedure-local labels such as `.exx__1`, and
`z80asm` emits `@exx__1`. The generic `asm` target and procedures containing
an `asm` block use unique names such as `exx__fallback_1`. A label in inline
assembly can change the scope of native local labels.

```text
A fallback(ready → Z) {
    if (!ready) goto failed
    return 1
failed:
    return 0
}
```

```asm
fallback:
    jr nz, exx__fallback_1
    ld a, 1
    ret
exx__fallback_1:
    ld a, 0
    ret
```

<a name="memory-and-symbols"></a>

## 4. Memory and symbols

<a name="byte-pointers"></a>

### 4.1 Byte pointers

`*ptr` accesses the byte addressed by BC, DE, HL, IX or IY. Transfers through BC and DE require
A. This copy emits `ld a,(de)` followed by `ld (hl),a`.

```text
(src, dst) → (DE, HL)
A = *src
*dst = A
```

```asm
    ld a, (de)
    ld (hl), a
```

<a name="word-loads-through-hl"></a>

### 4.2 Word loads through HL

`BC = *ptr` or `DE = *ptr` reads two consecutive bytes through a pointer
in HL, low byte first. The load preserves HL and all flags.

```text
BC load_word(ptr → HL) { return *ptr }
```

```asm
load_word:
    ld c, (hl)
    inc hl
    ld b, (hl)
    dec hl
    ret
```

<a name="indexed-bytes"></a>

### 4.3 Indexed bytes

An IX or IY pointer accepts a constant displacement from −128 to 127. The host assembler
resolves symbolic offsets.

```text
A previous(cursor → IX) { return cursor[-1] }
```

```asm
previous:
    ld a, (ix - 1)
    ret
```

<a name="incrementing-or-decrementing-a-memory-byte"></a>

### 4.4 Incrementing or decrementing a memory byte

Standalone `++` and `--` can update a writable byte addressed by HL, IX
or IY. They preserve CF and update S, Z, HF, PV and N. The result of an
update used as an expression requires a register operand.

```text
++*ptr                 // ptr → HL
--context->field       // context: CTX → IY
```

```asm
    inc (hl)
    dec (iy + CTX.field)
```

<a name="typed-structure-fields"></a>

### 4.5 Typed structure fields

A layout name supplies the offset prefix and is checked even when the pointer is passed by
register or alias. A byte load below uses `VID_CTX.config` for `asm` and `VID_CTX_config` for
`z80asm`. The caller supplies the actual address.

```text
A config(ctx: VID_CTX → IY) { return ctx->config }
```

```asm
config:
    ld a, (iy + VID_CTX.config)
    ret
```

<a name="word-fields"></a>

### 4.6 Word fields

Fields default to `u8`. Declare `u16` to read or write two bytes, low byte first. Both offsets
must fit the index range. BC, DE and HL can hold the word. Stores also accept constants.

```text
field DRV_HEADER.ops: u16
install(h: DRV_HEADER → IY, table → HL) { h->ops = table }
```

```asm
install:
    ld (iy + DRV_HEADER.ops), l
    ld (iy + DRV_HEADER.ops + 1), h
    ret
```

<a name="packed-bit-fields"></a>

### 4.7 Packed bit fields

A sized `layout` can contain byte fields and read-only bit fields. The
inclusive interval `bits[high:low]` uses the least significant bit of the
last byte as bit zero. Bit ranges may overlap each other or a byte field.
The byte field's offset still comes from its assembler symbol.

```exx
layout CELL: 2 {
    ch: u8
    attr: u8
    ink: bits[2:0]
}

A read_ink(cell: CELL → IX) clobbers(F) {
    A = cell->ink
}
```

```asm
read_ink:
    ld a, (ix + 1)
    and 7
    ret
```

Assign a field to a Z80 byte register, BC, DE, HL, or a tuple of distinct
destinations ordered from most to least significant, such as
`(E, B, C) = csd->c_size`. The output is zero-extended to the chosen
width. The extractor reads through the pointer and uses only the chosen
data registers. Shifts, masks, and bit tests can change flags, which are
checked by the usual register contract. For a comparison, use an explicit
assignment such as `if ((A = cell->ink) == 3)`.

<a name="embedded-structure-fields"></a>

### 4.8 Embedded structure fields

Declare an embedded field with its layout name and select its members with
a dot after the first field. EXX adds the assembler offsets along the path
and uses the size of the final field.

```text
field VID_SESSION.candidate: VID_SURFACE
field VID_SURFACE.mode: u16

set_mode(session: VID_SESSION → IX, mode → HL) {
    session->candidate.mode = mode
}
```

```asm
set_mode:
    ld (ix + VID_SESSION.candidate + VID_SURFACE.mode), l
    ld (ix + VID_SESSION.candidate + VID_SURFACE.mode + 1), h
    ret
```

<a name="bytes-of-a-word-field"></a>

### 4.9 Bytes of a word field

Append `.lo` or `.hi` to a field declared as `u16` to access one byte.
`.lo` uses the field offset and `.hi` adds one. This works with embedded
fields and with fields of a structure passed by value on the stack, where
the existing read-only rule applies. A structure can also define fields
named `lo` or `hi`.

```text
field VID_CTX.draw: VID_SURFACE
field VID_SURFACE.mode: u16

A read_mode(context: VID_CTX → IY) {
    return context->draw.mode.lo
}
```

```asm
read_mode:
    ld a, (iy + VID_CTX.draw + VID_SURFACE.mode)
    ret
```

<a name="external-data-addresses"></a>

### 4.10 External data addresses

Declare an assembly data symbol with `extern data` and take its address with `&`. The `z80asm`
target emits `EXTERN` for referenced data.

```text
extern data bs_storage_ops
HL table_address() { return &bs_storage_ops }
```

```asm
table_address:
    ld hl, bs_storage_ops
    ret
```

<a name="static-data-definitions"></a>

### 4.11 Static data definitions

Use `data` at file scope to define an initialized byte or word. Its
initializer may be a constant expression or, for a word, a data address.
The definition is emitted in source order in the selected section.
Use `name` for the stored value and `&name` for its address.

```text
data cursor: u16 = 0x4000
HL load_cursor() { return cursor }
```

```asm
cursor:
    defw 16384

load_cursor:
    ld hl, (cursor)
    ret
```

<a name="typed-external-data"></a>

### 4.12 Typed external data

Declare the size of a symbol defined in another module to read or write
its contents. On Z80, absolute byte loads and stores use A. Word loads and
stores use a supported register pair.

```text
extern data status: u8
set_status(value → A) { status = value }
```

```asm
set_status:
    ld (status), a
    ret
```

<a name="assembler-constants"></a>

### 4.13 Assembler constants

Uppercase names and qualified offsets remain symbolic. The host assembler supplies their values
and bank addresses.

```text
A = VID_CTX.slot0 ^ VID_CTX.slot1
```

```asm
    ld a, 0 + (VID_CTX.slot0 ^ VID_CTX.slot1)
```

<a name="constants-declared-in-exx"></a>

### 4.14 Constants declared in EXX

Declare one constant with `const NAME = expression` or put several in a
`const { … }` block. Constant expressions can use integer arithmetic,
other constants, and structure sizes and offsets. EXX emits `EQU` or `DEFC`
for definitions in the source being translated.

```text
const {
    SCREEN = 0x4000
    ATTRIBUTES = SCREEN + 0x1800
}
```

```asm
SCREEN EQU 16384
ATTRIBUTES EQU 22528
```

<a name="assembly-origin"></a>

### 4.15 Assembly origin

`origin expression` emits `ORG` at that point in the source. The assembler
applies its own placement rules. z88dk-z80asm can emit a separate binary for
a section with an explicit origin.

```text
origin 0x8000
data marker: u8 = 42
```

```asm
    ORG 32768
marker:
    defb 42
```

<a name="arithmetic-and-bits"></a>

## 5. Arithmetic and bits

<a name="integer-literals"></a>

### 5.1 Integer literals

Use decimal, hexadecimal or binary notation. Both assignments below load 128.

```text
A = 0x80
B = 0b10000000
```

```asm
    ld a, 128
    ld b, 128
```

<a name="accumulator-arithmetic"></a>

### 5.2 Accumulator arithmetic

Choose the destination explicitly. EXX loads the left operand into A before
adding C. The load must preserve the right operand.

```text
A = B + C
```

```asm
    ld a, b
    add a, c
```

<a name="prefix-increment"></a>

### 5.3 Prefix increment

`++reg` increments a register or register alias in place and produces its new
value. Use it on its own, in an assignment, or in a condition. The result wraps
at the register's width. Byte `inc` updates the other arithmetic flags and
preserves CF. Word `inc` preserves all flags.

```text
if ((A = ++column) < columns) return (CF, cursor)
```

```asm
    inc c
    ld a, c
    cp e
    ret c
```

Here `column` is C, `columns` is E, and `cursor` is BC. `cp e` sets the returned CF.

<a name="prefix-decrement"></a>

### 5.4 Prefix decrement

`--reg` decrements a register or register alias in place and produces the new
value. Byte `dec` preserves CF. Word `dec` preserves all flags.

```text
HL shorten(remaining → HL) {
    --remaining
    return remaining
}
```

```asm
shorten:
    dec hl
    ret
```

<a name="postfix-increment"></a>

### 5.5 Postfix increment

`reg++` increments the register. To use the original value, assign it to a
separate register of the same width. This also works inside a parenthesized
assignment in a condition.

```text
if ((A = column++) < columns) return (CF, cursor)
```

```asm
    ld a, c
    inc c
    cp e
    ret c
```

<a name="postfix-decrement"></a>

### 5.6 Postfix decrement

`reg--` decrements the register. A standalone statement discards the original
value. An assignment copies it to a separate register before decrementing.

```text
(A, B) take_count(count → B) clobbers(F) {
    A = count--
    return (A, count)
}
```

```asm
take_count:
    ld a, b
    dec b
    ret
```

<a name="assignment-in-arithmetic"></a>

### 5.7 Assignment in arithmetic

A parenthesized assignment writes the named register and uses that register
as the operand. The expression evaluates operands from left to right and
checks that a nested assignment preserves any value or address still in use.

```text
IY adjust(base → IY) clobbers(DE, CF, HF, N) {
    base += (DE = BS_WORKSPACE_OFF + RST8_DATA_OFF)
    return base
}
```

```asm
adjust:
    ld de, 0 + (BS_WORKSPACE_OFF + RST8_DATA_OFF)
    add iy, de
    ret
```

<a name="zero-extension-from-byte-to-word"></a>

### 5.8 Zero extension from byte to word

`u16(byte)` copies a byte register or its alias into the low half of BC, DE
or HL and clears the high half. The conversion preserves flags. In word
arithmetic it can initialize the destination, as in `HL = u16(A) + BC`.

```text
HL widen(byte → A) { return u16(byte) }
```

```asm
widen:
    ld l, a
    ld h, 0
    ret
```

A word field addressed through IX or IY also accepts `u16(byte)`. EXX
stores the byte at the field offset and zero at the next byte. In an
assignment, `u16(A = source->status)` first evaluates the explicit assignment
to A. The conversion and store use only that byte register and preserve flags.

```exx
field ROW.status: u16
copy_status(row: ROW → IX, source: DEVICE → IY) clobbers(A) {
    row->status = u16(A = source->status)
}
```

```asm
copy_status:
    ld a, (iy + DEVICE.status)
    ld (ix + ROW.status), a
    ld (ix + ROW.status + 1), 0
    ret
```

<a name="register-pair-arithmetic"></a>

### 5.9 Register-pair arithmetic

Increment or decrement a cursor directly. `HL += DE` selects `add hl,de`.

```text
HL += DE
HL -= 1
```

```asm
    add hl, de
    dec hl
```

<a name="register-pair-copies"></a>

### 5.10 Register-pair copies

Copies between BC, DE and HL use two byte loads and preserve flags.

```text
HL copy_pair(src → BC) { return src }
```

```asm
copy_pair:
    ld h, b
    ld l, c
    ret
```

Copies among BC, DE, HL, IX and IY that involve an index register use a
balanced `push` and `pop`. The copy preserves the source and flags and
uses two temporary stack bytes.

```exx
IY copy_pointer(record → HL) { IY = record }
```

```asm
copy_pointer:
    push hl
    pop iy
    ret
```

<a name="register-pair-subtraction"></a>

### 5.11 Register-pair subtraction

Subtracting BC, DE or HL from HL clears carry, then uses `sbc`.
The sequence preserves A and sets the flags from the subtraction.

```text
HL remaining(size → HL, skip → DE) clobbers(F) {
    size -= skip
    return size
}
```

```asm
remaining:
    or a
    sbc hl, de
    ret
```

<a name="register-pair-zero-tests"></a>

### 5.12 Register-pair zero tests

Combine a pair's two bytes with OR in an assignment to A. The condition
uses the flags from that OR.

```text
A has_size(size → BC) clobbers(F) {
    if ((A = B | C)) return 1
    return 0
}
```

```asm
has_size:
    ld a, b
    or c
    jr z, exx__has_size_1
    ld a, 1
    ret
exx__has_size_1:
    ld a, 0
    ret
```

<a name="bit-tests"></a>

### 5.13 Bit tests

`$` selects a constant bit index from 0 to 7. Testing a register or indexed field uses `bit` and
preserves CF.

```text
if (packet->status$3) return 1
return 0
```

```asm
    bit 3, (iy + PACKET.status)
    jr z, exx__example_1
    ld a, 1
    ret
exx__example_1:
    ld a, 0
    ret
```

<a name="bit-writes"></a>

### 5.14 Bit writes

Assign `true` or `false` to select `set` or `res`. Both instructions preserve F.

```text
packet->status$3 = false
```

```asm
    res 3, (iy + PACKET.status)
```

<a name="and-masks"></a>

### 5.15 AND masks

Keep selected bits in A with `&=`. This constant mask emits `and 127` and updates F.

```text
A &= ~(1 << 7)
```

```asm
    and 127
```

<a name="or-masks"></a>

### 5.16 OR masks

Set the mask bits in A with `|=`. This emits `or 128` and updates F.

```text
A |= 0x80
```

```asm
    or 128
```

<a name="exclusive-or"></a>

### 5.17 Exclusive OR

Toggle bits with `^=`. A register operand selects `xor` and updates F.

```text
A ^= E
```

```asm
    xor e
```

<a name="byte-complement"></a>

### 5.18 Byte complement

`~A` inverts all eight bits using `cpl`. CF, S, Z and PV are preserved.

```text
A = ~A
```

```asm
    cpl
```

<a name="accumulator-negation"></a>

### 5.19 Accumulator negation

`A = -A` selects `neg` and updates all six modeled flags. The same form
works with an alias of A as the destination and source.

```text
A = -A
```

```asm
    neg
```

<a name="logical-byte-shifts"></a>

### 5.20 Logical byte shifts

`<<=` shifts left and `>>=` shifts right, filling with zeros. Byte shifts and rotations accept a
byte register or indexed byte field and a count known to EXX (0–255). Each step updates F. Zero
steps preserve the value and flags.

```text
B >>= 2
```

```asm
    srl b
    srl b
```

<a name="arithmetic-right-shift"></a>

### 5.21 Arithmetic right shift

`sra` copies the sign bit into the high bit at each step. Named shifts and
rotations default to one step.

```text
sra(D, 2)
```

```asm
    sra d
    sra d
```

<a name="word-left-shift"></a>

### 5.22 Word left shift

Shifting HL left by one selects `add hl,hl`. It updates CF, HF and N and preserves the remaining
documented flags.

```text
HL <<= 1
```

```asm
    add hl, hl
```

<a name="logical-word-right-shift"></a>

### 5.23 Logical word right shift

`>>=` shifts BC, DE or HL right in place. `HL = value >> 3` assigns a
shifted word to HL. The step count must be known to EXX (0–255).
Each step shifts the high byte with `srl` and feeds its carry into `rr`
on the low byte. The final CF holds the last bit shifted out of the word.
S, Z and PV describe the final low byte. Zero steps preserve flags.

```text
HL >>= 3
```

```asm
    srl h
    rr l
    srl h
    rr l
    srl h
    rr l
```

<a name="multiplication-by-a-power-of-two"></a>

### 5.24 Multiplication by a power of two

`*=` multiplies a register in place. To assign a product, use
`A = value * 4` or `A = 4 * value`. A runtime product requires a factor
known to EXX as a positive power of two and a destination of A, HL, IX or IY.
The result wraps to the destination width. EXX emits one self-add for each
doubling. Flags follow the last ADD. A factor of one emits no additions
and preserves flags.

```text
A *= 4
```

```asm
    add a, a
    add a, a
```

Products of two constant operands are evaluated as constant expressions.
Binary `*` binds tighter than addition and subtraction. Unary `*ptr`
still dereferences the pointer.

<a name="circular-rotations"></a>

### 5.25 Circular rotations

`rlc` rotates left and `rrc` rotates right. The outgoing bit wraps around to the
other end of the byte and is also copied to CF.

```text
rlc(B)
```

```asm
    rlc b
```

<a name="rotations-through-carry"></a>

### 5.26 Rotations through carry

`rl` and `rr` use CF as an extra bit. Here `sra d` puts bit 0 of
D in carry, then `rr e` shifts that bit into E.

```text
sra(D)
rr(E)
```

```asm
    sra d
    rr e
```

<a name="single-byte-accumulator-rotations"></a>

### 5.27 Single-byte accumulator rotations

`rlca()`, `rrca()`, `rla()` and `rra()` select the one-byte instructions
with a fixed accumulator operand. They update A and CF, clear HF and N,
and preserve S, Z and PV. `rla()` and `rra()` also read the incoming CF.
The optional step count must be known to EXX (0–255). With no argument,
EXX emits one instruction. A count of zero preserves A and flags.

```text
rrca(3)
```

```asm
    rrca
    rrca
    rrca
```

<a name="carry-inversion"></a>

### 5.28 Carry inversion

`CF = !CF` requires an available carry flag and selects `ccf`. It copies
the old CF into HF, flips CF and clears N.

```text
CF = !CF
```

```asm
    ccf
```

<a name="addition-with-carry"></a>

### 5.29 Addition with carry

`adc` adds the second operand and incoming CF to the first operand and updates F. Both A
and HL have Z80 forms.

```text
adc(HL, DE)
```

```asm
    adc hl, de
```

<a name="subtraction-with-borrow"></a>

### 5.30 Subtraction with borrow

`sbc` subtracts the second operand and incoming CF from the first and updates F. Here it
selects `sbc a,e`.

```text
sbc(A, E)
```

```asm
    sbc a, e
```

<a name="decimal-adjustment"></a>

### 5.31 Decimal adjustment

`daa()` applies Z80 decimal adjustment to A after packed BCD arithmetic.
It reads A, CF, HF and N. It updates A, CF, HF, S, Z and PV and preserves N.

```text
A add_nine(value → A) clobbers(F) {
    A += 0x09
    daa()
}
```

```asm
add_nine:
    add a, 9
    daa
    ret
```

<a name="stack-and-register-banks"></a>

## 6. Stack and register banks

<a name="scoped-register-saves"></a>

### 6.1 Scoped register saves

`keep` pushes register pairs in list order and pops them in reverse order. Aliases are valid here.
This copy preserves both pointers, the count and AF, using eight bytes of stack.

```text
copy_bytes(source → HL, destination → DE, count → BC) {
    keep(AF, source, destination, count) {
        ldir(destination, source, count)
    }
}
```

```asm
copy_bytes:
    push af
    push hl
    push de
    push bc
    ldir
    pop bc
    pop de
    pop hl
    pop af
    ret
```

Nested blocks restore from the inside out. An early `return` restores all active saves. A `break`
restores only the blocks it leaves. Conditions use the flags at the branch, before restoration.
EXX reports an error if it cannot prove that restoring a pair preserves a live result or a tail-call
argument. For example, when returning A, place `return 5` after `keep(AF)` to return the new value.
Manual pushes and pops inside the block must balance above its saved words.

<a name="user-defined-saves"></a>

### 6.2 User-defined saves

Declare `guard name(const parameter) { save { … } restore { … } }` at file
scope in an EXX source or shared ABI. Guard calls in `keep` accept constant
expressions, including assembler symbols such as `BUFFER_ADDR`. The same
values are visible in both sections. A guard parameter used as a stack size
or an unroll count must resolve to an integer during EXX translation.
Register aliases declared within a section are local to it.

```text
extern (D, E) read_window(window → A) clobbers(AF, BC, HL)
extern write_window(window → B, entry → DE) clobbers(AF, BC)
extern A draw() clobbers(F)

guard window_map(const window) {
    save {
        (D, E) = read_window(A = window)
        push(DE)
    }
    restore {
        pop(DE)
        keep(AF) { write_window(B = window, DE) }
    }
}

A draw_with_saved_windows() clobbers(BC, DE, HL, F) {
    keep(window_map(1), window_map(3)) { return draw() }
}
```

Save sections run in list order and restore sections run in reverse order
on every exit from `keep`, including `return`, `break` and `goto`. A call in a
return runs before restoration. The restore section must consume exactly the
words left by its save section and preserve the return values. Within a guard
section use EXX stack operations and ordinary procedure calls. Inline ASM,
`via` calls, nested guards, `return`, labels and `goto` are unavailable there.

<a name="stack-buffers-shared-by-save-and-restore"></a>

#### 6.2.1 Stack buffers shared by `save` and `restore`

A guard can declare `stack(size, name → register)` after its parameters. Each
activation reserves its own buffer before `save` and releases it after
`restore`. The pointer is bound in both sections. EXX restores its register
at the end of each section and preserves the flags while calculating the
address. The size is a compile-time integer and may use a guard parameter.
Within each section, balance any additional pushes and pops.

`keep(guard_call(...) → name) { … }` exposes the pointer in the body under
a local alias. The alias uses the register declared in the guard's
`stack(...)` and follows the usual register clobber rules. Use distinct
registers for multiple buffer bindings in one `keep`. In a nested `keep`,
the inner guard can reuse the outer pointer register. Leaving the inner
scope restores its previous value. The pointer remains valid until
the end of the guard's `restore`, including on early exits.

```exx
const MESSAGE_LEN = 48
extern data message
extern (CF, A, DE) write_text(buffer → HL) clobbers(HL, F)

guard rom_bytes(const source, const size) stack(size, bytes → HL) {
    save {
        DE = bytes
        HL = source
        BC = size
        ldir(DE, HL, BC)
    }
    restore {}
}

(CF, A, DE) print_message() clobbers(BC, HL, F) {
    keep(rom_bytes(&message, MESSAGE_LEN) → text) {
        return write_text(HL = text)
    }
}
```

```text
extern map_save(window → B, snapshot → IX) clobbers(AF, BC, DE, HL)
extern map_restore(snapshot → IX) clobbers(AF, BC, DE, HL)
extern (CF, A) draw()
extern (CF, A) finish()

guard map_window(const window) stack(6, snapshot → IX) {
    save { map_save(B = window, snapshot) }
    restore { keep(AF) { map_restore(snapshot) } }
}

(CF, A) draw_with_windows() clobbers(BC, DE, HL, F) {
    keep(map_window(1), map_window(3)) {
        (CF, A) = draw()
        if (CF) return
        (CF, A) = finish()
    }
}
```

An early return restores window 3 and frees its buffer, then restores window
1 and frees the other buffer. The explicit `keep(AF)` preserves the status
across `map_restore`.

<a name="local-stack-buffers"></a>

### 6.3 Local stack buffers

`stack(size, name → register) { … }` reserves uninitialized bytes for the
block and binds their address to a register. The size must be a compile-time
integer. Z80 supports HL, IX and IY and sizes from 1 to 65532 bytes.
The block saves and restores the pointer register. It preserves incoming
flags and releases the bytes on every exit without changing the results.
A return call inside the block runs before the cleanup.

For guard buffers and ordinary stack blocks, EXX uses a full-width SP
adjustment when it is shorter than byte-by-byte adjustment. The compact
sequence preserves registers and flags using eight temporary stack bytes.

```text
extern A read_sample(sample → IX) clobbers(IX)
A sample_status() {
    stack(2, sample → IX) {
        return read_sample(sample)
    }
}
```

```asm
sample_status:
    push ix
    push af
    ld ix, 0
    add ix, sp
    pop af
    ld sp, ix
    call read_sample
    inc sp
    inc sp
    pop ix
    ret
```

<a name="stack-saves"></a>

### 6.4 Stack saves

`push` saves a word and `pop` restores it into the chosen pair. EXX tracks which parts were
initialized across calls. A restored BC can be preserved by the caller’s ABI. Stack depth must
match at joins and return to its entry value at every exit, including tail calls. SP is reserved
for the call stack. Keep saved words intact when writing through pointers.

```text
extern work() clobbers(BC)
run_preserving_bc() {
    push(BC)
    work()
    pop(BC)
}
```

```asm
run_preserving_bc:
    push bc
    call work
    pop bc
    ret
```

<a name="register-pair-exchange"></a>

### 6.5 Register-pair exchange

Exchange DE and HL in one instruction. Both `ex(DE, HL)` and `ex(HL, DE)` emit the same code.

```text
ex(DE, HL)
```

```asm
    ex de, hl
```

<a name="exchange-with-the-stack"></a>

### 6.6 Exchange with the stack

`ex_sp` exchanges HL, IX or IY with a saved word. Here IX receives the previous BC, then DE
receives the previous IX.

```text
push(BC)
ex_sp(IX)
pop(DE)
```

```asm
    push bc
    ex (sp), ix
    pop de
```

<a name="shadow-registers"></a>

### 6.7 Shadow registers

`ex(AF)` selects `ex af,af'`. Use `exx()` to exchange BC, DE and HL with their shadow pairs together.
Use `AF'`, `BC'`, `DE'` and `HL'` in ABI declarations and inline `asm` contracts.
Write the apostrophe directly after the pair name. The example writes the alternate
HL and restores the active bank.

```text
set_alt_pointer(pointer → HL) clobbers(HL') {
    push(pointer)
    exx()
    pop(HL)
    exx()
}
```

```asm
set_alt_pointer:
    push hl
    exx
    pop hl
    exx
    ret
```

<a name="ports-and-block-operations"></a>

## 7. Ports and block operations

<a name="port-input"></a>

### 7.1 Port input

With BC, `in` uses the full port address, updates flags and preserves CF. In the immediate
form, `A = in(0xFE)`, incoming A supplies the high address byte and F is preserved.

```text
D = in(BC)
```

```asm
    in d, (c)
```

<a name="port-output"></a>

### 7.2 Port output

`out(BC, E)` outputs E at the full BC address. In the immediate form shown here, A supplies
both the high address byte and the value written. Both forms preserve F.

```text
out(0xFE, A)
```

```asm
    out (254), a
```

<a name="block-copy"></a>

### 7.3 Block copy

`ldir()` copies from HL to DE with BC as the count. An initial zero copies 65,536 bytes.
Use `ldi`, `ldir`, `ldd` or `lddr` to choose direction and repetition.
Every block operation accepts either empty parentheses or its full register list. Both forms
read and modify the same registers and flags. The explicit form checks aliases in order:
with the bindings below, `ldir(src, dst, count)` is a compile-time error.

```text
(dst, src, count) → (DE, HL, BC)
ldir(dst, src, count)
```

```asm
    ldir
```

<a name="block-search"></a>

### 7.4 Block search

`cpir()` compares A with bytes starting at HL until it finds a match or exhausts BC.
The search family includes `cpi`, `cpir`, `cpd` and `cpdr`.

```text
cpir(HL, A, BC)
```

```asm
    cpir
```

<a name="block-input"></a>

### 7.5 Block input

`inir()` fills memory starting at HL. C supplies the low port byte. B counts transfers and
supplies the high port byte. The input family includes `ini`, `inir`, `ind` and `indr`.
After block I/O the analyzer exposes Z and treats the
remaining flags as clobbered.

```text
inir(HL, C, B)
```

```asm
    inir
```

<a name="block-output"></a>

### 7.6 Block output

`otir()` sends bytes starting at HL to the port, advancing HL and decrementing B at each
transfer. The output family includes `outi`, `otir`, `outd` and `otdr`.

```text
otir(C, HL, B)
```

```asm
    otir
```

<a name="assembly-blocks"></a>

## 8. Assembly blocks

<a name="file-scope-assembly"></a>

### 8.1 File-scope assembly

Use `asm { … }` to place tables, labels, macros or assembler directives between EXX procedures.
All targets emit the body in source order after the generated module header. Indentation, symbol
spelling and comments inside the body pass through to the selected assembler. Write conditional
assembly in its native dialect. EXX provides no separate `#define` or `#ifdef` preprocessor.

```text
asm {
hex_digits:
    defb "0123456789ABCDEF"
}
```

```asm
hex_digits:
    defb "0123456789ABCDEF"
```

<a name="inline-assembly-with-a-register-contract"></a>

### 8.2 Inline assembly with a register contract

Inside a procedure, write the registers read in parentheses, the results after the arrow and
other modified registers in `clobbers`. A contract can use register aliases. Inside the
assembler text use the physical names. An omitted list is empty, so `asm { nop }` preserves
all registers and flags. EXX uses the declaration to check surrounding code. The author of the
block must honour it, preserve stack balance and pass control to the following EXX statement.
Declare external references used solely in raw assembly using the assembler’s directives.

```text
A invert(value → A) clobbers(HF, N) {
    asm(value) → value clobbers(HF, N) {
        cpl
    }
    return value
}
```

```asm
invert:
        cpl
    ret
```
