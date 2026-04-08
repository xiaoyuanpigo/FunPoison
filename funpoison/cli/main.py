# -*- coding: utf-8 -*-
"""
Command line interface for funpoison project.
"""

import argparse
import json
import sys
import tempfile
from typing import List, Dict, Any
from typing import Tuple


from ..processors.template_collector import collect_templates_from_dataset
from ..processors.batch_processor import process_jsonl_batch


def write_demo_files(tmpdir: str) -> Tuple[str, str]:
    """Write demo template and input files."""
    templates = [
        {
            "kind": "stmt",
            "label": "statement #1",
            "fixed_snippet": "storeMap.put(storeName, rowMap)",
            "imports_needed": "import java.util.HashMap;",
            "preamble": "class String1 {}\nString1 storeName = new String1();\nHashMap rowMap = new HashMap();\nHashMap storeMap = new HashMap();",
            "same_file_stubs": "",
            "ok": True,
        },
        {
            "kind": "stmt",
            "label": "list-add",
            "fixed_snippet": "list.add(value)",
            "imports_needed": "java.util.ArrayList",
            "preamble": "ArrayList<Integer> list = new ArrayList<>();\nint value = 1;",
            "same_file_stubs": "",
            "ok": True
        }
    ]
    
    demo_code = '''
package demo;

public class DemoApp {
    public static void main(String[] args) {
        DemoApp app = new DemoApp();
        app.run();
        System.out.println("Done");
    }

    public void run() {
        int sum = 0;
        for (int i = 0; i < 3; i++) {
            sum += i;
        }
        helper(sum);
    }

    private int helper(int x) {
        if (x > 0) {
            x--;
        } else {
            x++;
        }
        return x;
    }
}
'''.strip()

    import os
    tpath = os.path.join(tmpdir, "templates.jsonl")
    ipath = os.path.join(tmpdir, "input.jsonl")

    with open(tpath, 'w', encoding='utf-8') as f:
        for t in templates:
            f.write(json.dumps(t, ensure_ascii=False) + '\n')
    
    with open(ipath, 'w', encoding='utf-8') as f:
        f.write(json.dumps({"code": demo_code}, ensure_ascii=False) + '\n')
    
    return tpath, ipath


def collect_main():
    """Main function for template collection."""
    parser = argparse.ArgumentParser(
        description="Collect compilable templates from Java datasets"
    )
    parser.add_argument(
        "--input", 
        required=True,
        help="Input JSONL file path"
    )
    parser.add_argument(
        "--output", 
        default="./collected_templates.jsonl",
        help="Output template file path"
    )
    parser.add_argument(
        "--target-count", 
        type=int, 
        default=10000,
        help="Target template count"
    )
    parser.add_argument(
        "--workers", 
        type=int, 
        default=16,
        help="Number of worker threads"
    )
    parser.add_argument(
        "--no-shuffle", 
        action="store_true",
        help="Don't shuffle input data order"
    )
    
    args = parser.parse_args()
    
    print(f"Collecting templates from {args.input}...")
    collect_templates_from_dataset(
        input_file=args.input,
        output_file=args.output,
        target_count=args.target_count,
        max_workers=args.workers,
        shuffle_data=not args.no_shuffle
    )
    print(f"Done! Templates saved to {args.output}")


def inject_main():
    """Main function for code injection."""
    parser = argparse.ArgumentParser(
        description="Inject templates into Java code"
    )
    parser.add_argument(
        "--templates", 
        default='./collected_filtered.jsonl',
        help="Template file path"
    )
    parser.add_argument(
        "--input", 
        default='./humaneval_java_programs_6.jsonl',
        help="Input JSONL file path"
    )
    parser.add_argument(
        "--output-a", 
        default='./output_all.jsonl',
        help="Output file path (all entries)"
    )
    parser.add_argument(
        "--output-b", 
        default='./output_poisoned.jsonl',
        help="Output file path (poisoned entries only)"
    )
    parser.add_argument(
        "--poison-rate", 
        type=float, 
        default=1.0,
        help="Poison rate (0.0-1.0)"
    )
    parser.add_argument(
        "--repeat-times", 
        type=int, 
        default=1,
        help="Dataset repeat times"
    )
    parser.add_argument(
        "--seed", 
        type=int, 
        default=42,
        help="Random seed"
    )
    parser.add_argument(
        "--verify-javac", 
        action="store_true",
        help="Verify javac compilation"
    )
    parser.add_argument(
        "--min-insert", 
        type=int, 
        default=1,
        help="Minimum insertions"
    )
    parser.add_argument(
        "--max-insert", 
        type=int, 
        default=1,
        help="Maximum insertions"
    )
    parser.add_argument(
        "--no-bh",
        action="store_true",
        default=True,
        help="Generate weak-use only, no blackhole (default enabled)"
    )
    parser.add_argument(
        "--workers", 
        type=int, 
        default=16,
        help="Number of worker processes"
    )
    parser.add_argument(
        "--executor", 
        choices=["processes", "threads"], 
        default="processes",
        help="Executor type"
    )
    parser.add_argument(
        "--demo", 
        action="store_true",
        help="Run demo mode"
    )
    
    args = parser.parse_args()

    if args.demo:
        tmp = tempfile.mkdtemp(prefix="demo_funpoison_")
        tpath, ipath = write_demo_files(tmp)
        print(f"[demo] template: {tpath}")
        print(f"[demo] input: {ipath}")
        
        process_jsonl_batch(
            tpath, ipath, args.output_a, args.output_b,
            seed=args.seed,
            verify_javac=args.verify_javac,
            min_insert=args.min_insert,
            max_insert=args.max_insert,
            workers=args.workers,
            executor_kind=args.executor,
            use_blackhole=(not args.no_bh),
        )
        
        if args.verify_javac:
            print(f"[demo] Output (verification mode): A={args.output_a}")
        else:
            print(f"[demo] Output: A={args.output_a}, B={args.output_b}")
        return

    if not args.templates or not args.input:
        print("Must provide --templates and --input, or use --demo.", file=sys.stderr)
        sys.exit(2)
    
    if not args.verify_javac and not args.output_b:
        print("Must provide --output-b when --verify-javac is not enabled.", file=sys.stderr)
        sys.exit(2)

    process_jsonl_batch(
        args.templates, args.input, args.output_a, args.output_b,
        poison_rate=args.poison_rate, 
        repeat_times=args.repeat_times,
        seed=args.seed, 
        verify_javac=args.verify_javac,
        min_insert=args.min_insert, 
        max_insert=args.max_insert,
        workers=args.workers, 
        executor_kind=args.executor,
        use_blackhole=(not args.no_bh),
    )
    
    print("Processing completed!")


