"""Parse the EXX token stream into a syntax tree."""

from dataclasses import replace
import re

from .diagnostics import ExxError
from .syntax import (
    AbiUse, AsmBlock, BitRange, Constant, DataSymbol, Expr, Field, Guard, Layout, MacroCall, Origin, Param, Proc, Program,
    RegisterBinding, StackAllocation, Stmt, Struct,
)
from .tokenizer import Token, tokenize


_ASSIGN = frozenset({"=", "^=", "+=", "-=", "*=", "&=", "|=", "<<=", ">>="})
_UPDATE = frozenset({"++", "--"})
_PRECEDENCE = {
    "||": 1,
    "&&": 2,
    "|": 3, "^": 4, "&": 5,
    "==": 6, "!=": 6,
    "<": 7, "<=": 7, ">": 7, ">=": 7,
    "<<": 8, ">>": 8,
    "+": 9, "-": 9,
    "*": 10,
}


class _Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.index = 0

    @property
    def token(self) -> Token:
        return self.tokens[self.index]

    def _advance(self) -> Token:
        token = self.token
        self.index += 1
        return token

    def _accept(self, value: str) -> bool:
        if self.token.value != value:
            return False
        self._advance()
        return True

    def _accept_after_newlines(self, *values: str) -> bool:
        index = self.index
        self._skip_newlines()
        if self.token.value in values:
            self._advance()
            return True
        self.index = index
        return False

    def _expect(self, value: str) -> Token:
        if self.token.value == value:
            return self._advance()
        raise ExxError(self.token.line, f"expected {value!r}, found {self._found()}")

    def _expect_name(self) -> Token:
        if self.token.kind == "name":
            return self._advance()
        raise ExxError(self.token.line, f"expected a name, found {self._found()}")

    def _integer(self) -> int:
        token = self.token
        if token.kind != "int":
            raise ExxError(token.line, f"expected an integer, found {self._found()}")
        self._advance()
        radix = 0 if token.value.lower().startswith(("0x", "0b")) else 10
        return int(token.value, radix)

    def _found(self) -> str:
        if self.token.kind == "eof":
            return "end of input"
        if self.token.kind == "newline":
            return "end of line"
        return repr(self.token.value)

    def _skip_newlines(self) -> None:
        while self.token.kind == "newline":
            self._advance()

    def _skip_separators(self) -> None:
        while self.token.kind == "newline" or self.token.value == ";":
            self._advance()

    def _expect_statement_end(self) -> None:
        if self.token.kind in {"newline", "eof"}:
            return
        if self._accept(";") or self.token.value == "}":
            return
        raise ExxError(self.token.line, f"expected end of statement, found {self._found()}")

    def program(self) -> Program:
        procs = []
        data = []
        fields = []
        assembly = []
        layouts = []
        structs = []
        constants = []
        origins = []
        uses = []
        procedure_types = []
        guards = []
        self._skip_separators()
        while self.token.kind != "eof":
            line = self.token.line
            is_extern = self._accept("extern")
            following = self.tokens[self.index + 1] if self.token.kind != "eof" else self.token
            if self.token.value == "data" and following.kind == "name":
                data.append(self._data(is_extern))
            elif not is_extern and self._accept("type"):
                procedure_types.append(self._procedure(True, line, is_type=True))
            elif not is_extern and self.token.value == "guard" and following.kind == "name":
                guards.append(self._guard())
            elif not is_extern and self.token.value == "field" and (following.kind == "name" or following.value == "{"):
                self._advance()
                self._declaration_group(lambda: self._field_entry(fields))
            elif not is_extern and self.token.value == "layout" and (following.kind == "name" or following.value == "{"):
                self._advance()
                self._declaration_group(lambda: self._layout_entry(layouts, fields))
            elif not is_extern and self.token.value == "struct" and following.kind == "name":
                self._advance()
                name = self._qualified_name()
                self._skip_newlines()
                self._expect("{")
                structs.append(Struct(name, self._members(), line))
            elif not is_extern and self.token.value == "const" and (following.kind == "name" or following.value == "{"):
                self._advance()
                self._declaration_group(lambda: constants.append(self._constant()))
            elif not is_extern and self.token.value == "origin":
                start = self._advance()
                origins.append(Origin(self._expression(), start.line, start.offset))
                self._expect_statement_end()
            elif not is_extern and self.token.value == "use" and following.value != "(":
                self._advance()
                self._declaration_group(lambda: uses.append(self._abi_use()))
            elif not is_extern and self.token.value == "asm":
                assembly.append(self._assembly(file_scope=True))
            else:
                procs.append(self._procedure(is_extern, line))
            self._skip_separators()
        return Program(tuple(procs), tuple(data), tuple(fields), tuple(assembly), tuple(layouts), tuple(structs),
                       tuple(constants), tuple(origins), tuple(uses), tuple(procedure_types), tuple(guards))

    def _guard(self) -> Guard:
        start = self._expect("guard")
        name = self._expect_name().value
        self._expect("(")

        def parameter():
            self._expect("const")
            return self._expect_name().value

        params = self._list_tail(parameter)
        self._skip_newlines()
        buffer = self._stack_binding() if self.token.value == "stack" else None
        self._skip_newlines()
        self._expect("{")
        self._skip_separators()
        self._expect("save")
        self._skip_newlines()
        save = self._block()
        self._skip_separators()
        self._expect("restore")
        self._skip_newlines()
        restore = self._block()
        self._skip_separators()
        self._expect("}")
        return Guard(name, params, save, restore, start.line, buffer)

    def _abi_use(self) -> AbiUse:
        token = self.token
        if token.kind != "string":
            raise ExxError(token.line, f"expected a quoted ABI path, found {self._found()}")
        self._advance()
        path = re.sub(r'\\(["\\])', r'\1', token.value[1:-1])
        if not path or "\0" in path:
            raise ExxError(token.line, "invalid ABI path")
        return AbiUse(path, token.line)

    def _declaration_group(self, entry):
        if self._accept("{"):
            self._declaration_entries(entry)
        else:
            entry()
            self._expect_statement_end()

    def _declaration_entries(self, entry):
        self._skip_separators()
        while not self._accept("}"):
            entry()
            if self.token.value == "}":
                continue
            if not self._accept(",") and self.token.value != ";" and self.token.kind != "newline":
                raise ExxError(self.token.line, f"expected a declaration separator, found {self._found()}")
            self._skip_separators()

    def _members(self, *, allow_bits=False):
        members = []

        def member():
            name = self._expect_name()
            self._expect(":")
            type_name = self._qualified_name()
            if type_name == "bits" and self._accept("["):
                if not allow_bits:
                    raise ExxError(name.line, "bit fields belong inside a sized layout")
                high = self._integer()
                self._expect(":")
                type_name = BitRange(high, self._integer())
                self._expect("]")
            members.append(Field(name.value, type_name, name.line))

        self._declaration_entries(member)
        return tuple(members)

    def _grouped_fields(self, name, fields, *, allow_bits=False):
        fields.extend(replace(member, name=f"{name}.{member.name}")
                      for member in self._members(allow_bits=allow_bits))

    def _field_entry(self, fields):
        line = self.token.line
        name = self._qualified_name()
        if self._accept_after_newlines("{"):
            self._grouped_fields(name, fields)
        else:
            if "." not in name:
                raise ExxError(line, "field declaration requires Layout.member")
            self._expect(":")
            fields.append(Field(name, self._qualified_name(), line))

    def _layout_entry(self, layouts, fields):
        line = self.token.line
        name = self._qualified_name()
        self._expect(":")
        layouts.append(Layout(name, self._integer(), line))
        if self._accept_after_newlines("{"):
            self._grouped_fields(name, fields, allow_bits=True)

    def _constant(self):
        name = self._expect_name()
        self._expect("=")
        return Constant(name.value, self._expression(), name.line, name.offset)

    def _data(self, is_extern):
        start = self._expect("data")
        name = self._expect_name()
        type_name = None
        if not is_extern or self.token.value == ":":
            self._expect(":")
            kind = self._expect_name()
            if kind.value not in ("u8", "u16"):
                raise ExxError(kind.line, "data type must be u8 or u16")
            type_name = kind.value
        initializer = None
        if not is_extern:
            self._expect("=")
            initializer = self._expression()
        self._expect_statement_end()
        return DataSymbol(name.value, start.line, type_name, initializer, start.offset)

    def _assembly(self, *, file_scope=False):
        start = self._expect("asm")
        self._skip_newlines()
        inputs = outputs = clobbers = ()
        if file_scope and self.token.value != "{":
            raise ExxError(start.line, "a file-scope asm block takes no register contract")
        if self.token.value == "(":
            inputs = self._names(qualified=True)
        if self._accept_after_newlines("→", "->"):
            outputs = self._names(qualified=True) if self.token.value == "(" else (self._location(qualified=True),)
        if self._accept_after_newlines("clobbers"):
            clobbers = self._names(qualified=True)
        self._skip_newlines()
        self._expect("{")
        body = self._advance()
        self._expect("}")
        return AsmBlock(body.value, start.line, body.offset, inputs, outputs, clobbers)

    def _procedure(self, is_extern: bool, line: int, *, is_type: bool = False) -> Proc:
        start = self.token.offset
        outputs = []
        optional_outputs = set()

        def result():
            location = self._location()
            outputs.append(location)
            if self._accept("?"):
                optional_outputs.add(location)

        if self._accept("("):
            if not self._accept(")"):
                result()
                while self._accept(","):
                    result()
                self._expect(")")
            if len(outputs) < 2:
                raise ExxError(line, "a result tuple requires at least two names")
        elif self.token.kind in ("name", "shadow_pair"):
            following = self.tokens[self.index + 1]
            if following.kind == "name" or following.value == "?":
                result()
        name = self._expect_name().value
        if name == "u16":
            raise ExxError(line, "u16 is reserved for byte extension")
        self._expect("(")
        params = []
        if not self._accept(")"):
            while True:
                param = self._parameter()
                if self._accept("="):
                    param = replace(param, default=self._expression())
                params.append(param)
                if self._accept(")"):
                    break
                self._expect(",")
        frame = None
        if is_extern and self.token.value == "frame":
            raise ExxError(line, "frame belongs on the procedure definition")
        if not is_extern and self._accept_after_newlines("frame"):
            self._expect("(")
            frame = self._expect_name().value
            self._expect(")")
        clobbers = self._names() if self._accept_after_newlines("clobbers") else ()
        via = None
        if self._accept_after_newlines("via"):
            if not is_extern or is_type:
                raise ExxError(line, "via belongs on an extern procedure declaration")
            macro = self._expect_name().value
            operands = self._list_tail(self._macro_operand) if self._accept("(") else (name,)
            via = MacroCall(macro, operands)
        if is_extern:
            self._expect_statement_end()
            body = None
        else:
            self._skip_newlines()
            body = self._block()
        end = self.tokens[self.index - 1]
        return Proc(name, tuple(params), tuple(outputs), clobbers, body, line,
                    end_line=end.line, start=start, end=end.offset, frame=frame,
                    optional_outputs=frozenset(optional_outputs), via=via)

    def _macro_operand(self) -> str:
        if self.token.kind == "int":
            return self._advance().value
        return self._qualified_name()

    def _parameter(self) -> Param:
        name = self._expect_name()
        type_name = self._qualified_name() if self._accept(":") else None
        if not (self._accept("->") or self._accept("→")):
            if type_name is None:
                raise ExxError(name.line, "a parameter requires a register binding or a stack type")
            return Param(name.value, None, type_name, name.line)
        location = self._location()
        if location != "stack":
            return Param(name.value, location, type_name, name.line)
        if type_name is None:
            raise ExxError(name.line, "a stack parameter requires a type")
        self._expect("[")
        offset = self._integer()
        self._expect("]")
        return Param(name.value, None, type_name, name.line, offset)

    def _qualified_name(self) -> str:
        parts = [self._expect_name().value]
        while self._accept("."):
            parts.append(self._expect_name().value)
        return ".".join(parts)

    def _location(self, *, qualified=False) -> str:
        if self.token.kind == "shadow_pair":
            return self._advance().value
        return self._qualified_name() if qualified else self._expect_name().value

    def _names(self, *, qualified=False) -> tuple[str, ...]:
        self._expect("(")
        names = []
        if not self._accept(")"):
            while True:
                names.append(self._location(qualified=qualified))
                if self._accept(")"):
                    break
                self._expect(",")
        return tuple(names)

    def _block(self) -> tuple[Stmt, ...]:
        self._expect("{")
        return self._block_contents()

    def _block_contents(self) -> tuple[Stmt, ...]:
        statements = []
        self._skip_separators()
        while self.token.value != "}":
            if self.token.kind == "eof":
                raise ExxError(self.token.line, "expected '}' before end of input")
            statements.append(self._statement())
            self._skip_separators()
        self._advance()
        return tuple(statements)

    def _body(self) -> tuple[Stmt, ...]:
        self._skip_newlines()
        if self.token.value == "{":
            return self._block()
        return (self._statement(),)

    def _statement(self) -> Stmt:
        start = self.token.offset
        stmt = self._statement_body()
        return replace(stmt, start=start, end=self.tokens[self.index - 1].offset)

    def _statement_body(self) -> Stmt:
        token = self.token
        if token.kind == "name" and self.tokens[self.index + 1].value == ":":
            self._advance()
            self._advance()
            after_colon = self.index
            if self.token.kind == "name":
                type_name = self._qualified_name()
                if self._accept("→"):
                    binding = RegisterBinding(token.value, self._location(), type_name)
                    self._expect_statement_end()
                    return Stmt("bind", token.line, (binding,))
                self.index = after_colon
            return Stmt("label", token.line, token.value)
        if self._accept("goto"):
            label = self._expect_name()
            self._expect_statement_end()
            return Stmt("goto", token.line, label.value)
        if token.value == "asm":
            return Stmt("asm", token.line, self._assembly())
        if token.value in {"if", "while", "do", "repeat", "unroll"}:
            return self._control()
        if self._accept("for"):
            return self._for_loop(token.line)
        if token.value == "stack" and self.tokens[self.index + 1].value == "(":
            return self._stack_allocation()
        if self._accept("break"):
            self._expect_statement_end()
            return Stmt("break", token.line)
        if self._accept("return"):
            result = None
            if self.token.kind not in {"newline", "eof"} and self.token.value not in {"}", ";"}:
                result = self._expression()
            self._expect_statement_end()
            return Stmt("return", token.line, result)
        if self._accept("try"):
            results = self._names()
            if self._accept_after_newlines("{"):
                body = self._block_contents()
                handler = self._body() if self._accept_after_newlines("else") else None
                return Stmt("try_block", token.line, body=body, otherwise=handler, try_results=results)
            return self._checked_call(token.line, results)
        target = self._expression()
        if target.kind == "call" and target.value == "keep" and self._accept_after_newlines("{"):
            if not target.args or any(arg.kind not in ("name", "call", "guard_binding") for arg in target.args):
                raise ExxError(token.line, "keep requires register pairs, their aliases or guard calls")
            return Stmt("keep", token.line, target, body=self._block_contents())
        if self._accept("→"):
            aliases = self._binding_names(target)
            registers = self._names() if self.token.value == "(" else (self._location(),)
            if not aliases or len(aliases) != len(registers):
                raise ExxError(token.line, "a binding needs one register per name")
            self._expect_statement_end()
            return Stmt("bind", token.line, tuple(RegisterBinding(name, reg) for name, reg in zip(aliases, registers)))
        if self._accept("←"):
            name = self._expect_name().value
            self._expect_statement_end()
            return Stmt("relocate", token.line, name, target=target)
        if self.token.value == "=" and self.tokens[self.index + 1].value == "try":
            self._advance()
            self._advance()
            return self._checked_call(token.line, self._names(), target)
        operation = self._operation(target, token.line)
        if operation is None:
            raise ExxError(token.line, "expected an assignment, binding, relocation, register update, or procedure call")
        self._expect_statement_end()
        return operation

    def _operation(self, target, line) -> Stmt | None:
        if self.token.value in _ASSIGN:
            operator = self._advance().value
            value = self._expression()
            return Stmt("assign", line, value, target=target, op=operator)
        if target.kind in ("call", "prefix_update", "postfix_update"):
            return Stmt(target.kind, line, target)
        return None

    def _for_clause(self, separator) -> Stmt | None:
        if self._accept(separator):
            return None
        token = self.token
        operation = self._operation(self._expression(), token.line)
        if operation is None:
            raise ExxError(token.line, "expected an assignment, update, or call in the for header")
        self._expect(separator)
        return operation

    def _for_loop(self, line) -> Stmt:
        self._expect("(")
        initializer = self._for_clause(";")
        condition = None
        if not self._accept(";"):
            condition = self._expression()
            self._expect(";")
        step = self._for_clause(")")
        return Stmt("for", line, condition, body=self._body(), for_init=initializer, for_step=step)

    def _checked_call(self, line, results, target=None):
        self._skip_newlines()
        call = self._expression()
        if call.kind != "call":
            raise ExxError(call.line, "try requires a procedure call")
        handler = None
        if self._accept_after_newlines("else"):
            handler = self._body()
        else:
            self._expect_statement_end()
        return Stmt("try_call", line, call, target=target, otherwise=handler, try_results=results)

    def _stack_allocation(self) -> Stmt:
        line = self.token.line
        value = self._stack_binding()
        self._skip_newlines()
        return Stmt("stack", line, value, body=self._block())

    def _stack_binding(self) -> StackAllocation:
        self._expect("stack")
        self._expect("(")
        self._skip_newlines()
        size = self._expression()
        self._expect(",")
        self._skip_newlines()
        name = self._expect_name().value
        self._expect("→")
        register = self._location()
        self._skip_newlines()
        self._expect(")")
        return StackAllocation(size, RegisterBinding(name, register))

    def _control(self) -> Stmt:
        token = self._advance()
        post_test = token.value == "do"
        if post_test:
            self._skip_newlines()
            body = self._block()
            self._skip_newlines()
            self._expect("while")
        self._expect("(")
        condition = self._expression()
        self._expect(")")
        if post_test:
            self._expect_statement_end()
            return Stmt(token.value, token.line, condition, body=body)
        if token.value == "unroll":
            self._skip_newlines()
            return Stmt("unroll", token.line, condition, body=self._block())
        body = self._body()
        otherwise = ()
        if token.value == "if" and self._accept_after_newlines("else"):
            otherwise = self._body()
        return Stmt(token.value, token.line, condition, body=body, otherwise=otherwise)

    def _binding_names(self, expr: Expr) -> tuple[str, ...]:
        names = expr.args if expr.kind == "tuple" else (expr,)
        if any(name.kind != "name" or "." in name.value for name in names):
            raise ExxError(expr.line, "expected names on the left side of the binding")
        return tuple(name.value for name in names)

    def _expression(self, minimum: int = 1) -> Expr:
        left = self._primary()
        while (precedence := _PRECEDENCE.get(self.token.value, 0)) >= minimum:
            operator = self._advance()
            self._skip_newlines()
            right = self._expression(precedence + 1)
            left = Expr("binary", operator.value, (left, right), operator.line)
        return left

    def _primary(self) -> Expr:
        token = self.token
        if token.value in _UPDATE:
            self._advance()
            return self._update("prefix_update", token, self._primary())
        if token.value in {"!", "~", "+", "-", "*", "&"}:
            self._advance()
            return Expr("unary", token.value, (self._primary(),), token.line)
        value = self._atom()
        while self._accept("["):
            index = self._expression()
            self._expect("]")
            value = Expr("index", None, (value, index), token.line)
        if self._accept("$"):
            index = self._atom()
            value = Expr("bit", None, (value, index), token.line)
        if self.token.value in _UPDATE:
            return self._update("postfix_update", self._advance(), value)
        return value

    def _update(self, kind, token, target):
        if target.kind not in ("name", "field", "index") and (target.kind, target.value) != ("unary", "*"):
            raise ExxError(token.line, f"{token.value} requires a register or an addressable byte")
        return Expr(kind, token.value, (target,), token.line)

    def _atom(self) -> Expr:
        token = self.token
        if token.value in {"true", "false"}:
            self._advance()
            return Expr("int", int(token.value == "true"), (), token.line)
        if token.kind == "int":
            return Expr("int", self._integer(), (), token.line)
        if self._accept("("):
            if self._accept(")"):
                return Expr("tuple", None, (), token.line)
            item = self._tuple_item()
            if self._accept("="):
                if item.kind != "name":
                    raise ExxError(item.line, "a nested assignment requires a register name")
                value = self._expression()
                self._expect(")")
                return Expr("assign", "=", (item, value), token.line)
            if self._accept(")"):
                return item
            self._expect(",")
            return Expr("tuple", None, (item, *self._list_tail(self._tuple_item)), token.line)
        if token.kind == "shadow_pair":
            self._advance()
            return Expr("name", token.value, (), token.line)
        if token.kind == "name":
            name = self._qualified_name()
            if self._accept("("):
                args = self._list_tail(self._keep_argument if name == "keep" else self._call_argument)
                if name == "u16":
                    if len(args) != 1:
                        raise ExxError(token.line, "u16 expects one byte operand")
                    return Expr("zero_extend", name, args, token.line)
                return Expr("call", name, args, token.line)
            value = Expr("name", name, (), token.line)
            if self._accept("->"):
                while True:
                    field = self._expect_name()
                    value = Expr("field", field.value, (value,), field.line)
                    if not self._accept("."):
                        break
            return value
        raise ExxError(token.line, f"expected an expression, found {self._found()}")

    def _tuple_item(self) -> Expr:
        item = self._expression()
        if not self._accept("→"):
            return item
        if item.kind != "name" or "." in item.value:
            raise ExxError(item.line, "a flag result alias requires a name")
        flag = self._expect_name()
        return Expr("flag_binding", item.value, (Expr("name", flag.value, (), flag.line),), item.line)

    def _call_argument(self) -> Expr:
        start = self.index
        token = self.token
        if token.kind == "name":
            name = self._qualified_name()
            if self._accept("{"):
                members = []

                def member():
                    field = self._expect_name()
                    self._expect(":")
                    self._skip_newlines()
                    members.append(Expr("member", field.value, (self._call_argument(),), field.line))

                self._declaration_entries(member)
                return Expr("struct", name, tuple(members), token.line)
            self.index = start
        value = self._expression()
        if self._accept("="):
            if value.kind != "name":
                raise ExxError(value.line, "an argument assignment requires a register name")
            return Expr("assign", "=", (value, self._expression()), value.line)
        return value

    def _keep_argument(self) -> Expr:
        arg = self._call_argument()
        if not self._accept("→"):
            return arg
        if arg.kind != "call":
            raise ExxError(arg.line, "a keep buffer binding requires a guard call")
        name = self._expect_name()
        return Expr("guard_binding", name.value, (arg,), name.line)

    def _list_tail(self, item=None):
        item = item or self._expression
        items = []
        while not self._accept(")"):
            items.append(item())
            if self._accept(")"):
                break
            self._expect(",")
        return tuple(items)


def parse(source: str, *, comments: list[Token] | None = None) -> Program:
    """Parse EXX source, raising ExxError for invalid syntax."""
    return _Parser(tokenize(source, comments=comments)).program()
