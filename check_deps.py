#!/usr/bin/env python3
"""Check for third-party dependencies in the project."""
import ast
import sys
from pathlib import Path

# Get standard library module names for Python 3.10+
if sys.version_info >= (3, 10):
    stdlib_modules = set(sys.stdlib_module_names)
else:
    # Fallback for older Python versions
    try:
        import stdlib_list
        stdlib_modules = set(stdllib_list.stdlib_list())
    except ImportError:
        # If we can't get stdlib list, assume common ones
        stdlib_modules = {
            'argparse', 'array', 'ast', 'asyncio', 'base64', 'binascii', 'bisect',
            'builtins', 'bz2', 'calendar', 'cmath', 'cmd', 'code', 'codecs',
            'collections', 'colorsys', 'compileall', 'concurrent', 'configparser',
            'contextlib', 'contextvars', 'copy', 'csv', 'ctypes', 'curses',
            'dataclasses', 'datetime', 'dbm', 'decimal', 'difflib', 'dis',
            'distutils', 'doctest', 'email', 'encodings', 'enum', 'errno',
            'faulthandler', 'fcntl', 'filecmp', 'fileinput', 'fnmatch', 'fractions',
            'ftplib', 'functools', 'gc', 'getopt', 'getpass', 'glob', 'grp',
            'gzip', 'hashlib', 'heapq', 'hmac', 'html', 'http', 'imaplib',
            'importlib', 'inspect', 'io', 'ipaddress', 'itertools', 'json',
            'keyword', 'lib2to3', 'linecache', 'locale', 'logging', 'lzma',
            'mailbox', 'mailcap', 'marshal', 'math', 'mimetypes', 'mmap',
            'modulefinder', 'msilib', 'msvcrt', 'multiprocessing', 'net',
            'nis', 'nntplib', 'numbers', 'operator', 'optparse', 'os',
            'ossaudiodev', 'pathlib', 'pdb', 'pickle', 'pickletools', 'pipes',
            'pkgutil', 'platform', 'plistlib', 'poplib', 'posix', 'post',
            'pprint', 'profile', 'pstats', 'pty', 'pwd', 'py_compile', 'pyclbr',
            'pydoc', 'queue', 'quopri', 'random', 're', 'readline', 'reprlib',
            'resource', 'rlcomptorun', 'runpy', 'sched', 'secrets', 'select',
            'selectors', 'shelve', 'shlex', 'shutil', 'signal', 'site',
            'smtpd', 'smtp', 'sndhdr', 'socket', 'socketserver', 'spwd',
            'sqlite3', 'ssl', 'stat', 'statistics', 'string', 'stringprep',
            'struct', 'subprocess', 'sunau', 'symtable', 'sys', 'sysconfig',
            'syslog', 'tabnanny', 'tarfile', 'telnet', 'tempfile', 'termios',
            'test', 'textwrap', 'threading', 'time', 'timeit', 'tkinter',
            'token', 'tokenize', 'trace', 'traceback', 'tracemalloc', 'tty',
            'turtle', 'turtledemo', 'types', 'typing', 'unicodedata', 'unittest',
            'urllib', 'uu', 'uuid', 'venv', 'warnings', 'wave', 'weakref',
            'webbrowser', 'winreg', 'winsound', 'wsgiref', 'xdrlib', 'xml',
            'xmlrpc', 'zipapp', 'zipfile', 'zipimport', 'zlib'
        }

def get_imports_from_file(file_path):
    """Extract all imports from a Python file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except UnicodeDecodeError:
        # Skip binary files
        return set()

    try:
        tree = ast.parse(content)
    except SyntaxError:
        # Skip files with syntax errors
        return set()

    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name.split('.')[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.add(node.module.split('.')[0])

    return imports

def is_our_module(module_name):
    """Check if a module is part of our project."""
    our_modules = {
        'app', 'build', 'check_deps', 'depgraph', 'evaluator', 'functions',
        'sheet', 'storage', 'terminal_spreadsheet', 'tui', 'ui', 'tests', 'src'
    }
    return module_name in our_modules

def main():
    project_root = Path(__file__).parent
    third_party = set()

    # Check all Python files in the project
    for py_file in project_root.rglob('*.py'):
        # Skip __pycache__ directories, output directory, and this script itself
        if '__pycache__' in py_file.parts or 'outputs' in py_file.parts or py_file.name == 'check_deps.py':
            continue

        imports = get_imports_from_file(py_file)
        for imp in imports:
            # Skip if it's a standard library module
            if imp in stdlib_modules:
                continue
            # Skip if it's one of our own modules
            if is_our_module(imp):
                continue
            # Skip special cases
            if imp in {'__future__', 'typing'}:
                continue
            # Everything else is considered third-party
            third_party.add(imp)

    if third_party:
        print("Third-party dependencies found:")
        for dep in sorted(third_party):
            print(f"  - {dep}")
        return 1
    else:
        print("No third-party dependencies found.")
        return 0

if __name__ == '__main__':
    sys.exit(main())