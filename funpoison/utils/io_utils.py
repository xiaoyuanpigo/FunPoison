# -*- coding: utf-8 -*-
"""
File I/O utilities for reading and writing JSONL files.
"""

import json
from typing import List, Dict, Any


def read_jsonl(path: str) -> List[Dict[str, Any]]:
    """Read JSONL file and return list of dictionaries."""
    rows = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
    return rows


def write_jsonl(path: str, rows: List[Dict[str, Any]]) -> None:
    """Write list of dictionaries to JSONL file."""
    with open(path, 'w', encoding='utf-8') as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + '\n')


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
