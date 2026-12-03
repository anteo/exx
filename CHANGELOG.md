# Changelog

## v0.6.0

### Documentation

- (install) document per-extension install commands

### Features

- (calls) support inline register pair arguments
- (calls) support default register arguments
- (keep) support user-defined guards
- (keep) support stack buffers in guards
- (abi) allow clobbers(any)
- (calls) support checked calls and error handlers

### Fixes

- (zed) resolve the macro operand grammar conflict
- (zed) replace dangling extension symlinks
- (zed) highlight identifiers after whitespace

## v0.5.0

### Features

- (z80) support logical word right shifts
- (layouts) support byte access to word fields
- (z80) support counted accumulator rotations
- (calls) support typed indirect calls
- (calls) bind extern calls to assembler macros
- (layouts) read packed bit fields
- (flags) name arithmetic flag results
- (control) unroll blocks at translation time
- (flags) return conditions in Z and CF

### Fixes

- (z80) record the encoded size of RET

### Tests

- (z80) update unsupported word shift case

## v0.4.0

### Documentation

- (exx) simplify the stack structure example
- (examples) demonstrate stack calls with structures

### Features

- (syntax) **Breaking.** spell shadow register pairs with apostrophes
- (build) generate Make dependencies for ABI imports
- (abi) support optional procedure results
- (abi) support typed register aliases
- (abi) detect stale register aliases
- (z80) add accumulator rotates and unary operations
- (z80) allow incrementing and decrementing memory bytes
- (z80) support word loads through HL and byte widening
- (stack) add scoped stack buffers
- (z80) support decimal adjust instruction
- (aliases) support explicit register relocation
- (z80) support power-of-two multiplication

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

