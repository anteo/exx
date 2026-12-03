# Changelog

## v0.7.0

### Build and CI

- (clion) update EXX syntax support

### Documentation

- (readme) explain register control and ABI checks
- (manual) number sections and link them from changelog
- (manual) move branch selection details from readmes
- (readme) add Built with Codex badge

### Features

- (calls) support [symbolic defaults](MANUAL.md#default-arguments)
- (control) add [for loops](MANUAL.md#for-loops)
- (keep) support [symbolic guard arguments](MANUAL.md#user-defined-saves)
- (guard) expose [stack buffers in keep](MANUAL.md#stack-buffers-shared-by-save-and-restore)
- (z80) support [zero extension into word fields](MANUAL.md#zero-extension-from-byte-to-word)
- (z80) support [index register copies](MANUAL.md#register-pair-copies)

### Fixes

- (vscode) scope clobbers(any) to EXX contracts
- (zed) respect statement boundaries across lines
- (zed) restrict for clauses to supported operations

### Other changes

- (editors) add CLion plugin submodule

### Performance

- (z80) compact large stack buffer adjustments

## v0.6.0

### Documentation

- (install) document per-extension install commands

### Features

- (calls) support inline register pair arguments · [Register parameters](MANUAL.md#register-parameters)
- (calls) support default register arguments · [Default arguments](MANUAL.md#default-arguments)
- (keep) support user-defined guards · [User-defined saves](MANUAL.md#user-defined-saves)
- (keep) support stack buffers in guards · [Stack buffers shared by `save` and `restore`](MANUAL.md#stack-buffers-shared-by-save-and-restore)
- (abi) allow clobbers(any) · [Register ABI](MANUAL.md#register-abi)
- (calls) support checked calls and error handlers · [Checked calls with `try`](MANUAL.md#checked-calls-1)

### Fixes

- (zed) resolve the macro operand grammar conflict
- (zed) replace dangling extension symlinks
- (zed) highlight identifiers after whitespace

## v0.5.0

### Features

- (z80) support logical word right shifts · [Logical word right shift](MANUAL.md#logical-word-right-shift)
- (layouts) support byte access to word fields · [Bytes of a word field](MANUAL.md#bytes-of-a-word-field)
- (z80) support counted accumulator rotations · [Single-byte accumulator rotations](MANUAL.md#single-byte-accumulator-rotations)
- (calls) support typed indirect calls · [Indirect calls](MANUAL.md#indirect-calls)
- (calls) bind extern calls to assembler macros · [Calls through assembler macros](MANUAL.md#calls-through-assembler-macros)
- (layouts) read packed bit fields · [Packed bit fields](MANUAL.md#packed-bit-fields)
- (flags) name arithmetic flag results · [Explicit arithmetic flags](MANUAL.md#explicit-arithmetic-flags)
- (control) unroll blocks at translation time · [Compile-time unrolling](MANUAL.md#compile-time-unrolling)
- (flags) return conditions in Z and CF · [Returning a condition in Z or CF](MANUAL.md#returning-a-condition-in-z-or-cf)

### Fixes

- (z80) record the encoded size of RET

### Tests

- (z80) update unsupported word shift case

## v0.4.0

### Documentation

- (exx) simplify the stack structure example
- (examples) demonstrate stack calls with structures

### Features

- (syntax) **Breaking.** spell shadow register pairs with apostrophes · [Shadow registers](MANUAL.md#shadow-registers)
- (build) generate Make dependencies for ABI imports
- (abi) support optional procedure results · [Optional results](MANUAL.md#optional-results)
- (abi) support typed register aliases · [Typed register aliases](MANUAL.md#typed-register-aliases)
- (abi) detect stale register aliases · [Register aliases after a write](MANUAL.md#register-aliases-after-a-write)
- (z80) add accumulator rotates and unary operations · [Single-byte accumulator rotations](MANUAL.md#single-byte-accumulator-rotations) · [Carry inversion](MANUAL.md#carry-inversion) · [Accumulator negation](MANUAL.md#accumulator-negation)
- (z80) allow incrementing and decrementing memory bytes · [Incrementing or decrementing a memory byte](MANUAL.md#incrementing-or-decrementing-a-memory-byte)
- (z80) support word loads through HL and byte widening · [Word loads through HL](MANUAL.md#word-loads-through-hl) · [Zero extension](MANUAL.md#zero-extension-from-byte-to-word)
- (stack) add scoped stack buffers · [Local stack buffers](MANUAL.md#local-stack-buffers)
- (z80) support decimal adjust instruction · [Decimal adjustment](MANUAL.md#decimal-adjustment)
- (aliases) support explicit register relocation · [Moving a register alias](MANUAL.md#moving-a-register-alias)
- (z80) support power-of-two multiplication · [Multiplication by a power of two](MANUAL.md#multiplication-by-a-power-of-two)

### Fixes

- (quicklook) highlight lowercase shadow registers

### Performance

- (z80) merge identical return sequences
- (z80) omit jumps to adjacent procedures
- (z80) hoist common loads and shorten zero assignments

## v0.3.0

### Documentation

- (exx) add a quick reference for coding agents

### Features

- (syntax) return declared results at procedure exits
- (abi) support incoming stack arguments
- (layout) share structure declarations with assemblers
- (syntax) add constant and origin declarations
- (cli) configure generated assembly indentation
- (asm) emit procedure-local labels for native targets
- (syntax) support do-while loops
- (abi) import shared declarations with use
- (syntax) expose low and high bytes of register pairs
- (abi) lower outgoing stack arguments

## v0.2.1

### Features

- (syntax) **Breaking.** put procedure results before names
- (syntax) add register increment and decrement operators

### Fixes

- (highlight) style flags like registers
- (release) publish GitHub releases with changelog notes

### Tests

- (abi) use result prefixes in interface fixtures

## v0.2.0

### Documentation

- (readme) clarify generic Z80 assembly output

### Features

- (quicklook) add separate build and install targets
- (editors) add EXX highlighting for Zed and VS Code

### Fixes

- (release) push release commits and tags atomically

### Refactoring

- (build) delegate test and release targets

## v0.1.0

### Documentation

- (readme) document the compiler in English and Russian
- (readme) pair EXX examples with assembly and compare languages
- (exx) split syntax manuals from project documentation

### Features

- (compiler) translate register-bound EXX procedures to Z80 assembly
- (compiler) register backends and check shared procedure contracts
- (z80) support bit operations and carry arithmetic
- (compiler) add typed memory access and counted loops
- (z80) track stack transfers and support port and block operations
- (compiler) preserve register pairs across scoped exits with keep
- (codegen) preserve source comments in generated assembly
- (compiler) support native assembly blocks with register contracts
- (z80) select short branches when destinations are in range
- (compiler) support embedded structure fields
- (z80) lower register-pair copies and arithmetic
- (z80) fold guarded calls and tail jumps
- (compiler) allow nested assignments in arithmetic
- (compiler) support local labels and checked goto
- (compiler) define and access typed static data
- (quicklook) add macOS previews for EXX sources
- (release) add EXX versioning and local release workflow

### Tests

- (codegen) compare example output with assembly fixtures
- (build) expose test suites through Make

