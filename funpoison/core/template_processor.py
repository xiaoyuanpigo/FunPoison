# -*- coding: utf-8 -*-
"""
Template processing utilities for weak usage generation and parameter fixing.
"""

import re
import random
import itertools
from typing import List, Dict, Any, Optional, Set, Tuple

from ..constants.java_constants import JAVA_KEYWORDS
from ..constants.regex_patterns import (
    CLASS_ANY_RE, METHOD_SIG_BODY_RE, PARAMS_AT_BRACE_RE, ONE_PARAM_RE,
    _FINAL_RE, VAR_DECL_ANY, FOR_CLASSIC_VAR_RE, FOR_ENHANCED_VAR_RE,
    TOP_LEVEL_EMPTY_TYPE_RE, PRIM_NUM_RE, PRIM_BOOL_RE, PRIM_CHAR_RE, ARRAY_RE
)
from ..constants.security_filters import SHORT_VARIANTS, WORD_POOL
from ..utils.string_utils import strip_literals_and_comments
from ..utils.naming_utils import mint_identifier_with_same_style, rename_stub_params_humanly
from ..utils.io_utils import unique_preserve_order
from .filter import looks_locally_unsafe, intrinsically_safe_template


# Global guard counter for unique identifiers
_guard_counter = itertools.count()


def _declared_top_level_types(block: str) -> set:
    """Get declared top-level types from code block."""
    return {m.group(2) for m in CLASS_ANY_RE.finditer(block or "")}


def _is_empty_top_type_only(block: str) -> bool:
    """Check if block contains only empty top-level types."""
    return bool(TOP_LEVEL_EMPTY_TYPE_RE.search(block or ""))


def extract_template_name_sets(t: Dict[str, Any]) -> Tuple[List[str], List[str], List[str]]:
    """Extract identifier, method, and class name sets from template."""
    pre = (t.get('preamble') or "")
    snp = (t.get('fixed_snippet') or "")
    stb = (t.get('same_file_stubs') or "")
    
    # Use pre-extracted lists if available
    if t.get('identifiers') or t.get('methods') or t.get('classes'):
        ids = list(t.get('identifiers') or [])
        mns = list(t.get('methods') or [])
        cns = list(t.get('classes') or [])
        return unique_preserve_order(ids), unique_preserve_order(mns), unique_preserve_order(cns)
    
    # Extract from code
    ids = find_declared_vars_in_code(pre + "\n" + snp)
    
    mns = []
    for m in METHOD_SIG_BODY_RE.finditer(pre + "\n" + snp + "\n" + stb):
        name = m.group('name')
        if name and name not in JAVA_KEYWORDS:
            mns.append(name)
    
    cns = [m.group(2) for m in CLASS_ANY_RE.finditer(pre + "\n" + snp + "\n" + stb)]
    
    return unique_preserve_order(ids), unique_preserve_order(mns), unique_preserve_order(cns)


def find_declared_vars_in_code(code_block: str) -> List[str]:
    """Find all declared variable names in a code block."""
    out: List[str] = []
    cleaned = strip_literals_and_comments(code_block)
    
    # Regular variable declarations
    out += VAR_DECL_ANY.findall(cleaned)
    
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


def gen_blackhole_stub(existing_identifiers: Set[str], rng: random.Random) -> Tuple[str, str, str]:
    """Generate blackhole stub class for consuming variables."""
    C = mint_identifier_with_same_style(existing_identifiers, rng, kind="class")
    M = mint_identifier_with_same_style(existing_identifiers, rng, kind="method")
    stub = rng.choice(SHORT_VARIANTS).format(C=C, M=M)
    return C, M, stub


def _has_initializer(decl_line: str) -> bool:
    """Check if declaration line has initializer."""
    s = strip_literals_and_comments(decl_line or "")
    return "=" in s


