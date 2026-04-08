# -*- coding: utf-8 -*-
"""
Java compilation utilities.
"""

import os
import subprocess
import tempfile
import shutil
from typing import Tuple

from ..constants.regex_patterns import PACKAGE_RE
from .java_utils import find_primary_class_name


def _run(cmd, cwd=None):
    """Run subprocess command."""
    return subprocess.run(cmd, cwd=cwd, text=True, capture_output=True)


def write_java_to_fs(code: str, base_dir: str) -> str:
    """Write Java code to filesystem with proper package structure."""
    pkg = None
    pm = PACKAGE_RE.search(code)
    if pm:
        pkg = pm.group(1)
    
    cls = find_primary_class_name(code) or "Main"
    target_dir = os.path.join(base_dir, *pkg.split('.')) if pkg else base_dir
    os.makedirs(target_dir, exist_ok=True)
    
    filename = os.path.join(target_dir, f"{cls}.java")
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(code)
    
    return filename


def try_javac_compile(java_code: str) -> Tuple[bool, str]:
    """Try to compile Java code using javac."""
    tmpdir = tempfile.mkdtemp(prefix="javac_check_")
    
    try:
        path = write_java_to_fs(java_code, tmpdir)
        outdir = os.path.join(tmpdir, "out")
        os.makedirs(outdir, exist_ok=True)
        
        cmd = ["javac", "-d", outdir, path]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        
        OK = (proc.returncode == 0)
        return OK, proc.stdout
        
    except FileNotFoundError:
        return False, "javac not available: not found in PATH. Please install JDK or add javac to PATH."
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
