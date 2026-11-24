"""Authoritative ASHER design tokens shared by native Qt and local web UI.

Cinematic obsidian glassmorphism palette with electric cyan accents.
"""
from types import MappingProxyType

PALETTE = MappingProxyType({
    "canvas": "#02050b",
    "surface": "#061224",
    "elevated": "#0c1e36",
    "accent": "#00e5ff",
    "accent_dim": "#00a3cc",
    "gold": "#ff9500",
    "gold_bright": "#ffb800",
    "secondary": "#8e9bb0",
    "primary": "#f8fafc",
    "danger": "#ff3344",
    "danger_text": "#ff6b7d",
    "positive": "#00ff88",
    "warning": "#ffb800",
})
FONT_FAMILY = '"Segoe UI Variable Text", "Segoe UI", sans-serif'
MONOSPACE_FAMILY = '"Consolas", "Cascadia Code", monospace'
TYPE_SIZES = MappingProxyType({"metadata": 11, "body": 13, "card_header": 16, "page_title": 22})
SPACING = (4, 8, 12, 16, 24)
RADII = MappingProxyType({"control": 10, "card": 14})


def web_tokens() -> dict[str, str]:
    """CSS custom properties sent through the existing presentation bridge."""
    tokens = {f"--{name.replace('_', '-')}": value for name, value in PALETTE.items()}
    tokens.update({"--font-family": FONT_FAMILY, "--font-mono": MONOSPACE_FAMILY})
    tokens.update({f"--font-{name.replace('_', '-')}": f"{value}px" for name, value in TYPE_SIZES.items()})
    tokens.update({f"--space-{value}": f"{value}px" for value in SPACING})
    tokens.update({f"--radius-{name}": f"{value}px" for name, value in RADII.items()})
    return tokens


def css_variables() -> str:
    """Generate the static :root fallback used before the bridge connects."""
    return ":root {\n" + "".join(f"    {key}: {value};\n" for key, value in web_tokens().items()) + "}\n"


def relative_luminance(color: str) -> float:
    """WCAG 2.2 sRGB relative luminance (opaque six-digit colors)."""
    channels = [int(color.lstrip('#')[i:i+2], 16) / 255 for i in (0, 2, 4)]
    linear = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in channels]
    return sum(value * weight for value, weight in zip(linear, (.2126, .7152, .0722)))


def contrast_ratio(foreground: str, background: str = PALETTE['canvas']) -> float:
    light, dark = sorted((relative_luminance(foreground), relative_luminance(background)), reverse=True)
    return (light + .05) / (dark + .05)


def accessible_text_color(color: str, background: str = PALETTE['canvas']) -> str:
    return color if contrast_ratio(color, background) >= 4.5 else PALETTE['secondary']