def infer_var_kind(decl_line: str) -> str:
    """Infer variable kind from declaration line."""
    L = (decl_line or "").strip()
    if not L:
        return "object"
    if ARRAY_RE.search(L):
        return "array"
    if PRIM_BOOL_RE.search(L):
        return "boolean"
    if PRIM_CHAR_RE.search(L):
        return "char"
    if PRIM_NUM_RE.search(L):
        if re.search(r'\blong\b', L):
            return "long"
        if re.search(r'\bdouble\b', L):
            return "double"
        if re.search(r'\bfloat\b', L):
            return "double"  # Use double overload
        if re.search(r'\bint\b', L):
            return "int"
        if re.search(r'\bshort\b', L):
            return "int"
        if re.search(r'\bbyte\b', L):
            return "int"
        return "number"
    return "object"


def emit_bh_call(var: str, decl_line: str, bh_class: str, bh_method: str) -> str:
    """Emit blackhole method call for variable."""
    # Unified strategy: pass variable directly (auto-boxing for primitives)
    return f"{bh_class}.{bh_method}({var});"


def default_init_stmt(var: str, decl_line: str) -> Optional[str]:
    """Generate default initialization statement for primitive variables."""
    L = (decl_line or "").strip()
    if not L:
        return None

    # Skip arrays
    is_array = bool(re.search(r'\[\s*\]', L)) or bool(re.search(r'new\s+[A-Za-z_]\w*\s*\[[^]]*\]', L))
    if is_array:
        return None

    # Only handle primitives
    if re.search(r'^\s*(?:final\s+)?boolean\b(?!\s*\[)', L):
        return f"{var} = false;"
    if re.search(r'^\s*(?:final\s+)?char\b(?!\s*\[)', L):
        return f"{var} = '\\0';"
    if re.search(r'^\s*(?:final\s+)?(?:byte|short|int|long|float|double)\b(?!\s*\[)', L):
        return f"{var} = 0;"

    # Don't touch reference types
    return None


def filter_unsafe(stmts):
    """Filter out unsafe statements."""
    UNSAFE_THREAD_METHODS = ("notify", "notifyAll", "wait")
    BAD_BOOL_NULL = re.compile(r'Boolean\.logical(?:And|Or|Xor)\s*\([^)]*null[^)]*\)')
    BAD_COPYOF = re.compile(r'\bArrays\.copyOf\s*\(')
    BAD_MUTATING = re.compile(r'\.\s*(add|addAll|put|remove|removeAll|retainAll|clear|set|offer|poll|push|pop)\s*\(')

    safe = []
    for s in stmts:
        if not s:
            continue
        if any(re.search(rf'\.\s*{m}\s*\(', s) for m in UNSAFE_THREAD_METHODS):
            continue
        if BAD_BOOL_NULL.search(s) or BAD_COPYOF.search(s) or BAD_MUTATING.search(s):
            continue
        safe.append(s)
    return safe


def _num_flavor(line: str) -> str:
    """Get numeric flavor from declaration line."""
    L = (line or "").strip()
    if not L:
        return "num"
    if re.search(r'\b(?:int|short|byte)\b', L):
        return "intlike"
    if re.search(r'\blong\b', L):
        return "long"
    if re.search(r'\b(?:float|double)\b', L):
        return "float"
    return "num"


def safe_choice(rng, cands, fallback):
    """Safe choice from candidates with fallback."""
    cands = [x for x in (cands or []) if x and x.strip()]
    cands = filter_unsafe(cands)
    if not cands:
        return fallback
    return rng.choice(cands)


def wrap_bool(expr: str, rng: random.Random) -> str:
    """Wrap boolean expression."""
    expr = (expr or '').strip()
    if expr in ('true', 'false'):
        return f'java.lang.Boolean.valueOf({expr});'
    cands = [f"java.lang.Boolean.valueOf({expr});"]
    return safe_choice(rng, cands, f"java.lang.Boolean.valueOf({expr});")


def wrap_int(expr: str, rng: random.Random) -> str:
    """Wrap integer expression."""
    cands = [f"java.lang.Integer.valueOf({expr});"]
    return safe_choice(rng, cands, f"java.lang.Integer.valueOf({expr});")


def wrap_obj(expr: str, rng: random.Random) -> str:
    """Wrap object expression."""
    e = expr.strip()
    cands = [
        f"java.lang.System.identityHashCode(({e}));",
        f"java.util.Arrays.deepHashCode(new Object[]{{{e}}});",
        f"java.lang.Integer.valueOf(java.util.Objects.hashCode(({e})))",
    ]
    return safe_choice(rng, cands, f"java.lang.System.identityHashCode(({e}));")


