"""Render an offline SVG of calibration and selective risk from a study report."""

import argparse
import json
from pathlib import Path

COLORS = ("#2455a4", "#007968", "#b05c03", "#a62b57")
LABELS = ("Serving", "Word + char", "Augmented", "Calibrated")


def render(report):
    width, height = 900, 420
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="Frozen v3 calibration and selective risk across four classifiers">',
        '<rect width="900" height="420" fill="white"/>',
        '<g font-family="system-ui,sans-serif" fill="#1f2937">',
    ]
    for offset, title, x_label, y_label in (
        (55, "Calibration", "Mean top-class probability", "Empirical accuracy"),
        (500, "Selective risk", "Coverage", "Accepted error rate"),
    ):
        parts.append(
            f'<text x="{offset}" y="32" font-size="21">{title} · 27 frozen synthetic prompts</text>'
        )
        for j in range(6):
            x, y = offset + 64 * j, 330 - 54 * j
            parts.extend(
                [
                    f'<path d="M{x} 60V330 M{offset} {y}h320" stroke="#dbe0e8"/>',
                    f'<text x="{x}" y="349" text-anchor="middle" font-size="12">{j / 5:g}</text>',
                    f'<text x="{offset - 8}" y="{y + 4}" text-anchor="end" font-size="12">{j / 5:g}</text>',
                ]
            )
        parts.extend(
            [
                f'<text x="{offset + 160}" y="368" text-anchor="middle" font-size="14">{x_label}</text>',
                f'<text x="{offset - 35}" y="195" transform="rotate(-90 {offset - 35} 195)" text-anchor="middle" font-size="14">{y_label}</text>',
            ]
        )
    parts.append('<path d="M55 330L375 60" stroke="#64748b" stroke-dasharray="6 4"/>')
    for index, ((_, model), color, label) in enumerate(
        zip(report["results"].items(), COLORS, LABELS)
    ):
        data = model["frozen_v3"]
        for point in data["calibration"]:
            x, y = 55 + 320 * point["confidence"], 330 - 270 * point["accuracy"]
            parts.append(
                f'<circle cx="{x}" cy="{y}" r="{3 + point["n"] ** 0.5}" fill="{color}" fill-opacity=".7"/>'
            )
        points = sorted(
            {
                item["coverage"]: item["risk"]
                for item in data["risk_coverage"]
                if item["risk"] is not None
            }.items()
        )
        coords = " ".join(f"{500 + 320 * x},{330 - 270 * y}" for x, y in points)
        parts.append(
            f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"/>'
        )
        parts.append(
            f'<text x="{55 + index * 205}" y="401" fill="{color}" font-size="15">{label}</text>'
        )
    return "\n".join(parts + ["</g></svg>"]) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf8") as file:
        file.write(render(json.loads(args.report.read_text(encoding="utf8"))))
