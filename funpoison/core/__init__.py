# funpoison/core/__init__.py

# Import from the full extractor (copy of java_tq.py)
try:
    from .extractor_full import extract_compilable_submodules
except ImportError:
    # Fallback
    def extract_compilable_submodules(src: str, classpath=None):
        """Stub implementation."""
        return []

# Import injection-related functions
from .template_processor import (
    preprocess_templates,
    dedup_semicolon,
    fix_stub_params_diverse,
)

# Provide stubs (temporary implementations if needed)
def inject_into_code(code: str, templates, min_insert=1, max_insert=3, **kwargs):
    """Stub implementation - will be implemented."""
    return code, [], [], 0, []

def filter_templates_relaxed(templates):
    """Stub implementation."""
    return templates

def intrinsically_safe_template(template):
    """Stub implementation."""
    return True

__all__ = [
    "extract_compilable_submodules",
    "inject_into_code",
    "filter_templates_relaxed",
    "intrinsically_safe_template",
    "preprocess_templates",
    "dedup_semicolon",
    "fix_stub_params_diverse",
]