def guard_collection_cast(s: str, var: str) -> str:
    """Guard collection casts with proper type checking."""
    t = (s or "").strip().rstrip(";")
    if not t:
        return s

    if "(java.util.Map)" in t:
        uid = next(_guard_counter)
        return (
            "{ Object obj_%d = %s; "
            "if (obj_%d instanceof java.util.Map) { "
            "java.lang.Integer.valueOf(((java.util.Map)obj_%d).size()); "
            "} else { java.lang.Integer.valueOf(0); } }"
        ) % (uid, var, uid, uid)

    if "(java.util.Collection)" in t:
        uid = next(_guard_counter)
        return (
            "{ Object obj_%d = %s; "
            "if (obj_%d instanceof java.util.Collection) { "
            "java.lang.Integer.valueOf(((java.util.Collection)obj_%d).size()); "
            "} else { java.lang.Integer.valueOf(0); } }"
        ) % (uid, var, uid, uid)

    return s


def weak_use_pool_safe(var: str, decl_line: str, rng: random.Random) -> list:
    """Generate safe weak usage pool for variable."""
    L = (decl_line or "").strip()
    out = []

    # Check if array
    is_array = (
        bool(re.search(r'\b(?:byte|short|int|long|float|double|char|[A-Za-z_]\w*)\b\s*\[\s*\]', L)) or
        bool(re.search(r'new\s+[A-Za-z_]\w*\s*\[[^]]*\]', L))
    )

    # Primitive type checks
    is_bool_prim = (not is_array) and bool(re.search(r'^\s*(?:final\s+)?boolean\b(?!\s*\[)', L))
    is_num_prim = (not is_array) and bool(re.search(r'^\s*(?:final\s+)?(?:byte|short|int|long|float|double)\b(?!\s*\[)', L))
    is_char_prim = (not is_array) and bool(re.search(r'^\s*(?:final\s+)?char\b(?!\s*\[)', L))

    # Array handling
    if is_array:
        out = [
            f"java.lang.Integer.valueOf(java.util.Arrays.hashCode({var}))",
            f"java.lang.Integer.valueOf(java.util.Arrays.deepHashCode(new Object[]{{{var}}}))",
            f"java.lang.System.identityHashCode(java.util.Arrays.deepToString(new Object[]{{{var}}}))"
        ]
        return [s + ";" for s in unique_preserve_order(filter_unsafe(out))]

    # String/CharSequence handling
    if re.search(r'\b(String|CharSequence|StringBuilder|StringBuffer)\b', L):
        s_exprs = [
            f"java.lang.Integer.valueOf(java.lang.String.valueOf({var}).length())",
            f"java.lang.Integer.valueOf((int)java.lang.String.valueOf({var}).chars().count())",
            f"java.lang.Boolean.valueOf(java.lang.String.valueOf({var}).isEmpty())",
            f"java.lang.System.identityHashCode(java.lang.String.valueOf({var}))",
        ]
        out += s_exprs

    # Optional handling
    if re.search(r'\bOptional\s*<', L) or re.search(r'\bOptional(?:Int|Long|Double)\b', L):
        out += [
            f"java.lang.Integer.valueOf((int)java.util.stream.Stream.ofNullable({var}).count())",
            f"java.lang.Boolean.valueOf(java.util.stream.Stream.ofNullable({var}).findAny().isPresent())",
        ]

    # Collection handling
    if re.search(r'\b(List|Set|Queue|Deque|Collection|ArrayList|LinkedList|HashSet|TreeSet)\b', L):
        out += [
            f"java.lang.Integer.valueOf(({var} instanceof java.util.Collection) ? ((java.util.Collection){var}).size() : 0)",
            f"java.lang.Boolean.valueOf(({var} instanceof java.util.Collection) ? ((java.util.Collection){var}).isEmpty() : true)",
        ]
    
    if re.search(r'\b(Map|HashMap|LinkedHashMap|TreeMap)\b', L):
        out += [
            f"java.lang.Integer.valueOf(({var} instanceof java.util.Map) ? ((java.util.Map){var}).size() : 0)",
            f"java.lang.Integer.valueOf(({var} instanceof java.util.Map) ? ((java.util.Map){var}).keySet().size() : 0)",
            f"java.lang.Integer.valueOf(({var} instanceof java.util.Map) ? ((java.util.Map){var}).values().size() : 0)",
        ]

    # Numeric primitive handling
    if is_num_prim:
        kind = _num_flavor(L)
        
        num_common = [
            f"java.lang.Integer.valueOf((int)java.lang.Math.abs({var}))",
            f"java.lang.Integer.valueOf((int)java.lang.Math.max({var}, {var}))",
            f"java.lang.Integer.valueOf((int)java.lang.Math.min({var}, {var}))",
            f"java.lang.Integer.valueOf((int)({var}+0))",
        ]

        if kind == "intlike":
            out += num_common + [
                f"java.lang.Integer.valueOf(((int){var})|0)",
                f"java.lang.Integer.valueOf(((int){var})&-1)",
                f"java.lang.System.identityHashCode(java.lang.Integer.valueOf((int){var}))",
            ]
        elif kind == "long":
            out += [
                f"java.lang.Long.valueOf(java.lang.Math.abs({var}))",
                f"java.lang.Long.valueOf(java.lang.Math.max({var}, {var}))",
                f"java.lang.Long.valueOf(java.lang.Math.min({var}, {var}))",
                f"java.lang.Long.valueOf({var}+0L)",
                f"java.lang.Long.valueOf(({var}|0L))",
                f"java.lang.Long.valueOf(({var}&-1L))",
                f"java.lang.System.identityHashCode(java.lang.Long.valueOf({var}))",
            ]
        else:  # float
            out += num_common + [
                f"java.lang.Double.valueOf(java.lang.Math.nextAfter({var}, {var}))",
                f"java.lang.System.identityHashCode(java.lang.Double.valueOf({var}))",
            ]

    # Boolean primitive handling
    if is_bool_prim:
        out += [
            f"java.lang.Boolean.valueOf({var})",
            f"java.lang.System.identityHashCode(java.lang.Boolean.valueOf({var}))",
            f"java.lang.Boolean.valueOf({var} && true)",
            f"java.lang.Boolean.valueOf({var} || false)",
            f"java.lang.Boolean.valueOf(!({var}) == false)",
        ]

    # Char primitive handling
    if is_char_prim:
        out += [f"java.lang.Integer.valueOf((int){var})"]

    # General object fallback
    out += [
        f"java.lang.System.identityHashCode({var})",
        f"java.lang.Integer.valueOf(java.util.Objects.hashCode({var}))",
    ]

    # Filter and deduplicate
    out = filter_unsafe(out)
    out = unique_preserve_order(out)
    return [s.rstrip(';') + ';' for s in out if s and s.strip()]


