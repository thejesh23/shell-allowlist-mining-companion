import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from allowmine.shellcmd import parse, written_files

GOOD = {
    "ls -la": [("ls", "-la")],
    "cd /x && python a.py": [("cd", "/x"), ("python", "a.py")],
    "a | b || c; d & e": [("a",), ("b",), ("c",), ("d",), ("e",)],
    "python a.py 2>&1 | head -5": [("python", "a.py"), ("head", "-5")],
    "find . -name '*.py' 2>/dev/null": [("find", ".", "-name", "*.py")],
    "x &>/dev/null": [("x",)], "x >/dev/null 2>&1": [("x",)],
    "find . -exec /bin/sh \\; -quit": [("find", ".", "-exec", "/bin/sh", ";", "-quit")],
    "echo 'a && b; $(c) `d`'": [("echo", "a && b; $(c) `d`")],
    'echo "a > b"': [("echo", "a > b")], "echo a\\ b": [("echo", "a b")],
    "ls # note; rm x": [("ls",)], "ls a#b": [("ls", "a#b")],
    "cd a\nls": [("cd", "a"), ("ls",)], "ls \\\n -l": [("ls", "-l")],
    'echo ""': [("echo", "")], "echo 2 3>&1": [("echo", "2")], "grep '\"' f": [("grep", '"', "f")],
    'echo "a\\"b" c': [("echo", 'a"b', "c")], 'grep "\\bfoo" x': [("grep", "\\bfoo", "x")],
    "echo $HOME": [("echo", "$HOME")], "'if' x": [("if", "x")],
}
BAD = {
    "echo $(id)": "substitution", 'echo "$(id)"': "substitution", "echo `id`": "substitution", "echo $'a'": "substitution",
    "cat <<EOF\nx\nEOF": "here-document", "echo a > f": "redirection", "echo a >> f": "redirection", "sort < f": "redirection",
    "(cd a; ls)": "subshell", "diff <(a) <(b)": "subshell", "X=1 python a": "assignment", "X=1": "assignment",
    "for f in a; do ls; done": "control", "if true; then ls; fi": "control", "$CMD x": "variable program",
    "echo 'a": "syntax", 'echo "a': "syntax", "": "empty", "# only": "empty", "ls; X=1 b": "assignment",
    "cat x >&f": "redirection", "echo a >": "redirection", "ls\\": "syntax",
}


def test_good():
    for s, want in GOOD.items():
        got = parse(s)
        assert got == (want, None), (s, got)


def test_bad():
    for s, why in BAD.items():
        got = parse(s)
        assert got == (None, why), (s, got)


def test_written():
    assert written_files("cat > a.py <<'EOF'\nx\nEOF") == ["a.py"]
    assert written_files("echo x >> b/c.txt 2>&1") == ["b/c.txt"]
    assert written_files("ls 2>/dev/null") == [] and written_files("ls > /dev/null") == []
    assert written_files("echo a | tee -a z.sh") == ["z.sh"]


if __name__ == "__main__":
    test_good(); test_bad(); test_written(); print("shellcmd: %d good, %d refused forms pass" % (len(GOOD), len(BAD)))
