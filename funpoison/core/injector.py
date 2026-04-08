# -*- coding: utf-8 -*-
"""
Java code injection functionality - standalone implementation.
"""

import os
import sys
import re
import random
from typing import List, Dict, Any, Optional, Tuple, Set
from ..constants.java_constants import JAVA_KEYWORDS
from ..utils.string_utils import strip_literals_and_comments

from ..constants.regex_patterns import (
    METHOD_SIG_RE, CLASS_PUBLIC_RE, CLASS_ANY_RE, 
    CONTROL_TRANSFER_RE, CASE_LABEL_RE, CATCH_FINALLY_HEAD_RE,
    EMPTY_WHILE_STMT_RE, METHOD_SIG_BODY_RE, VAR_DECL_ASSIGN_RE,
    VAR_DECL_SEMI_RE, FOR_CLASSIC_VAR_RE, FOR_ENHANCED_VAR_RE,
    IDENTIFIER_RE
)
from .template_processor import (
    preprocess_templates,
    dedup_semicolon,
    fix_stub_params_diverse,
)

from ..constants.java_constants import (
    JAVA_KEYWORDS,
    JAVA_LANG_SIMPLE,
    RESERVED_STDLIB_NAMES,
)
from ..utils.java_utils import(
    extract_methods_ranges,
    collect_type_names,
    collect_existing_method_names_in_class,
    candidate_insert_lines,
    find_declared_vars_in_code,
)
from ..utils.naming_utils import(
    pick_two_names_make_camel,
    rename_identifiers,
    rename_stub_params_humanly,
)
from ..utils.string_utils import(
    strip_strings_and_comments,
    sanitize_java_string_literals,
    prepend_imports_and_stubs,
    unique_preserve_order,
)
from ..core.template_processor import(
    gen_blackhole_stub,
    build_weak_use_lines_for_declared_vars,
)

def _deambiguate_arrays_null(s: str) -> str:
    s = re.sub(r'(?:java\.util\.)?Arrays\.toString\s*\(\s*null\s*\)',     'null', s)
    s = re.sub(r'(?:java\.util\.)?Arrays\.deepToString\s*\(\s*null\s*\)', 'null', s)
    s = re.sub(r'(?:java\.util\.)?Arrays\.hashCode\s*\(\s*null\s*\)',     '0',    s)
    s = re.sub(r'(?:java\.util\.)?Arrays\.deepHashCode\s*\(\s*null\s*\)', '0',    s)
    return s
def collect_method_param_names(lines: List[str], body_range: Tuple[int, int]) -> List[str]:
    s, _ = body_range
    start = max(0, s - 30)
    header_block = "\n".join(lines[start:s + 1])
    if "{" not in header_block: return []
    before_brace = header_block.rsplit("{", 1)[0]
    if "(" not in before_brace or ")" not in before_brace: return []
    lp = before_brace.rfind("("); rp = before_brace.rfind(")")
    if rp < lp: return []
    params_str = before_brace[lp + 1:rp]
    if not params_str.strip(): return []
    names: List[str] = []
    for piece in params_str.split(","):
        piece = piece.strip()
        if not piece: continue
        piece = re.sub(r'@\w+(?:\([^)]*\))?\s*', '', piece)
        piece = re.sub(r'\b(final|volatile|transient)\b\s*', '', piece)
        ids = re.findall(r'[A-Za-z_]\w*', piece)
        if ids: names.append(ids[-1])
    return unique_preserve_order([n for n in names if n not in JAVA_KEYWORDS])
def needs_arrays_import(blob: str) -> bool:
    if "Arrays." not in blob: return False
    if "java.util.Arrays." in blob: return False
    if re.search(r'\bimport\s+java\.util\.Arrays\s*;', blob): return False
    return True
# Get the path to original files
def uses_undefined_identifiers(preamble: str, snippet: str, in_scope_names: set) -> bool:
    text = (preamble or "") + "\n" + (snippet or "")
    declared_here = set(find_declared_vars_in_code(text))
    allowed = set(in_scope_names) | declared_here | set(JAVA_KEYWORDS) | {"true","false","null"}
    ids = IDENTIFIER_RE.findall(text)
    rhs_id_pat = re.compile(r'=\s*([A-Za-z_]\w*)\s*;')
    for rhs in rhs_id_pat.findall(text):
        if rhs not in allowed and not (rhs and rhs[0].isupper()):
            return True
    for tok in ids:
        if tok in allowed: continue
        if tok and tok[0].isupper(): continue
    return False
