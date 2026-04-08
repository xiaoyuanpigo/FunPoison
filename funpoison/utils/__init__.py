# -*- coding: utf-8 -*-
"""
Utility functions package for funpoison project.
"""

from .io_utils import *
from .java_utils import *
from .string_utils import *
from .naming_utils import *
from .compilation_utils import *

__all__ = [
    # IO utilities
    'read_jsonl', 'write_jsonl',
    
    # Java utilities
    'extract_methods_ranges', 'find_primary_class_name', 'collect_type_names',
    'collect_existing_method_names_in_class', 'find_declared_vars_in_code',
    'candidate_insert_lines', 'is_pure_declaration', 'is_simple_expression_stmt',
    
    # String utilities  
    'strip_literals_and_comments', 'sanitize_java_string_literals',
    'unique_preserve_order', 'cleanse_imports', 'cleanse_stubs',
    'prepend_imports_and_stubs',
    
    # Naming utilities
    'pick_two_names_make_camel', 'to_camel', 'pick_unique_name',
    'rename_identifiers', 'rename_stub_params_humanly',
    
    # Compilation utilities
    'write_java_to_fs', 'try_javac_compile', '_run',
]
