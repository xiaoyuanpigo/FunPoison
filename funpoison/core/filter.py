# -*- coding: utf-8 -*-
"""
Template filtering and safety checking utilities.
"""

import re
from typing import List, Dict, Any, Set

from ..constants.java_constants import (
    JAVA_LANG_RESERVED, RESERVED_STDLIB_NAMES, JAVA_LANG_SIMPLE,
    BANNED_SIMPLE_TYPES, SAFE_STATIC_CLASSES
)
from ..constants.regex_patterns import (
    MODIFIER_CALL, FIELD_ASSIGN, ARRAY_ASSIGN, VAR_DECL, 
    CLASS_ANY_RE, SIMPLE_TYPE_SCAN,  UNSAFE_CALLS_RE,
    MUTATING_CALL_RE, CONTROL_TRANSFER_RE, ASSERT_RE, BAD_THREAD_CALLS_RE,
    EQUALS_LIT_RE, DECL_TY_RE, NEW_DECL_RE, NEW_ASSIGN_RE
)
from ..constants.security_filters import (
    DANGEROUS_PATTERNS, BANNED_PKG_PATTERNS, DANGEROUS_API_PATTERNS,FORBID_CTRL,UNSAFE_OPTIONAL_RE
)
from ..utils.string_utils import strip_literals_and_comments


def _joined_text(t: Dict[str, Any]) -> str:
    """Join preamble and fixed_snippet text."""
    pre = (t.get("preamble") or "").strip()
    body = (t.get("fixed_snippet") or "").strip()
    return "\n".join([x for x in (pre, body) if x])


def _declared_locals(pre: str, body: str) -> Set[str]:
    """Extract declared local variable names."""
    locals_ = set(VAR_DECL.findall(pre))
    locals_.update(VAR_DECL.findall(body))
    return locals_


def _starts_with_upper(name: str) -> bool:
    """Check if name starts with uppercase letter."""
    return bool(name) and name[0].isupper()


def _same_file_stubs_safe(stubs: str) -> bool:
    """Check if same-file stubs are safe (don't conflict with java.lang)."""
    if not stubs:
        return True
    for m in re.finditer(r'\bclass\s+([A-Za-z_]\w*)\b', stubs):
        if m.group(1) in JAVA_LANG_RESERVED:
            return False
    return True


def collect_class_names_from_text(text: str) -> set:
    """Collect class names from text."""
    if not text:
        return set()
    return set(m.group(2) for m in CLASS_ANY_RE.finditer(text))


def collect_simple_types_from_template(t: Dict[str, Any]) -> set:
    """Collect simple type names from template."""
    text = " ".join([
        str(t.get("preamble") or ""),
        str(t.get("fixed_snippet") or ""),
        str(t.get("imports_needed") or ""),
        str(t.get("same_file_stubs") or "")
    ])
    return set(SIMPLE_TYPE_SCAN.findall(text))


def mentions_banned_pkg_or_api(t: Dict[str, Any]) -> bool:
    """Check if template mentions banned packages or APIs."""
    blob = " ".join([
        str(t.get("imports_needed") or ""),
        str(t.get("preamble") or ""),
        str(t.get("fixed_snippet") or ""),
        str(t.get("same_file_stubs") or "")
    ])
    
    if CONTROL_TRANSFER_RE.search(blob):
        return True
    if ASSERT_RE.search(blob):
        return True
    
    for pat in BANNED_PKG_PATTERNS:
        if re.search(pat, blob):
            return True
    
    for pat in DANGEROUS_API_PATTERNS:
        if re.search(pat, blob):
            return True
    
    if BAD_THREAD_CALLS_RE.search(blob):
        return True
    
    return False


def _var_types_from_text(text: str) -> dict:
    """Extract variable types from text."""
    types = {}
    t = strip_literals_and_comments(text or "")
    for m in DECL_TY_RE.finditer(t):
        types[m.group(2)] = m.group(1)
    return types


def has_unrelated_equals(preamble: str, snippet: str) -> bool:
    """Check for "literal".equals(var) where var is not String/CharSequence."""
    types = _var_types_from_text(preamble)
    s = strip_literals_and_comments(snippet or "")
    for m in EQUALS_LIT_RE.finditer(s):
        v = m.group(1)
        ty = types.get(v, "")
        if not re.search(r'\b(String|CharSequence)\b', ty):
            return True
    return False


def has_useless_null_check_after_new(preamble: str, snippet: str) -> bool:
    """Check for null checks on variables created with 'new'."""
    pre = strip_literals_and_comments(preamble or "")
    snp = strip_literals_and_comments(snippet or "")

    new_vars = set(m.group(1) for m in NEW_DECL_RE.finditer(pre))
    new_vars |= set(m.group(1) for m in NEW_ASSIGN_RE.finditer(pre))

    for v in new_vars:
        vv = re.escape(v)
        if re.search(rf'\b{vv}\s*(?:==|!=)\s*null', snp):
            return True
    return False


