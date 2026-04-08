# java_extract_compilable.py
# -*- coding: utf-8 -*-
"""
we extract compilable submodules as follows:
	•	Top-level type blocks (class / interface / enum): reduced to the minimal set of imports actually required by the submodule.
	•	Top-level statements: wrapped with a minimal shell and validated with javac; the result is returned as the smallest patch sufficient to reinsert into the same file.

For each extracted submodule, we also generate an anonymized copy together with a name manifest, enabling subsequent conflict detection.
{
  kind, label, ok, fixed_snippet, imports_needed, preamble, same_file_stubs, reason,
  identifiers, methods, classes,
  preamble_anonymized, fixed_snippet_anonymized, same_file_stubs_anonymized
}
"""

import re
import hashlib
from typing import List, Dict, Any, Tuple, Optional, Set
import tempfile, os, subprocess, shutil, textwrap

JDK_PREFIXES = (
    "java.", "javax.", "jakarta.", "org.w3c.", "org.xml.sax.", "org.ietf.jgss.",
    "org.omg.", "org.xml.", "org.jcp.xml.", "jdk.", "sun."
)
JDK_SIMPLE_IMPORTS = {
    "List": "java.util.List",
    "ArrayList": "java.util.ArrayList",
    "Map": "java.util.Map",
    "HashMap": "java.util.HashMap",
    "LinkedHashMap": "java.util.LinkedHashMap",
    "Set": "java.util.Set",
    "HashSet": "java.util.HashSet",
    "LinkedList": "java.util.LinkedList",
    "Optional": "java.util.Optional",
    "Pattern": "java.util.regex.Pattern",
    "Matcher": "java.util.regex.Matcher",
    "AtomicInteger": "java.util.concurrent.atomic.AtomicInteger",
    "AtomicLong": "java.util.concurrent.atomic.AtomicLong",
    "LocalDate": "java.time.LocalDate",
    "LocalDateTime": "java.time.LocalDateTime",
    "Instant": "java.time.Instant",
    "Duration": "java.time.Duration",
    "StringBuilder": "java.lang.StringBuilder",
    "StringBuffer": "java.lang.StringBuffer",
}
COL = r'[:：]'
WS  = r'[ \t]*'
_BUILTIN = {"String","Object","System","Math","Integer","Long","Double","Float","Boolean",
            "Character","Thread","Runnable","Exception","List","Map","Set"}

def _run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)

def _normalize_stmt(snippet: str) -> str:
    s = snippet.strip()
    if not s: return s
    if s.endswith(';'): return s
    if any(ch in s for ch in '{};'):
        return s
    return s + ';'

def _find_fqcns(snippet: str):
    found = []
    for m in re.finditer(r'\b([a-z_]\w*(?:\.[a-z_]\w*)*)\.([A-Z][A-Za-z0-9_]*)\b', snippet):
        found.append((m.group(1), m.group(2), m.group(0), m.span()))
    return found

def _is_jdk_fqcn(fqcn: str) -> bool:
    return fqcn.startswith(JDK_PREFIXES)