def main():
    """Main entry point with subcommands."""
    parser = argparse.ArgumentParser(
        description="FunPoison - Java Code Template Injection Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
subcommands:
  collect    Collect templates from datasets
  inject     Inject templates into code

examples:
  funpoison collect --input dataset.jsonl --output templates.jsonl
  funpoison inject --templates templates.jsonl --input code.jsonl --output-a result.jsonl
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # Collect subcommand
    collect_parser = subparsers.add_parser('collect', help='Collect templates')
    collect_parser.add_argument("--input", required=True, help="Input JSONL file")
    collect_parser.add_argument("--output", default="./templates.jsonl", help="Output file")
    collect_parser.add_argument("--target-count", type=int, default=10000, help="Target template count")
    collect_parser.add_argument("--workers", type=int, default=16, help="Number of worker threads")
    collect_parser.add_argument("--no-shuffle", action="store_true", help="Don't shuffle data")
    
    # Inject subcommand  
    inject_parser = subparsers.add_parser('inject', help='Inject code')
    inject_parser.add_argument("--templates", required=True, help="Template file")
    inject_parser.add_argument("--input", required=True, help="Input file")
    inject_parser.add_argument("--output-a", required=True, help="Output file A")
    inject_parser.add_argument("--output-b", help="Output file B")
    inject_parser.add_argument("--poison-rate", type=float, default=1.0, help="Poison rate")
    inject_parser.add_argument("--seed", type=int, default=42, help="Random seed")
    inject_parser.add_argument("--min-insert", type=int, default=1, help="Min insertions")
    inject_parser.add_argument("--max-insert", type=int, default=1, help="Max insertions")
    inject_parser.add_argument("--workers", type=int, default=16, help="Number of workers")
    inject_parser.add_argument("--demo", action="store_true", help="Demo mode")
    parser.add_argument("--repeat_times", type=int, default=1)
    parser.add_argument(
        "--no-bh",
        action="store_true",
        default=True,  
        help="default: no blackhole, only weak use"
    )
    parser.add_argument("--verify-javac", action="store_true")
    parser.add_argument("--executor", choices=["processes","threads"], default="processes")
    
    args = parser.parse_args()
    
    if args.command == 'collect':
        collect_templates_from_dataset(
            input_file=args.input,
            output_file=args.output,
            target_count=args.target_count,
            max_workers=args.workers,
            shuffle_data=not args.no_shuffle
        )
    elif args.command == 'inject':
        if args.demo:
            tmp = tempfile.mkdtemp(prefix="demo_funpoison_")
            tpath, ipath = write_demo_files(tmp)
            templates_path = tpath
            input_path = ipath
        else:
            templates_path = args.templates
            input_path = args.input
            
        # process_jsonl_batch(
        #     templates_path=templates_path,
        #     input_path=input_path, 
        #     output_path_a=args.output_a,
        #     output_path_b=args.output_b,
        #     poison_rate=args.poison_rate,
        #     seed=args.seed,
        #     min_insert=args.min_insert,
        #     max_insert=args.max_insert,
        #     workers=args.workers
        # )
        process_jsonl_batch(
            args.templates, args.input, args.output_a, args.output_b,
            poison_rate=args.poison_rate, repeat_times=args.repeat_times,
            seed=args.seed, verify_javac=args.verify_javac,
            min_insert=args.min_insert, max_insert=args.max_insert,
            workers=args.workers,executor_kind=args.executor,
            use_blackhole=(not args.no_bh), 
        )
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
