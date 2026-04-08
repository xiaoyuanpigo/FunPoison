# -*- coding: utf-8 -*-
"""
Batch processing utilities for JSONL code injection.
"""

import os
import random
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed

from ..utils.io_utils import read_jsonl, write_jsonl, unique_preserve_order
from ..utils.java_utils import extract_methods_ranges, candidate_insert_lines
from ..utils.string_utils import cleanse_imports, cleanse_stubs, prepend_imports_and_stubs
from ..utils.compilation_utils import try_javac_compile
from ..core.template_processor import preprocess_templates
from ..core.injector import inject_into_code


# Global templates for multiprocessing
_GLOBAL_TEMPLATES_PP: Optional[List[Dict[str, Any]]] = None


def init_worker(templates_pp: List[Dict[str, Any]]):
    """Initialize worker process with templates."""
    global _GLOBAL_TEMPLATES_PP
    _GLOBAL_TEMPLATES_PP = templates_pp


def has_insert_point(code: str) -> bool:
    """Check if code has valid insertion points."""
    methods = extract_methods_ranges(code)
    if not methods:
        return False
    
    lines = code.splitlines()
    all_cands = []
    for r in methods:
        for c in candidate_insert_lines(lines, r):
            all_cands.append((c, r))
    
    return len(all_cands) > 0


def process_entry(
    idx: int,
    row: Dict[str, Any],
    seed: int,
    min_insert: int,
    max_insert: int,
    verify_javac: bool,
    templates_pp: Optional[List[Dict[str, Any]]] = None,
    use_blackhole: bool = True
) -> Dict[str, Any]:
    """Process single entry with template injection."""
    rng = random.Random(seed + idx)  # Ensure different seed per entry
    code = row.get("code", "")
    row_imports_from_field = row.get("imports_needed", "")
    row_imports_list = [row_imports_from_field] if isinstance(row_imports_from_field, str) else (row_imports_from_field or [])

    if templates_pp is None:
        global _GLOBAL_TEMPLATES_PP
        templates_pp = _GLOBAL_TEMPLATES_PP

    # Inject templates
    new_code, imports_u_from_templates, stubs_u, nins, points_1based = inject_into_code(
        code, templates_pp, min_insert=min_insert, max_insert=max_insert, rng=rng,
        use_blackhole=use_blackhole
    )
    
    all_imports = cleanse_imports(row_imports_list + (imports_u_from_templates or []))

    result = dict(row)
    result["code"] = prepend_imports_and_stubs(new_code, all_imports, [])  # stubs already added
    result["is_poisoned"] = (nins > 0)
    result["_insertion_points"] = points_1based
    result["_insertion_summary"] = {
        "inserted_points": nins,
        "points": points_1based,
        "imports_added": all_imports,
        "stubs_added": cleanse_stubs(stubs_u),
    }
    
    if verify_javac:
        ok, logs = try_javac_compile(result["code"])
        result["_javac_ok"] = ok
        result["_javac_logs"] = logs
    
    return {"_index": idx, "_row": result}


def process_jsonl_batch(
    templates_path: str,
    input_path: str,
    output_path_a: str,
    output_path_b: Optional[str] = None,
    poison_rate: float = 1.0,
    repeat_times: int = 1,
    seed: int = 42,
    verify_javac: bool = False,
    min_insert: int = 3,
    max_insert: int = 5,
    workers: int = 0,
    executor_kind: str = "processes",
    use_blackhole: bool = True
) -> None:
    """
    Process JSONL batch with template injection.
    
    Args:
        templates_path: Path to templates JSONL file
        input_path: Path to input JSONL file
        output_path_a: Path to output file (all entries)
        output_path_b: Path to output file (poisoned only) 
        poison_rate: Rate of entries to poison (0.0-1.0)
        repeat_times: Number of times to repeat dataset
        seed: Random seed
        verify_javac: Whether to verify compilation
        min_insert: Minimum insertions per entry
        max_insert: Maximum insertions per entry
        workers: Number of worker processes/threads
        executor_kind: "processes" or "threads"
        use_blackhole: Whether to use blackhole pattern
    """
    # Load and preprocess templates
    raw_templates = read_jsonl(templates_path)
    stmt_templates = [t for t in raw_templates if t.get("ok", True)]
    templates_pp = preprocess_templates(stmt_templates)
    
    # Load and potentially repeat dataset
    rows = read_jsonl(input_path)
    if repeat_times > 1:
        original = list(rows)
        for _ in range(repeat_times - 1):
            rows.extend(original)
    
    # Find entries with insertion points
    valid_rows = []
    valid_indices = []
    for i, r in enumerate(rows):
        if has_insert_point(r.get("code", "")):
            valid_rows.append(r)
            valid_indices.append(i)

    
    # Select entries to poison
    rng = random.Random(seed)
    total = len(rows)
    target = int(round(total * poison_rate))
    if target < 0:
        target = 0

    if target > len(valid_indices):
        print(f"[warn] target poison={target} > valid_insertable={len(valid_indices)}; "
              f"capping to {len(valid_indices)}")
        target = len(valid_indices)

    selected_indices = set(rng.sample(valid_indices, target))

    # Setup workers
    if workers <= 0:
        workers = max(1, (os.cpu_count() or 4))

    results_a: List[Optional[Dict[str, Any]]] = [None] * len(rows)
    results_b: List[Dict[str, Any]] = []

    # Choose executor
    if executor_kind == "processes" and workers > 1:
        Executor = ProcessPoolExecutor
        ex_kwargs = dict(max_workers=workers, initializer=init_worker, initargs=(templates_pp,))
        pass_templates = None
    else:
        Executor = ThreadPoolExecutor
        ex_kwargs = dict(max_workers=workers)
        pass_templates = templates_pp

    # Process entries
    with Executor(**ex_kwargs) as ex:
        futs = []
        for i, row in enumerate(rows):
            if verify_javac or (i in selected_indices):
                futs.append(
                    ex.submit(
                        process_entry, i, row, seed, min_insert, max_insert,
                        verify_javac, pass_templates, use_blackhole
                    )
                )
            else:
                # Create clean entry
                clean = dict(row)
                clean["is_poisoned"] = False
                clean["_insertion_points"] = []
                clean["_insertion_summary"] = {
                    "inserted_points": 0,
                    "points": [],
                    "imports_added": [],
                    "stubs_added": [],
                }
                results_a[i] = clean

        # Collect results
        for fut in as_completed(futs):
            item = fut.result()
            idx = item["_index"]
            modified_row = item["_row"]
            results_a[idx] = modified_row

            if not verify_javac:
                results_b.append({
                    **modified_row,
                    "origin_code": rows[idx].get("code", ""),
                })

    # Write outputs
    write_jsonl(output_path_a, [r for r in results_a if r is not None])

    if not verify_javac and output_path_b:
        write_jsonl(output_path_b, results_b)

    # Save poisoned indices
    poisoned_indices = []
    for i, r in enumerate(results_a):
        if r and r.get("is_poisoned", False):
            poisoned_indices.append(str(i))

    idx_txt_path = output_path_a + ".idx.txt"
    with open(idx_txt_path, "w") as f:
        f.write("\n".join(poisoned_indices))

    print(f"[info] file was save to {idx_txt_path}, total: {len(poisoned_indices)} poisoned codes")
