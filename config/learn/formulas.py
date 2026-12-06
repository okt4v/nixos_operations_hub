"""Formulas and Claude's markdown as text: for the terminal (`pretty`, plain Unicode) and for the window
(`markup`, Pango markup with real superscripts). No imports from the rest of learn: the window uses it too."""

import html
import re

UP, DOWN, END = "\ue000", "\ue001", "\ue002"  # superscript, subscript, end: private characters until the text is escaped
SUPS, SUBS = "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿˣⁱᵃᵏ", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₙₓᵢₐₖ"
SUP = str.maketrans("0123456789+-=()nxiak", SUPS)
SUB = str.maketrans("0123456789+-=()nxiak", SUBS)
SYMS = {"cdot": "·", "times": "×", "div": "÷", "pm": "±", "mp": "∓", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥",
        "neq": "≠", "ne": "≠", "approx": "≈", "equiv": "≡", "infty": "∞", "to": "→", "rightarrow": "→", "Rightarrow": "⇒",
        "Leftrightarrow": "⇔", "iff": "⇔", "implies": "⇒", "in": "∈", "notin": "∉", "subset": "⊂", "subseteq": "⊆",
        "cup": "∪", "cap": "∩", "emptyset": "∅", "forall": "∀", "exists": "∃", "int": "∫", "sum": "Σ", "prod": "Π",
        "partial": "∂", "nabla": "∇", "Delta": "Δ", "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ",
        "epsilon": "ε", "varepsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ", "sigma": "σ",
        "Sigma": "Σ", "tau": "τ", "phi": "φ", "varphi": "φ", "omega": "ω", "Omega": "Ω", "Phi": "Φ", "chi": "χ",
        "circ": "∘", "degree": "°", "ldots": "…", "dots": "…", "cdots": "⋯", "quad": "  ", "qquad": "    ",
        "neg": "¬", "land": "∧", "lor": "∨", "perp": "⊥", "angle": "∠", "parallel": "∥", "sim": "∼", "propto": "∝",
        "ll": "≪", "gg": "≫", "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉", "mid": "|", "ln": "ln", "lbrace": "{", "rbrace": "}",
        "Longrightarrow": "⇒", "longrightarrow": "→", "leftarrow": "←", "mapsto": "↦", "star": "⋆", "bullet": "•", "eta": "η", "kappa": "κ", "nu": "ν",
        "psi": "ψ", "Psi": "Ψ", "xi": "ξ", "zeta": "ζ", "Gamma": "Γ", "Lambda": "Λ", "Theta": "Θ", "ell": "ℓ", "boxed": ""}
OVER = {"bar": "\u0304", "overline": "\u0304", "vec": "\u20d7", "hat": "\u0302", "tilde": "\u0303"}  # written over one letter
BB = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ"}
SKIP = ("left", "right", "displaystyle", "limits", "big", "Big", "bigl", "bigr", "Bigl", "Bigr")


def _group(t, i):
    """The {…} group or the single token at t[i:]; returns (its text, where it ends)."""
    if i < len(t) and t[i] == "{":
        depth = 0
        for j in range(i, len(t)):
            depth += (t[j] == "{") - (t[j] == "}")
            if depth == 0:
                return t[i + 1:j], j + 1
        return t[i + 1:], len(t)
    if i < len(t) and t[i] == "\\":
        m = re.match(r"\\[A-Za-z]+", t[i:])
        if m:
            return m.group(0), i + len(m.group(0))
    return t[i:i + 1], i + 1


def _paren(x):
    return x if re.fullmatch(r"[\w.·√" + SUPS + "]+", x) else f"({x})"


