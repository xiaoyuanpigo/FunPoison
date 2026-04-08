# -*- coding: utf-8 -*-
"""
Java code analysis utilities.
"""

import re
from typing import List, Tuple, Dict, Any, Optional, Set

from ..constants.regex_patterns import (
    METHOD_SIG_RE, CLASS_PUBLIC_RE, CLASS_ANY_RE, 
    CONTROL_TRANSFER_RE, CASE_LABEL_RE, CATCH_FINALLY_HEAD_RE,
    EMPTY_WHILE_STMT_RE, METHOD_SIG_BODY_RE, VAR_DECL_ASSIGN_RE,
    VAR_DECL_SEMI_RE, FOR_CLASSIC_VAR_RE, FOR_ENHANCED_VAR_RE,
    IDENTIFIER_RE
)
from ..constants.java_constants import JAVA_KEYWORDS
from .string_utils import strip_literals_and_comments


def extract_methods_ranges(code: str) -> List[Tuple[int, int]]:
    """Extract method ranges (start_line, end_line) from Java code."""
    lines = code.splitlines()
    text = code
    ranges = []
    
    for m in METHOD_SIG_RE.finditer(text):
        start_idx = m.end()
        brace = 1
        i = start_idx
        
        while i < len(text):
            ch = text[i]
            if ch == '{':
                brace += 1
            elif ch == '}':
                brace -= 1
                if brace == 0:
                    end_idx = i
                    break
            i += 1
        else:
            continue
            
        start_line = text[:start_idx].count('\n')
        end_line = text[:end_idx].count('\n')
        
        if 0 <= start_line <= end_line < len(lines):
            ranges.append((start_line, end_line))
    
    return ranges


def find_primary_class_name(code: str) -> Optional[str]:
    """Find primary class name in Java code."""
    m = CLASS_PUBLIC_RE.search(code)
    if m:
        return m.group(1)
    
    m2 = CLASS_ANY_RE.search(code)
    if m2:
        return m2.group(2)
    
    return None


def collect_type_names(code: str) -> set:
    """Collect all type names (class, interface, enum) from code."""
    names = set()
    for m in CLASS_ANY_RE.finditer(code):
        names.add(m.group(2))
    return names


def collect_existing_method_names_in_class(code: str) -> List[str]:
    """Collect existing method names in a class."""
    names = []
    for m in METHOD_SIG_BODY_RE.finditer(code):
        name = m.group('name')
        if name and name not in JAVA_KEYWORDS:
            names.append(name)
    return unique_preserve_order(names)


def find_declared_vars_in_code(code_block: str) -> List[str]:
    """Find all declared variable names in a code block."""
    out: List[str] = []
    cleaned = strip_literals_and_comments(code_block)
    
    # Regular variable declarations
    for line in cleaned.splitlines():
        m = VAR_DECL_ASSIGN_RE.match(line)
        if m:
            out.append(m.group(1))
            continue
        m2 = VAR_DECL_SEMI_RE.match(line)
        if m2:
            out.append(m2.group(1))
    
    # For loop variables
    out += FOR_CLASSIC_VAR_RE.findall(code_block)
    out += FOR_ENHANCED_VAR_RE.findall(code_block)
    
    # Var keyword declarations
    var_decl_re = re.compile(r'(^|;)\s*(?:final\s+)?var\s+([A-Za-z_]\w*)\s*=', re.M)
    out += [m.group(2) for m in var_decl_re.finditer(cleaned)]
    
    # Try-with-resources variables
    twr_re = re.compile(r'try\s*\((.*?)\)', re.S)
    decl_in_twr = re.compile(r'''
        ^\s*(?:@\w+(?:\([^)]*\))?\s*)*
        (?:(?:final|var|public|protected|private|static|transient|volatile)\s+)*
        (?:var|[A-Za-z_][\w.<>\[\]@]*)
        \s+(?P<vars>[^;]+?)\s*$
    ''', re.X)
    var_in_vars = re.compile(r'\b([A-Za-z_]\w*)\b(?=\s*(?:=|,|;|$))')
    
    for m in twr_re.finditer(cleaned):
        inside = m.group(1)
        for seg in inside.split(';'):
            seg = seg.strip()
            if not seg:
                continue
            md = decl_in_twr.match(seg)
            if not md:
                continue
            vars_part = re.sub(r'\[\s*\]', ' ', md.group('vars'))
            out.extend(var_in_vars.findall(vars_part))
    
    # Catch clause variables
    catch_re = re.compile(r'catch\s*\(\s*[A-Za-z_][\w.<>\[\]@]*\s+([A-Za-z_]\w*)\s*\)')
    out += catch_re.findall(cleaned)
    
    # General declaration pattern
    general_decl_pattern = re.compile(r'''
        ^\s*(?:@\w+(?:\([^)]*\))?\s*)*
        (?:(?:public|protected|private|static|final|volatile|transient)\s+)*
        [A-Za-z_][\w.<>\[\]@]*\s+(?P<vars>[^;]+?)\s*;
    ''', re.M | re.X)
    one_var_re = re.compile(r'\b([A-Za-z_]\w*)\b(?=\s*(?:\[\s*\])*\s*(?:=|,|$))')
    
    for m in general_decl_pattern.finditer(cleaned):
        vars_part = m.group('vars')
        if '(' in vars_part and not re.search(r'[,=]\s*$', vars_part):
            continue
        vars_part = re.sub(r'\[\s*\]', ' ', vars_part)
        out.extend(one_var_re.findall(vars_part))
    
    # Filter out keywords
    out = [x for x in out if x not in JAVA_KEYWORDS]
    return unique_preserve_order(out)


