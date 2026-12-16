"""
Tests for error_parser.py — stderr classification.
"""
from debug404.error_parser import ParsedError, parse_error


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


class TestCommandTokens:
    CPP_STDERR = "main.c:4:1: error: expected ';' before '}' token\n"

    def test_cc_inside_a_word_is_not_cpp(self):
        stderr = "main.c:4:1: error: something odd\n"
        for command in ("./success", "python3 access_check.py", "make accept"):
            r = parse_error(stderr, command)
            assert r.language != "cpp", command
            assert r.error_type != "CompileError", command

    def test_cc_as_a_program_is_cpp(self):
        for command in (
            "cc main.c",
            "gcc-13 -Wall main.c",
            "x86_64-w64-mingw32-gcc main.c",
            "clang++ -std=c++20 main.c",
            r"C:\msys64\ucrt64\bin\gcc.exe main.c",
        ):
            r = parse_error(self.CPP_STDERR, command)
            assert r.language == "cpp", command
            assert r.file_hint == "main.c", command
            assert r.line_hint == 4, command

    def test_python_must_be_a_program_name(self):
        r = parse_error("boom\n", "./run-python-tests.sh")
        assert r.language == "unknown"
        assert parse_error("boom\n", "python3.12 app.py").language == "python"
        assert parse_error("boom\n", r"C:\Python312\python.exe app.py").language == "python"

    def test_node_must_be_a_program_name(self):
        assert parse_error("boom\n", "cat nodes.txt").language == "unknown"
        r = parse_error("TypeError: x is not a function\n", "npx tsx app.ts")
        assert r.language == "javascript"
        assert r.error_type == "TypeError"

    def test_java_must_be_a_program_name(self):
        assert parse_error("boom\n", "./javadoc-lint").language == "unknown"
        assert parse_error("boom\n", "java -jar app.jar").language == "java"

    def test_unbalanced_quotes_do_not_raise(self):
        r = parse_error(self.CPP_STDERR, "gcc 'main.c")
        assert r.language == "cpp"

    def test_segfault_language_uses_tokens(self):
        r = parse_error("Segmentation fault (core dumped)", "./access_test")
        assert r.error_type == "SegmentationFault"
        assert r.language == "unknown"