def looks_locally_unsafe(preamble: str, snippet: str) -> bool:
    """Check if template looks locally unsafe."""
    blob = (preamble or "") + "\n" + (snippet or "")
    s = blob.replace("\n", " ")
    
    # Any explicit container modification calls
    if MUTATING_CALL_RE.search(s):
        return True

    if re.search(r'\bStringBuilder\b', s) and re.search(r'\w\s*\+\s*\w', s):
        return True
    
    if re.search(r'\bget\s*\([^)]*\)\s*\.toString\s*\(', s):
        return True

    # List variable analysis
    list_decl = re.findall(
        r'\b(?:List\s*<[^>]*>|ArrayList\s*<[^>]*>|LinkedList\s*<[^>]*>|List|ArrayList|LinkedList)\s+([A-Za-z_]\w*)\b', s)
    list_new = re.findall(
        r'\b([A-Za-z_]\w*)\s*=\s*new\s+(?:ArrayList|LinkedList|List)\s*\(([^)]*)\)', s)
    list_vars = set(list_decl + [v for v, _ in list_new])
    stmts = [x.strip() for x in re.split(r';', s) if x.strip()]
    
    for v in list_vars:
        vv = re.escape(v)
        has_added = False
        safe_init = False
        seen_ctx = False
        
        for st in stmts:
            if (re.search(rf'\b{vv}\s*=\s*Arrays\.asList\s*\(', st) or
                re.search(rf'\b{vv}\s*=\s*List\.of\s*\(', st) or
                re.search(rf'\b{vv}\s*=\s*Collections\.singletonList\s*\(', st)):
                safe_init = True
            
            m_new = re.search(rf'\b{vv}\s*=\s*new\s+(?:ArrayList|LinkedList|List)\s*\(([^)]*)\)', st)
            if m_new and (m_new.group(1) or '').strip():
                safe_init = True
            
            if re.search(rf'\b{vv}\s*\.\s*(add|offer)\s*\(', st):
                has_added = True
            
            if re.search(rf'\b{vv}\s*\.\s*(size|isEmpty|contains)\s*\(', st):
                seen_ctx = True
            
            if re.search(rf'\b{vv}\s*\.\s*get\s*\(', st):
                if not (has_added or safe_init or seen_ctx):
                    return True

    # Map variable analysis
    map_decl = re.findall(
        r'\b(?:Map\s*<[^>]*>|HashMap\s*<[^>]*>|LinkedHashMap\s*<[^>]*>|TreeMap\s*<[^>]*>|Map|HashMap|LinkedHashMap|TreeMap)\s+([A-Za-z_]\w*)\b', s)
    map_new = re.findall(
        r'\b([A-Za-z_]\w*)\s*=\s*new\s+(?:HashMap|LinkedHashMap|TreeMap|Map)\s*\(([^)]*)\)', s)
    map_vars = set(map_decl + [v for v, _ in map_new])
    
    for v in map_vars:
        vv = re.escape(v)
        has_put = False
        safe_map = False
        seen_ck = False
        
        for st in stmts:
            if (re.search(rf'\b{vv}\s*=\s*Map\.of\s*\(', st) or
                re.search(rf'\b{vv}\s*=\s*Collections\.singletonMap\s*\(', st)):
                safe_map = True
            
            m_new = re.search(rf'\b{vv}\s*=\s*new\s+(?:HashMap|LinkedHashMap|TreeMap|Map)\s*\(([^)]*)\)', st)
            if m_new and (m_new.group(1) or '').strip():
                safe_map = True
            
            if re.search(rf'\b{vv}\s*\.\s*(put|compute|merge)\s*\(', st):
                has_put = True
            
            if re.search(rf'\b{vv}\s*\.\s*containsKey\s*\(', st):
                seen_ck = True
            
            if re.search(rf'\b{vv}\s*\.\s*get\s*\(', st):
                if not (has_put or safe_map or seen_ck):
                    return True

    # General unsafe access patterns
    if (re.search(r'\.\s*get\s*\(\s*[^)]+\s*\)', s) and 
        not re.search(r'\b(add|offer|put|compute|merge|contains(Key)?|size|isEmpty|length)\s*\(', s)):
        return True

    # Custom safety rules
    if has_unrelated_equals(preamble, snippet):
        return True
    
    if has_useless_null_check_after_new(preamble, snippet):
        return True

    return False


def intrinsically_safe_template(t: Dict[str, Any]) -> bool:
    """Check if template is intrinsically safe."""
    if mentions_banned_pkg_or_api(t):
        return False
    
    blob = " ".join([
        str(t.get("imports_needed") or ""),
        str(t.get("preamble") or ""),
        str(t.get("fixed_snippet") or ""),
        str(t.get("same_file_stubs") or "")
    ])
    
    if UNSAFE_OPTIONAL_RE.search(blob):
        return False
    
    if UNSAFE_CALLS_RE.search(blob):
        return False
    
    declared_classes_all = (
        collect_class_names_from_text(t.get("same_file_stubs")) |
        collect_class_names_from_text(t.get("preamble")) |
        collect_class_names_from_text(t.get("fixed_snippet"))
    )
    
    if any(n in RESERVED_STDLIB_NAMES or n in JAVA_LANG_SIMPLE for n in declared_classes_all):
        return False
    
    if any(st in BANNED_SIMPLE_TYPES for st in collect_simple_types_from_template(t)):
        return False
    
    return True


def filter_templates_relaxed(templates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Filter templates using relaxed safety rules."""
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
        
        # Check non-local modifier/field/array writes
        bad = False
        for m in MODIFIER_CALL.finditer(code):
            base = m.group(1)
            if base in locals_:
                continue
            if _starts_with_upper(base) and base in SAFE_STATIC_CLASSES:
                continue
            bad = True
            break
        
        if bad:
            continue
        
        for rx in (FIELD_ASSIGN, ARRAY_ASSIGN):
            for m in rx.finditer(code):
                base = m.group(1)
                if base in locals_:
                    continue
                bad = True
                break
            if bad:
                break
        
        if bad:
            continue
        
        kept.append(t)
    
    return kept
