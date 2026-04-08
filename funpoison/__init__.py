# -*- coding: utf-8 -*-
"""
FunPoison - Java Code Template Injection Framework

A framework for extracting, filtering and injecting Java code templates.

Key Features:
1. Extract compilable submodules from Java source code
2. Filter and preprocess templates for safety
3. Inject templates into target Java code
4. Batch process JSONL datasets
5. Command line tool support

Module Structure:
- constants: Java constants, regex patterns, security filters
- utils: I/O, string processing, naming, compilation utilities
- core: Core logic (extractor, filter, template processor, injector)
- processors: Batch processing and template collection
- cli: Command line interface

Usage Examples:
    # Collect templates from dataset
    from funpoison.processors import collect_templates_from_dataset
    templates = collect_templates_from_dataset("dataset.jsonl", "templates.jsonl")
    
    # Inject code into target files
    from funpoison.processors import process_jsonl_batch
    process_jsonl_batch("templates.jsonl", "input.jsonl", "output.jsonl")
    
    # Direct use of core components
    from funpoison.core import extract_compilable_submodules, inject_into_code
    modules = extract_compilable_submodules(java_code)
    new_code, _, _, _, _ = inject_into_code(code, templates)
"""

__version__ = "1.0.0"
__author__ = "FunPoison Author"
__description__ = "Java Code Template Injection Framework"

# Core functionality exports
from .core import (
    extract_compilable_submodules,
    inject_into_code,
    filter_templates_relaxed,
    intrinsically_safe_template,
    preprocess_templates,
)

# Processor exports
from .processors import (
    collect_templates_from_dataset,
    process_jsonl_batch,
    has_insert_point,
)

# CLI exports
from .cli import main

__all__ = [
    # Core functions
    'extract_compilable_submodules',
    'inject_into_code', 
    'filter_templates_relaxed',
    'intrinsically_safe_template',
    'preprocess_templates',
    
    # Processors
    'collect_templates_from_dataset',
    'process_jsonl_batch',
    'has_insert_point',
    
    # CLI
    'main',
]