def collect_free_vars_in_template(preamble: str, snippet: str, method_var_set: set, known_type_names: set, extra_known: set = None) -> set:
    code = strip_literals_and_comments(f"{preamble}\n{snippet}")
    tokens = set(IDENTIFIER_RE.findall(code))
    not_vars = set(JAVA_KEYWORDS) | set(known_type_names) | {'this','super'}
    if extra_known: not_vars |= set(extra_known)
    declared_here = set(find_declared_vars_in_code(preamble + "\n" + snippet))
    call_names = set(m.group(1) for m in re.finditer(r'\b([A-Za-z_]\w*)\s*\(', code))
    dot_call_names = set(m.group(1) for m in re.finditer(r'\.\s*([A-Za-z_]\w*)\s*\(', code))
    not_vars |= call_names | dot_call_names
    free = (tokens - not_vars) - declared_here - method_var_set
    return free
def collect_method_declared_vars(lines: List[str], body_range: Tuple[int, int]) -> List[str]:
    s, e = body_range
    out: List[str] = []
    out.extend(collect_method_param_names(lines, body_range))
    for i in range(s, e + 1):
        line = lines[i]
        m = VAR_DECL_ASSIGN_RE.match(line)
        if m: out.append(m.group(1))
        m2 = VAR_DECL_SEMI_RE.match(line)
        if m2: out.append(m2.group(1))
        m3 = FOR_CLASSIC_VAR_RE.search(line)
        if m3: out.append(m3.group(1))
        m4 = FOR_ENHANCED_VAR_RE.search(line)
        if m4: out.append(m4.group(1))
    method_text = "\n".join(lines[s:e+1])
    out += find_declared_vars_in_code(method_text)
    out = [x for x in out if x not in JAVA_KEYWORDS]
    return unique_preserve_order(out)