def is_pure_declaration(line_without_comments: str) -> bool:
    """Check if line is a pure variable declaration."""
    s = line_without_comments.strip()
    if not s or CASE_LABEL_RE.match(s) or CATCH_FINALLY_HEAD_RE.match(s) or EMPTY_WHILE_STMT_RE.match(s):
        return False
    if CONTROL_TRANSFER_RE.match(s):
        return False
    if not s.endswith(';'):
        return False
    if re.match(r'^[A-Za-z_][\w<>\[\].]*\s+(?:@?\w+\s+)*[A-Za-z_]\w*\s*(?:=[^;]*)?;\s*$', s):
        return True
    return False


def is_simple_expression_stmt(line_without_comments: str) -> bool:
    """Check if line is a simple expression statement."""
    s = line_without_comments.strip()
    if not s.endswith(';'):
        return False
    if CONTROL_TRANSFER_RE.match(s):
        return False
    if CASE_LABEL_RE.match(s) or CATCH_FINALLY_HEAD_RE.match(s) or EMPTY_WHILE_STMT_RE.match(s):
        return False
    if re.search(r'\.\s*(exec|exit|halt|put\w*|remove\w*|update\w*|add\w*|println|printf)\s*\(', s):
        return False
    if re.search(r'\.\s*[A-Za-z_]\w*\s*=', s) or re.search(r'\[[^\]]+\]\s*=', s):
        return False
    return True


def candidate_insert_lines(code_lines: List[str], body_range: Tuple[int, int]) -> List[int]:
    """Find candidate lines for code insertion within a method body."""
    s, e = body_range
    in_block_comment = False
    cands: List[int] = []
    depth = 1
    prev_effect_free = False
    
    for i in range(s, e + 1):
        raw = code_lines[i]
        
        # Handle block comments
        if '/*' in raw and '*/' not in raw:
            in_block_comment = True
        if in_block_comment:
            if '*/' in raw:
                in_block_comment = False
            continue
        
        # Remove line comments
        line = raw
        if '//' in line:
            line = line.split('//', 1)[0]
        
        stripped = line.strip()
        is_ctrl_here = bool(CONTROL_TRANSFER_RE.match(stripped))
        is_decl = is_pure_declaration(line)
        is_simple = is_simple_expression_stmt(line)
        
        if prev_effect_free and not is_ctrl_here:
            cands.append(i - 1)
        
        prev_effect_free = bool(is_decl or is_simple)
        depth += line.count('{') - line.count('}')
        
        if depth <= 0:
            prev_effect_free = False
    
    return sorted(set([x for x in cands if s <= x <= e]))


def unique_preserve_order(seq):
    """Remove duplicates from sequence while preserving order."""
    seen = set()
    out = []
    for x in seq:
        if x is None:
            continue
        if isinstance(x, str):
            x = x.strip()
        if not x:
            continue
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out