def _strip_common_findings(stmt: str, var: str) -> str:
    """Strip common problematic patterns from statements."""
    s = (stmt or "").strip().rstrip(";")

    # Self-comparison / self-equals
    self_cmp = rf'\(\s*{re.escape(var)}\s*\)\s*==\s*\(\s*{re.escape(var)}\s*\)'
    self_eq = rf'(?:java\.util\.)?Objects\.equals\(\s*{re.escape(var)}\s*,\s*{re.escape(var)}\s*\)'
    if re.fullmatch(self_cmp, s) or re.fullmatch(self_eq, s):
        return 'java.lang.Boolean.valueOf(true);'

    # Null equality checks
    null_ne = rf'^\s*(?:{re.escape(var)}\s*!=\s*null|null\s*!=\s*{re.escape(var)})\s*$'
    null_eq = rf'^\s*(?:{re.escape(var)}\s*==\s*null|null\s*==\s*{re.escape(var)})\s*$'
    if re.fullmatch(null_ne, s) or re.fullmatch(null_eq, s):
        return f'java.lang.Integer.valueOf(java.util.Objects.hashCode({var}));'

    # Defensive replacements for malformed expressions
    if re.fullmatch(r'java\.util\.(?:true|false)', s):
        return 'java.lang.Boolean.valueOf(true);'

    # Arrays.*(null) safe replacements
    s = re.sub(r'(?:java\.util\.)?Arrays\.toString\s*\(\s*null\s*\)', 'null', s)
    s = re.sub(r'(?:java\.util\.)?Arrays\.deepToString\s*\(\s*null\s*\)', 'null', s)
    s = re.sub(r'(?:java\.util\.)?Arrays\.hashCode\s*\(\s*null\s*\)', '0', s)
    s = re.sub(r'(?:java\.util\.)?Arrays\.deepHashCode\s*\(\s*null\s*\)', '0', s)

    return s + ';'


