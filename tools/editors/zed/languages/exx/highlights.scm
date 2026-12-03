[ (line_comment) (block_comment) (assembly_comment) ] @comment
[ (abi_path) (assembly_string) ] @string
[ (number) (assembly_number) ] @number
(boolean) @boolean
(builtin_type) @type.builtin
"bits" @type.builtin
[ (type_name) (binding_type) ] @type

[ "if" "else" "do" "while" "for" "repeat" "unroll" "break" "goto" "return" "try" "keep"
  "extern" "type" "data" "field" "layout" "struct" "const" "guard" "save" "restore"
  "origin" "use" "frame" "stack" "clobbers" "asm" "via" ] @keyword
(clobbers "any" @keyword)

[ (arrow) (assignment_operator) (postfix_operator) "→" "←" "->" "=" "++" "--" "+" "-" "*" "!" "~" "$"
  "&" "|" "^" "&&" "||" "<<" ">>" "==" "!=" "<" "<=" ">" ">=" "?" ] @operator
[ "(" ")" "[" "]" "{" "}" ] @punctuation.bracket
[ "," "." ":" ";" ] @punctuation.delimiter

(procedure name: (identifier) @function)
(external_procedure name: (identifier) @function)
(call_macro name: (identifier) @function.macro)
(procedure_type name: (identifier) @type)
(guard_declaration name: (identifier) @function)
(guard_parameter name: (identifier) @variable.parameter)
(guard_buffer_binding name: (identifier) @variable)
(call function: (_) @function)
(parameter name: (identifier) @variable.parameter)
(flag_result_alias name: (identifier) @variable)
(member_declaration name: (identifier) @property)
(bit_field_declaration name: (identifier) @property)
(field_argument name: (identifier) @property)
(constant_entry name: (identifier) @constant)
(access member: (identifier) @property)
(label name: (identifier) @label)
(goto_statement target: (identifier) @label)

; Identifier ranges can include horizontal whitespace before the name.
((identifier) @constant
  (#match? @constant "^[[:blank:]]*[A-Z][A-Z0-9_]+$"))
(shadow_pair) @variable.special
((identifier) @variable.special
  (#match? @variable.special "^[[:blank:]]*(AF|BC|DE|HL|[A-FHL]|CF|Z|S|PV|HF|N|IX|IY|SP)$"))

((assembly_word) @variable.special
  (#match? @variable.special "(?i)^((af|bc|de|hl)'?|ix[hl]?|iy[hl]?|sp|[abcdefhilr])$"))
((assembly_word) @keyword
  (#match? @keyword "(?i)^(adc|add|and|bit|call|ccf|cp|cp[di]r?|cpl|daa|dec|di|djnz|ei|ex|exx|halt|im|in|inc|in[di]r?|jp|jr|ld|ld[di]r?|neg|nop|or|ot[di]r|out[di]?|pop|push|res|ret[in]?|rl[ac]?|rlca|rld|rr[ac]?|rrca|rrd|rst|sbc|scf|set|sla|sll|sra|srl|sub|xor)$"))
((assembly_word) @keyword.directive
  (#match? @keyword.directive "(?i)^[.#]?(assert|align|db|dw|ds|def[bdsw]|define|else|endif|endm|equ|extern|if|ifdef|ifndef|incbin|include|macro|org|public|section)$"))
