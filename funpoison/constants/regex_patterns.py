# -*- coding: utf-8 -*-
"""
Regular expression patterns for Java code analysis.
"""

import re

METHOD_SIG_RE = re.compile(r"""
    (?P<sig>
        (?:public|protected|private|static|\s|final|synchronized|abstract|native|strictfp)*
        [\w\<\>\[\]]+\s+
        [A-Za-z_]\w*
        \s*\([^;{}]*\)
        (?:\s*throws\s+[A-Za-z0-9_.,\s]+)?
    )
    \s*\{
""", re.VERBOSE)

METHOD_SIG_BODY_RE = re.compile(r"""
    (?P<sig>
        (?:public|protected|private|static|\s|final|synchronized|abstract|native|strictfp)*
        [\w\<\>\[\]]+\s+
        (?P<name>[A-Za-z_]\w*)
        \s*\([^;{}]*\)
        (?:\s*throws\s+[A-Za-z0-9_.,\s]+)?
    )
    \s*\{
""", re.VERBOSE)

CLASS_PUBLIC_RE = re.compile(r'\bpublic\s+class\s+([A-Za-z_]\w*)')
CLASS_ANY_RE = re.compile(r'\b(class|interface|enum)\s+([A-Za-z_]\w*)')
CLASS_NAME_RE = re.compile(r'\bclass\s+([A-Za-z_]\w*)\b')
PACKAGE_RE = re.compile(r'^\s*package\s+([A-Za-z0-9_.]+)\s*;\s*$', re.M)
IMPORT_RE = re.compile(r'^\s*import\s+(?:static\s+)?[A-Za-z0-9_.*\s.]+;\s*$', re.M)
VAR_DECL_ASSIGN_RE = re.compile(r'^\s*[A-Za-z_][\w<>\[\].]*\s*(?:\s+|>)([A-Za-z_]\w*)\s*=')
VAR_DECL_SEMI_RE = re.compile(r'^\s*[A-Za-z_][\w<>\[\].]*\s*(?:\s+|>)([A-Za-z_]\w*)\s*;')
VAR_DECL_ANY = re.compile(r'^\s*(?:final\s+)?[A-Za-z_][\w<>\[\].]*\s+(?:@?\w+\s+)*([A-Za-z_]\w*)\s*(?:=[^;]*)?;\s*$', re.M)
VAR_DECL = re.compile(r'^\s*[A-Za-z_][\w<>\[\].]*\s+(?:final\s+)?([A-Za-z_]\w*)\s*(?:=[^;]*)?;\s*$', re.M)
FOR_CLASSIC_VAR_RE = re.compile(r'for\s*\(\s*[\w<>\[\].\s]+\s+([A-Za-z_]\w*)\s*=')
FOR_ENHANCED_VAR_RE = re.compile(r'for\s*\(\s*[\w<>\[\].\s]+\s+([A-Za-z_]\w*)\s*:')
IDENTIFIER_RE = re.compile(r'\b([A-Za-z_]\w*)\b')
SIMPLE_TYPE_SCAN = re.compile(rf'\b[A-Z][A-Za-z0-9_]*\b')
LINE_COMMENT_RE = re.compile(r'//')
CONTROL_TRANSFER_RE = re.compile(r'^\s*(return|throw|break|continue)\b')
CASE_LABEL_RE = re.compile(r'^\s*(case\b.*:|default\s*:)')
CATCH_FINALLY_HEAD_RE = re.compile(r'^\s*(catch\s*\(|finally\b)')
EMPTY_WHILE_STMT_RE = re.compile(r'^\s*while\s*\([^)]*\)\s*;\s*$')
PARAM_LIST_RE = re.compile(r'(\()\s*([^)]*?)\s*(\))', re.S)
ONE_PARAM_RE = re.compile(r'([A-Za-z_][\w.<>\[\]@]*)\s+([A-Za-z_]\w*)')
PARAMS_AT_BRACE_RE = re.compile(r'\((?P<params>[^)]*)\)\s*\{')
A_NAME_RE = re.compile(r'^a\d+$')
EQUALS_LIT_RE = re.compile(r'"[^"]*"\s*\.equals\s*\(\s*([A-Za-z_]\w*)\s*\)')
DECL_TY_RE = re.compile(r'\b([A-Za-z_][\w.<>\[\]]*)\s+([A-Za-z_]\w*)\s*(?:[=;])')
NEW_DECL_RE = re.compile(
    r'\b(?:final\s+)?[A-Za-z_][\w.<>\[\]]*\s+([A-Za-z_]\w*)\s*=\s*new\s+[A-Za-z_][\w.<>\[\]]*\s*\([^)]*\)'
)
NEW_ASSIGN_RE = re.compile(
    r'\b([A-Za-z_]\w*)\s*=\s*new\s+[A-Za-z_][\w.<>\[\]]*\s*\([^)]*\)'
)
STRING_ESCAPE_BAD = re.compile(r'(?<!\\)\\(?![btnfr"\'\\])')
PRIM_NUM_RE = re.compile(r'^\s*(?:final\s+)?(?:byte|short|int|long|float|double)\b(?!\s*\[)')
PRIM_BOOL_RE = re.compile(r'^\s*(?:final\s+)?boolean\b(?!\s*\[)')
PRIM_CHAR_RE = re.compile(r'^\s*(?:final\s+)?char\b(?!\s*\[)')
ARRAY_RE = re.compile(r'\[\s*\]')
_FINAL_RE = re.compile(r'(^|\s)final\b')
TOP_LEVEL_EMPTY_TYPE_RE = re.compile(
    r'^\s*(?:public\s+)?(class|interface|enum)\s+([A-Za-z_]\w*)\s*\{\s*\}\s*$', re.M
)
ASSERT_RE = re.compile(r'(^|\W)assert\b')
MODIFIER_CALL = re.compile(r'\b([A-Za-z_]\w*)\s*\.\s*(set\w*|put\w*|add\w*|remove\w*|update\w*)\s*\(')
FIELD_ASSIGN = re.compile(r'\b([A-Za-z_]\w*)\s*\.\s*[A-Za-z_]\w*\s*=')
ARRAY_ASSIGN = re.compile(r'\b([A-Za-z_]\w*)\s*\[.*?\]\s*=')
UNSAFE_CALLS_RE = re.compile(r'\.(?:hasNext|next)\s*\(')
BAD_THREAD_CALLS_RE = re.compile(r'\.\s*(?:notify|notifyAll|wait)\s*\(')
MUTATING_CALL_RE = re.compile(
    r'\.\s*(add|addAll|put|remove|removeAll|retainAll|clear|set|offer|poll|push|pop)\s*\('
)
_PRIM_NUM = re.compile(r'^\s*(?:final\s+)?(?:byte|short|int|long|float|double)\b(?!\s*\[)')
_PRIM_BOOL = re.compile(r'^\s*(?:final\s+)?boolean\b(?!\s*\[)')
_PRIM_CHAR = re.compile(r'^\s*(?:final\s+)?char\b(?!\s*\[)')
_ARRAY = re.compile(r'\[\s*\]')
