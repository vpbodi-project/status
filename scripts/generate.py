"""Render a weighted development status card as a PNG."""
from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont
from project import apply_project, fetch_items, prepare_project

ROOT = Path(__file__).resolve().parents[1]
FONT_DIR = ROOT / "assets" / "fonts"
DEFAULT_COLORS = {
    "background": "#15121f", "border": "#30283e", "text": "#e8d9ff",
    "muted": "#b9abc9", "accent": "#b184f5", "track": "#30283e",
    "divider": "#30283e",
}
DEFAULT_TEXT = {
    "title": "Development Status", "stage": "", "overall_label": "Overall project progress",
    "target": "", "target_label": "Target:", "footer": "Auto-generated",
}
WIDTH = 720
SCALE = 2


def number(value, field, minimum, maximum):
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"{field} must be a number")
    result = Decimal(str(value))
    if not result.is_finite() or not minimum <= result <= maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}")
    return result


def string(value, field, required=False, limit=180):
    if not isinstance(value, str) or len(value) > limit or any(ord(c) < 32 for c in value):
        raise ValueError(f"{field} must be a single-line string of at most {limit} characters")
    if required and not value.strip():
        raise ValueError(f"{field} must not be empty")
    return value.strip()


def validate(raw):
    if not isinstance(raw, dict):
        raise ValueError("configuration must be a JSON object")
    config = {k: string(raw.get(k, v), k, k in ("title", "overall_label"))
              for k, v in DEFAULT_TEXT.items()}
    colors = raw.get("colors", {})
    if not isinstance(colors, dict):
        raise ValueError("colors must be an object")
    config["colors"] = {}
    for key, default in DEFAULT_COLORS.items():
        value = colors.get(key, default)
        if key in ("background", "border") and isinstance(value, str) and value.lower() == "transparent":
            config["colors"][key] = None
            continue
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError(f"colors.{key} must have format #RRGGBB")
        config["colors"][key] = value
    components = raw.get("components")
    if not isinstance(components, list) or not 1 <= len(components) <= 50:
        raise ValueError("components must contain between 1 and 50 entries")
    config["components"] = []
    for i, item in enumerate(components):
        if not isinstance(item, dict):
            raise ValueError(f"components[{i}] must be an object")
        prefix = f"components[{i}]"
        entry = {
            "name": string(item.get("name"), f"{prefix}.name", True),
            "progress": number(item.get("progress"), f"{prefix}.progress", 0, 100),
            "weight": number(item.get("weight"), f"{prefix}.weight", 0, 1_000_000),
        }
        if "done" in item or "total" in item:
            completed, total = item.get("done"), item.get("total")
            if type(completed) is not int or type(total) is not int or not 0 <= completed <= total <= 1_000_000:
                raise ValueError(f"{prefix}: expected integers 0 <= done <= total <= 1000000")
            entry.update(done=completed, total=total)
        config["components"].append(entry)
    if not sum(c["weight"] for c in config["components"]):
        raise ValueError("at least one component must have a positive weight")
    return config


def overall_progress(components):
    return sum(c["progress"] * c["weight"] for c in components) / sum(
        c["weight"] for c in components
    )


def percent(value):
    return f"{Decimal(value).quantize(Decimal('1'), rounding=ROUND_HALF_UP)}%"


def font(size, bold=False):
    return ImageFont.truetype(str(FONT_DIR / ("Inter_700Bold.ttf" if bold else "Inter_400Regular.ttf")),
                              size * SCALE)


def wrap(text, face, max_width):
    """Wrap even single long tokens so custom labels cannot overlap bars."""
    lines = []
    line = ""
    for word in text.split():
        trial = f"{line} {word}" if line else word
        if face.getlength(trial) <= max_width * SCALE:
            line = trial
            continue
        if line:
            lines.append(line)
        line = ""
        for char in word:
            if line and face.getlength(line + char) > max_width * SCALE:
                lines.append(line)
                line = ""
            line += char
    if line:
        lines.append(line)
    return lines


