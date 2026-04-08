#!/usr/bin/env python3
"""
FunPoison usage example - demonstrates template extraction and injection.
"""

import sys
import os

# Add current directory to path so we can import the modules
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Test the import
try:
    from core.extractor import extract_compilable_submodules
    from core.injector import inject_into_code
    from utils.io_utils import read_jsonl, write_jsonl
    print("✓ All imports successful")
except ImportError as e:
    print(f"✗ Import failed: {e}")
    print("Let's try a simpler approach...")
    
    # Try the original modules directly
    try:
        import java_tq
        print("✓ Original java_tq module available")
        extract_compilable_submodules = java_tq.extract_compilable_submodules
        
        import jsonl_java_inserter_temp
        print("✓ Original injector module available") 
        inject_into_code = jsonl_java_inserter_temp.inject_into_code
        
        # Simple I/O functions
        def read_jsonl(filename):
            import json
            with open(filename, 'r') as f:
                return [json.loads(line) for line in f]
        
        def write_jsonl(filename, data):
            import json
            with open(filename, 'w') as f:
                for item in data:
                    f.write(json.dumps(item) + '\n')
                    
    except ImportError as e2:
        print(f"✗ Fallback import also failed: {e2}")
        exit(1)

def create_sample_data():
    """Create sample Java code for testing."""
    
    # Sample Java code with extractable templates
    sample_code = """
package com.example;

import java.util.*;

public class Calculator {
    private static final int MAX_VALUE = 1000;
    
    public static int add(int a, int b) {
        return a + b;
    }
    
    public static void main(String[] args) {
        System.out.println("Hello World");
        int result = add(5, 3);
        List<String> items = new ArrayList<>();
        items.add("test");
    }
    
    static class Helper {
        public static String format(Object obj) {
            return String.valueOf(obj);
        }
    }
}

class MathUtils {
    public static double sqrt(double x) {
        return Math.sqrt(x);
    }
}
"""
    
    # Target code to inject templates into
    target_code = """
public class TestTarget {
    public void process() {
        String data = "test data";
        System.out.println(data);
    }
}
"""
    
    return sample_code, target_code

def test_extraction():
    """Test template extraction."""
    print("\n=== Testing Template Extraction ===")
    
    sample_code, _ = create_sample_data()
    
    try:
        modules = extract_compilable_submodules(sample_code)
        print(f"✓ Extracted {len(modules)} modules")
        
        for i, module in enumerate(modules):
            if module.get('ok', False):
                print(f"  Module {i+1}: {module.get('kind', 'unknown')} - {module.get('label', 'no label')}")
                print(f"    Snippet: {module.get('fixed_snippet', '')[:50]}...")
            
        return modules
    except Exception as e:
        print(f"✗ Extraction failed: {e}")
        return []

def test_injection(templates):
    """Test template injection."""
    print("\n=== Testing Template Injection ===")
    
    _, target_code = create_sample_data()
    
    if not templates:
        print("✗ No templates available for injection")
        return
        
    # Filter for valid templates
    valid_templates = [t for t in templates if t.get('ok', False) and t.get('fixed_snippet')]
    
    if not valid_templates:
        print("✗ No valid templates found")
        return
        
    try:
        new_code, imports, stubs, count, points = inject_into_code(
            target_code, 
            valid_templates[:2],  # Use first 2 templates
            min_insert=1, 
            max_insert=1
        )
        
        print(f"✓ Injection successful: {count} templates injected")
        print(f"  Imports needed: {len(imports)}")
        print(f"  Stubs needed: {len(stubs)}")
        print(f"  Modified code length: {len(new_code)} chars")
        
        return new_code
        
    except Exception as e:
        print(f"✗ Injection failed: {e}")
        return None

def test_cli_commands():
    """Test CLI command availability."""
    print("\n=== Testing CLI Commands ===")
    
    try:
        # Test help command
        import subprocess
        result = subprocess.run(['python3', '-c', 'import funpoison.cli.main; print("CLI module loaded")'], 
                              capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✓ CLI module loads successfully")
        else:
            print(f"✗ CLI module failed: {result.stderr}")
            
    except Exception as e:
        print(f"✗ CLI test failed: {e}")

def create_sample_files():
    """Create sample JSONL files for testing."""
    print("\n=== Creating Sample Files ===")
    
    sample_code, target_code = create_sample_data()
    
    # Create sample dataset
    dataset = [
        {"code": sample_code},
        {"code": "public class Simple { public static void test() { int x = 42; } }"},
        {"code": "interface Processor { void process(String data); }"}
    ]
    
    # Create target dataset  
    targets = [
        {"code": target_code},
        {"code": "public class Another { private String name; }"}
    ]
    
    try:
        write_jsonl("sample_dataset.jsonl", dataset)
        write_jsonl("sample_targets.jsonl", targets)
        print("✓ Created sample_dataset.jsonl and sample_targets.jsonl")
        
        # Verify we can read them back
        read_back = read_jsonl("sample_dataset.jsonl")
        print(f"✓ Verified: Read back {len(read_back)} entries")
        
    except Exception as e:
        print(f"✗ File creation failed: {e}")

def main():
    """Run all tests."""
    print("FunPoison Functionality Test")
    print("=" * 40)
    
    # Test extraction
    templates = test_extraction()
    
    # Test injection
    test_injection(templates)
    
    # Test CLI
    test_cli_commands()
    
    # Create sample files
    create_sample_files()
    
    print("\n" + "=" * 40)
    print("✓ All basic functionality tests completed!")
    print("\nNext steps:")
    print("1. Try: python3 -m funpoison.cli.main --help")
    print("2. Collect templates: python3 -c \"from funpoison.processors import collect_templates_from_dataset; collect_templates_from_dataset('sample_dataset.jsonl', 'templates.jsonl', 5)\"")
    print("3. Check files: ls -la *.jsonl")

if __name__ == "__main__":
    main()