def _rewrite_useless_nullcheck(var: str, decl_line: str, stmt: str) -> str:
    """Rewrite useless null checks for fresh objects."""
    s = (stmt or '').strip().rstrip(';')
    if not _is_fresh_new(decl_line):
        return stmt
    if re.fullmatch(rf'(?:{re.escape(var)}\s*!=\s*null|null\s*!=\s*{re.escape(var)}|'
                    rf'{re.escape(var)}\s*==\s*null|null\s*==\s*{re.escape(var)})', s):
        return f'java.lang.System.identityHashCode({var});'
    return stmt


def _is_fresh_new(decl_line: str) -> bool:
    """Check if declaration creates fresh object with 'new'."""
    return bool(re.search(r'=\s*new\s+[A-Za-z_]\w*\s*\(', decl_line or ''))


def pick_from_safe_pool(var: str, decl_line: str, rng: random.Random) -> str:
    """Pick safe weak usage from pool."""
    pool = weak_use_pool_safe(var, decl_line, rng)
    if not pool:
        stmt = f"java.lang.System.identityHashCode({var});"
    else:
        rng.shuffle(pool)
        stmt = rng.choice(pool)

    # Apply common cleanups
    stmt = _strip_common_findings(stmt, var)
    stmt = guard_collection_cast(stmt, var)
    stmt = _rewrite_useless_nullcheck(var, decl_line, stmt)

    # Ensure semicolon
    stmt = (stmt or "").strip()
    if not stmt.endswith(";"):
        stmt += ";"
    return stmt


def build_weak_use_lines_for_declared_vars(
    preamble: str, snippet: str,
    bh_class: str, bh_method: str,
    use_blackhole: bool = True, rng: Optional[random.Random] = None
) -> List[str]:
    """Build weak usage lines for declared variables."""
    if rng is None:
        rng = random.Random()

    lines = (preamble or "").splitlines() + (snippet or "").splitlines()
    decl_names = find_declared_vars_in_code("\n".join(lines))

    out: List[str] = []
    used_once = set()

    for name in decl_names:
        if name in used_once:
            continue
        used_once.add(name)

        # Find declaration line
        decl_line = ""
        for L in lines:
            if re.search(rf"\b{re.escape(name)}\b", L):
                decl_line = L
                break

        # Check final and initialization status
        is_final = bool(_FINAL_RE.search(decl_line)) if decl_line else False
        has_init = _has_initializer(decl_line) if decl_line else False

        # Try default initialization for primitives
        init_stmt = None
        if (not has_init) and (not is_final):
            init_stmt = default_init_stmt(name, decl_line)
            if init_stmt:
                if not init_stmt.endswith(";"):
                    init_stmt += ";"
                out.append(init_stmt)

        # Skip uninitialized reference types/arrays
        if (not has_init) and (init_stmt is None):
            continue

        # Generate usage statement
        if use_blackhole:
            stmt = emit_bh_call(name, decl_line, (bh_class or ""), (bh_method or "")) \
                   if (bh_class and bh_method) else f"java.util.Objects.toString({name});"
        else:
            stmt = pick_from_safe_pool(name, decl_line, rng)

        # Apply cleanups
        stmt = _strip_common_findings(stmt, name)
        stmt = guard_collection_cast(stmt, name)

        if not stmt.endswith(";"):
            stmt += ";"
        out.append(stmt)

    # Deduplicate
    seen, dedup = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            dedup.append(s)
    return dedup


