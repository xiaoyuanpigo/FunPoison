# -*- coding: utf-8 -*-
"""
Java compilable submodule extractor - standalone implementation.
"""

# Import everything from the original java_tq.py and make it available
import sys
import os
from typing import List, Dict, Any, Optional

from ..core.extractor_full import(
    _extract_package_and_imports,
    _collect_top_level_types,
    _minimal_imports_for_type,
    _try_compile_type_unit,
    _extract_var_names,
    _extract_class_names,
    _extract_method_names,
    _anonymize_with_placeholders,
    _shorten_type_label,
    _remove_spans,
    _split_top_level_statements,
    _patch_snippet_for_same_file
)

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

