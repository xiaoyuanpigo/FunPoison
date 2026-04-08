# Train in Vain: Functionality-Preserving Poisoning to Prevent Unauthorized Use of Code Datasets
FunPoison: our proposed functionality-preserving poisoning framework, which embeds short, compilable, and semantically harmless weak-use fragments into live execution paths. This design maintains full usability (compilability, executability) while delivering robust poisoning signals.



---

## Funpoison


#### Install
```bash
pip install -e .
```

#### Step-by-step CLI Usage

**Step 1: Collect and filter templates**
```bash
# Extract templates from a Java dataset
funpoison collect --input dataset.jsonl --output templates.jsonl --target-count 5000
```

**Step 2: Inject templates into target code**  
```bash
# Inject filtered templates into target Java code
funpoison inject --templates templates.jsonl --input target.jsonl --output-a results.jsonl --output-b poisoned_only.jsonl
```

**Advanced options Step 2:**
```bash
# Control injection parameters
funpoison inject \
  --templates templates.jsonl \
  --input target.jsonl \
  --output-a all_results.jsonl \
  --output-b poisoned_results.jsonl \
  --min-insert 1 \
  --max-insert 3 \
  --poison-rate 0.5 \
  --seed 42 \
  --workers 8
```

### Project structure

```
funpoison/
├── constants/           # Java language constants and patterns
│   ├── java_constants.py
│   ├── regex_patterns.py
│   └── security_filters.py
├── utils/              # Helper functions
│   ├── io_utils.py         # File I/O operations
│   ├── java_utils.py       # Java parsing utilities
│   ├── string_utils.py     # String processing
│   ├── naming_utils.py     # Identifier generation
│   └── compilation_utils.py # javac integration
├── core/               # Main logic
│   ├── extractor.py        # Extract code snippets
│   ├── filter.py           # Safety filtering
│   ├── template_processor.py # Template processing
│   └── injector.py         # Code injection
├── processors/         # Batch processing
│   ├── template_collector.py # Collect from datasets
│   └── batch_processor.py   # Process JSONL files
└── cli/                # Command line interface
```

