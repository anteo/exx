# EXX

[![English](https://img.shields.io/badge/lang-en-blue.svg)](README.md) [![Русский](https://img.shields.io/badge/lang-ru-green.svg)](README.ru.md)

EXX is a higher-level assembly language for the Z80. Named register values,
expressions and structured control flow make assembly source much easier to
read. EXX generates readable Z80 assembly for firmware, drivers and routines
with a hand-written calling convention.

**You choose the physical registers for arguments, results and temporary
values.** This makes register effects predictable. On return from an EXX
procedure, every modeled register and flag outside its declared results
and `clobbers(...)` retains its original value.

[Syntax manual](MANUAL.md) · [Quick reference for coding agents](QUICK_REFERENCE.md)

## What EXX gives you

- **An explicit register contract.** `buffer → HL` specifies where an input
  arrives. `(CF, A)` declares a flag and a register as results. `clobbers(...)`
  lists the registers and flags a call may change.
- **Checks across calls and exits.** EXX catches an argument in the wrong
  register, a required result left undefined on a return path, and changes
  to registers the procedure promises to preserve. It also checks stack
  balance and reads of unavailable registers or flags.
- **Names for register values.** A binding such as `cursor → BC` gives the
  pair a name without emitting an instruction. `cursor.lo` and `cursor.hi`
  refer to `C` and `B`. `E ← count` explicitly moves the value and rebinds its
  name. EXX catches reads through aliases whose values have been overwritten.
- **Direct Z80 operations.** Use port I/O, block transfers, rotations and
  the alternate register set. An assignment such as `(A, borrow → CF) = A - 7`
  names the carry produced by the subtraction so you can test it later.
- **Control flow and cleanup.** Use `if`, `while` and `repeat(B)` for
  branches and loops. `keep` restores registers or user-defined state on
  block exit. `try(CF, A)` checks error results and runs the required cleanup
  before returning or entering `else`.
- **Memory and stack layouts.** Name structure and bit fields, access
  memory through register pointers, and declare packed stack arguments by
  type or explicit offset. Scoped stack buffers have a named pointer and
  are released on block exit.
- **Integration with existing ASM.** Share calling conventions in `.abi`
  files, describe external routines with `extern`, and call assembler
  macros through `via`. Inline `asm` blocks can declare their register effects.

## Advancing a text cursor

Advance the text cursor by one column, wrapping at the right edge. The
cursor arrives in `BC`, the column and row limits in `E` and `D`. `CF`
reports whether the advance fits without scrolling.

```exx
(CF, BC) zx__console_advance(cursor → BC, geometry → DE) clobbers(A, F) {
    (column, columns, rows) → (C, E, D)
    if ((A = ++column) < columns) return
    return zx__console_newline(cursor, rows)
}
```

```asm
zx__console_advance:
    inc c
    ld a, c
    cp e
    ret c
    jr zx__console_newline
```

`column` names C, so `++column` updates the low byte of the cursor in place.
The source explicitly uses A for the comparison. EXX checks that the tail
call supplies the callee's inputs in `BC` and `D` and returns the same
`(CF, BC)` results. [Full source](examples/sdk_console_cursor.exx) · [Generated ASM](tests/golden/asm/sdk_console_cursor.asm)

### Checked calls with cleanup

One `try(CF, A)` can check a chain of calls whose ABI guarantees `CF` and `A`.
On error, EXX restores the active page before the handler converts the status
in A to the result in BC.

```exx
BC draw(config → A, color → E) clobbers(AF) {
    try(CF, A) {
        A = read_config(config)
        keep(preserve_page()) {
            if (A == 0) A = 1
            else A = 3
            selected_page = A
            draw_frame(A = color)
        }
    } else return u16(A)
    return 0
}
```

The example also shows the single-call form `A = try(CF) read_config(config) else return u16(A)`.
[Complete EXX example](examples/checked_calls.exx) · [asm](tests/golden/asm/checked_calls.asm) · [z80asm](tests/golden/z80asm/checked_calls.asm)

## Build a module

EXX requires Python 3.10 or newer and uses only the standard library.

### Assembly fragment

The `asm` target emits a plain Z80 assembly fragment for inclusion in an
assembly project. The surrounding source determines its address. The examples
are tested with sjasmplus, which includes the fragment with `INCLUDE "cursor.asm"`.

```sh
./exx --target asm examples/sdk_console_cursor.exx -o cursor.asm
```

The two cursor routines can now be included together. [Generated cursor.asm](tests/golden/asm/sdk_console_cursor.asm)

Use `--target sjasmplus` to include native `STRUCT … ENDS` declarations in
the fragment. Use `asm` for portable output with numeric structure offsets.

### Linkable assembly module

The `z80asm` target emits the same instructions with `SECTION`, `PUBLIC` and `EXTERN` for
`z88dk-z80asm`. Link the object with other ASM modules. A C caller needs a compatible calling
convention or an ASM adapter.

```sh
./exx --target z80asm --section code_clib examples/sdk_console_cursor.exx -o cursor.asm
z88dk-z80asm cursor.asm
```

The generated module begins with these directives.

```asm
    SECTION code_clib
    PUBLIC zx__console_newline
    PUBLIC zx__console_advance
```

### Assembly indentation

`--indent N` sets the number of spaces per level in generated ASM. The default
is four. Code inside `asm { … }` keeps its original indentation.

```sh
./exx --target z80asm --indent 8 examples/sdk_console_cursor.exx -o cursor.asm
```

### CPU selection

Use `--platform` to select the CPU. By default EXX uses the first platform supported by the
target. Omitting `-o` prints the assembly to stdout.

```sh
./exx --platform z80 --target asm examples/advance_block.exx
```

The output contains both the routine and its caller. [Generated advance_block.asm](tests/golden/asm/advance_block.asm)

### Assembler includes

Use `--include` to place layout and constant definitions before the generated procedures.

```sh
./exx --target asm --include layout.inc examples/buffer.exx -o buffer.asm
```

```asm
    INCLUDE "layout.inc"
```

### Sharing structures with ASM

Define the records with `struct` in `layout.abi`. Pass that file as
`--abi layout.abi` to each EXX translation and generate an include for ASM.

```sh
./exx --target sjasmplus --layouts-only layout.abi -o layout.sjasm.inc
./exx --target z80asm --layouts-only layout.abi -o layout.z80asm.inc
```

In ASM, include the file for your assembler. sjasmplus can use the generated
structures to declare instances and access members such as `CELL.surface.page1`.
z88dk-z80asm gets the corresponding offsets such as `CELL_surface_page1` and
the size `CELL`, which can be used to reserve storage with `defs CELL`.

### Shared interfaces

Load the same declarations in the caller and the implementation. EXX checks input registers,
layouts, result order and clobbers. Put `use "video.abi"` in both source files to resolve
the path relative to each file, or pass `--abi` from the build. External ASM implementations
must honour their declarations. The [syntax manual](MANUAL.md#importing-abi-declarations)
shows how to import several files or share dependencies between ABI files.

```sh
./exx --target z80asm --abi video.abi video.exx -o video.asm
./exx --target z80asm --abi video.abi caller.exx -o caller.asm
```

For example, put `extern A read_page(page → E)` in `video.abi`. With
`A read_page(page → E) { return page }` in `video.exx` and
`A fetch_page(page → E) { return read_page(page) }` in `caller.exx`, the two modules use the same symbol.

```asm
; video.asm
    SECTION code_user
    PUBLIC read_page

read_page:
    ld a, e
    ret
```

```asm
; caller.asm
    SECTION code_user
    PUBLIC fetch_page
    EXTERN read_page

fetch_page:
    jp read_page
```

### Make integration

Include `exx.mk` and register the generated assembly targets. `exx_compile` writes an `.asm.d`
file next to each `.asm`. Make uses it to rebuild when an ABI file from `use` or `EXX_ABI` changes,
including indirect imports.

```make
include path/to/exx/exx.mk
EXX_TARGET := asm
EXX_ABI := video.abi
EXX_OUTPUTS := build/video.asm

all: $(EXX_OUTPUTS)

$(EXX_OUTPUTS): build/%.asm: src/%.exx $(EXX_TOOL_DEPS)
	$(exx_compile)

$(eval $(call exx_include_dependencies,$(EXX_OUTPUTS)))
```

For a custom rule, pass `--depfile build/video.asm.d` alongside `-o build/video.asm`.

## Editor highlighting

Zed and VS Code recognize `.exx` files and highlight EXX syntax and embedded
Z80 assembly using the active theme. Run `make install` from the repository
root to build and install the extensions for editors it finds. The installer
prints a message for each missing editor and returns an error if a build or
installation fails. It looks for `zed`, `zeditor`, and `code` on `PATH` and
also checks the system and user Applications folders on macOS.

- **Zed.** `make zed-install` registers `build/zed/exx` as a local dev extension.
  Keep that directory while the extension is installed. Restart Zed if it was
  open. To install through the editor, run `make zed` and
  select `build/zed/exx` with **Install Dev Extension**. Building requires
  Node.js and the [Tree-sitter CLI](https://tree-sitter.github.io/tree-sitter/cli/).
  The first build may download the WASI SDK for Tree-sitter.
- **VS Code.** `make vscode-install` uses the VS Code CLI. Set `CODE` to use a
  specific executable. Building requires Node.js 20 or later and npm. For
  installation through the editor, run `make vscode` and select `build/exx.vsix`
  with **Extensions: Install from VSIX**.

`make editors` builds both extensions and also builds Quick Look on macOS.
Each integration also has its own `make install` target. Run one of these
commands from the repository root.

```sh
make -C tools/editors/vscode install
make -C tools/editors/zed install
make -C tools/macos-quicklook install
```

For CLion and other JetBrains IDEs, initialize the [Z80 Assembler plugin
submodule](tools/editors/clion) with `git submodule update --init tools/editors/clion`
and follow the build instructions in its README.

## Quick Look on macOS

The Quick Look extension previews `.exx` files in Finder with highlighting
for keywords, Z80 registers, flags, numbers, strings and comments.
Build and install it from the repository root with the macOS developer tools.

```sh
make quicklook-install
```

The installer registers the extension in `~/Applications/EXX File Type.app`.
Select an EXX file in Finder and press Space.
To build the app separately, run `make quicklook`. The signed app is in
`build/quicklook/`.

## Automatic branch selection

For both `asm` and `z80asm`, EXX emits `jr` for unconditional jumps and for
`Z`, `NZ`, `C`, or `NC` when the destination is −128 to +127 bytes from the
end of the instruction. This also applies to a tail jump to another procedure
in the same module. Other conditions, external destinations, and jumps across
a raw assembly block use `jp`. Instructions written inside `asm` pass through verbatim.

[Conditional branch example](MANUAL.md#conditional-branching)

## Complete examples

- [inline_asm.exx](examples/inline_asm.exx) — hexadecimal lookup table and inline assembly with register effects. [asm](tests/golden/asm/inline_asm.asm) · [z80asm](tests/golden/z80asm/inline_asm.asm)
- [buffer.exx](examples/buffer.exx) — symbol addresses, word fields and bounded buffer copying. [asm](tests/golden/asm/buffer.asm) · [z80asm](tests/golden/z80asm/buffer.asm)
- [transfer.exx](examples/transfer.exx) — stack saves, shadow registers and port access. [asm](tests/golden/asm/transfer.asm) · [z80asm](tests/golden/z80asm/transfer.asm)
- [stack_call.exx](examples/stack_call.exx) — by-value structure and byte arguments packed into two pushes, then read through an IX frame. [asm](tests/golden/asm/stack_call.asm) · [z80asm](tests/golden/z80asm/stack_call.asm)
- [bit_operations.exx](examples/bit_operations.exx) — indexed bits and a signed shift across two registers. [asm](tests/golden/asm/bit_operations.asm) · [z80asm](tests/golden/z80asm/bit_operations.asm)
- [video_plan_plane.exx](examples/video_plan_plane.exx) — video plane selection with external calls and flag results. [asm](tests/golden/asm/video_plan_plane.asm) · [z80asm](tests/golden/z80asm/video_plan_plane.asm)
- [sdk_console_cursor.exx](examples/sdk_console_cursor.exx) — text cursor advance and line wrapping with a register ABI. [asm](tests/golden/asm/sdk_console_cursor.asm) · [z80asm](tests/golden/z80asm/sdk_console_cursor.asm)
- [advance_block.exx](examples/advance_block.exx) — loop with three results in A, HL and DE. [asm](tests/golden/asm/advance_block.asm) · [z80asm](tests/golden/z80asm/advance_block.asm)

## Language comparison

| Language | Strengths and typical uses | Limitations |
| --- | --- | --- |
| **EXX** | Register names and flags are part of the interface. A driver can return a status in CF alongside a byte in A, and `keep(BC)` can preserve a caller’s counter across several exits. EXX checks these contracts across branches and calls. | You choose working registers and write the moves. Even a byte comparison between C and D needs an explicit accumulator load. Algorithms with many intermediate values require more bookkeeping. |
| **Wiz** | Structures, arrays, pointers and individual bits make hardware data layouts readable. A field such as `monster.flags$0` names a bit directly. Banks and compile-time expressions are useful for game data and memory maps. | Expression selection depends on the target CPU’s registers and addressing modes. An expression with no instruction match must be split into supported steps. Moving hardware-specific code to another Wiz target can require rewriting it. [Wiz language guide](https://github.com/wiz-lang/wiz) · [Z80 bit-field examples](https://github.com/wiz-lang/wiz/blob/5a8ea1ce15953d6ed9d222a54a31cb6447c79121/tests/block/z80_bitindex_i8.wiz) |
| **Z80HLA** | Structured loops and branches fit hand-written instruction sequences. A loop can end with `dec a` followed by `while(nz)`, using the flag that the decrement just set. Structures and unions give names to data layouts. | The programmer selects loads, temporaries and arithmetic instructions. A `function` declaration has an empty parameter list, so callers must track the argument registers and flag results by convention. [Z80HLA manual](https://github.com/internalregister/z80hla/blob/master/MANUAL.md) |
| **C with SDCC** | Locals, pointers, arrays and compound expressions suit parsers, state machines and buffer algorithms. The optimizer allocates registers, so adding an intermediate value rarely requires reorganizing the whole routine. | The generated instruction sequence depends on optimization. For a loop with a fixed cycle budget, inspect the generated ASM. A hardware flag used as an extra return value can require an assembly wrapper. [SDCC manual](https://sdcc.sourceforge.net/doc/sdccman.pdf) |

### Build integration

| Tool | Output and integration |
| --- | --- |
| **EXX** | Include the generated `asm` in the host assembler, or assemble the `z80asm` output with `z88dk-z80asm` and link the object. [Build a module](#build-a-module) |
| **Wiz** | Wiz lays out banks and writes a raw binary or a supported console ROM image. When embedding a separately built binary, the host project must agree on placement and external addresses. [Wiz output formats](https://github.com/wiz-lang/wiz#features) |
| **Z80HLA** | The assembler reads one entry file, follows its includes and writes a binary. An instruction listing is optional. [Z80HLA command-line options](https://github.com/internalregister/z80hla#using-it) |
| **SDCC** | Use `sdcc -mz80 -c` to build a relocatable object for a compatible linker, or `sdcc -mz80 -S` to inspect the assembly. Mixed C and ASM modules must agree on the calling convention. [SDCC manual](https://sdcc.sourceforge.net/doc/sdccman.pdf) |

## Compiler development

### CPU platform registration

The tokenizer and parser in `exxlang/tokenizer.py` and `exxlang/parser.py` build nodes from
`exxlang/syntax.py`. A registered platform defines register overlap, selects instructions and
records their effects. Branches describe their destination and fallthrough for the shared flow
analysis. The Z80 implementation starts with this declaration.
[Z80 platform](exxlang/platforms/z80.py)

```python
@platforms.register
class Z80:
    name = "z80"
    ...
```

### Assembler target registration

A target declares its supported platforms and can override the assembly header and operand
spelling. The registries discover modules in `exxlang/platforms/` and `exxlang/targets/`. The
CLI uses the registered names to check the selected combination.
[Plain ASM target](exxlang/targets/asm.py)

```python
@targets.register
class PlainAsm(Assembler):
    name = "asm"
    platforms = ("z80",)
```

### Assembly text regression tests

The unit suite runs each `examples/*.exx` through the CLI and compares its complete output to
`tests/golden/asm/` and `tests/golden/z80asm/`. A mismatch shows the changed lines. Review the
reference files when changing the output intentionally. Tokenizer, parser and register contracts
have dedicated tests. CPU-specific tests live in `tests/platforms/`.

```sh
make test
```

### Binary comparison

The assembly check compares both binaries for every example. The video-plane test supplies
matching layout constants and four external helper stubs at the same addresses. Put sjasmplus
and z88dk-z80asm on PATH or set `SJASMPLUS` and `Z88DK_Z80ASM` to their paths.

```sh
make test-asm
```