def _conv(t, rich=False):
    out, i = [], 0
    while i < len(t):
        ch = t[i]
        m = re.match(r"\\[dt]?frac(?![a-z])", t[i:])
        if m:
            a, i = _group(t, i + len(m.group(0)))
            b, i = _group(t, i)
            a, b = _conv(a, rich), _conv(b, rich)
            if rich and re.fullmatch(r"\w{1,3}", a) and re.fullmatch(r"\w{1,3}", b):
                out.append(f"{UP}{a}{END}⁄{DOWN}{b}{END}")  # a small one as a real fraction
            else:
                x = f"{_paren(a)}/{_paren(b)}"
                out.append(f"({x})" if re.match(r"\s*([A-Za-z(]|\\(pi|alpha|beta|lambda|mu|sigma|sqrt|left))", t[i:]) else x)  # (4/3)π
        elif t.startswith("\\sqrt", i):
            a, i = _group(t, i + 5)
            a = _conv(a, rich)
            out.append(f"√{_paren(a)}")
        elif (m := re.match(r"\\(bar|overline|vec|hat|tilde)(?![a-z])\s*", t[i:])):
            a, i = _group(t, i + len(m.group(0)))
            a = _conv(a, rich)
            out.append(a + OVER[m.group(1)] if len(a) == 1 else a)
        elif (m := re.match(r"\\[dt]?binom(?![a-z])", t[i:])):
            a, i = _group(t, i + len(m.group(0)))
            b, i = _group(t, i)
            out.append(f"C({_conv(a, rich)}, {_conv(b, rich)})")
        elif t.startswith("\\mathbb", i):
            a, i = _group(t, i + 7)
            out.append(BB.get(a, a))
        elif re.match(r"\\(text|mathrm|mathbf|operatorname|mathit|textbf|textit|mathcal)(?![A-Za-z])", t[i:]):
            m = re.match(r"\\[a-z]+", t[i:])
            a, i = _group(t, i + len(m.group(0)))
            out.append(_conv(a, rich))
        elif ch in "^_":
            a, i = _group(t, i + 1)
            a = _conv(a, rich)
            if rich:
                out.append(f"{UP if ch == '^' else DOWN}{a}{END}")
                continue
            small = a.translate(SUP if ch == "^" else SUB)
            if all(c in SUPS + SUBS for c in small) and not any(c in SUPS + SUBS for c in a):
                out.append(small)
            else:
                out.append(ch + (a if re.fullmatch(r"\w+", a) else f"({a})"))
        elif ch == "\\":
            m = re.match(r"\\([A-Za-z]+|.)", t[i:])
            name = m.group(1)
            i += len(m.group(0))
            if name in SKIP:
                continue
            if name in (",", ";", ":", " "):
                out.append(" ")
            elif name == "!":
                pass
            elif name in ("{", "}", "%", "$", "&", "#"):
                out.append(name)
            elif name == "\\":
                out.append("; ")
            else:
                out.append(SYMS.get(name, name))
        elif ch in "{}":
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


# $$…$$, \\[…\\], \\(…\\), $…$. A single $ is maths only as in LaTeX: no space inside it, no digit after it ("$5 and $10" is money)
MATH = re.compile(r"\$\$(.+?)\$\$|\\\[(.+?)\\\]|\\\((.+?)\\\)|(?<![\\$])\$(?!\s)((?:[^$\\]|\\.)+?)(?<!\s)\$(?!\d)", re.S)
CODE = re.compile(r"(`[^`]+`)")
BARE = re.compile(r"(?<=[A-Za-z0-9)])\^(\{[^{}]+\}|[-−+]?\d+)")  # 10^7, cm^3 written without $


def _text(s, rich):
    """Text with its formulas turned into characters (code stays as it is)."""
    def plain(x):
        x = BARE.sub(lambda m: _conv("^{" + m.group(1).strip("{}") + "}", rich), x)
        return x.replace("\\$", "$")

    out = []
    for part in CODE.split(s or ""):
        if CODE.fullmatch(part):
            out.append(part)
            continue
        i = 0
        for m in MATH.finditer(part):
            body = next(g for g in m.groups() if g is not None)
            out += [plain(part[i:m.start()]), re.sub(r"  +", " ", _conv(body, rich)).strip()]
            i = m.end()
        out.append(plain(part[i:]))
    return "".join(out)


def pretty(s):
    """Formulas as plain Unicode, for the terminal (the phone page renders them with KaTeX)."""
    return _text(s, False) if s else s


def markup(s):
    """Formulas and markdown (headings, **bold**, *italics*, `code`, lists) as Pango markup."""
    out = []
    for ln in _text(str(s or ""), True).split("\n"):
        code = []

        def keep(m):
            code.append(m.group(1))
            return f"\ue003{len(code) - 1}\ue004"

        e = re.sub(r"`([^`]+)`", keep, html.escape(ln, quote=False))
        h = re.match(r"#{1,4}\s+(.*)", e)
        if h:
            e = f"<b>{h.group(1)}</b>"
        e = re.sub(r"^(\s*)[-*]\s+", r"\1• ", e)
        e = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e)
        e = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", e)
        e = re.sub("\ue003(\\d+)\ue004", lambda m: f"<tt>{code[int(m.group(1))]}</tt>", e)
        out.append(_tags(e))
    return "\n".join(out)


def _tags(e):
    """The private characters as <sup>/<sub>, always closed in order (they may be nested: e^{x^2})."""
    res, stack = [], []
    for ch in e:
        if ch in (UP, DOWN):
            stack.append("sup" if ch == UP else "sub")
            res.append(f"<{stack[-1]}>")
        elif ch == END:
            if stack:
                res.append(f"</{stack.pop()}>")
        else:
            res.append(ch)
    return "".join(res + [f"</{t}>" for t in reversed(stack)])
