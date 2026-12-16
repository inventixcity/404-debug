"""
Tests for error_parser.py — stderr classification.
"""
from debug404.error_parser import ParsedError, _make_fp, parse_error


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


class TestGoErrors:
    def test_build_error_with_package_header(self):
        stderr = (
            "# example.com/shop/cart\n"
            "./cart.go:14:9: undefined: totl\n"
        )
        r = parse_error(stderr, "go build ./...")
        assert r.language   == "go"
        assert r.error_type == "CompileError"
        assert r.file_hint  == "cart.go"
        assert r.line_hint  == 14
        assert r.summary    == "CompileError: undefined: totl"
        assert r.fingerprint == _make_fp("CompileError", "cart.go", 14)

    def test_first_of_several_diagnostics_is_selected(self):
        stderr = (
            "# example.com/shop/cart\n"
            "cart/cart.go:14:9: undefined: totl\n"
            "cart/cart.go:20:2: declared and not used: n\n"
            "cart/price.go:3:8: \"strconv\" imported and not used\n"
        )
        r = parse_error(stderr, "go run ./cmd/shop")
        assert r.file_hint == "cart.go"
        assert r.line_hint == 14
        assert r.summary   == "CompileError: undefined: totl"

    def test_go_test_build_failure(self):
        stderr = (
            "# example.com/shop/cart [example.com/shop/cart.test]\n"
            "./cart_test.go:31:15: not enough arguments in call to Total\n"
            "FAIL\texample.com/shop/cart [build failed]\n"
        )
        r = parse_error(stderr, "go test -run TestTotal ./cart")
        assert r.language   == "go"
        assert r.file_hint  == "cart_test.go"
        assert r.line_hint  == 31
        assert r.summary    == "CompileError: not enough arguments in call to Total"

    def test_windows_paths(self):
        stderr = (
            "# example.com/shop\r\n"
            "C:\\Users\\dev\\My Projects\\shop\\main.go:7:2: undefined: run\r\n"
        )
        r = parse_error(stderr, r"C:\Go\bin\go.exe build .")
        assert r.language  == "go"
        assert r.file_hint == "main.go"
        assert r.line_hint == 7
        assert r.summary   == "CompileError: undefined: run"

        r = parse_error(".\\main.go:9:1: syntax error: unexpected }\n", "go build")
        assert r.file_hint == "main.go"
        assert r.line_hint == 9

    def test_location_without_column(self):
        r = parse_error("./main.go:5: missing return\n", "go build")
        assert r.file_hint == "main.go"
        assert r.line_hint == 5

    def test_go_output_from_a_build_script(self):
        stderr = (
            "# example.com/shop\n"
            "./main.go:7:2: undefined: run\n"
            "make: *** [Makefile:3: build] Error 1\n"
        )
        r = parse_error(stderr, "make build")
        assert r.language  == "go"
        assert r.file_hint == "main.go"
        assert r.line_hint == 7

    def test_test_failures_and_panics_are_not_compile_errors(self):
        stderr = (
            "--- FAIL: TestTotal (0.00s)\n"
            "    cart_test.go:12: got 3, want 4\n"
            "FAIL\n"
            "FAIL\texample.com/shop/cart\t0.002s\n"
        )
        r = parse_error(stderr, "go test ./cart")
        assert r.language   == "go"
        assert r.error_type == "RuntimeError"
        assert r.file_hint is None
        assert r.summary    == "FAIL\texample.com/shop/cart\t0.002s"

        stderr = (
            "panic: runtime error: index out of range [3] with length 3\n\n"
            "goroutine 1 [running]:\n"
            "main.main()\n"
            "\t/home/dev/shop/main.go:9 +0x1d\n"
        )
        r = parse_error(stderr, "go run .")
        assert r.error_type == "RuntimeError"
        assert r.file_hint is None

    def test_unrelated_output_mentioning_go_or_cc(self):
        for command in ("cargo build", "./go-server", "mongod", "echo go", "go version"):
            r = parse_error("error: something went wrong\n", command)
            assert r.language != "go", command

        r = parse_error("./main.go:7:2: undefined: run\n", "python3 lint.py")
        assert r.language == "python"

        # A .go location without the package header is not enough on its own.
        r = parse_error("see ./main.go:7:2: for details\n", "./deploy")
        assert r.language == "unknown"

    def test_go_is_not_mistaken_for_cpp(self):
        stderr = "# example.com/shop\n./main.go:7:2: undefined: run\n"
        r = parse_error(stderr, "go build -ldflags=-s -o success .")
        assert r.language == "go"
        assert parse_error("boom\n", "./go-cc-wrapper").language == "unknown"

    def test_segfault_in_go_program_reports_go(self):
        r = parse_error("Segmentation fault (core dumped)\n", "go run .")
        assert r.error_type == "SegmentationFault"
        assert r.language   == "go"
