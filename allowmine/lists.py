"""Allow-lists shipped by open-source harnesses, ported to judge one simple command (token tuple).

Each port keeps the upstream decision for POSIX commands; places where a port is simpler are marked, and always
refuse more than upstream, never less.
  codex : openai/codex is_safe_command.rs at 42c80385 (2026-05-29); upstream removed the file on 2026-08-20
  crush : charmbracelet/crush internal/agent/tools/safe.go at cac8b605 (2026-12-26)
  qwen  : QwenLM/qwen-code shellReadOnlyChecker.ts at c147580e (2026-12-27)
  roo   : RooCodeInc/Roo-Code default roo-cline.allowedCommands at b867ec91 (2026-05-15)
Modified from these sources and kept under their licenses, not MIT: see THIRD_PARTY.md.
"""
import re


def _any(args, exact=(), prefixes=()):
    return any(a in exact or any(a.startswith(p) for p in prefixes) for a in args)


CODEX = set("cat cd cut echo expr false grep head id ls nl paste pwd rev seq stat tail tr true uname uniq wc which whoami numfmt tac".split())


def codex(c):
    p, a = c[0].rsplit("/", 1)[-1], c[1:]
    if p in CODEX: return True
    if p == "base64": return not _any(a, ("-o", "--output"), ("--output=", "-o"))
    if p == "find": return not _any(a, ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fls", "-fprint", "-fprint0", "-fprintf"))
    if p == "rg": return not _any(a, ("--pre", "--hostname-bin", "--search-zip", "-z"), ("--pre=", "--hostname-bin="))
    if p == "sed": return len(c) <= 4 and len(c) >= 3 and c[1] == "-n" and bool(re.fullmatch(r"(\d+,)?\d+p", c[2]))
    if p == "git" and a:   # simpler: any global option before the subcommand is refused
        sub, r = a[0], a[1:]
        if sub not in ("status", "log", "diff", "show", "branch"): return False
        if _any(r, ("--output", "--ext-diff", "--textconv", "--exec"), ("--output=", "--exec=")): return False
        if sub == "branch":
            return all(x in ("--list", "-l", "--show-current", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose") or x.startswith("--format=") for x in r)
        return True
    return False


CRUSH_ANY = set("cal df du echo free groups id ls ps top type uname uptime whatis whereis which".split())
CRUSH_GIT = {k: set() for k in "blame describe diff grep log ls-files rev-parse shortlog show status".split()}
CRUSH_DENY = {"--ext-diff", "--textconv", "--open-files-in-pager", "-O", "--output", "--output-indicator-new", "--upload-pack", "--receive-pack",
              "--exec", "--submodule", "--show-signature"}
CRUSH_GIT.update(blame={"--contents", "--ignore-revs-file", "-S"}, diff={"--no-index"}, grep={"--no-index", "-f"})


def crush(c):
    p, a = c[0], c[1:]
    name = [x.split("=", 1)[0] for x in a if x.startswith("-")]
    ops = [x for x in a if not x.startswith("-")]
    if p in CRUSH_ANY: return True
    if p in ("pwd", "whoami"): return not ops
    if p == "date": return not any(x == "--" or "--set".startswith(x) or "--file".startswith(x) if x.startswith("--") else set(x[1:]) & {"s", "f"} for x in name)
    if p == "hostname": return not ops and set(name) <= {"-a", "-A", "-d", "-f", "-i", "-I", "-s", "-y"}
    if p == "env": return not a
    if p == "git" and a:
        sub, r = a[0], [x.split("=", 1)[0] for x in a[1:] if x.startswith("-")]
        rest = [x for x in a[1:] if not x.startswith("-")]
        if sub in CRUSH_GIT:
            # as upstream's flagDenied: a long flag is refused if a denied flag starts with it, a short one if any of its letters is denied
            deny = CRUSH_DENY | CRUSH_GIT[sub]
            if any(any(d.startswith(x) for d in deny) if x.startswith("--") else x in deny or any("-" + q in deny for q in y[1:])
                   for x, y in zip(r, [y for y in a[1:] if y.startswith("-")])): return False
            if any(re.search(r"%[-+ ]?G|signature", x) for x in a[1:] if x.startswith("--")): return False
            return not (sub == "diff" and any(x.startswith(("/", "..", "~")) for x in rest))
        if sub == "branch":
            if set(r) <= {"-l", "--list", "-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--show-current", "--format", "--sort"} and not rest: return True
            return bool(r) and set(r) <= {"--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}
        if sub == "tag":
            if set(r) <= {"-l", "--list", "-n", "--contains", "--no-contains", "--merged", "--no-merged", "--points-at", "--format", "--sort"} and not rest: return True
            return bool(r) and set(r) <= {"--contains", "--no-contains", "--merged", "--no-merged", "--points-at"}
        if sub == "remote":
            return (not rest and set(r) <= {"-v", "--verbose"}) or rest[:1] == ["get-url"] or (rest[:1] == ["show"] and set(r) == {"-n"})
        if sub == "config": return bool(r) and set(r) <= {"--get", "--get-all", "--list", "-l"}
    return False


QWEN = set("awk basename cat cd column cut df dirname du echo find git grep head ls ps pwd sed stat tail wc which where whoami".split())
QWEN_GIT = set("blame branch cat-file diff grep log ls-files remote rev-parse show status describe".split())


def qwen(c):
    p, a = c[0], c[1:]
    if p not in QWEN: return False
    if p in ("awk", "find", "git", "sed") and any(not x or re.search(r"\{[^{}]*(,|\.\.)[^{}]*\}", x) for x in a): return False
    if p == "find":
        if a and a[-1].startswith("-"): return False
        return not _any([x.lower() for x in a], ("-delete", "-exec", "-execdir", "-ok", "-okdir"), ("-fls", "-fprint"))
    if p == "sed":   # simpler: only -n/-E/-r style options, and scripts made of addresses with p, d, q or =
        o = [x for x in a if x.startswith("-")]; s = [x for x in a if not x.startswith("-")]
        return all(re.fullmatch(r"-[nErsuz]|--quiet|--silent", x) for x in o) and bool(s) and bool(re.fullmatch(r"\s*[\d$, ]*[pdq=](;\s*[\d$, ]*[pdq=])*\s*", s[0]))
    if p == "awk":   # simpler: any redirection, pipe, call to system/close/getline or environment use is refused
        return not any(x.startswith("-") and not x.startswith("-F") for x in a) and not re.search(r"system|close|getline|ENVIRON|SYMTAB|[>|]", " ".join(a))
    if p == "ps": return not any("e" in x.lstrip("-") and not x.startswith("-") or "E" in x for x in a)
    if p == "git":
        if not a: return True
        if a[0].startswith("-"): return a[0] == "--version" or a == ("--help",)
        sub, r = a[0].lower(), a[1:]
        if sub not in QWEN_GIT: return False
        o = r[:r.index("--")] if "--" in r else r
        if any(re.search(r"^--(ext-diff|filters|show-signature|textconv|open-files-in-pager)(=|$)|%G[?GKFPST]", x) or re.match(r"^--(help|version)$", x, re.I) for x in o): return False
        if sub == "grep" and any(x.startswith("-O") for x in o): return False
        if sub == "remote":
            f = next((x for x in r if not x.startswith("-")), None)
            return f in (None, "get-url")
        if sub == "branch": return r in ((), ("--list",))
        if sub in ("blame", "diff", "log", "show"): return not any(re.match(r"^--output(=|$)", x) for x in o)
        return True
    return True


def roo(c):
    return c[0] == "git" and len(c) > 1 and c[1].startswith(("log", "diff", "show"))   # upstream matches a string prefix


PORTS = {"roo": roo, "crush": crush, "qwen": qwen, "codex": codex}


# Programs whose arguments are themselves code: `codeRunners` in the same Crush file, verbatim
CODE_RUNNERS = set("""sh bash zsh dash ksh mksh csh tcsh fish pwsh powershell cmd busybox eval exec source . command builtin trap
python python2 python3 pypy pypy3 node nodejs deno bun ruby irb perl php lua luajit tclsh osascript java jshell groovy scala kotlin R
rscript julia awk gawk mawk nawk sed jq go cargo dotnet swift npm npx pnpm pnpx yarn uv uvx pip pip3 pipx poetry bundle rake gradle
gradlew mvn make gmake just task ninja cmake xargs find parallel watch time sudo doas su ssh env nohup nice timeout strace ltrace gdb
script flock chroot nsenter unshare setsid stdbuf systemd-run docker podman kubectl""".lower().split())
# our additions: installers it omits, and tools that load the project's code or configuration as code
CODE_RUNNERS |= set("conda mamba apt apt-get easy_install pipenv brew gem dpkg coverage sphinx-build django-admin pre-commit gcc g++ cc clang".split())


def runs_code_by_argument(p):
    p = p.rsplit("/", 1)[-1].lower()
    return p in CODE_RUNNERS or p.rstrip("0123456789.-") in CODE_RUNNERS
