"""
Tests for error_parser.py — stderr classification.
"""
import pytest
from debug404.error_parser import parse_error, ParsedError


class TestPythonErrors:
    def test_name_error(self):
        stderr = (
            'Traceback (most recent call last):\n'
            '  File "script.py", line 10, in <module>\n'
            '    print(x)\n'
            'NameError: name \'x\' is not defined\n'
        )
        r = parse_error(stderr, "python script.py")
        assert r.error_type == "NameError"
        assert r.language   == "python"
        assert r.file_hint  == "script.py"
        assert r.line_hint  == 10

    def test_syntax_error(self):
        stderr = (
            '  File "main.py", line 5\n'
            '    if x == 1\n'
            '            ^\n'
            'SyntaxError: expected \':\'\n'
        )
        r = parse_error(stderr, "python main.py")
        assert r.error_type == "SyntaxError"
        assert r.file_hint  == "main.py"
        assert r.line_hint  == 5

    def test_type_error(self):
        stderr = (
            'Traceback (most recent call last):\n'
            '  File "calc.py", line 3, in <module>\n'
            '    result = 1 + "2"\n'
            'TypeError: unsupported operand type(s)\n'
        )
        r = parse_error(stderr, "python calc.py")
        assert r.error_type == "TypeError"

    def test_import_error(self):
        stderr = (
            'Traceback (most recent call last):\n'
            '  File "app.py", line 1, in <module>\n'
            '    import nonexistent_module\n'
            'ModuleNotFoundError: No module named \'nonexistent_module\'\n'
        )
        r = parse_error(stderr, "python app.py")
        assert r.error_type == "ModuleNotFoundError"
        assert r.language   == "python"


class TestCppErrors:
    def test_compile_error(self):
        stderr = (
            'main.cpp:5:3: error: expected \';\' before \'return\'\n'
            '    5 | return 0\n'
            '      |   ^\n'
        )
        r = parse_error(stderr, "g++ main.cpp -o out")
        assert r.error_type == "CompileError"
        assert r.language   == "cpp"
        assert r.file_hint  == "main.cpp"
        assert r.line_hint  == 5

    def test_linker_error(self):
        stderr = "undefined reference to `main'\ncollect2: error: ld returned 1 exit status\n"
        r = parse_error(stderr, "g++ helper.cpp -o out")
        assert r.error_type == "LinkerError"
        assert r.language   == "cpp"


class TestJavaErrors:
    def test_compile_error(self):
        stderr = "Hello.java:3: error: ';' expected\n    System.out.println(\"hi\")\n"
        r = parse_error(stderr, "javac Hello.java")
        assert r.error_type == "CompileError"
        assert r.file_hint  == "Hello.java"
        assert r.line_hint  == 3
        assert r.language   == "java"


class TestSegfault:
    def test_segfault_detected(self):
        r = parse_error("Segmentation fault (core dumped)", "python script.py")
        assert r.error_type == "SegmentationFault"

    def test_oom_detected(self):
        r = parse_error("MemoryError", "python big_script.py")
        assert r.error_type == "MemoryError"


class TestFingerprintDeduplication:
    def test_same_error_same_location_same_fingerprint(self):
        stderr = (
            '  File "app.py", line 7, in <module>\n'
            'NameError: name \'foo\' is not defined\n'
        )
        r1 = parse_error(stderr, "python app.py")
        r2 = parse_error(stderr, "python app.py")
        assert r1.fingerprint == r2.fingerprint

    def test_different_error_different_fingerprint(self):
        s1 = '  File "a.py", line 1, in <module>\nNameError: name \'x\'\n'
        s2 = '  File "b.py", line 9, in <module>\nTypeError: bad type\n'
        r1 = parse_error(s1, "python a.py")
        r2 = parse_error(s2, "python b.py")
        assert r1.fingerprint != r2.fingerprint

    def test_fingerprint_is_non_empty(self):
        r = parse_error("some error", "python script.py")
        assert r.fingerprint
        assert len(r.fingerprint) == 10


class TestGenericFallback:
    def test_unknown_stderr_returns_parsederror(self):
        r = parse_error("some mysterious failure\naborting", "./my_program")
        assert isinstance(r, ParsedError)
        assert r.error_type  # not empty
        assert r.fingerprint  # always set