def inject_into_code(
    code: str,
    templates_pp: List[Dict[str, Any]],
    min_insert: int = 3,
    max_insert: int = 5,
    rng: Optional[random.Random] = None,
    use_blackhole: bool = True
) -> Tuple[str, List[str], List[str], int, List[int]]:
    if rng is None:
        rng = random.Random()

    lines = code.splitlines()
    methods = extract_methods_ranges(code)
    imports_collect, stubs_collect = [], []
    total_inserted = 0
    inserted_points_1based: List[int] = []
    bh_declared_flag = False
    bh_class = None
    bh_method = None

    if not methods:
        new_code = prepend_imports_and_stubs(code, [], [])
        return (new_code, [], [], 0, [])

    SAFE_TEMPLATES = [t for t in templates_pp if t["ok"]]
    if not SAFE_TEMPLATES:
        return (code, [], [], 0, [])

    method_vars: Dict[Tuple[int, int], set] = {}
    for r in methods:
        method_vars[r] = set(collect_method_declared_vars(lines, r))

    existing_type_names   = collect_type_names(code)
    existing_method_names = set(collect_existing_method_names_in_class(code))
    used_identifiers      = set(re.findall(r'\b[A-Za-z_]\w*\b', code))

    all_cands: List[Tuple[int, Tuple[int, int]]] = []
    for r in methods:
        for c in candidate_insert_lines(lines, r):
            all_cands.append((c, r))
    all_cands = sorted(set(all_cands))
    if not all_cands:
        new_code = prepend_imports_and_stubs(code, [], [])
        return (new_code, [], [], 0, [])

    rng.shuffle(all_cands)

    k = rng.randint(min_insert, max_insert)
    k = max(0, min(k, len(all_cands)))   # clamp

    chosen_points = sorted(all_cands[:k], key=lambda x: x[0], reverse=True)
    

    for (line_idx, method_range) in chosen_points:
        mvars_now = set(method_vars[method_range])

        t = None
        candidates = SAFE_TEMPLATES[:]
        rng.shuffle(candidates)

        for cand in candidates:
            if (set(cand["mns"]) & existing_method_names) or \
               (cand["cand_class_names"] & existing_type_names) or \
               any(n in RESERVED_STDLIB_NAMES or n in JAVA_LANG_SIMPLE for n in cand["cand_class_names"]) or \
               (cand["cand_class_names"] & used_identifiers):
                continue
            if cand["uses_arrays"] and 'Arrays' in existing_type_names:
                whole = cand["pre"] + "\n" + cand["snp"]
                if 'java.util.Arrays.' not in whole:
                    continue
            free_vars = collect_free_vars_in_template(
                cand["pre"], cand["snp"], mvars_now, existing_type_names, extra_known=set(cand["mns"])
            )
            if cand["declared_vars_cand"] & mvars_now:
                continue
            if free_vars:
                continue
            in_scope = set(mvars_now) | existing_method_names | existing_type_names
            if uses_undefined_identifiers(cand["pre"], cand["snp"], in_scope):
                continue
            if cand["declared_vars_cand"] & used_identifiers:
                continue
            t = cand
            break

        if t is None:
            continue

        preamble       = t["pre"]
        fixed_snippet  = t["snp"]
        raw_stub       = t["stb"]

        declared_vars = set(find_declared_vars_in_code(preamble + "\n" + fixed_snippet))
        var_map: Dict[str, str] = {}
        global_used = set(used_identifiers)
        used_names = set(mvars_now) | declared_vars | global_used
        pool = list(used_names)

        for v in declared_vars:
            if (v in mvars_now) or (v in global_used):
                tries = 0; newname = None
                while tries < 60:
                    _, _, candidate = pick_two_names_make_camel(pool, rng)
                    if candidate not in used_names and candidate not in JAVA_KEYWORDS:
                        newname = candidate; break
                    tries += 1
                if newname is None: newname = v + rng.choice('abcdefghijklmnopqrstuvwxyz')
                var_map[v] = newname; used_names.add(newname)

        if var_map:
            preamble      = rename_identifiers(preamble, var_map)
            fixed_snippet = rename_identifiers(fixed_snippet, var_map)
            mvars_now |= set(var_map.values())
        mvars_now |= declared_vars
        method_vars[method_range] = mvars_now

        scope_names = set(mvars_now) | set(declared_vars)
        def has_undefined_bare_assignment(text: str, scope_names: set) -> Optional[str]:
            ASSIGN_BARE_ID_RE = re.compile(r'=\s*([A-Za-z_]\w*)\s*;')
            if not text: return None
            t = strip_strings_and_comments(text)
            for m in ASSIGN_BARE_ID_RE.finditer(t):
                rhs = m.group(1)
                if rhs in JAVA_KEYWORDS or rhs in {"true","false","null"}: continue
                if rhs not in scope_names: return rhs
            return None
        if has_undefined_bare_assignment(preamble, scope_names) or has_undefined_bare_assignment(fixed_snippet, scope_names):
            continue

        if 'throw' in preamble: preamble = re.sub(r'^\s*throw\b', lambda m: "if (false) " + m.group(0), preamble, flags=re.M)
        if 'throw' in fixed_snippet: fixed_snippet = re.sub(r'^\s*throw\b', lambda m: "if (false) " + m.group(0), fixed_snippet, flags=re.M)

        if '"' in preamble: preamble = sanitize_java_string_literals(preamble)
        if '"' in fixed_snippet: fixed_snippet = sanitize_java_string_literals(fixed_snippet)

        if fixed_snippet and not fixed_snippet.strip().endswith(';'):
            fixed_snippet = fixed_snippet.strip() + ';'

        inserted_points_1based.append(line_idx + 1)

        base_line   = lines[line_idx]
        base_indent = re.match(r'^(\s*)', base_line).group(1) if base_line is not None else ''
        to_insert   = []
        if preamble.strip():
            to_insert.append("\n".join(base_indent + l.rstrip() for l in preamble.splitlines() if l.strip()))
        if fixed_snippet.strip():
            to_insert.append("\n".join(base_indent + l.rstrip() for l in fixed_snippet.splitlines() if l.strip()))

        if "bh_declared_flag" not in locals():
            bh_declared_flag = False
        if use_blackhole and not bh_declared_flag:
            bh_class, bh_method, bh_stub = gen_blackhole_stub(set(used_identifiers), rng)
            stubs_collect.append(bh_stub)
            bh_declared_flag = True

        else:
            pass  


        weak_uses = build_weak_use_lines_for_declared_vars(
            preamble, fixed_snippet,
            (bh_class or ""), (bh_method or ""),
            use_blackhole=use_blackhole,rng=rng
        )
        weak_uses = [ _deambiguate_arrays_null(u) for u in weak_uses ]
        if weak_uses:
            to_insert.append("\n".join(base_indent + u for u in weak_uses))
        if not to_insert:
            inserted_points_1based.pop()
            continue
        block = "\n".join(to_insert)
        insert_pos = line_idx + 1
        lines[insert_pos:insert_pos] = [block]
        total_inserted += 1

        blob_t = " ".join([preamble, fixed_snippet, raw_stub, str(t.get('imports_needed') or "")])
        if needs_arrays_import(blob_t):
            imports_collect.append("import java.util.Arrays;")
        if t["imports_needed"]:
            imports_collect.append(t["imports_needed"])
        if raw_stub:
            raw_stub = rename_stub_params_humanly(raw_stub, rng)
            raw_stub = fix_stub_params_diverse(raw_stub, rng)     
            stubs_collect.append(raw_stub)

    new_code = '\n'.join(lines)
    imports_u = unique_preserve_order(sum((([x] if isinstance(x, str) else (x or [])) for x in imports_collect), []))
    stubs_u   = unique_preserve_order(sum((([x] if isinstance(x, str) else (x or [])) for x in stubs_collect), []))
    new_code = prepend_imports_and_stubs(new_code, imports_u, stubs_u)
    new_code = sanitize_java_string_literals(new_code)  
    return (new_code, imports_u, stubs_u, total_inserted, sorted(inserted_points_1based))