def _infer_type_from_usage(var: str, snippet: str) -> str:
    s = snippet or ""
    v_pat = re.escape(var)
    var_lc = (var or "").lower()

    def to_class_name(name: str) -> str:
        parts = re.split(r"[^A-Za-z0-9]+", name)
        parts = [p for p in parts if p]
        if not parts:
            return "Tmp"
        return "".join(p[:1].upper() + p[1:] for p in parts)

    m = re.search(r"\b" + v_pat + r"\s*=\s*new\s+([A-Z_][A-Za-z0-9_]*)\b", s)
    if m:
        return m.group(1)

    if re.search(r"\b" + v_pat + r"\s*=\s*\"[^\"]*\"", s):
        return "String"

    def used_method(rx: str) -> bool:
        return re.search(r"\b" + v_pat + rx, s) is not None

    if (
        used_method(r"\s*\.substring\s*\(") or
        used_method(r"\s*\.charAt\s*\(") or
        used_method(r"\s*\.toCharArray\s*\(") or
        used_method(r"\s*\.length\s*\(") or
        re.search(r"\"[^\"]*\"\s*\+\s*" + v_pat, s) or
        re.search(r"" + v_pat + r"\s*\+\s*\"", s)
    ):
        return "String"

    if used_method(r"\s*\.append\s*\("):
        return "StringBuilder"

    if used_method(r"\s*\.containsKey\s*\(") or used_method(r"\s*\.put\s*\(") or used_method(r"\s*\.putAll\s*\("):
        return "HashMap"
    if re.search(r"\b" + v_pat + r"\s*\.get\s*\(\s*\"(?:[^\"\\]|\\.)*\"\s*\)", s):
        return "HashMap"
    if re.search(r"\b" + v_pat + r"\s*\.get\s*\(\s*\d+\s*\)", s):
        return "ArrayList"
    if used_method(r"\s*\.add\s*\("):
        return "ArrayList"
    if used_method(r"\s*\.stream\s*\(") or used_method(r"\s*\.size\s*\(") or used_method(r"\s*\.isEmpty\s*\("):
        return "ArrayList"

    if re.search(r"for\s*\(\s*[^:]+:\s*" + v_pat + r"\s*\)", s):
        return "ArrayList"

    if re.search(r"\b" + v_pat + r"\s*\.\s*[A-Za-z_][A-Za-z0-9_]*\s*\(", s):
        return to_class_name(var)

    if any(var_lc.endswith(suf) for suf in ("list", "arr", "array")):
        return "ArrayList"
    if any(var_lc.endswith(suf) for suf in ("map", "dict")):
        return "HashMap"
    if var_lc.endswith("set"):
        return "HashSet"
    if ("builder" in var_lc) or var_lc.endswith(("buf", "buffer")):
        return "StringBuilder" if "builder" in var_lc else "StringBuffer"
    if var_lc.endswith(("str", "text", "name", "title", "msg")):
        return "String"

    if re.search(r"\b" + v_pat + r"\s*\.", s):
        return to_class_name(var)

    safe_pool = ["String","StringBuilder","ArrayList","HashMap","LinkedList","HashSet"]
    h = int(hashlib.md5((var + "|" + s).encode("utf-8")).hexdigest(), 16)
    return safe_pool[h % len(safe_pool)]

def _unique_tmp(base: str, used: set) -> str:
    i = 0
    name = base
    while name in used:
        i += 1
        name = f"{base}{i}"
    used.add(name)
    return name

def _parse_missing_vars(stderr: str):
    names = set()
    names |= set(re.findall(rf'cannot{WS}find{WS}symbol[\s\S]*?symbol{WS}{COL}{WS}variable{WS}([A-Za-z_]\w*)', stderr, re.I))
    names |= set(re.findall(rf'error{WS}{COL}{WS}cannotfindsymbol[\s\S]*?symbol{WS}{COL}{WS}variable{WS}([A-Za-z_]\w*)', stderr))
    return list(names)

def _parse_missing_classes(stderr: str):
    names = set()
    names |= set(re.findall(rf'cannot{WS}find{WS}symbol[\s\S]*?symbol{WS}{COL}{WS}(?:class|interface|enum){WS}([A-Za-z_]\w*)', stderr, re.I))
    names |= set(re.findall(rf'error{WS}{COL}{WS}cannotfindsymbol[\s\S]*?symbol{WS}{COL}{WS}(?:class|interface|enum){WS}([A-Za-z_]\w*)', stderr))
    return [n for n in names if n not in _BUILTIN]