def render(config):
    colors = config["colors"]
    total = overall_progress(config["components"])
    faces = {"title": font(25, True), "stage": font(13, True),
             "caption": font(15), "number": font(36, True),
             "label": font(17), "value": font(15), "footer": font(14)}
    left, right = 28, WIDTH - 28
    stage_width = 170 if config["stage"] else 0
    title_lines = wrap(config["title"], faces["title"], right-left-stage_width-(16 if stage_width else 0))
    stage_lines = wrap(config["stage"], faces["stage"], stage_width) if stage_width else []
    header_height = max(len(title_lines)*33, len(stage_lines)*19)
    caption_lines = wrap(config["overall_label"], faces["caption"], right-left)
    # Each milestone row shows its label on the left and counts/percentage on
    # the right, with a full-width progress bar below.
    counts = [f'{c["done"]}/{c["total"]}' if "done" in c else "" for c in config["components"]]
    count_width = max((faces["caption"].getlength(t)/SCALE for t in counts), default=0)
    count_width = max(0, count_width)
    label_width = right-left-65-(count_width+20 if count_width else 0)
    rows = [(c, wrap(c["name"], faces["label"], label_width), count)
            for c, count in zip(config["components"], counts)]
    row_heights = [max(55, len(lines)*23+32) for _, lines, _ in rows]
    target = " ".join(x for x in (config["target_label"], config["target"]) if x) if config["target"] else ""
    footer_width = 205 if config["footer"] else 0
    target_lines = wrap(target, faces["footer"], right-left-footer_width-(18 if footer_width else 0))
    footer_lines = wrap(config["footer"], faces["footer"], footer_width) if footer_width else []
    footer_height = max(len(target_lines), len(footer_lines))*20
    y0 = 25
    caption_y = y0 + header_height + 24
    number_y = caption_y + len(caption_lines)*20 + 6
    bar_y = number_y + 51
    line_y = bar_y + 33
    rows_y = line_y + 9
    footer_line_y = rows_y + sum(row_heights) + 9
    footer_y = footer_line_y + 19
    height = (footer_y + footer_height + 22) if footer_height else (footer_line_y + 10)

    image = Image.new("RGBA", (WIDTH*SCALE, height*SCALE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def xy(x, y):
        return (round(x*SCALE), round(y*SCALE))

    def rounded(x, y, w, h, color, radius, outline=None):
        if w <= 0 or h <= 0:
            return
        draw.rounded_rectangle((*xy(x, y), *xy(x+w-1/SCALE, y+h-1/SCALE)),
                               radius=round(min(radius, h/2, w/2)*SCALE),
                               fill=color, outline=outline, width=SCALE)

    def lines_at(x, y, lines, face, color, spacing, right_align=False):
        for i, line in enumerate(lines):
            draw.text(xy(x, y+i*spacing), line, font=face, fill=color,
                      anchor="rt" if right_align else "lt")

    def divider(y):
        draw.line((*xy(left,y), *xy(right,y)), fill=colors["divider"], width=SCALE)

    def progress_bar(x, y, w, h, value):
        rounded(x,y,w,h,colors["track"],h/2)
        filled = w * float(value) / 100
        if filled >= 1/SCALE:
            rounded(x,y,filled,h,colors["accent"],h/2)

    if colors["background"] is not None or colors["border"] is not None:
        rounded(1,1,WIDTH-2,height-2,colors["background"],18,colors["border"])
    lines_at(left,y0,title_lines,faces["title"],colors["text"],33)
    lines_at(right,y0+7,stage_lines,faces["stage"],colors["accent"],19,True)
    lines_at(left,caption_y,caption_lines,faces["caption"],colors["muted"],20)
    lines_at(left,number_y,[percent(total)],faces["number"],colors["accent"],45)
    progress_bar(left,bar_y,right-left,12,total)
    divider(line_y)
    y = rows_y
    for (component, label_lines, count), row_h in zip(rows,row_heights):
        lines_at(left,y+5,label_lines,faces["label"],colors["text"],23)
        if count:
            lines_at(right-64,y+7,[count],faces["caption"],colors["muted"],20,True)
        lines_at(right,y+7,[percent(component["progress"])],
                 faces["value"],colors["text"],20,True)
        progress_bar(left,y+len(label_lines)*23+12,right-left,7,component["progress"])
        y += row_h
    if footer_height:
        divider(footer_line_y)
        lines_at(left,footer_y,target_lines,faces["footer"],colors["muted"],20)
        lines_at(right,footer_y,footer_lines,faces["footer"],colors["muted"],20,True)
    return image


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT/"status.json")
    parser.add_argument("--output", type=Path, default=ROOT/"output/status.png")
    parser.add_argument("--both", action="store_true", help="Also generate a light-theme PNG")
    args = parser.parse_args()
    try:
        raw = json.loads(args.config.read_text(encoding="utf-8"), parse_float=Decimal)
        if isinstance(raw, dict) and "project" in raw:
            raw = apply_project(raw, fetch_items(prepare_project(raw)))
        config = validate(raw)
        image = render(config)
        light = None
        if args.both:
            overrides = raw.get("light_colors", {})
            if not isinstance(overrides, dict):
                raise ValueError("light_colors must be an object")
            light = render(validate({**raw, "colors": {**raw.get("colors", {}), **overrides}}))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        image.save(args.output, format="PNG", optimize=True)
        if light is not None:
            light_path = args.output.with_name(args.output.stem + "-light.png")
            light.save(light_path, format="PNG", optimize=True)
        print(f"Generated {args.output} ({image.width} × {image.height}; "
              f"{percent(overall_progress(config['components']))})")
    except (OSError, ValueError, ArithmeticError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
