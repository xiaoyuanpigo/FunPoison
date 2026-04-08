# -*- coding: utf-8 -*-
"""
Java language related constants and configurations.
"""

# JDK constants
JDK_PREFIXES = (
    "java.", "javax.", "jakarta.", "org.w3c.", "org.xml.sax.", "org.ietf.jgss.",
    "org.omg.", "org.xml.", "org.jcp.xml.", "jdk.", "sun."
)

JDK_SIMPLE_IMPORTS = {
    "List": "java.util.List",
    "ArrayList": "java.util.ArrayList",
    "Map": "java.util.Map",
    "HashMap": "java.util.HashMap",
    "LinkedHashMap": "java.util.LinkedHashMap",
    "Set": "java.util.Set",
    "HashSet": "java.util.HashSet",
    "LinkedList": "java.util.LinkedList",
    "Optional": "java.util.Optional",
    "Pattern": "java.util.regex.Pattern",
    "Matcher": "java.util.regex.Matcher",
    "AtomicInteger": "java.util.concurrent.atomic.AtomicInteger",
    "AtomicLong": "java.util.concurrent.atomic.AtomicLong",
    "LocalDate": "java.time.LocalDate",
    "LocalDateTime": "java.time.LocalDateTime",
    "Instant": "java.time.Instant",
    "Duration": "java.time.Duration",
    "StringBuilder": "java.lang.StringBuilder",
    "StringBuffer": "java.lang.StringBuffer",
}

# Built-in type names
_BUILTIN = {
    "String", "Object", "System", "Math", "Integer", "Long", "Double", "Float", "Boolean",
    "Character", "Thread", "Runnable", "Exception", "List", "Map", "Set"
}

# Java keywords
JAVA_KEYWORDS = {
    "abstract", "assert", "boolean", "break", "byte", "case", "catch", "char", "class", "const", "continue",
    "default", "do", "double", "else", "enum", "extends", "final", "finally", "float", "for", "goto", "if",
    "implements", "import", "instanceof", "int", "interface", "long", "native", "new", "package", "private",
    "protected", "public", "return", "short", "static", "strictfp", "super", "switch", "synchronized", "this",
    "throw", "throws", "transient", "try", "void", "volatile", "while", "var", "record", "sealed", "permits", "non-sealed"
}

# Java.lang simple types
JAVA_LANG_SIMPLE = {
    "Object", "Objects", "String", "StringBuilder", "StringBuffer",
    "Integer", "Long", "Double", "Float", "Short", "Byte", "Character", "Boolean", "Number",
    "System", "Math", "Thread", "Runnable", "Exception", "Error", "Runtime", "Class",
    "Enum", "Iterable", "Override", "Deprecated", "SuppressWarnings", "AutoCloseable",
}

# Reserved stdlib names
RESERVED_STDLIB_NAMES = {
    "Arrays", "Collections", "Math", "System", "Objects",
    "List", "ArrayList", "LinkedList", "Map", "HashMap",
    "LinkedHashMap", "TreeMap", "Set", "HashSet",
}

# Banned simple types
BANNED_SIMPLE_TYPES = {
    "InputStream", "OutputStream", "File", "FileInputStream", "FileOutputStream",
    "BufferedInputStream", "BufferedOutputStream", "Reader", "Writer", "FileReader", "FileWriter",
    "RandomAccessFile", "Path", "Paths", "Files", "Channels", "FileChannel",
    "URL", "URI", "URLConnection", "HttpURLConnection", "Socket", "ServerSocket", "InetAddress",
    "Field", "Method", "Constructor", "Proxy", "InvocationHandler", "Unsafe",
    "Executor", "ExecutorService", "Semaphore", "Lock", "ReentrantLock", "Future", "CompletableFuture",
}

# Safe static classes
SAFE_STATIC_CLASSES = {
    'Math', 'Objects', 'Collections', 'Arrays', 'Pattern', 'Matcher', 'Optional',
    'Locale', 'Charset', 'StandardCharsets', 'UUID', 'Base64'
}

# Java.lang reserved types
JAVA_LANG_RESERVED = {
    'Object', 'String', 'StringBuilder', 'StringBuffer', 'Integer', 'Long', 'Double', 'Float',
    'Short', 'Byte', 'Character', 'Boolean', 'System', 'Math', 'Thread', 'Runnable', 'Exception', 'Error'
}

# Unsafe thread methods
UNSAFE_THREAD_METHODS = ("notify", "notifyAll", "wait")

# Character constants
COL = r'[:：]'
WS = r'[ \t]*'
CAP_ID = r'[A-Z][A-Za-z0-9_]*'
