# -*- coding: utf-8 -*-
"""
Setup script for FunPoison package.
"""

from setuptools import setup, find_packages

# Read README for long description
try:
    with open("README.md", "r", encoding="utf-8") as f:
        long_description = f.read()
except FileNotFoundError:
    long_description = "Java code template injection framework for research purposes."

setup(
    name="funpoison",
    version="1.0.0",
    description="Java Code Template Injection Framework",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="FunPoison Team",
    packages=find_packages(),
    python_requires=">=3.8",
    install_requires=[
        "tqdm>=4.60.0",
    ],
    entry_points={
        "console_scripts": [
            "funpoison=funpoison.cli.main:main",
            "funpoison-collect=funpoison.cli.main:collect_main", 
            "funpoison-inject=funpoison.cli.main:inject_main",
        ],
    },
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: Software Development :: Code Generators",
        "Topic :: Software Development :: Testing",
    ],
)
