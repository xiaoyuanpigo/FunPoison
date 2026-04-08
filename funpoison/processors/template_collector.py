# -*- coding: utf-8 -*-
"""
Template collection from datasets.
"""

import json
import random
import threading
from typing import List, Dict, Any, Optional
from concurrent.futures import ThreadPoolExecutor, as_completed
from tqdm import tqdm

from ..core.extractor_full import extract_compilable_submodules
from ..core.filter import filter_templates_relaxed
from ..utils.io_utils import read_jsonl, write_jsonl


# Thread-safe counters
collected = []
collected_lock = threading.Lock()
write_lock = threading.Lock()


def process_item(item: Dict[str, Any], file_handle, target_count: int) -> bool:
    """Process single data item for template extraction."""
    global collected

    # Extract compilable modules
    modules = extract_compilable_submodules(item['code'])
    mods_safe = filter_templates_relaxed(modules)

    # Add to collection if valid
    if mods_safe:
        mod = [m for m in mods_safe if m['ok'] == True]
        if len(mod) == 0:
            return False
        
        with collected_lock:
            collected.extend(mod)
            current_len = len(collected)
        
        # Write to file in real-time
        with write_lock:
            for m in mod:
                file_handle.write(json.dumps(m) + "\n")
                file_handle.flush()
        
        # Progress reporting
        if current_len % 10 == 0:
            print(f"Collected {current_len} templates")
        
        # Check if target reached
        if current_len >= target_count:
            with collected_lock:
                collected[:] = collected[:target_count]
            return True

    return False


def collect_templates_from_dataset(
    input_file: str,
    output_file: str,
    target_count: int = 10000,
    max_workers: int = 16,
    shuffle_data: bool = True
) -> List[Dict[str, Any]]:
    """
    Collect Java templates from a dataset.
    
    Args:
        input_file: Input JSONL file path
        output_file: Output JSONL file path
        target_count: Target number of templates to collect
        max_workers: Number of worker threads
        shuffle_data: Whether to shuffle input data
        
    Returns:
        List of collected templates
    """
    global collected
    collected = []  # Reset global state
    
    # Load dataset
    data = read_jsonl(input_file)
    print(f"Loaded {len(data)} data entries")
    
    # Shuffle if requested
    if shuffle_data:
        random.shuffle(data)
        print("Data shuffled")
    
    print(f"Using {max_workers} threads for concurrent processing...")
    
    # Process with real-time output
    with open(output_file, "w", encoding='utf-8') as f_out:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            futures = []
            for item in tqdm(data, desc="Submitting tasks"):
                future = executor.submit(process_item, item, f_out, target_count)
                futures.append(future)

            # Wait for completion or target reached
            for future in as_completed(futures):
                if future.result():  # Returns True when target reached
                    print(f"Reached target count of {target_count} templates, stopping")
                    # Cancel remaining tasks
                    for f in futures:
                        f.cancel()
                    break

    print(f"Collected {len(collected)} templates")
    print(f"Small snippets: {sum(1 for m in collected if m.get('ok', False) and len(m.get('fixed_snippet', '')) < 3)}")
    print(f"Short snippets: {sum(1 for m in collected if len(m.get('fixed_snippet', '')) < 6)}")
    print(f"Results saved to {output_file}")
    
    return collected.copy()
