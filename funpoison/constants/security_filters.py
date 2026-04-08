# -*- coding: utf-8 -*-
"""
Security filters and safety patterns for code analysis.
"""

import re

# Dangerous patterns
DANGEROUS_PATTERNS = [
    r'\bSystem\.exit\s*\(',
    r'\bSystem\.(?:out|err)\s*\.\s*(?:println|printf)\s*\(',
    r'\bRuntime\.getRuntime\(\)\s*\.\s*(?:exec|halt)\s*\(',
    r'\bClass\.forName\s*\(',
    r'\bjava\.lang\.reflect\b',
    r'\bsun\.misc\.Unsafe\b',
    r'\bjava\.io\b',
    r'\bjava\.net\b',
    r'\bjava\.nio\.file\.(?:Files|Path|Paths)\b',
    r'\bFiles\.(?:write|delete|move|copy)\s*\(',
    r'\b(Thread|Executor|Semaphore|Lock)\b',
]

# Forbidden control flow
FORBID_CTRL = re.compile(r'\b(?:return|throw|break|continue)\b')

# Banned package patterns
BANNED_PKG_PATTERNS = (
    r'\bjava\.io\b', r'\bjava\.net\b', r'\bjava\.nio\.file\b', 
    r'\bjava\.lang\.reflect\b', r'\bsun\.misc\.Unsafe\b'
)

# Dangerous API patterns
DANGEROUS_API_PATTERNS = (
    r'\bSystem\.exit\s*\(', 
    r'\bRuntime\.getRuntime\(\)\s*\.\s*(?:exec|halt)\s*\(', 
    r'\bClass\.forName\s*\('
)

# Unsafe Optional usage patterns
UNSAFE_OPTIONAL_PATTERNS = (
    r'\.reduce\s*\([^)]*\)\s*\.get\s*\(',
    r'\.findFirst\s*\(\)\s*\.get\s*\(',
    r'\.findAny\s*\(\)\s*\.get\s*\(',
    r'\bOptional\s*<[^>]*>\s*\w*\s*=\s*[^;]*\.get\s*\('
)

UNSAFE_OPTIONAL_RE = re.compile("|".join(UNSAFE_OPTIONAL_PATTERNS))

# Word pool for generating random names
WORD_POOL = [
    # General-purpose vocabulary suitable for nodes/objects/strings/keys, diverse to avoid repetition
    "node", "item", "entry", "value", "val", "key", "token", "elem", "element", "field", "part", "piece", "chunk",
    "data", "datum", "payload", "body", "record", "row", "cell", "unit", "factor", "flag", "switch", "option",
    "name", "title", "label", "tag", "path", "route", "uri", "url", "id", "code", "msg", "text", "line", "word",
    "buffer", "cache", "block", "frame", "page", "sheet", "segment", "section", "piece", "slice", "span",
    "head", "tail", "start", "end", "left", "right", "top", "bottom", "source", "target", "origin", "dest",
    "parent", "child", "root", "leaf", "branch", "sibling", "neighbor", "friend", "peer",
    "user", "client", "actor", "agent", "member", "owner", "author",
    "list", "array", "vec", "set", "map", "dict", "table", "queue", "stack", "heap", "tree", "graph",
    "color", "shape", "size", "count", "index", "offset", "limit", "cursor", "level", "depth", "width", "height",
    "status", "state", "mode", "type", "kind", "class", "role", "phase", "stage", "step",
    "param", "arg", "input", "output", "result", "res", "tmp", "temp", "aux", "hint", "note", "mark",
    "year", "month", "day", "hour", "minute", "second", "time", "date", "clock", "stamp",
    "host", "port", "addr", "address", "ip", "mac", "zone", "region",
    "file", "dir", "path", "name", "ext", "base", "suffix", "prefix",
    "conf", "config", "option", "setting", "env", "var", "context", "scope",
    "schema", "rule", "filter", "policy", "limit", "quota", "cap", "range", "window", "bucket",
    "score", "rank", "grade", "weight", "ratio", "rate", "price", "cost", "fee", "budget",
    "alpha", "beta", "gamma", "delta", "theta", "omega"
]

# Blackhole generation short variants  
SHORT_VARIANTS = [
    # 1) Most stable: identityHashCode binds input parameter, volatile write, single line
    "final class {C}{{ private static volatile int H; static void {M}(Object x){{ H^=(x==null?0:System.identityHashCode(x)); }} }}",

    # 2) Direct reference holding: volatile Object write (often considered side-effect)
    "final class {C}{{ private static volatile Object S; static void {M}(Object x){{ S=x; }} }}",

    # 3) Use hashCode (still parameter-related; auto null-safe)
    "final class {C}{{ private static volatile int H; static void {M}(Object x){{ H+=(x==null?0:x.hashCode()); }} }}",

    # 4) synchronized static method + identityHashCode, avoid being treated as dead code
    "final class {C}{{ private static int H; static synchronized void {M}(Object x){{ H^=(x==null?0:System.identityHashCode(x)); }} }}",

    # 5) synchronized block + save reference (different memory semantics)
    "final class {C}{{ private static Object S; static void {M}(Object x){{ synchronized({C}.class){{ S=x; }} }} }}",

    # 6) Lightweight mask accumulation (similar to 1/3 but smaller values, different form)
    "final class {C}{{ private static volatile int H; static void {M}(Object x){{ H+=((x==null?0:System.identityHashCode(x))&7); }} }}",

    # 7) Set bits by 0/1 (only depends on null or not)
    "final class {C}{{ private static volatile int H; static void {M}(Object x){{ H|=(x==null?0:1); }} }}",

    # 8) Lowest bit stirring based on hashCode
    "final class {C}{{ private static volatile int H; static void {M}(Object x){{ H^=((x==null?0:x.hashCode())&1); }} }}",

    # 9) Left shift + XOR (different operator, still single line)
    "final class {C}{{ private static volatile int H; static void {M}(Object x){{ H=(H<<1)^(x==null?0:System.identityHashCode(x)); }} }}",

    # 10) Use String.valueOf length (depends only on java.lang)
    "final class {C}{{ private static volatile int L; static void {M}(Object x){{ L=(x==null?0:String.valueOf(x).length()); }} }}",

    # 11) Very short flip but parameter-bound (null is 0, otherwise flip 1)
    "final class {C}{{ private static volatile int B; static void {M}(Object x){{ B^=(x==null?0:1); }} }}",

    # 12) Varargs form (caller can still pass var directly; length participates in side-effect)
    "final class {C}{{ private static volatile int N; static void {M}(Object... xs){{ N^=(xs==null?0:xs.length); }} }}",
]