def _parse_missing_methods(stderr: str):
    out = []
    for m in re.finditer(
        rf'symbol{WS}{COL}{WS}method{WS}([A-Za-z_]\w*){WS}\(([^)]*)\)[\s\S]*?location{WS}{COL}{WS}class{WS}([A-Za-z_]\w*)',
        stderr, re.I):
        name, sig, owner = m.group(1), m.group(2), m.group(3)
        if owner == "_Tmp": continue
        argc = 0 if sig.strip()=="" else len([x for x in sig.split(",") if x.strip()])
        out.append((owner, name, argc))
    for m in re.finditer(
        rf'symbol{WS}{COL}{WS}method{WS}([A-Za-z_]\w*){WS}\(([^)]*)\)[\s\S]*?location{WS}{COL}{WS}class{WS}([A-Za-z_]\w*)',
        stderr):
        name, sig, owner = m.group(1), m.group(2), m.group(3)
        if owner == "_Tmp": continue
        argc = 0 if sig.strip()=="" else len([x for x in sig.split(",") if x.strip()])
        out.append((owner, name, argc))
    for m in re.finditer(
        rf'location{WS}{COL}{WS}variable{WS}[A-Za-z_]\w*{WS}of{WS}type{WS}([A-Za-z_]\w*)',
        stderr, re.I):
        owner = m.group(1)
        if owner == "_Tmp": continue
        nm = re.search(rf'symbol{WS}{COL}{WS}method{WS}([A-Za-z_]\w*){WS}\(([^)]*)\)', stderr, re.I)
        if nm:
            name, sig = nm.group(1), nm.group(2)
            argc = 0 if sig.strip()=="" else len([x for x in sig.split(",") if x.strip()])
            out.append((owner, name, argc))
    for m in re.finditer(
        rf'location{WS}{COL}{WS}type([A-Za-z_]\w*)variable{WS}[A-Za-z_]\w*', stderr):
        owner = m.group(1)
        if owner == "_Tmp": continue
        nm = re.search(rf'symbol{WS}{COL}{WS}method{WS}([A-Za-z_]\w*){WS}\(([^)]*)\)', stderr)
        if nm:
            name, sig = nm.group(1), nm.group(2)
            argc = 0 if sig.strip()=="" else len([x for x in sig.split(",") if x.strip()])
            out.append((owner, name, argc))
    return out

def _apply_jdk_simple_imports(snippet: str, imports: List[str]) -> str:
    if re.search(r'\bList\s*<', snippet):
        imp = f"import {JDK_SIMPLE_IMPORTS['List']};"
        if imp not in imports: imports.append(imp)
    if re.search(r'\bnew\s+ArrayList\b', snippet):
        imp = f"import {JDK_SIMPLE_IMPORTS['ArrayList']};"
        if imp not in imports: imports.append(imp)
    for simple, full in JDK_SIMPLE_IMPORTS.items():
        if re.search(rf'\b{simple}\s*(?:<|\(|\[|\w*\s+\w+)', snippet):
            imp = f"import {full};"
            if imp not in imports: imports.append(imp)
    return snippet

def _rewrite_all_lonely_news(snippet: str) -> str:
    used=set(); out=[]; toks=[t for t in re.split(r'(;)', snippet) if t!='']
    j=0
    def uniq():
        i=0
        while True:
            n=f"__tmp{i}"
            if n not in used:
                used.add(n); return n
            i+=1
    while j < len(toks):
        part=toks[j]
        if part==';': out.append(part); j+=1; continue
        stmt=part.strip()
        m=re.match(r'^\s*new\s+([A-Za-z_]\w*)\s*(<\s*>\s*)?\s*\([^;]*\)\s*$', stmt)
        if m:
            t=m.group(1); has_d=bool(m.group(2)); v=uniq()
            if has_d:
                out.append(re.sub(r'^\s*new\s+([A-Za-z_]\w*)\s*(<\s*>\s*)?\s*\(',
                                  f'{t}<?> {v} = new {t}<>(', part))
            else:
                out.append(re.sub(r'^\s*new\s+([A-Za-z_]\w*)\s*\(',
                                  f'{t} {v} = new {t}(', part))
        else:
            out.append(part)
        j+=1
    return "".join(out)

