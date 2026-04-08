# -*- coding: utf-8 -*-
"""
Naming utilities for identifier generation and renaming.
"""

import re
import random
import string
from typing import List, Dict, Tuple, Set

from ..constants.regex_patterns import (
    IDENTIFIER_RE, PARAM_LIST_RE, ONE_PARAM_RE, A_NAME_RE
)
from ..constants.java_constants import JAVA_KEYWORDS
from ..constants.security_filters import WORD_POOL


def to_camel(a: str, b: str) -> str:
    """Convert two words to camelCase."""
    def norm(x: str) -> str:
        x = re.sub(r'[^A-Za-z0-9_]', '', x)
        parts = re.split(r'[_\s]+', x) if '_' in x else re.findall(r'[A-Z]?[a-z0-9]+|[A-Z]+(?=[A-Z]|$)', x)
        parts = [p for p in parts if p]
        if not parts:
            return 'x'
        first = parts[0].lower()
        rest = ''.join(w.capitalize() for w in parts[1:])
        return first + rest
    
    A, B = norm(a), norm(b)
    return A + (B[0].upper() + B[1:] if B else '')


def pick_two_names_make_camel(pool: List[str], rng: random.Random) -> Tuple[str, str, str]:
    """Pick two names from pool and create camelCase combination."""
    p = [x for x in pool if isinstance(x, str) and re.match(r'^[A-Za-z_]\w*$', x)]
    
    if len(p) >= 2:
        a = rng.choice(p)
        b = rng.choice([x for x in p if x != a]) if len(p) > 1 else a
        return a, b, to_camel(a, b)
    
    if len(p) == 1:
        a = p[0]
        b = rng.choice(string.ascii_lowercase) + rng.choice(string.ascii_lowercase + string.digits)
        return a, b, to_camel(a, b)
    
    a = rng.choice('abcdefghijklmnopqrstuvwxyz')
    b = rng.choice('abcdefghijklmnopqrstuvwxyz') + rng.choice('abcdefghijklmnopqrstuvwxyz0123456789')
    return a, b, to_camel(a, b)


def pick_unique_name(base: str, used: set, rng: random.Random) -> str:
    """Generate unique name based on base, avoiding conflicts with used names."""
    if base not in used:
        used.add(base)
        return base
    
    for i in range(100):
        cand = f"{base}{i}"
        if cand not in used:
            used.add(cand)
            return cand
    
    while True:
        cand = f"{base}_{rng.randrange(10**6)}"
        if cand not in used:
            used.add(cand)
            return cand


def mint_identifier_with_same_style(used: Set[str], rng: random.Random, *, kind="method") -> str:
    """Generate identifier with same style as rename_stub_params_humanly."""
    local_counter: Dict[str, int] = {}
    
    base = rng.choice(WORD_POOL)
    idx = local_counter.get(base, -1) + 1
    local_counter[base] = idx
    stem = (base[0].upper() + base[1:]) if kind == "class" else base
    name = f"{stem}{idx}"
    
    i = 0
    while (name in used) or (not re.match(r'^[A-Za-z_]\w*$', name)):
        base = rng.choice(WORD_POOL)
        idx = local_counter.get(base, -1) + 1
        local_counter[base] = idx
        stem = (base[0].upper() + base[1:]) if kind == "class" else base
        name = f"{stem}{idx}"
        i += 1
        if i > 200:
            name = f"x{rng.randrange(10**6)}"
            if name not in used:
                break
    
    used.add(name)
    return name


def rename_identifiers(text: str, mapping: Dict[str, str]) -> str:
    """Rename identifiers in text according to mapping, preserving strings and comments."""
    if not mapping:
        return text
    
    n = len(text)
    i = 0
    res = []
    seg_start = 0
    in_str = False
    in_chr = False
    in_line_cmt = False
    in_blk_cmt = False
    esc = False
    
    def flush_code_segment(s: str) -> str:
        if not s:
            return s
        return IDENTIFIER_RE.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
    
    while i < n:
        ch = text[i]
        
        if in_str:
            if esc:
                esc = False
                i += 1
                continue
            if ch == '\\':
                esc = True
                i += 1
                continue
            if ch == '"':
                i += 1
                res.append(text[seg_start:i])
                seg_start = i
                in_str = False
                continue
            i += 1
            continue
            
        if in_chr:
            if esc:
                esc = False
                i += 1
                continue
            if ch == '\\':
                esc = True
                i += 1
                continue
            if ch == "'":
                i += 1
                res.append(text[seg_start:i])
                seg_start = i
                in_chr = False
                continue
            i += 1
            continue
            
        if in_line_cmt:
            if ch == '\n':
                i += 1
                res.append(text[seg_start:i])
                seg_start = i
                in_line_cmt = False
                continue
            i += 1
            continue
            
        if in_blk_cmt:
            if ch == '*' and i + 1 < n and text[i + 1] == '/':
                i += 2
                res.append(text[seg_start:i])
                seg_start = i
                in_blk_cmt = False
                continue
            i += 1
            continue
            
        if ch == '"':
            res.append(flush_code_segment(text[seg_start:i]))
            seg_start = i
            in_str = True
            i += 1
            continue
        if ch == "'":
            res.append(flush_code_segment(text[seg_start:i]))
            seg_start = i
            in_chr = True
            i += 1
            continue
        if ch == '/' and i + 1 < n and text[i + 1] == '/':
            res.append(flush_code_segment(text[seg_start:i]))
            seg_start = i
            in_line_cmt = True
            i += 2
            continue
        if ch == '/' and i + 1 < n and text[i + 1] == '*':
            res.append(flush_code_segment(text[seg_start:i]))
            seg_start = i
            in_blk_cmt = True
            i += 2
            continue
            
        i += 1
    
    tail = text[seg_start:]
    if in_str or in_chr or in_line_cmt or in_blk_cmt:
        res.append(tail)
    else:
        res.append(flush_code_segment(tail))
    
    return ''.join(res)


def rename_stub_params_humanly(stub_text: str, rng: random.Random) -> str:
    """Rename stub parameters from a0/a1/... to human-readable names."""
    if not stub_text:
        return stub_text
    
    text = stub_text
    mappings: Dict[str, str] = {}
    
    def fresh_name(local_counter: Dict[str, int]) -> str:
        base = rng.choice(WORD_POOL)
        idx = local_counter.get(base, -1) + 1
        local_counter[base] = idx
        return f"{base}{idx}"

    new_pieces = []
    last = 0
    
    for m in PARAM_LIST_RE.finditer(text):
        new_pieces.append(text[last:m.start(2)])
        params = m.group(2)
        local_counter: Dict[str, int] = {}
        rebuilt = []
        
        for p in params.split(','):
            p = p.strip()
            if not p:
                continue
            mm = ONE_PARAM_RE.match(p)
            if not mm:
                rebuilt.append(p)
                continue
            
            ptype, pname = mm.group(1), mm.group(2)
            if A_NAME_RE.fullmatch(pname):
                new_name = fresh_name(local_counter)
                mappings[pname] = new_name
                rebuilt.append(f"{ptype} {new_name}")
            else:
                rebuilt.append(p)
        
        new_pieces.append(", ".join(rebuilt))
        last = m.end(2)
    
    new_pieces.append(text[last:])
    new_text = "".join(new_pieces)

    # Apply identifier replacements throughout the stub
    if mappings:
        new_text = IDENTIFIER_RE.sub(lambda mm: mappings.get(mm.group(0), mm.group(0)), new_text)
    
    return new_text
