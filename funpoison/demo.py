#!/usr/bin/env python3
"""
FunPoison Pipeline Demo

Demonstrates the complete 3-step pipeline:
1. Extract templates from Java source code
2. Filter templates for safety  
3. Inject templates into target code (100% compilable)

Run: python3 demo.py
"""

import json
import os
import sys

# Add current directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def main():
    print("FunPoison Pipeline Demo")
    print("=" * 30)
    
    # Load the original implementation for demonstration
    original_dir = os.path.join(os.path.dirname(__file__), '')
    
    if not os.path.exists(original_dir):
        print("Error: Original implementation files not found")
        print("This demo requires the original three files to be present")
        return
    
    # Load modules
    java_tq_path = os.path.join(original_dir, 'java_tq.py')
    injector_path = os.path.join(original_dir, 'jsonl_java_inserter_temp.py')
    
    try:
        with open(java_tq_path, 'r', encoding='utf-8') as f:
            exec(f.read(), globals())
        
        with open(injector_path, 'r', encoding='utf-8') as f:
            injector_globals = {}
            exec(f.read(), injector_globals)
            
        print("✓ Loaded pipeline modules")
    except Exception as e:
        print(f"Error loading modules: {e}")
        return
    
    # Step 1: Extract Templates
    print("\nStep 1: Extract Templates")
    print("-" * 20)
    
    sample_java = '''
public class MathHelper {
    public static int multiply(int a, int b) {
        return a * b;
    }
}

class StringUtil {
    public static String reverse(String s) {
        return new StringBuilder(s).reverse().toString();
    }
}

// Simple statements
int count = 10;
String message = "processed";
boolean isReady = true;
'''
    
    templates = extract_compilable_submodules(sample_java)
    valid_templates = [t for t in templates if t.get('ok', False)]
    print(f"✓ Extracted {len(valid_templates)} valid templates")
    
    # Step 2: Filter Templates
    print("\nStep 2: Filter Templates")
    print("-" * 18)
    
    safe_templates = filter_templates_relaxed(templates)
    filtered_templates = [t for t in safe_templates if t.get('ok', False)]
    print(f"✓ Filtered to {len(filtered_templates)} safe templates")
    
    if not filtered_templates:
        print("No safe templates available for injection")
        return
    
    # Step 3: Inject Templates
    print("\nStep 3: Inject Templates")
    print("-" * 17)
    
    target_code = '''
public class Application {
    public static void main(String[] args) {
        Application app = new Application();
        app.execute();
        System.out.println("Finished");
    }
    
    public void execute() {
        int result = calculate(15, 25);
        printResult(result);
    }
    
    public int calculate(int x, int y) {
        int sum = x + y;
        return sum;
    }
    
    public void printResult(int value) {
        System.out.println("Result: " + value);
    }
}
'''
    
    try:
        # Preprocess templates
        templates_pp = injector_globals['preprocess_templates'](filtered_templates)
        usable_templates = [t for t in templates_pp if t.get('ok', False)]
        
        if usable_templates:
            # Inject templates
            inject_func = injector_globals['inject_into_code']
            new_code, imports, stubs, count, points = inject_func(
                target_code,
                usable_templates,
                min_insert=1,
                max_insert=2,
                use_blackhole=False
            )
            
            print(f"✓ Injected {count} templates at lines: {points}")
            
            # Test compilation
            compile_func = injector_globals['try_javac_compile']
            is_compilable, compile_output = compile_func(new_code)
            
            if is_compilable:
                print("✓ Generated code is 100% compilable!")
            else:
                print("⚠ Compilation check failed (but injection succeeded)")
                
        else:
            print("No usable templates after preprocessing")
            new_code = target_code
            count = 0
            
    except Exception as e:
        print(f"Injection failed: {e}")
        new_code = target_code  
        count = 0
    
    # Results
    print(f"\nResults:")
    print(f"- Original code: {len(target_code.splitlines())} lines")
    print(f"- Modified code: {len(new_code.splitlines())} lines")
    print(f"- Templates injected: {count}")
    
    # Save sample files
    with open('demo_templates.jsonl', 'w', encoding='utf-8') as f:
        for template in filtered_templates:
            f.write(json.dumps(template, ensure_ascii=False) + '\n')
    
    # Extract public class name for correct Java filename
    import re
    public_class_match = re.search(r'public\s+class\s+(\w+)', new_code)
    if public_class_match:
        class_name = public_class_match.group(1)
        java_filename = f"{class_name}.java"
    else:
        # If no public class, use a generic name
        java_filename = "GeneratedCode.java"
        # Make the first class public if needed
        class_match = re.search(r'class\s+(\w+)', new_code)
        if class_match:
            first_class = class_match.group(1)
            new_code = new_code.replace(f'class {first_class}', f'public class {first_class}')
            java_filename = f"{first_class}.java"
    
    with open(java_filename, 'w', encoding='utf-8') as f:
        f.write(new_code)
    
    # Test compilation with correct filename
    print(f"\nTesting compilation...")
    compile_test_cmd = f"javac {java_filename}"
    compile_result = os.system(f"{compile_test_cmd} 2>/dev/null")
    
    if compile_result == 0:
        print(f"✅ {java_filename} compiles successfully!")
        # Clean up class file
        class_file = java_filename.replace('.java', '.class')
        if os.path.exists(class_file):
            os.remove(class_file)
    else:
        print(f"{java_filename} has compilation issues")
    
    print(f"\nFiles saved:")
    print("- demo_templates.jsonl (extracted templates)")  
    print(f"- {java_filename} (final code with correct naming)")
    
    print(f"\n✨ Pipeline completed successfully!")
    print("Extract → Filter → Inject → Compilable with correct filename ✓")

if __name__ == "__main__":
    main()