def _patch_snippet_for_same_file(snippet: str, current_package: Optional[str]=None,
                                 classpath: Optional[List[str]]=None,
                                 max_rounds:int=3) -> Dict[str, Any]:
    classpath = classpath or []
    original = snippet
    fixed = _normalize_stmt(snippet)
    imports: List[str] = []
    preamble_lines: List[str] = []
    same_file_stubs: Dict[str, str] = {}

    for pkg, cls, fq, span in sorted(_find_fqcns(fixed), key=lambda x:x[3][0], reverse=True):
        fqcn=f"{pkg}.{cls}"
        if _is_jdk_fqcn(fqcn):
            imp = f"import {fqcn};"
            if imp not in imports: imports.append(imp)
            fixed = fixed[:span[0]] + cls + fixed[span[1]:]
        else:
            fixed = fixed[:span[0]] + cls + fixed[span[1]:]
            if cls not in same_file_stubs:
                same_file_stubs[cls] = f"class {cls} "+"{}\n"

    fixed = _apply_jdk_simple_imports(fixed, imports)
    for imp in list(imports):
        simple = imp.split()[-1].split('.')[-1]
        same_file_stubs.pop(simple, None)

    fixed = _rewrite_all_lonely_news(fixed)

    tmp = tempfile.mkdtemp(prefix="jx_")
    try:
        def render_wrapper():
            hdr = f"package {current_package};\n" if current_package else ""
            imps="\n".join(sorted(set(imports)))
            pre="\n".join("    "+ln for ln in preamble_lines)
            stubs="\n".join(same_file_stubs.values())
            body = hdr + (imps+"\n" if imps else "") + "class _Tmp{\n  static void _m(){\n"
            if pre: body += pre + "\n"
            body += textwrap.indent(_normalize_stmt(fixed), "    ").rstrip() + "\n  }\n}\n"
            if stubs: body += "\n"+stubs
            return body
        def _javac():
            cmd=["javac","-encoding","UTF-8","Unit.java"]
            if classpath: cmd+=["-classpath", os.pathsep.join(classpath)]
            return _run(cmd, cwd=tmp)

        last_err=""
        for _ in range(max_rounds+1):
            with open(os.path.join(tmp,"Unit.java"),"w",encoding="utf-8") as f:
                f.write(render_wrapper())
            p=_javac()
            if p.returncode==0:
                return {
                    "fixed_snippet": fixed.strip(),
                    "imports_needed": "\n".join(sorted(set(imports))),
                    "preamble": "\n".join(preamble_lines),
                    "same_file_stubs": "\n".join(same_file_stubs.values()),
                    "ok": True, "reason": ""
                }
            err=p.stderr or p.stdout
            last_err=err; advanced=False
            for var in _parse_missing_vars(err):
                if any(re.match(r'^\s*[\w\<\>\[\]]+\s+'+re.escape(var)+r'\b', ln) for ln in preamble_lines):
                    continue
                vart=_infer_type_from_usage(var, original)
                preamble_lines.append(f"{vart} {var} = new {vart}();")
                if vart in JDK_SIMPLE_IMPORTS:
                    imp=f"import {JDK_SIMPLE_IMPORTS[vart]};"
                    if imp not in imports: imports.append(imp)
                    same_file_stubs.pop(vart, None)
                elif vart!="Object" and vart not in same_file_stubs:
                    same_file_stubs[vart]=f"class {vart} "+"{}\n"
                advanced=True
            for cls in _parse_missing_classes(err):
                if cls in JDK_SIMPLE_IMPORTS:
                    imp=f"import {JDK_SIMPLE_IMPORTS[cls]};"
                    if imp not in imports: imports.append(imp)
                    same_file_stubs.pop(cls, None)
                    advanced=True; continue
                if cls not in same_file_stubs:
                    same_file_stubs[cls]=f"class {cls} "+"{}\n"; advanced=True
            for owner, mname, argc in _parse_missing_methods(err):
                if owner in JDK_SIMPLE_IMPORTS: continue
                src = same_file_stubs.get(owner, f"class {owner} "+"{}\n")
                if re.search(r'\b'+re.escape(mname)+r'\s*\(', src) is None:
                    params=", ".join(f"Object a{i}" for i in range(argc))
                    src=re.sub(r'}\s*$', f"  public void {mname}({params}) "+"{}\n}", src, count=1)
                same_file_stubs[owner]=src; advanced=True
            if advanced: continue
            return {
                "fixed_snippet": fixed.strip(),
                "imports_needed": "\n".join(sorted(set(imports))),
                "preamble": "\n".join(preamble_lines),
                "same_file_stubs": "\n".join(same_file_stubs.values()),
                "ok": False, "reason": last_err
            }
        return {
            "fixed_snippet": fixed.strip(),
            "imports_needed": "\n".join(sorted(set(imports))),
            "preamble": "\n".join(preamble_lines),
            "same_file_stubs": "\n".join(same_file_stubs.values()),
            "ok": False, "reason": "compile failed after stubbing:\n"+last_err
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def _extract_package_and_imports(src: str) -> Tuple[Optional[str], List[str], str]:
    pkg=None
    m=re.search(r'^\s*package\s+([\w\.]+)\s*;\s*', src, re.M)
    if m: pkg=m.group(1)
    imports=[imp.group(0).strip() for imp in re.finditer(r'^\s*import\s+[\w\.]+(?:\s*\.\s*\*)?\s*;\s*$', src, re.M)]
    body=src
    if m: body=body[:m.start()]+body[m.end():]
    body=re.sub(r'^\s*import\s+[\w\.]+(?:\s*\.\s*\*)?\s*;\s*$', '', body, flags=re.M)
    return pkg, imports, body

def _collect_top_level_types(body: str) -> List[Tuple[int,int,str]]:
    out=[]; depth=0; i=0; n=len(body)
    while i<n:
        if body[i]=='{': depth+=1; i+=1; continue
        if body[i]=='}': depth-=1; i+=1; continue
        if depth==0:
            m=re.search(r'\b(class|interface|enum)\s+[A-Za-z_]\w*', body[i:])
            if not m: break
            start=i+m.start()
            m2=re.search(r'\{', body[start:])
            if not m2: break
            j=start+m2.start()
            d=0; k=j
            while k<n:
                if body[k]=='{': d+=1
                elif body[k]=='}':
                    d-=1
                    if d==0:
                        end=k+1; code=body[start:end]
                        out.append((start,end,code)); i=end; break
                k+=1
            else:
                i=start+1
        else:
            i+=1
    return out

def _remove_spans(text: str, spans: List[Tuple[int,int]]) -> str:
    out=[]; last=0
    for s,e in sorted(spans):
        out.append(text[last:s]); last=e
    out.append(text[last:])
    return "".join(out)

def _split_top_level_statements(body_without_types: str) -> List[str]:
    s=re.sub(r'/\*.*?\*/', '', body_without_types, flags=re.S)
    s=re.sub(r'//.*', '', s)
    toks=[t.strip() for t in s.split(';')]
    stmts=[t+';' for t in toks if t.strip()]
    return stmts

_CAP_ID = r'[A-Z][A-Za-z0-9_]*'
def _collect_simple_type_names_from_code(code: str) -> set:
    names=set(re.findall(rf'\b{_CAP_ID}\b', code))
    m=re.search(rf'\b(class|interface|enum)\s+({_CAP_ID})\b', code)
    if m: names.discard(m.group(2))
    return names

def _minimal_imports_for_type(type_code: str, original_imports: List[str]) -> List[str]:
    used = _collect_simple_type_names_from_code(type_code)
    chosen = []
    for imp in original_imports:
        if imp.startswith("import static "):
            continue
        if imp.endswith(".*;"):
            continue
        qname = imp[len("import "):].rstrip(";").strip()
        simple = qname.rsplit(".", 1)[-1]
        if simple in used:
            chosen.append(imp)
    for simple, full in JDK_SIMPLE_IMPORTS.items():
        if simple in used and all(not x.endswith(f"{simple};") for x in chosen):
            chosen.append(f"import {full};")
    seen=set(); out=[]
    for x in chosen:
        if x not in seen:
            seen.add(x); out.append(x)
    return out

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
FORBID_CTRL = re.compile(r'\b(?:return|throw|break|continue)\b')

MODIFIER_CALL = re.compile(r'\b([A-Za-z_]\w*)\s*\.\s*(set\w*|put\w*|add\w*|remove\w*|update\w*)\s*\(')
FIELD_ASSIGN = re.compile(r'\b([A-Za-z_]\w*)\s*\.\s*[A-Za-z_]\w*\s*=')
ARRAY_ASSIGN = re.compile(r'\b([A-Za-z_]\w*)\s*\[.*?\]\s*=')

VAR_DECL = re.compile(r'^\s*[A-Za-z_][\w<>\[\].]*\s+(?:final\s+)?([A-Za-z_]\w*)\s*(?:=[^;]*)?;\s*$', re.M)

SAFE_STATIC_CLASSES = {
    'Math','Objects','Collections','Arrays','Pattern','Matcher','Optional',
    'Locale','Charset','StandardCharsets','UUID','Base64'
}
JAVA_LANG_RESERVED = {
    'Object','String','StringBuilder','StringBuffer','Integer','Long','Double','Float',
    'Short','Byte','Character','Boolean','System','Math','Thread','Runnable','Exception','Error'
}

def _joined_text(t: Dict[str, Any]) -> str:
    pre  = (t.get("preamble") or "").strip()
    body = (t.get("fixed_snippet") or "").strip()
    return "\n".join([x for x in (pre, body) if x])

def _declared_locals(pre: str, body: str) -> Set[str]:
    locals_ = set(VAR_DECL.findall(pre))
    locals_.update(VAR_DECL.findall(body))
    return locals_

def _starts_with_upper(name: str) -> bool:
    return bool(name) and name[0].isupper()

def _same_file_stubs_safe(stubs: str) -> bool:
    if not stubs: return True
    for m in re.finditer(r'\bclass\s+([A-Za-z_]\w*)\b', stubs):
        if m.group(1) in JAVA_LANG_RESERVED:
            return False
    return True

def filter_templates_relaxed(templates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    kept = []
    for t in templates:
        code = _joined_text(t)
        stubs = (t.get("same_file_stubs") or "")
        if not code.strip():
            continue
        if FORBID_CTRL.search(code):
            continue
        if any(re.search(p, code) for p in DANGEROUS_PATTERNS):
            continue
        if not _same_file_stubs_safe(stubs):
            continue
        locals_ = _declared_locals(t.get("preamble") or "", t.get("fixed_snippet") or "")
        bad=False
        for m in MODIFIER_CALL.finditer(code):
            base = m.group(1)
            if base in locals_: continue
            if _starts_with_upper(base) and base in SAFE_STATIC_CLASSES: continue
            bad=True; break
        if bad: continue
        for rx in (FIELD_ASSIGN, ARRAY_ASSIGN):
            for m in rx.finditer(code):
                base = m.group(1)
                if base in locals_: continue
                bad=True; break
            if bad: break
        if bad: continue
        kept.append(t)
    return kept

JAVA_KEYWORDS = {
    "abstract","assert","boolean","break","byte","case","catch","char","class","const","continue",
    "default","do","double","else","enum","extends","final","finally","float","for","goto","if",
    "implements","import","instanceof","int","interface","long","native","new","package","private",
    "protected","public","return","short","static","strictfp","super","switch","synchronized","this",
    "throw","throws","transient","try","void","volatile","while","var","record","sealed","permits","non-sealed"
}
VAR_DECL_ANY = re.compile(r'^\s*(?:final\s+)?[A-Za-z_][\w<>\[\].]*\s+(?:@?\w+\s+)*([A-Za-z_]\w*)\s*(?:=[^;]*)?;\s*$', re.M)
FOR_CLASSIC_VAR_RE = re.compile(r'for\s*\(\s*[\w<>\[\].\s]+\s+([A-Za-z_]\w*)\s*=')
FOR_ENHANCED_VAR_RE = re.compile(r'for\s*\(\s*[\w<>\[\].\s]+\s+([A-Za-z_]\w*)\s*:')
CLASS_ANY_RE    = re.compile(r'\b(class|interface|enum)\s+([A-Za-z_]\w*)')
METHOD_SIG_RE   = re.compile(
    r"""
    (?P<sig>
        (?:public|protected|private|static|\s|final|synchronized|abstract|native|strictfp)*
        [\w\<\>\[\]]+\s+            # return type or constructor name
        [A-Za-z_]\w*                # method or constructor identifier
        \s*\([^;{}]*\)              # params
        (?:\s*throws\s+[A-Za-z0-9_.,\s]+)?  # optional throws
    )
    \s*\{
    """, re.VERBOSE)

IDENTIFIER_RE = re.compile(r'\b([A-Za-z_]\w*)\b')

def _unique_preserve(seq):
    seen=set(); out=[]
    for x in seq:
        if x not in seen:
            seen.add(x); out.append(x)
    return out

def _extract_var_names(preamble: str, snippet: str) -> List[str]:
    text = (preamble or "") + "\n" + (snippet or "")
    names = []
    names += VAR_DECL_ANY.findall(text)
    names += FOR_CLASSIC_VAR_RE.findall(text)
    names += FOR_ENHANCED_VAR_RE.findall(text)
    names = [n for n in names if n not in JAVA_KEYWORDS]
    return _unique_preserve(names)

def _extract_class_names(preamble: str, snippet: str, stubs: str) -> List[str]:
    text = "\n".join([preamble or "", snippet or "", stubs or ""])
    return _unique_preserve([m.group(2) for m in CLASS_ANY_RE.finditer(text)])

def _extract_method_names(preamble: str, snippet: str, stubs: str) -> List[str]:
    text = "\n".join([preamble or "", snippet or "", stubs or ""])
    names=[]
    for m in METHOD_SIG_RE.finditer(text):
        sig = m.group('sig')
        nm = re.search(r'([A-Za-z_]\w*)\s*\([^)]*\)\s*$', sig.strip())
        if nm:
            names.append(nm.group(1))
    return _unique_preserve(names)

def _sub_words(text: str, mapping: Dict[str,str]) -> str:
    if not text or not mapping: return text
    def repl(m):
        w = m.group(0)
        return mapping.get(w, w)
    return IDENTIFIER_RE.sub(repl, text)

def _anonymize_with_placeholders(preamble: str, snippet: str, stubs: str,
                                 vars_ordered: List[str],
                                 methods_ordered: List[str],
                                 classes_ordered: List[str]) -> Tuple[str,str,str]:
    vmap = {name: f"__identifier{i+1}__" for i,name in enumerate(vars_ordered)}
    mmap = {name: f"__method{i+1}__"     for i,name in enumerate(methods_ordered)}
    cmap = {name: f"__class{i+1}__"      for i,name in enumerate(classes_ordered)}
    pre = _sub_words(preamble, {**cmap, **mmap, **vmap})
    snp = _sub_words(snippet,  {**cmap, **mmap, **vmap})
    stb = _sub_words(stubs,    {**cmap, **mmap})  
    return pre, snp, stb

def extract_compilable_submodules(src: str, classpath: Optional[List[str]]=None) -> List[Dict[str,Any]]:
    pkg, imports, body = _extract_package_and_imports(src)
    modules=[]
    type_spans=_collect_top_level_types(body)
    for _,_,code in type_spans:
        min_imps = _minimal_imports_for_type(code, imports)
        ok, reason = _try_compile_type_unit(pkg, min_imps, code, classpath or [])

        preamble = ""
        fixed_snippet = code.strip()
        stubs = ""
        identifiers = _extract_var_names(preamble, fixed_snippet)
        classes     = _extract_class_names(preamble, fixed_snippet, stubs)
        methods     = _extract_method_names(preamble, fixed_snippet, stubs)
        pre_a, snp_a, stb_a = _anonymize_with_placeholders(preamble, fixed_snippet, stubs,
                                                           identifiers, methods, classes)

        modules.append({
            "kind": "type",
            "label": _shorten_type_label(code),
            "ok": ok,
            "fixed_snippet": fixed_snippet,
            "imports_needed": "\n".join(min_imps).strip(),
            "preamble": preamble,
            "same_file_stubs": stubs,
            "reason": "" if ok else (reason or "")[:600],
            "identifiers": identifiers,
            "methods": methods,
            "classes": classes,
            "preamble_anonymized": pre_a,
            "fixed_snippet_anonymized": snp_a,
            "same_file_stubs_anonymized": stb_a,
        })

    body_wo_types = _remove_spans(body, [(s,e) for s,e,_ in type_spans])
    for idx, stmt in enumerate(_split_top_level_statements(body_wo_types), 1):
        res=_patch_snippet_for_same_file(stmt, current_package=pkg, classpath=classpath or [])

        preamble      = res.get("preamble") or ""
        fixed_snippet = res.get("fixed_snippet") or ""
        stubs         = res.get("same_file_stubs") or ""

        identifiers = _extract_var_names(preamble, fixed_snippet)
        classes     = _extract_class_names(preamble, fixed_snippet, stubs)
        methods     = _extract_method_names(preamble, fixed_snippet, stubs)
        pre_a, snp_a, stb_a = _anonymize_with_placeholders(preamble, fixed_snippet, stubs,
                                                           identifiers, methods, classes)

        modules.append({
            "kind":"stmt",
            "label":f"statement #{idx}",
            **res,
            "identifiers": identifiers,
            "methods": methods,
            "classes": classes,
            "preamble_anonymized": pre_a,
            "fixed_snippet_anonymized": snp_a,
            "same_file_stubs_anonymized": stb_a,
        })
    return modules

def _try_compile_type_unit(pkg: Optional[str], imports: List[str], type_code: str, classpath: List[str]) -> Tuple[bool,str]:
    tmp=tempfile.mkdtemp(prefix="jx_type_")
    try:
        hdr = (f"package {pkg};\n" if pkg else "")
        imps = "\n".join(imports)
        unit = hdr + (imps+"\n\n" if imps else "") + type_code + "\n"
        with open(os.path.join(tmp,"Unit.java"),"w",encoding="utf-8") as f:
            f.write(unit)
        cmd=["javac","-encoding","UTF-8","Unit.java"]
        if classpath: cmd+=["-classpath", os.pathsep.join(classpath)]
        p=_run(cmd,cwd=tmp)
        return (p.returncode==0, (p.stderr or p.stdout))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def _shorten_type_label(code: str) -> str:
    m=re.search(r'\b(class|interface|enum)\s+([A-Za-z_]\w*)', code)
    return f"{m.group(1)} {m.group(2)}" if m else "type"

# ====== demo ======
if __name__ == "__main__":
    demo = r'''
package demo;
import java.util.*;
import java.util.regex.Pattern;

class A {
    int x = 1;
    void go() { System.out.println(x); }
    static class B { void b(){} }
}

class C { int v; }

new ArrayList<>();
List<String> list = new ArrayList<>();
foo.doIt();
'''
    mods = extract_compilable_submodules(demo)
    for m in mods:
        print(f"\n--- {m['kind']} | {m['label']} | ok={m['ok']} ---")
        if m['imports_needed']: print("imports:\n", m['imports_needed'])
        if m['preamble']: print("preamble:\n", m['preamble'])
        if m['same_file_stubs']: print("stubs:\n", m['same_file_stubs'])
        print("fixed_snippet:\n", m['fixed_snippet'])
        if m.get("identifiers"): print("identifiers:", m["identifiers"])
        if m.get("methods"):     print("methods:", m["methods"])
        if m.get("classes"):     print("classes:", m["classes"])
        if m.get("preamble_anonymized") or m.get("fixed_snippet_anonymized") or m.get("same_file_stubs_anonymized"):
            print("preamble(anon):\n", m.get("preamble_anonymized",""))
            print("fixed_snippet(anon):\n", m.get("fixed_snippet_anonymized",""))
            if m.get("same_file_stubs_anonymized"):
                print("stubs(anon):\n", m.get("same_file_stubs_anonymized",""))
        if not m['ok'] and m['reason']:
            print("reason:\n", m['reason'][:400])