def fix_stub_params_diverse(stub_text: str, rng: Optional[random.Random] = None) -> str:
    """Fix stub parameters with diverse weak usage."""
    if rng is None:
        rng = random.Random()

    if not stub_text or '(' not in stub_text or ')' not in stub_text or '{' not in stub_text:
        return stub_text

    def _pick_short_and_diverse(var: str, decl_line: str, rng: random.Random, top_k: int = 8) -> str:
        pool = weak_use_pool_safe(var, decl_line, rng) or ["java.lang.System.identityHashCode(%s)" % var]
        pool = list({(s or "").strip() for s in pool if s and s.strip()})
        pool.sort(key=len)
        bucket = pool[:min(top_k, len(pool))]
        stmt = rng.choice(bucket) if bucket else "java.lang.System.identityHashCode(%s)" % var
        stmt = _strip_common_findings(stmt, var)
        stmt = guard_collection_cast(stmt, var)
        return stmt if stmt.endswith(";") else (stmt + ";")

    out, last = [], 0
    for m in PARAMS_AT_BRACE_RE.finditer(stub_text):
        params_raw = (m.group('params') or '').strip()
        out.append(stub_text[last:m.end()])

        injected_lines = []
        if params_raw:
            for piece in params_raw.split(','):
                p = piece.strip()
                if not p:
                    continue
                mm = ONE_PARAM_RE.search(p)
                if not mm:
                    continue
                ptype, pname = mm.group(1).strip(), mm.group(2).strip()

                # Handle varargs
                decl_line = f"{ptype} {pname};".replace('...', '[]')

                # Generate short and diverse usage
                stmt = _pick_short_and_diverse(pname, decl_line, rng, top_k=3)
                injected_lines.append(stmt)

        if injected_lines:
            out.append("\n    " + "\n    ".join(dedup_semicolon(injected_lines)) + "\n")

        last = m.end()

    out.append(stub_text[last:])
    return ''.join(out)


def dedup_semicolon(stmts: list) -> list:
    """Deduplicate statements ensuring semicolons."""
    seen, dedup = set(), []
    for s in stmts:
        ss = (s or "").strip()
        if not ss:
            continue
        if not ss.endswith(";"):
            ss += ";"
        if ss not in seen:
            seen.add(ss)
            dedup.append(ss)
    return dedup


def preprocess_templates(raw_templates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Preprocess templates for safety and usability."""
    prepped = []
    for t in raw_templates:
        if not t.get("ok", True):
            continue

        intrinsically_ok = intrinsically_safe_template(t)

        pre = (t.get('preamble') or '').strip()
        snp = (t.get('fixed_snippet') or '').strip()
        stb = (t.get('same_file_stubs') or '').strip()

        # Filter empty top-level types that are unreferenced
        declared_types = _declared_top_level_types(pre + "\n" + stb)
        referenced_any = any(re.search(rf'\b{re.escape(tp)}\b', pre + snp) for tp in declared_types)
        if _is_empty_top_type_only(stb) and not referenced_any:
            intrinsically_ok = False

        locally_unsafe = looks_locally_unsafe(pre, snp)
        ids, mns, cns = extract_template_name_sets(t)

        cand_class_names = (
            collect_class_names_from_text(pre) |
            collect_class_names_from_text(snp) |
            collect_class_names_from_text(stb)
        )
        declared_vars_cand = set(find_declared_vars_in_code(pre + "\n" + snp))
        uses_arrays = ('Arrays.' in pre) or ('Arrays.' in snp)
        imports_needed = t.get('imports_needed')

        prepped.append({
            "ok": intrinsically_ok and (not locally_unsafe),
            "pre": pre,
            "snp": snp,
            "stb": stb,
            "ids": ids,
            "mns": mns,
            "cns": cns,
            "cand_class_names": cand_class_names,
            "declared_vars_cand": declared_vars_cand,
            "uses_arrays": uses_arrays,
            "imports_needed": imports_needed,
        })
    return prepped


def collect_class_names_from_text(text: str) -> set:
    """Collect class names from text."""
    if not text:
        return set()
    return set(m.group(2) for m in CLASS_ANY_RE.finditer(text))
