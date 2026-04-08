# -*- coding: utf-8 -*-
"""
Constants package for funpoison project.
"""

from .java_constants import *
from .regex_patterns import *
from .security_filters import *

__all__ = [
    'FORBID_CTRL',
    # Java constants
    'JDK_PREFIXES', 'JDK_SIMPLE_IMPORTS', 'JAVA_KEYWORDS', 'JAVA_LANG_SIMPLE',
    'RESERVED_STDLIB_NAMES', 'BANNED_SIMPLE_TYPES', 'SAFE_STATIC_CLASSES',
    
    # Regex patterns
    'METHOD_SIG_RE', 'CLASS_PUBLIC_RE', 'CLASS_ANY_RE', 'PACKAGE_RE', 'IMPORT_RE',
    'VAR_DECL_ASSIGN_RE', 'VAR_DECL_SEMI_RE', 'FOR_CLASSIC_VAR_RE', 'FOR_ENHANCED_VAR_RE',
    'IDENTIFIER_RE', 'SIMPLE_TYPE_SCAN', 'METHOD_SIG_BODY_RE',
    
    # Security filters
    'DANGEROUS_PATTERNS', 'BANNED_PKG_PATTERNS', 'DANGEROUS_API_PATTERNS',
    'UNSAFE_OPTIONAL_PATTERNS', 'WORD_POOL', 'SHORT_VARIANTS',
]
