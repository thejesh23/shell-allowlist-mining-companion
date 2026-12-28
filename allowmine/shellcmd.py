"""Split a shell command line into simple commands that a prefix rule can judge.

parse(line) -> (commands, reason). `commands` is a list of token tuples, or None when a rule that reads only
text cannot judge the line; `reason` then names the construct. Operators that only join commands
(&& || ; | & and an unquoted newline) are split. Two redirection forms that write no file are dropped:
descriptor copies such as 2>&1, and output to /dev/null. Everything else that changes meaning
(substitution, here-documents, other redirections, leading assignments, control flow, a program name
that is a variable) is not judged, so the harness asks.
"""
import re

SEPARATORS = {"&&", "||", ";", "|", "&", "|&", "\n", ";;"}
KEYWORDS = {"if", "then", "else", "elif", "fi", "for", "while", "until", "do", "done", "case", "esac",
            "function", "select", "{", "}", "!", "[[", "((", "coproc"}
ASSIGN = re.compile(r"^[A-Za-z_]\w*\+?=")
OPS = ("&>>", "<<<", "<<-", "&&", "||", ";;", "|&", "&>", ">>", "<<", ">&", "<&", ">|", "<>", "<(", ">(",
       "|", "&", ";", ">", "<", "(", ")", "\n")


def tokenize(s):
    """Return (tokens, reason). Tokens are ("w", word, quoted) or ("o", operator, fd-or-None)."""
    out, cur, quoted, i, n = [], None, False, 0, len(s)

    def flush():
        nonlocal cur, quoted
        if cur is not None:
            out.append(("w", cur, quoted))
        cur, quoted = None, False

    while i < n:
        c = s[i]
        if c == "\\":
            if i + 1 >= n:
                return None, "syntax"
            if s[i + 1] != "\n":
                cur, quoted = (cur or "") + s[i + 1], True
            i += 2
        elif c == "'":
            j = s.find("'", i + 1)
            if j < 0:
                return None, "syntax"
            cur, quoted, i = (cur or "") + s[i + 1:j], True, j + 1
        elif c == '"':
            cur, quoted, i = cur or "", True, i + 1
            while i < n and s[i] != '"':
                if s[i] == "\\" and i + 1 < n:
                    if s[i + 1] in '"\\$`':
                        cur += s[i + 1]
                    elif s[i + 1] != "\n":
                        cur += s[i:i + 2]
                    i += 2
                    continue
                if s[i] == "`" or s.startswith("$(", i):
                    return None, "substitution"
                cur += s[i]
                i += 1
            if i >= n:
                return None, "syntax"
            i += 1
        elif c == "`" or s.startswith("$(", i):
            return None, "substitution"
        elif s.startswith("$'", i) or s.startswith('$"', i):
            return None, "substitution"
        elif c == "#" and cur is None:
            while i < n and s[i] != "\n":
                i += 1
        elif c in " \t\r":
            flush()
            i += 1
        elif c in "&|;<>()\n":
            fd = None
            if c in "<>" and cur is not None and not quoted and cur.isdigit():
                fd, cur = cur, None
            flush()
            op = next(o for o in OPS if s.startswith(o, i))
            out.append(("o", op, fd))
            i += len(op)
        else:
            cur = (cur or "") + c
            i += 1
    flush()
    return out, None


def parse(line):
    toks, why = tokenize(line)
    if toks is None:
        return None, why
    cmds, cur, i = [], [], 0
    toks = toks + [("o", ";", None)]
    while i < len(toks):
        kind, val, extra = toks[i]
        if kind == "w":
            if not cur:
                if not extra and val in KEYWORDS:
                    return None, "control"
                if ASSIGN.match(val):
                    return None, "assignment"
                if val.startswith("$"):
                    return None, "variable program"
            cur.append(val)
        elif val in SEPARATORS:
            if cur:
                cmds.append(tuple(cur))
            cur = []
        elif val in (">", ">>", "&>", "&>>", ">&") and i + 1 < len(toks) and toks[i + 1][0] == "w":
            target = toks[i + 1][1]
            if target != "/dev/null" and not (val == ">&" and re.fullmatch(r"\d+|-", target)):
                return None, "redirection"
            i += 1
        elif val in ("<<", "<<-", "<<<"):
            return None, "here-document"
        elif val in ("(", ")", "<(", ">("):
            return None, "subshell"
        else:
            return None, "redirection"
        i += 1
    return (cmds, None) if cmds else (None, "empty")


def written_files(line):
    """Files a line writes by redirection or tee, whether or not the line can be judged."""
    return [a or b for a, b in re.findall(r"(?<![0-9&])>{1,2}\s*['\"]?([\w./~-]+)|\btee\s+(?:-a\s+)?([\w./~-]+)", line)
            if (a or b) != "/dev/null"]
