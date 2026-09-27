"""Authoritative ASHER design tokens shared by native Qt and local web UI."""
from types import MappingProxyType

PALETTE = MappingProxyType({
    "canvas": "#090d16", "surface": "#111726", "elevated": "#1a2236",
    "accent": "#38bdf8", "secondary": "#94a3b8", "primary": "#f8fafc", "danger": "#ef4444",
})
FONT_FAMILY = '"Segoe UI Variable Text", "Segoe UI", sans-serif'
MONOSPACE_FAMILY = '"Consolas", "Cascadia Code", monospace'
TYPE_SIZES = MappingProxyType({"metadata": 11, "body": 13, "card_header": 16, "page_title": 22})
SPACING = (4, 8, 12, 16, 24)
RADII = MappingProxyType({"control": 10, "card": 14})


def web_tokens() -> dict[str, str]:
    """CSS custom properties sent through the existing presentation bridge."""
    tokens = {f"--{name}": value for name, value in PALETTE.items()}
    tokens.update({"--font-family": FONT_FAMILY, "--font-mono": MONOSPACE_FAMILY})
    tokens.update({f"--font-{name.replace('_', '-')}": f"{value}px" for name, value in TYPE_SIZES.items()})
    tokens.update({f"--space-{value}": f"{value}px" for value in SPACING})
    tokens.update({f"--radius-{name}": f"{value}px" for name, value in RADII.items()})
    return tokens


def css_variables() -> str:
    """Generate the static :root fallback used before the bridge connects."""
    return ":root {\n" + "".join(f"    {key}: {value};\n" for key, value in web_tokens().items()) + "}\n"
