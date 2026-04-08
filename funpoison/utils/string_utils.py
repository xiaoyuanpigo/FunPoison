# -*- coding: utf-8 -*-
"""
String processing utilities for Java code.
"""

import re
from typing import List, Optional

from ..constants.regex_patterns import (
    PACKAGE_RE, IMPORT_RE, STRING_ESCAPE_BAD
)


def strip_literals_and_comments(s: str) -> str:
    """Remove string literals and comments from Java code."""
    n, i, out = len(s), 0, []
    in_str = in_chr = in_line = in_blk = False
    esc = False
    
    while i < n:
        ch = s[i]
        nx = s[i+1] if i+1 < n else ''
        
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
            
        if in_chr:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == "'":
                in_chr = False
            i += 1
            continue
            
        if in_line:
            if ch == '\n':
                in_line = False
                out.append('\n')
            i += 1
            continue
            
        if in_blk:
            if ch == '*' and nx == '/':
                in_blk = False
                i += 2
                continue
            i += 1
            continue
            
        if ch == '"':
            in_str = True
            i += 1
            continue
        if ch == "'":
            in_chr = True
            i += 1
            continue
        if ch == '/' and nx == '/':
            in_line = True
            i += 2
            continue
        if ch == '/' and nx == '*':
            in_blk = True
            i += 2
            continue
            
        out.append(ch)
        i += 1
    
    return ''.join(out)


def strip_strings_and_comments(code: str) -> str:
    """Strip strings and comments, replacing with spaces."""
    i, n = 0, len(code)
    out = []
    in_str = in_chr = in_line = in_blk = False
    esc = False
    
    while i < n:
        ch = code[i]
        nxt = code[i+1] if i+1 < n else ''
        
        if in_str:
            out.append(' ')
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
            
        if in_chr:
            out.append(' ')
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == "'":
                in_chr = False
            i += 1
            continue
            
        if in_line:
            out.append(' ')
            if ch == '\n':
                in_line = False
            i += 1
            continue
            
        if in_blk:
            out.append(' ')
            if ch == '*' and nxt == '/':
                in_blk = False
                i += 2
            else:
                i += 1
            continue
            
        if ch == '"':
            in_str = True
            out.append(' ')
            i += 1
            continue
        if ch == "'":
            in_chr = True
            out.append(' ')
            i += 1
            continue
        if ch == '/' and nxt == '/':
            in_line = True
            out.append(' ')
            i += 2
            continue
        if ch == '/' and nxt == '*':
            in_blk = True
            out.append(' ')
            i += 2
            continue
            
        out.append(ch)
        i += 1
    
    return ''.join(out)


def sanitize_java_string_literals(code_str: str) -> str:
    """Fix illegal single backslashes in Java string literals."""
    def fix_in_literal(s: str) -> str:
        return STRING_ESCAPE_BAD.sub(r'\\\\', s)

    if '"' not in code_str:
        return code_str

    out = []
    i = 0
    n = len(code_str)
    in_str = esc = False
    start = 0
    
    while i < n:
        ch = code_str[i]
        if in_str:
            if esc:
                esc = False
            elif ch == '\\':
                esc = True
            elif ch == '"':
                i += 1
                out.append(fix_in_literal(code_str[start:i]))
                start = i
                in_str = False
                continue
        else:
            if ch == '"':
                out.append(code_str[start:i])
                start = i
                in_str = True
        i += 1

    out.append(code_str[start:])
    return ''.join(out)


def normalize_single_import(s: str) -> Optional[str]:
    """Normalize a single import statement."""
    if not s:
        return None
    s = s.strip()
    if not s:
        return None
    if s.startswith("import "):
        return s.rstrip(';') + ';'
    if re.match(r'^[A-Za-z_][\w.]*$', s):
        return f"import {s};"
    return None


def cleanse_imports(imports: List[str]) -> List[str]:
    """Clean and deduplicate import statements."""
    seen = set()
    cleaned = []
    
    for x in imports:
        if not x:
            continue
            
        if isinstance(x, str):
            for line in x.splitlines():
                line = line.strip()
                if not line:
                    continue
                # Normalize to "import xxx;"
                if not line.startswith("import "):
                    line = "import " + line
                if not line.endswith(";"):
                    line = line + ";"
                if line not in seen:
                    seen.add(line)
                    cleaned.append(line)
        elif isinstance(x, list):
            for y in x:
                line = str(y).strip()
                if not line:
                    continue
                if not line.startswith("import "):
                    line = "import " + line
                if not line.endswith(";"):
                    line = line + ";"
                if line not in seen:
                    seen.add(line)
                    cleaned.append(line)
    
    return cleaned


def cleanse_stubs(stubs: List[str]) -> List[str]:
    """Clean stub code blocks."""
    cleaned = []
    for s in stubs:
        if not s:
            continue
        block = str(s).strip()
        if block:
            cleaned.append(block)
    return unique_preserve_order(cleaned)


def prepend_imports_and_stubs(code: str, imports: List[str], stubs: List[str]) -> str:
    """Prepend imports and stubs to Java code."""
    imps = cleanse_imports(imports)
    stbs = cleanse_stubs(stubs)
    
    if not imps and not stbs:
        return code
    
    # Check for wildcard imports
    wildcard_pkgs = set()
    for m in IMPORT_RE.finditer(code):
        imp_line = m.group(0)
        m2 = re.match(r'^\s*import\s+([A-Za-z0-9_.]+)\.\*\s*;', imp_line)
        if m2:
            wildcard_pkgs.add(m2.group(1))
    
    def covered_by_wildcard(fqcn: str) -> bool:
        for pkg in wildcard_pkgs:
            if fqcn.startswith(pkg + "."):
                remainder = fqcn[len(pkg) + 1:]
                return '.' not in remainder
        return False
    
    # Filter imports covered by wildcards
    if wildcard_pkgs:
        filtered_imps = []
        for imp in imps:
            m3 = re.match(r'^\s*import\s+([A-Za-z0-9_.]+)\s*;', imp)
            if m3:
                fqcn = m3.group(1)
                if covered_by_wildcard(fqcn):
                    continue
            filtered_imps.append(imp)
        imps = filtered_imps
    
    # Find insertion points
    package_match = PACKAGE_RE.search(code)
    import_matches_before = list(IMPORT_RE.finditer(code))
    
    insert_after = 0
    if package_match:
        insert_after = package_match.end()
    if import_matches_before:
        insert_after = import_matches_before[-1].end()
    
    # Insert imports
    if imps:
        imports_block = "\n" + "\n".join(imps) + "\n"
        code = code[:insert_after] + imports_block + code[insert_after:]
        insert_after += len(imports_block)
    
    # Find stub insertion point
    import_matches_after = list(IMPORT_RE.finditer(code))
    if import_matches_after:
        stubs_insert_pos = import_matches_after[-1].end()
    else:
        stubs_insert_pos = package_match.end() if package_match else 0
    
    # Insert stubs
    if stbs:
        stubs_block = "\n" + "\n".join(stbs).rstrip() + "\n"
        code = code[:stubs_insert_pos] + stubs_block + code[stubs_insert_pos:]
    
    return code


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
