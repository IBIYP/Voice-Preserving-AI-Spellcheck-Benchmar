"""Generate current v0.4 charts from saved H-suite artifacts."""

import html
import json
import math
from pathlib import Path


ROOT = Path(__file__).parent
RESULTS_PATH = ROOT / "raw_results" / "blind_4pillars_eval_run_v4.json"
PAIRED_RESULTS_PATH = ROOT / "raw_results" / "h_suite_locale_eval_v1.json"
QUALITY_HISTORY_PATH = ROOT / "raw_results" / "quality_history.json"
WEEKLY_HISTORY_PATH = ROOT / "raw_results" / "h_suite_weekly_history.json"
ASSETS = ROOT / "assets"

CURRENT_ENGINE_COLORS = {
    "BCorrect (FMM)": "#F08060",
    "LanguageTool API": "#58C4DC",
    "TextGears API": "#3FB950",
    "DeepL Write": "#4F8BFF",
    "Sapling Grammar Checker": "#E9DFA9",
    "JSpell Free Web Checker": "#BC8CFF",
    "Grammarly Free Grammar Checker": "#F778BA",
}

EXTRA_ENGINE_COLORS = {
    "LanguageTool (Web)": "#58C4DC",
    "JSpell Cloud Spell Check API": "#BC8CFF",
}

# Per-engine line texture and marker shape so series stay distinguishable in
# greyscale or for readers with colour-vision differences. Every shape is
# fillable so filled (retested) and hollow (anchor-only) markers stay distinct.
ENGINE_LINE_STYLES = {
    "BCorrect (FMM)": {"dash": "", "marker": "square"},
    "LanguageTool API": {"dash": "3 3", "marker": "circle"},
    "TextGears API": {"dash": "6 3", "marker": "triangle"},
    "DeepL Write": {"dash": "9 3 2 3", "marker": "diamond"},
    "JSpell Free Web Checker": {"dash": "2 3", "marker": "inv_triangle"},
    "Sapling Grammar Checker": {"dash": "5 3", "marker": "square"},
    "Grammarly Free Grammar Checker": {"dash": "3 2 1 2", "marker": "circle"},
}

ENGINE_STYLE_ALIASES = {
    "LanguageTool (Web)": "LanguageTool API",
    "JSpell Cloud Spell Check API": "JSpell Free Web Checker",
}

DEFAULT_LINE_STYLE = {"dash": "4 3", "marker": "circle"}


def _engine_line_style(engine):
    return ENGINE_LINE_STYLES.get(
        ENGINE_STYLE_ALIASES.get(engine, engine), DEFAULT_LINE_STYLE
    )


def _marker_svg(shape, x, y, color, filled, size=4.6, opacity=None):
    opacity_attr = f' opacity="{opacity}"' if opacity is not None else ""
    fill = color if filled else "#0d1117"
    stroke = "#0d1117" if filled else color
    stroke_w = "1.3" if filled else "1.9"
    if shape == "square":
        return (
            f'<rect x="{x - size:g}" y="{y - size:g}" width="{2 * size:g}" '
            f'height="{2 * size:g}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{stroke_w}"{opacity_attr}/>'
        )
    if shape == "triangle":
        return (
            f'<polygon points="{x:g},{y - size - 1:g} {x - size - 0.5:g},{y + size:g} '
            f'{x + size + 0.5:g},{y + size:g}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{stroke_w}"{opacity_attr}/>'
        )
    if shape == "inv_triangle":
        return (
            f'<polygon points="{x:g},{y + size + 1:g} {x - size - 0.5:g},{y - size:g} '
            f'{x + size + 0.5:g},{y - size:g}" fill="{fill}" stroke="{stroke}" '
            f'stroke-width="{stroke_w}"{opacity_attr}/>'
        )
    if shape == "diamond":
        return (
            f'<polygon points="{x:g},{y - size - 1:g} {x + size + 0.5:g},{y:g} '
            f'{x:g},{y + size + 1:g} {x - size - 0.5:g},{y:g}" fill="{fill}" '
            f'stroke="{stroke}" stroke-width="{stroke_w}"{opacity_attr}/>'
        )
    return (
        f'<circle cx="{x:g}" cy="{y:g}" r="{size:g}" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="{stroke_w}"{opacity_attr}/>'
    )



def _validate_engine_roster(scores, source, expected_engines):
    if set(scores) != set(expected_engines):
        missing = sorted(set(expected_engines) - set(scores))
        unexpected = sorted(set(scores) - set(expected_engines))
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if unexpected:
            details.append("unexpected: " + ", ".join(unexpected))
        raise ValueError(f"{source} competitor roster mismatch ({'; '.join(details)})")




def _load_results():
    with RESULTS_PATH.open("r", encoding="utf-8") as file:
        results = json.load(file)
    if results["benchmark_metadata"].get("version") != "4.0":
        raise ValueError(f"{RESULTS_PATH} does not contain v4.0 results")
    summary = results["engine_summary"]
    _validate_engine_roster(summary, str(RESULTS_PATH), CURRENT_ENGINE_COLORS)
    return summary


def _load_paired_results():
    with PAIRED_RESULTS_PATH.open("r", encoding="utf-8") as file:
        results = json.load(file)
    if results["benchmark_metadata"].get("version") != "4.1-locale-paired":
        raise ValueError(f"{PAIRED_RESULTS_PATH} does not contain paired locale results")
    locale_results = results["locales"]
    if set(locale_results) != {"en-US", "en-GB"}:
        raise ValueError(f"{PAIRED_RESULTS_PATH} must contain en-US and en-GB")
    for locale, result in locale_results.items():
        _validate_engine_roster(
            result["engine_summary"],
            f"{PAIRED_RESULTS_PATH} ({locale})",
            CURRENT_ENGINE_COLORS,
        )
    return locale_results


def _load_quality_history():
    with QUALITY_HISTORY_PATH.open("r", encoding="utf-8") as file:
        history = json.load(file)
    if history.get("schema_version") not in (1, 2):
        raise ValueError(f"{QUALITY_HISTORY_PATH} has an unsupported schema version")
    snapshots = history.get("snapshots")
    if not isinstance(snapshots, list) or not snapshots:
        raise ValueError(f"{QUALITY_HISTORY_PATH} must contain measured snapshots")

    loaded = []
    seen_ids = set()
    required_fields = {
        "id",
        "release",
        "artifact",
        "result_version",
        "score_field",
        "metric",
        "methodology",
    }
    for snapshot in snapshots:
        if not isinstance(snapshot, dict) or not required_fields.issubset(snapshot):
            raise ValueError(f"Invalid snapshot entry in {QUALITY_HISTORY_PATH}")
        if snapshot["id"] in seen_ids:
            raise ValueError(f"Duplicate snapshot id: {snapshot['id']}")
        seen_ids.add(snapshot["id"])
        artifact_path = (ROOT / snapshot["artifact"]).resolve()
        try:
            artifact_path.relative_to(ROOT.resolve())
        except ValueError as error:
            raise ValueError("Quality-history artifacts must be inside the repository") from error
        with artifact_path.open("r", encoding="utf-8") as file:
            artifact = json.load(file)
        metadata = artifact.get("benchmark_metadata", {})
        if metadata.get("version") != snapshot["result_version"]:
            raise ValueError(
                f"{artifact_path} does not contain version "
                f"{snapshot['result_version']}"
            )
        summary = artifact.get("engine_summary")
        if not isinstance(summary, dict) or not summary:
            raise ValueError(f"{artifact_path} has no engine summary")
        if history["schema_version"] == 2:
            pillar_fields = snapshot.get("pillar_fields")
            pillars = snapshot.get("pillars")
            if not isinstance(pillar_fields, dict) or not pillar_fields:
                raise ValueError(
                    f"{snapshot['id']} has no artifact field mapping for its pillars"
                )
            if not isinstance(pillars, dict) or set(pillars) != set(summary):
                raise ValueError(
                    f"{snapshot['id']} pillar engine roster does not match "
                    f"{artifact_path}"
                )
            for engine, recorded_pillars in pillars.items():
                if (
                    not isinstance(recorded_pillars, dict)
                    or set(recorded_pillars) != set(pillar_fields)
                ):
                    raise ValueError(
                        f"{snapshot['id']} has invalid pillar fields for {engine}"
                    )
                for pillar, field_path in pillar_fields.items():
                    if not isinstance(field_path, str) or not field_path:
                        raise ValueError(
                            f"{snapshot['id']} has an invalid source for pillar {pillar}"
                        )
                    source_value = summary[engine]
                    for field in field_path.split("."):
                        if not isinstance(source_value, dict) or field not in source_value:
                            raise ValueError(
                                f"{snapshot['id']} source field {field_path} is missing "
                                f"for {engine}"
                            )
                        source_value = source_value[field]
                    if recorded_pillars[pillar] != source_value:
                        raise ValueError(
                            f"{snapshot['id']} pillar {pillar} for {engine} does not "
                            f"match {artifact_path}"
                        )
        scores = {}
        for engine, result in summary.items():
            score = result.get(snapshot["score_field"])
            if (
                isinstance(score, bool)
                or not isinstance(score, (int, float))
                or not 0 <= score <= 100
            ):
                raise ValueError(
                    f"Invalid {snapshot['score_field']} score for {engine} "
                    f"in {artifact_path}"
                )
            scores[engine] = score
        evaluation_date = metadata.get("eval_date")
        if not isinstance(evaluation_date, str) or not evaluation_date:
            raise ValueError(f"{artifact_path} has no evaluation date")
        loaded.append(
            {
                **snapshot,
                "evaluation_date": evaluation_date,
                "scores": scores,
            }
        )
    return loaded


def _start_svg(width, height, title, subtitle):
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        'style="background:#0d1117; font-family:-apple-system,BlinkMacSystemFont,'
        '\'Segoe UI\',Helvetica,Arial,sans-serif;">',
        f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" '
        'fill="none" stroke="#30363d" stroke-width="1"/>',
        f'<text x="{width / 2:g}" y="32" fill="#f0f6fc" font-size="18" '
        f'font-weight="700" text-anchor="middle">{html.escape(title)}</text>',
        f'<text x="{width / 2:g}" y="54" fill="#8b949e" font-size="13" '
        f'text-anchor="middle">{html.escape(subtitle)}</text>',
    ]


def _write_svg(filename, lines):
    lines.append("</svg>")
    (ASSETS / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Generated assets/{filename}")


def build_quality_chart(scores):
    if WEEKLY_HISTORY_PATH.exists():
        with WEEKLY_HISTORY_PATH.open("r", encoding="utf-8") as file:
            entries = json.load(file).get("entries", [])
        if entries:
            site_range = _format_count_range(entries, "quality_composite", "sites")
            _build_single_history_line_chart(
                "hybrid_score_comparison.svg",
                "QUALITY COMPOSITE OVER TIME (ALL COMPETITORS)",
                "v0.4 fixed anchor (left) separated from fresh 10-passage repeat batches (right) | 43.75% spelling, 31.25% grammar, 25% voice",
                "quality_composite",
                scores,
                entries,
                full_legend_names=True,
                tolerance_note=f"Typical tolerance: ~+/-5% ({site_range})",
            )
            return

    engines = sorted(
        scores.items(),
        key=lambda item: item[1]["quality_composite"],
        reverse=True,
    )
    height = 100 + len(engines) * 42 + 62
    svg = _start_svg(
        1200,
        height,
        "V0.4 H-SUITE QUALITY COMPOSITE",
        "Public benchmark release v0.4 (result artifact version 4.0); single-locale baseline",
    )
    x0, chart_width = 300, 760
    for pct in (0, 25, 50, 75, 100):
        x = x0 + chart_width * pct / 100
        svg.append(
            f'<line x1="{x:g}" y1="68" x2="{x:g}" y2="{height - 48}" '
            f'stroke="#30363d" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{height - 28}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{pct}%</text>'
        )
    for index, (engine, result) in enumerate(engines):
        y = 76 + index * 42
        score = result["quality_composite"]
        color = CURRENT_ENGINE_COLORS[engine]
        svg.append(
            f'<text x="288" y="{y + 17}" fill="{color}" font-size="11" '
            f'text-anchor="end">{html.escape(engine)}</text>'
        )
        svg.append(
            f'<rect x="{x0}" y="{y}" width="{chart_width * score / 100:.2f}" '
            f'height="24" fill="{color}" stroke="#f0f6fc" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x0 + chart_width * score / 100 + 8:.2f}" y="{y + 17}" '
            f'fill="#f0f6fc" font-size="11" font-weight="700">{score:.1f}%</text>'
        )
    svg.append(
        f'<text x="600" y="{height - 6}" fill="#8b949e" font-size="10" '
        'text-anchor="middle">Weights: spelling 43.75%, grammar 31.25%, voice 25% '
        '| November 14, 2026</text>'
    )
    _write_svg("hybrid_score_comparison.svg", svg)


def _wilson_ci_percent(hits, total, z=1.96):
    """Return (low_pct, high_pct, half_width_pct) for a 95% Wilson score interval."""
    if not total:
        return 0.0, 0.0, 0.0
    p = hits / total
    z2 = z * z
    denom = 1.0 + z2 / total
    center = (p + z2 / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + z2 / (4.0 * total)) / total)) / denom
    low = max(0.0, (center - margin) * 100.0)
    high = min(100.0, (center + margin) * 100.0)
    return low, high, (high - low) / 2.0


def _load_v04_passage_voice_margins():
    """Return (eval_date, {engine: 1.96 * SEM}) from the saved v0.4 artifact."""
    if not RESULTS_PATH.exists():
        return "November 14, 2026", {}
    with RESULTS_PATH.open("r", encoding="utf-8") as file:
        artifact = json.load(file)
    eval_date = artifact.get("benchmark_metadata", {}).get("eval_date", "November 14, 2026")
    per_engine = {}
    for passage in artifact.get("passages", []):
        for engine, entry in passage.get("scores", {}).items():
            metrics = entry.get("metrics", {}) if isinstance(entry, dict) else {}
            if "voice_preservation" in metrics:
                per_engine.setdefault(engine, []).append(float(metrics["voice_preservation"]))
    margins = {}
    for engine, values in per_engine.items():
        n = len(values)
        if n > 1:
            mean = sum(values) / n
            variance = sum((v - mean) ** 2 for v in values) / (n - 1)
            sem = math.sqrt(variance / n)
            margins[engine] = 1.96 * sem
        else:
            margins[engine] = 0.0
    return eval_date, margins


def build_pillars_chart(scores):
    engines = sorted(
        scores.items(),
        key=lambda item: item[1]["quality_composite"],
        reverse=True,
    )
    eval_date, voice_margins = _load_v04_passage_voice_margins()
    height = 152 + len(engines) * 54 + 48
    svg = _start_svg(
        1540,
        height,
        "V0.4 H-SUITE QUALITY PILLARS",
        f"Snapshot: {eval_date} | Single-locale baseline | Whiskers show 95% confidence intervals",
    )
    columns = [
        ("Spelling (n=49)", "spelling_accuracy", "spelling"),
        ("Grammar (n=12)", "grammar_accuracy", "grammar"),
        ("Voice (n=10)", "voice_preservation", "voice"),
    ]
    x_positions = [500, 860, 1220]
    for (label, _, _), x in zip(columns, x_positions):
        svg.append(
            f'<text x="{x}" y="88" fill="#f0f6fc" font-size="16" '
            f'font-weight="700" text-anchor="middle">{label}</text>'
        )
    for row, (engine, result) in enumerate(engines):
        y = 114 + row * 54
        color = CURRENT_ENGINE_COLORS[engine]
        svg.append(
            f'<text x="350" y="{y + 20}" fill="{color}" font-size="16" '
            f'text-anchor="end">{html.escape(engine)}</text>'
        )
        for (_, key, kind), x in zip(columns, x_positions):
            score = float(result[key])
            if kind == "spelling":
                hits = result.get("spelling_target_hits", round(score * 49 / 100))
                total = result.get("spelling_target_count", 49)
                low, high, half = _wilson_ci_percent(hits, total)
            elif kind == "grammar":
                hits = result.get("grammar_target_hits", round(score * 12 / 100))
                total = result.get("grammar_target_count", 12)
                low, high, half = _wilson_ci_percent(hits, total)
            else:
                half = voice_margins.get(engine, 0.0)
                low = max(0.0, score - half)
                high = min(100.0, score + half)

            bar_x = x - 110
            bar_w = 220
            svg.append(
                f'<rect x="{bar_x}" y="{y}" width="{bar_w}" height="28" '
                'fill="#161b22" stroke="#30363d" stroke-width="1"/>'
            )
            svg.append(
                f'<rect x="{bar_x}" y="{y}" width="{bar_w * score / 100:.2f}" '
                f'height="28" fill="{color}" opacity="0.72"/>'
            )
            # 95% confidence interval whisker overlay
            x_low = bar_x + bar_w * low / 100.0
            x_high = bar_x + bar_w * high / 100.0
            y_mid = y + 14
            svg.append(
                f'<line x1="{x_low:.2f}" y1="{y_mid}" x2="{x_high:.2f}" y2="{y_mid}" '
                'stroke="#f0f6fc" stroke-width="1.8" opacity="0.9"/>'
            )
            svg.append(
                f'<line x1="{x_low:.2f}" y1="{y_mid - 5}" x2="{x_low:.2f}" y2="{y_mid + 5}" '
                'stroke="#f0f6fc" stroke-width="1.8" opacity="0.9"/>'
            )
            svg.append(
                f'<line x1="{x_high:.2f}" y1="{y_mid - 5}" x2="{x_high:.2f}" y2="{y_mid + 5}" '
                'stroke="#f0f6fc" stroke-width="1.8" opacity="0.9"/>'
            )
            svg.append(
                f'<text x="{x + 118}" y="{y + 19}" fill="#f0f6fc" font-size="12.5" '
                f'font-weight="700">{score:.1f}% '
                f'<tspan fill="#8b949e" font-size="11" font-weight="400">&#177;{half:.1f}%</tspan></text>'
            )
    svg.append(
        f'<text x="770" y="{height - 10}" fill="#8b949e" font-size="12" '
        'text-anchor="middle">95% Wilson intervals for Spelling (n=49) &amp; Grammar (n=12); '
        '95% mean interval (&#177;1.96 SEM) across 10 passages for Voice | v4.0</text>'
    )
    _write_svg("pillars_breakdown.svg", svg)


def build_pillars_profile_chart(scores):
    """Parallel coordinates profile line chart across evaluation pillars.
    Draws a distinct line for each competitor across P1 (Spelling), P2 (Grammar),
    P3 (Voice), and P4 (Site Retention) showing distinct engineering tradeoffs.
    """
    width = 1200
    height = 540
    svg = _start_svg(
        width,
        height,
        "THE 4 EVALUATION PILLARS: ENGINE BREAKDOWN",
        "H-01 to H-10 | Voice scoring: lexical-marker-f1-v2 | November 14, 2026",
    )

    columns = [
        ("P1: Spelling", "spelling_accuracy", "43.75% weight", 240),
        ("P2: Grammar", "grammar_accuracy", "31.25% weight", 520),
        ("P3: Voice", "voice_preservation", "25.0% weight", 800),
        ("P4: Site Retention", "site_retention", "100% - Unapproved", 1040),
    ]

    y_top = 100
    y_bottom = 400
    y_range = y_bottom - y_top

    for pct in (0, 25, 50, 75, 100):
        y_line = y_bottom - (pct * y_range / 100)
        dash = ' stroke-dasharray="2 2"' if pct > 0 else ""
        svg.append(
            f'<line x1="120" y1="{y_line:g}" x2="1140" y2="{y_line:g}" '
            f'stroke="#30363d" stroke-width="1"{dash}/>'
        )
        svg.append(
            f'<text x="110" y="{y_line + 4:g}" fill="#8b949e" font-size="10" '
            f'text-anchor="end">{pct}%</text>'
        )

    for title, _, weight_subtext, x in columns:
        svg.append(
            f'<line x1="{x}" y1="{y_top}" x2="{x}" y2="{y_bottom}" '
            'stroke="#21262d" stroke-width="1" stroke-dasharray="3 3"/>'
        )
        svg.append(
            f'<text x="{x}" y="{y_bottom + 22}" fill="#f0f6fc" font-size="11" '
            f'font-weight="700" text-anchor="middle">{title}</text>'
        )
        svg.append(
            f'<text x="{x}" y="{y_bottom + 36}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">({weight_subtext})</text>'
        )

    engine_styles = {
        "BCorrect (FMM)": {"stroke": "#ffffff", "width": 3, "dash": "", "marker": "square_solid"},
        "DeepL Write": {"stroke": "#3B74E8", "width": 2, "dash": ' stroke-dasharray="2 3"', "marker": "square_open"},
        "TextGears API": {"stroke": "#3FB950", "width": 2, "dash": ' stroke-dasharray="6 3"', "marker": "square_solid"},
        "LanguageTool API": {"stroke": "#58C4DC", "width": 2, "dash": ' stroke-dasharray="6 3 2 3"', "marker": "square_open"},
        "Sapling Grammar Checker": {"stroke": "#E9DFA9", "width": 2, "dash": ' stroke-dasharray="4 2"', "marker": "square_solid"},
        "JSpell Free Web Checker": {"stroke": "#D47440", "width": 2, "dash": ' stroke-dasharray="2 4"', "marker": "square_open"},
        "Grammarly Free Grammar Checker": {"stroke": "#D8976F", "width": 2, "dash": ' stroke-dasharray="5 3"', "marker": "square_solid"},
    }

    for engine, style in engine_styles.items():
        if engine not in scores:
            continue
        data = scores[engine]
        points = []
        coords = []
        for _, key, _, x in columns:
            if key == "site_retention":
                diag = data.get("correction_site_diagnostic", {})
                rate = diag.get("unapproved_edit_rate")
                val = 100.0 - rate if rate is not None else 100.0
            else:
                val = data.get(key, 0.0)
            val = max(0.0, min(100.0, float(val)))
            y_pos = y_bottom - (val * y_range / 100.0)
            coords.append((x, y_pos, val))
            points.append(f"{x:g},{y_pos:g}")

        svg.append(
            f'<polyline points="{" ".join(points)}" fill="none" stroke="{style["stroke"]}" '
            f'stroke-width="{style["width"]}"{style["dash"]}/>'
        )

        for x, y_pos, _val in coords:
            fill = style["stroke"] if style["marker"] == "square_solid" else "#0d1117"
            svg.append(
                f'<rect x="{x - 4}" y="{y_pos - 4}" width="8" height="8" '
                f'fill="{fill}" stroke="{style["stroke"]}" stroke-width="1.5"/>'
            )

    svg.append(
        '<rect x="80" y="468" width="1040" height="66" fill="#161b22" '
        'stroke="#30363d" stroke-width="1"/>'
    )
    legend_engines = [e for e in engine_styles if e in scores]
    mid = (len(legend_engines) + 1) // 2
    legend_rows = (legend_engines[:mid], legend_engines[mid:])
    for row_index, row in enumerate(legend_rows):
        if not row:
            continue
        legend_spacing = 1040 / len(row)
        for i, engine in enumerate(row):
            style = engine_styles[engine]
            lx = 95 + i * legend_spacing
            ly = 490 + row_index * 24
            svg.append(
                f'<line x1="{lx}" y1="{ly}" x2="{lx + 18}" y2="{ly}" stroke="{style["stroke"]}" '
                f'stroke-width="{style["width"]}"{style["dash"]}/>'
            )
            fill = style["stroke"] if style["marker"] == "square_solid" else "#0d1117"
            svg.append(
                f'<rect x="{lx + 5}" y="{ly - 4}" width="8" height="8" fill="{fill}" '
                f'stroke="{style["stroke"]}" stroke-width="1.5"/>'
            )
            svg.append(
                f'<text x="{lx + 24}" y="{ly + 4}" fill="{style["stroke"]}" font-size="10">'
                f'{html.escape(engine)}</text>'
            )

    _write_svg("pillars_profile.svg", svg)


def build_diagnostic_chart(scores):
    has_missing_rate = any(
        result.get("correction_site_diagnostic", {}).get("unapproved_edit_rate") is None
        for result in scores.values()
    )
    if not has_missing_rate and WEEKLY_HISTORY_PATH.exists():
        with WEEKLY_HISTORY_PATH.open("r", encoding="utf-8") as file:
            entries = json.load(file).get("entries", [])
        if entries:
            site_range = _format_count_range(entries, "unapproved_edit_rate", "sites")
            _build_single_history_line_chart(
                "correction_site_diagnostic.svg",
                "UNAPPROVED EDIT RATE OVER TIME (LOWER IS BETTER)",
                "Share of marked correction sites changed to an unapproved edit | v0.4 anchor (left) vs. fresh repeat batches (right)",
                "unapproved_edit_rate",
                scores,
                entries,
                full_legend_names=True,
                tolerance_note=f"Typical tolerance: ~+/-5% ({site_range})",
                lower_is_better=True,
                preferred_y_max=50,
            )
            return

    engines = sorted(
        scores.items(),
        key=lambda item: (
            item[1]["correction_site_diagnostic"]["unapproved_edit_rate"] is None,
            item[1]["correction_site_diagnostic"]["unapproved_edit_rate"] or 0,
            item[0],
        ),
    )
    height = 100 + len(engines) * 42 + 65
    svg = _start_svg(
        1200,
        height,
        "V0.4 CORRECTION-SITE EDIT DIAGNOSTIC",
        "Single-locale baseline; lower is fewer unapproved edits; not a hallucination rate",
    )
    x0, chart_width, axis_max = 300, 660, 50
    for pct in (0, 10, 20, 30, 40, 50):
        x = x0 + chart_width * pct / axis_max
        svg.append(
            f'<line x1="{x:g}" y1="68" x2="{x:g}" y2="{height - 54}" '
            f'stroke="#30363d" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{height - 34}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{pct}%</text>'
        )
    for index, (engine, result) in enumerate(engines):
        y = 76 + index * 42
        diagnostic = result["correction_site_diagnostic"]
        rate = diagnostic["unapproved_edit_rate"]
        count = diagnostic["unapproved_edits"]
        applicable = diagnostic["applicable_sites"]
        color = CURRENT_ENGINE_COLORS[engine]
        svg.append(
            f'<text x="288" y="{y + 17}" fill="{color}" font-size="11" '
            f'text-anchor="end">{html.escape(engine)}</text>'
        )
        if rate is None:
            svg.append(
                f'<text x="{x0}" y="{y + 17}" fill="#8b949e" font-size="11">'
                f'n/a ({count}/{applicable})</text>'
            )
        else:
            width = chart_width * min(rate, axis_max) / axis_max
            svg.append(
                f'<rect x="{x0}" y="{y}" width="{width:.2f}" height="24" '
                f'fill="{color}" stroke="#f0f6fc" stroke-width="1"/>'
            )
            svg.append(
                f'<text x="{x0 + width + 8:.2f}" y="{y + 17}" fill="#f0f6fc" '
                f'font-size="11">{count}/{applicable} ({rate:.1f}%)</text>'
            )
    svg.append(
        f'<text x="600" y="{height - 9}" fill="#8b949e" font-size="10" '
        'text-anchor="middle">Shared rules across engines; only annotated spelling/grammar sites are examined</text>'
    )
    _write_svg("correction_site_diagnostic.svg", svg)


def build_latency_chart(scores):
    measured = sorted(
        (
            (engine, result["latency_ms"])
            for engine, result in scores.items()
            if result["latency_ms"] is not None
        ),
        key=lambda item: item[1],
    )
    unmeasured = [
        (engine, None)
        for engine, result in scores.items()
        if result["latency_ms"] is None
    ]
    rows = measured + unmeasured
    height = 100 + len(rows) * 42 + 50
    svg = _start_svg(
        1200,
        height,
        "V0.4 H-SUITE LATENCY",
        "Single-locale baseline; mean recorded REST timings; web-demo timing unavailable",
    )
    x0, chart_width, max_latency = 300, 700, 1400
    for ms in (0, 350, 700, 1050, 1400):
        x = x0 + chart_width * ms / max_latency
        svg.append(
            f'<line x1="{x:g}" y1="68" x2="{x:g}" y2="{height - 48}" '
            f'stroke="#30363d" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{height - 28}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{ms} ms</text>'
        )
    for index, (engine, latency) in enumerate(rows):
        y = 76 + index * 42
        color = CURRENT_ENGINE_COLORS[engine]
        svg.append(
            f'<text x="288" y="{y + 17}" fill="{color}" font-size="11" '
            f'text-anchor="end">{html.escape(engine)}</text>'
        )
        if latency is None:
            reason = (
                "n/a (web demo)"
                if CURRENT_ENGINE_COLORS[engine]
                and engine
                in {
                    "Grammarly Free Grammar Checker",
                    "Sapling Grammar Checker",
                    "JSpell Free Web Checker",
                }
                else "n/a (not recorded)"
            )
            svg.append(
                f'<text x="{x0}" y="{y + 17}" fill="#8b949e" '
                f'font-size="11">{reason}</text>'
            )
        else:
            width = chart_width * min(latency, max_latency) / max_latency
            samples = scores[engine].get("latency_samples")
            sample_label = f" ({samples} samples)" if samples is not None else ""
            svg.append(
                f'<rect x="{x0}" y="{y}" width="{width:.2f}" height="24" '
                f'fill="{color}" stroke="#f0f6fc" stroke-width="1"/>'
            )
            svg.append(
                f'<text x="{x0 + width + 8:.2f}" y="{y + 17}" fill="#f0f6fc" '
                f'font-size="11">~{latency:g} ms{sample_label}</text>'
            )
    svg.append(
        f'<text x="600" y="{height - 6}" fill="#8b949e" font-size="10" '
        'text-anchor="middle">Latency values are carried in the saved v4 H-suite artifact</text>'
    )
    _write_svg("latency_comparison.svg", svg)


def build_quality_history_chart(snapshots):
    engines = list(CURRENT_ENGINE_COLORS)
    for snapshot in snapshots:
        engines.extend(
            engine for engine in snapshot["scores"] if engine not in engines
        )
    panel_height = 42 + len(engines) * 28
    height = 94 + len(snapshots) * panel_height + 42
    width = 1400
    svg = _start_svg(
        width,
        height,
        "H-SUITE HISTORICAL ACCURACY & PROGRESSION OVER TIME",
        "Benchmark upgrade date (V0.3 to V0.4): Nov 14, 2026 artifact date; exact transition not recorded; scores are not comparable",
    )
    chart_x, chart_width = 330, 950
    snapshot_colors = ("#A97070", "#6E9A80", "#C99B5B", "#6B8EAC")
    for snapshot_index, snapshot in enumerate(snapshots):
        panel_top = 72 + snapshot_index * panel_height
        color = snapshot_colors[snapshot_index % len(snapshot_colors)]
        dash = ' stroke-dasharray="5 3"' if snapshot_index % 2 == 0 else ""
        svg.append(
            f'<text x="24" y="{panel_top + 20}" fill="#f0f6fc" font-size="18" '
            f'font-weight="700">{html.escape(snapshot["release"])} - '
            f'{html.escape(snapshot["metric"])}</text>'
        )
        svg.append(
            f'<text x="{width - 24}" y="{panel_top + 20}" fill="#8b949e" '
            f'font-size="14" text-anchor="end">'
            f'{html.escape(snapshot["evaluation_date"])}</text>'
        )
        svg.append(
            f'<text x="24" y="{panel_top + 38}" fill="#8b949e" font-size="13">'
            f'{html.escape(snapshot["methodology"])}</text>'
        )
        for tick in (0, 25, 50, 75, 100):
            x = chart_x + chart_width * tick / 100
            svg.append(
                f'<line x1="{x:g}" y1="{panel_top + 40}" x2="{x:g}" '
                f'y2="{panel_top + panel_height - 4}" stroke="#30363d" '
                'stroke-width="1"/>'
            )
            svg.append(
                f'<text x="{x:g}" y="{panel_top + panel_height + 9}" '
                'fill="#8b949e" font-size="12" text-anchor="middle">'
                f'{tick}%</text>'
            )
        for row, engine in enumerate(engines):
            y = panel_top + 44 + row * 28
            score = snapshot["scores"].get(engine)
            label_color = CURRENT_ENGINE_COLORS.get(engine, "#c9d1d9")
            svg.append(
                f'<text x="315" y="{y + 14}" fill="{label_color}" '
                f'font-size="14" text-anchor="end">{html.escape(engine)}</text>'
            )
            if score is None:
                svg.append(
                    f'<text x="{chart_x}" y="{y + 14}" fill="#8b949e" '
                    'font-size="13">not evaluated in this snapshot</text>'
                )
                continue
            bar_width = chart_width * score / 100
            svg.append(
                f'<rect x="{chart_x}" y="{y}" width="{bar_width:.2f}" '
                f'height="18" fill="{color}" stroke="#f0f6fc"{dash} '
                'stroke-width="1"/>'
            )
            svg.append(
                f'<text x="{chart_x + bar_width + 7:.2f}" y="{y + 14}" '
                'fill="#f0f6fc" font-size="13" font-weight="700">'
                f'{score:.1f}%</text>'
            )
    svg.append(
        f'<text x="{width / 2:g}" y="{height - 10}" fill="#8b949e" '
        'font-size="12" text-anchor="middle">'
        'Both available snapshots are dated November 14, 2026; no earlier measured trend is available. '
        'Add future dated runs only within the matching scoring methodology.</text>'
    )
    _write_svg("quality_history.svg", svg)


def build_paired_locale_quality_chart(locale_results):
    engines = sorted(
        CURRENT_ENGINE_COLORS,
        key=lambda engine: sum(
            locale_results[locale]["engine_summary"][engine]["quality_composite"]
            for locale in ("en-US", "en-GB")
        ) / 2,
        reverse=True,
    )
    height = 100 + len(engines) * 54 + 62
    svg = _start_svg(
        1200,
        height,
        "V4.1 PAIRED LOCALE QUALITY COMPOSITE",
        "Matched en-US and en-GB runs; locale-specific spelling targets included",
    )
    x0, chart_width = 300, 760
    locale_colors = {"en-US": "#409DC6", "en-GB": "#D8976F"}
    for pct in (0, 25, 50, 75, 100):
        x = x0 + chart_width * pct / 100
        svg.append(
            f'<line x1="{x:g}" y1="68" x2="{x:g}" y2="{height - 48}" '
            'stroke="#30363d" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{height - 28}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{pct}%</text>'
        )
    for index, engine in enumerate(engines):
        y = 76 + index * 54
        color = CURRENT_ENGINE_COLORS[engine]
        svg.append(
            f'<text x="288" y="{y + 22}" fill="{color}" font-size="11" '
            f'text-anchor="end">{html.escape(engine)}</text>'
        )
        for offset, locale in ((0, "en-US"), (17, "en-GB")):
            score = locale_results[locale]["engine_summary"][engine][
                "quality_composite"
            ]
            width = chart_width * score / 100
            svg.append(
                f'<rect x="{x0}" y="{y + offset}" width="{width:.2f}" '
                f'height="13" fill="{locale_colors[locale]}"/>'
            )
            svg.append(
                f'<text x="{x0 + width + 7:.2f}" y="{y + offset + 11}" '
                f'fill="#f0f6fc" font-size="10">{locale} {score:.1f}%</text>'
            )
    svg.append(
        f'<text x="600" y="{height - 6}" fill="#8b949e" font-size="10" '
        'text-anchor="middle">Quality weights: spelling 43.75%, grammar 31.25%, voice 25%</text>'
    )
    _write_svg("paired_locale_quality_comparison.svg", svg)


def build_paired_locale_pillars_chart(locale_results):
    engines = sorted(
        CURRENT_ENGINE_COLORS,
        key=lambda engine: sum(
            locale_results[locale]["engine_summary"][engine]["quality_composite"]
            for locale in ("en-US", "en-GB")
        ) / 2,
        reverse=True,
    )
    height = 110 + len(engines) * 54 + 48
    svg = _start_svg(
        1200,
        height,
        "V4.1 PAIRED LOCALE QUALITY PILLARS",
        "Locale-specific spelling targets; voice scoring formula unchanged",
    )
    columns = [
        ("Spelling", "spelling_accuracy"),
        ("Grammar", "grammar_accuracy"),
        ("Voice", "voice_preservation"),
    ]
    centres = [400, 660, 920]
    locale_colors = {"en-US": "#409DC6", "en-GB": "#D8976F"}
    for (label, _), x in zip(columns, centres):
        svg.append(
            f'<text x="{x}" y="82" fill="#f0f6fc" font-size="11" '
            f'font-weight="700" text-anchor="middle">{label}</text>'
        )
    for row, engine in enumerate(engines):
        y = 100 + row * 54
        svg.append(
            f'<text x="288" y="{y + 22}" fill="{CURRENT_ENGINE_COLORS[engine]}" '
            f'font-size="11" text-anchor="end">{html.escape(engine)}</text>'
        )
        for (_, metric), centre in zip(columns, centres):
            for offset, locale in ((0, "en-US"), (17, "en-GB")):
                score = locale_results[locale]["engine_summary"][engine][metric]
                width = 170 * score / 100
                x = centre - 85
                svg.append(
                    f'<rect x="{x}" y="{y + offset}" width="{width:.2f}" '
                    f'height="13" fill="{locale_colors[locale]}"/>'
                )
                svg.append(
                    f'<text x="{centre}" y="{y + offset + 11}" fill="#0d1117" '
                    'font-size="9" font-weight="700" text-anchor="middle">'
                    f'{locale} {score:.1f}%</text>'
                )
    svg.append(
        f'<text x="600" y="{height - 8}" fill="#8b949e" font-size="10" '
        'text-anchor="middle">US and GB denote the en-US and en-GB locale runs</text>'
    )
    _write_svg("paired_locale_pillars.svg", svg)


def build_paired_locale_diagnostic_chart(locale_results):
    engines = sorted(
        CURRENT_ENGINE_COLORS,
        key=lambda engine: sum(
            locale_results[locale]["engine_summary"][engine][
                "correction_site_diagnostic"
            ]["unapproved_edit_rate"] or 0
            for locale in ("en-US", "en-GB")
        ) / 2,
    )
    height = 100 + len(engines) * 54 + 65
    svg = _start_svg(
        1200,
        height,
        "V4.1 PAIRED LOCALE CORRECTION-SITE DIAGNOSTIC",
        "Unapproved edits at annotated sites; not a semantic or hallucination rate",
    )
    x0, chart_width, axis_max = 300, 660, 50
    locale_colors = {"en-US": "#409DC6", "en-GB": "#D8976F"}
    for pct in (0, 10, 20, 30, 40, 50):
        x = x0 + chart_width * pct / axis_max
        svg.append(
            f'<line x1="{x:g}" y1="68" x2="{x:g}" y2="{height - 54}" '
            'stroke="#30363d" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{height - 34}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{pct}%</text>'
        )
    for index, engine in enumerate(engines):
        y = 76 + index * 54
        svg.append(
            f'<text x="288" y="{y + 22}" fill="{CURRENT_ENGINE_COLORS[engine]}" '
            f'font-size="11" text-anchor="end">{html.escape(engine)}</text>'
        )
        for offset, locale in ((0, "en-US"), (17, "en-GB")):
            diagnostic = locale_results[locale]["engine_summary"][engine][
                "correction_site_diagnostic"
            ]
            rate = diagnostic["unapproved_edit_rate"]
            x = x0
            if rate is None:
                label = f'{locale} n/a ({diagnostic["unapproved_edits"]}/{diagnostic["applicable_sites"]})'
            else:
                width = chart_width * min(rate, axis_max) / axis_max
                svg.append(
                    f'<rect x="{x0}" y="{y + offset}" width="{width:.2f}" '
                    f'height="13" fill="{locale_colors[locale]}"/>'
                )
                x += width + 7
                label = (
                    f'{locale} {diagnostic["unapproved_edits"]}/'
                    f'{diagnostic["applicable_sites"]} ({rate:.1f}%)'
                )
            svg.append(
                f'<text x="{x:.2f}" y="{y + offset + 11}" fill="#f0f6fc" '
                f'font-size="10">{label}</text>'
            )
    svg.append(
        f'<text x="600" y="{height - 9}" fill="#8b949e" font-size="10" '
        'text-anchor="middle">Lower is fewer unapproved edits at shared annotated correction sites</text>'
    )
    _write_svg("paired_locale_diagnostic.svg", svg)


def build_paired_locale_latency_chart(locale_results):
    rows = []
    for engine in CURRENT_ENGINE_COLORS:
        for locale in ("en-US", "en-GB"):
            result = locale_results[locale]["engine_summary"][engine]
            rows.append((engine, locale, result["latency_ms"], result["latency_samples"]))
    rows.sort(
        key=lambda row: (row[2] is None, row[2] if row[2] is not None else 0)
    )
    height = 100 + len(rows) * 28 + 54
    svg = _start_svg(
        1200,
        height,
        "V4.1 PAIRED LOCALE RECORDED LATENCY",
        "Mean recorded request timings only; web-demo latency remains unavailable",
    )
    x0, chart_width, max_latency = 300, 700, 1400
    locale_colors = {"en-US": "#409DC6", "en-GB": "#D8976F"}
    for ms in (0, 350, 700, 1050, 1400):
        x = x0 + chart_width * ms / max_latency
        svg.append(
            f'<line x1="{x:g}" y1="68" x2="{x:g}" y2="{height - 45}" '
            'stroke="#30363d" stroke-width="1"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{height - 25}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{ms} ms</text>'
        )
    for index, (engine, locale, latency, samples) in enumerate(rows):
        y = 76 + index * 28
        svg.append(
            f'<text x="288" y="{y + 13}" fill="{CURRENT_ENGINE_COLORS[engine]}" '
            f'font-size="10" text-anchor="end">{html.escape(engine)} {locale}</text>'
        )
        if latency is None:
            svg.append(
                f'<text x="{x0}" y="{y + 13}" fill="#8b949e" font-size="10">n/a</text>'
            )
            continue
        width = chart_width * min(latency, max_latency) / max_latency
        svg.append(
            f'<rect x="{x0}" y="{y}" width="{width:.2f}" height="18" '
            f'fill="{locale_colors[locale]}"/>'
        )
        svg.append(
            f'<text x="{x0 + width + 7:.2f}" y="{y + 13}" fill="#f0f6fc" '
            f'font-size="10">~{latency:g} ms ({samples} samples)</text>'
        )
    _write_svg("paired_locale_latency.svg", svg)








def _spread_label_ys(items, min_gap=15, y_min=86, y_max=365):
    """Adjust label y-coordinates to prevent overlapping text on line endpoints."""
    if not items:
        return {}
    ordered = sorted(items, key=lambda pair: pair[1])
    placed = []
    for key, y in ordered:
        adjusted = max(y_min, min(y_max, y))
        if placed and adjusted - placed[-1][1] < min_gap:
            adjusted = placed[-1][1] + min_gap
        placed.append([key, adjusted])
    if placed and placed[-1][1] > y_max:
        overflow = placed[-1][1] - y_max
        placed[-1][1] = y_max
        for i in range(len(placed) - 2, -1, -1):
            if placed[i + 1][1] - placed[i][1] < min_gap:
                placed[i][1] = max(y_min, placed[i + 1][1] - min_gap)
    return {key: y for key, y in placed}


def _extract_metric(score_obj, metric_key):
    if not isinstance(score_obj, dict):
        return None
    if metric_key in score_obj and score_obj[metric_key] is not None:
        return float(score_obj[metric_key])
    if metric_key == "unapproved_edit_rate":
        diag = score_obj.get("correction_site_diagnostic")
        if isinstance(diag, dict) and diag.get("unapproved_edit_rate") is not None:
            return float(diag["unapproved_edit_rate"])
    return None


def _wrap_text(text, max_chars):
    """Greedy word-wrap for SVG <text> footnotes (SVG has no auto-wrap)."""
    words = text.split()
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _extract_batch_target_count(scores_dict, metric_key):
    """Return integer target/site count for a batch, or None if unavailable."""
    if not isinstance(scores_dict, dict):
        return None
    if metric_key == "voice_preservation":
        return 10
    for sc in scores_dict.values():
        if not isinstance(sc, dict):
            continue
        if metric_key in ("quality_composite", "unapproved_edit_rate"):
            if sc.get("correction_site_count") is not None:
                return int(sc["correction_site_count"])
            diag = sc.get("correction_site_diagnostic")
            if isinstance(diag, dict) and diag.get("applicable_sites") is not None:
                return int(diag["applicable_sites"])
        elif metric_key == "spelling_accuracy":
            for field in ("spelling_target_count", "spelling_total_targets"):
                if sc.get(field) is not None:
                    return int(sc[field])
        elif metric_key == "grammar_accuracy":
            for field in ("grammar_target_count", "grammar_total_targets"):
                if sc.get(field) is not None:
                    return int(sc[field])
    return None


def _format_count_range(entries, metric_key, unit):
    counts = [
        c
        for c in (
            _extract_batch_target_count(entry.get("provider_scores", {}), metric_key)
            for entry in entries
        )
        if c is not None
    ]
    if not counts:
        return f"n=10 {unit}"
    lo, hi = min(counts), max(counts)
    if lo == hi:
        return f"n={lo} {unit}"
    return f"n={lo}-{hi} {unit}"


def _short_count_label(count, metric_key):
    if count is None:
        return ""
    if metric_key == "voice_preservation":
        return f"{count} pass."
    if metric_key in ("spelling_accuracy", "grammar_accuracy"):
        return f"{count} tgt"
    return f"{count} sites"


def _cluster_x_offsets(items, y_threshold=8.5, step=10.0):
    """Fan out x-offsets for coincident points in a column so markers never hide each other."""
    if not items:
        return {}
    ordered = sorted(items, key=lambda pair: (pair[1], pair[0]))
    clusters = []
    for engine, y in ordered:
        if clusters and y - clusters[-1][-1][1] <= y_threshold:
            clusters[-1].append((engine, y))
        else:
            clusters.append([(engine, y)])
    offsets = {}
    for cluster in clusters:
        size = len(cluster)
        for idx, (engine, _y) in enumerate(cluster):
            offsets[engine] = (idx - (size - 1) / 2.0) * step
    return offsets


def _short_engine_name(engine):
    if engine == "BCorrect (FMM)":
        return "BCorrect"
    if engine == "TextGears API":
        return "TextGears"
    if engine == "DeepL Write":
        return "DeepL"
    if engine in ("LanguageTool API", "LanguageTool (Web)"):
        return "LanguageTool"
    if engine == "JSpell Free Web Checker":
        return "JSpell"
    if engine == "Sapling Grammar Checker":
        return "Sapling"
    if engine == "Grammarly Free Grammar Checker":
        return "Grammarly"
    return engine


def _build_single_history_line_chart(
    filename,
    title,
    subtitle,
    metric_key,
    baseline_summary,
    entries,
    baseline_date="2026-11-14",
    full_legend_names=True,
    tolerance_note="Typical tolerance: ~+/-5%",
    lower_is_better=False,
    preferred_y_max=100,
):
    """Build a two-panel chart separating the v0.4 fixed anchor from fresh repeat runs.

    Left panel: v0.4 fixed H-suite anchor (all 7 engines evaluated on the same
    baseline set). Right panel: measured fresh repeat runs only, with no
    carry-forward lines across unmeasured batches and a consistent core-cohort
    average for comparing batch difficulty.
    """
    width, height = 1220, 528
    svg = _start_svg(width, height, title, subtitle)

    y_top, y_bottom = 96, 380
    y_range = y_bottom - y_top

    anchor_left, anchor_right = 84, 216
    x_anchor = 150
    divider_x = 232
    repeat_left, repeat_right = 248, 792
    repeat_x_start, repeat_x_end = 296, 716

    time_points = [
        {
            "label": entry.get("suite_id", "batch").replace("h-suite-", ""),
            "short_tag": entry.get("suite_id", "batch").replace("h-suite-repeat-", ""),
            "date": entry.get("week_start_date", ""),
            "scores": entry.get("provider_scores", {}),
        }
        for entry in entries
    ]

    all_engines = list(CURRENT_ENGINE_COLORS.keys())
    engine_aliases = {"LanguageTool (Web)": "LanguageTool API"}
    merged_time_points = []
    for tp in time_points:
        merged_scores = {}
        for eng, sc in tp["scores"].items():
            canonical = engine_aliases.get(eng, eng)
            merged_scores[canonical] = sc
            if canonical not in all_engines:
                all_engines.append(canonical)
        merged_time_points.append({**tp, "scores": merged_scores})

    # Determine y-axis upper bound (always starting honestly at 0%).
    observed_vals = []
    for eng in all_engines:
        v0 = _extract_metric(baseline_summary.get(eng), metric_key)
        if v0 is not None:
            observed_vals.append(v0)
        for tp in merged_time_points:
            vr = _extract_metric(tp["scores"].get(eng), metric_key)
            if vr is not None:
                observed_vals.append(vr)
    max_obs = max(observed_vals) if observed_vals else 100.0
    if preferred_y_max == 50 and max_obs <= 45.0:
        y_max = 50
        y_ticks = (0, 10, 20, 30, 40, 50)
    else:
        y_max = 100
        y_ticks = (0, 25, 50, 75, 100)

    def y_for(val):
        clamped = max(0.0, min(float(y_max), float(val)))
        return y_bottom - clamped * y_range / y_max

    # Panel headers and subtle anchor backdrop (sharp square corners per style guide).
    svg.append(
        f'<rect x="{anchor_left}" y="{y_top}" width="{anchor_right - anchor_left}" '
        f'height="{y_range}" fill="#161b22" opacity="0.65"/>'
    )
    svg.append(
        f'<text x="{x_anchor}" y="83" fill="#8b949e" font-size="10" '
        'font-weight="700" letter-spacing="0.6" text-anchor="middle">FIXED ANCHOR</text>'
    )
    svg.append(
        f'<text x="{(repeat_left + repeat_right) / 2:g}" y="83" fill="#8b949e" '
        'font-size="10" font-weight="700" letter-spacing="0.6" text-anchor="middle">'
        'FRESH REPEAT BATCHES (10 NEW PASSAGES EACH - DIFFERENT SETS)</text>'
    )
    svg.append(
        f'<line x1="{divider_x}" y1="74" x2="{divider_x}" y2="444" '
        'stroke="#30363d" stroke-width="1.5" stroke-dasharray="4 4"/>'
    )

    # Horizontal gridlines across both panels (broken cleanly at the panel divider).
    for pct in y_ticks:
        y = y_for(pct)
        dash = ' stroke-dasharray="3 3"' if pct > 0 else ""
        stroke_col = "#30363d" if pct > 0 else "#484f58"
        svg.append(
            f'<line x1="{anchor_left}" y1="{y:g}" x2="{anchor_right}" y2="{y:g}" '
            f'stroke="{stroke_col}" stroke-width="1"{dash}/>'
        )
        svg.append(
            f'<line x1="{repeat_left}" y1="{y:g}" x2="{repeat_right}" y2="{y:g}" '
            f'stroke="{stroke_col}" stroke-width="1"{dash}/>'
        )
        svg.append(
            f'<text x="{anchor_left - 12}" y="{y + 4:g}" fill="#8b949e" '
            f'font-size="11" text-anchor="end">{pct}%</text>'
        )

    n_pts = len(merged_time_points)
    if n_pts == 1:
        x_positions = [(repeat_x_start + repeat_x_end) / 2]
    else:
        step = (repeat_x_end - repeat_x_start) / (n_pts - 1)
        x_positions = [repeat_x_start + i * step for i in range(n_pts)]

    # Vertical gridlines & column headers (anchor + repeat batches).
    svg.append(
        f'<line x1="{x_anchor}" y1="{y_top}" x2="{x_anchor}" y2="{y_bottom}" '
        'stroke="#21262d" stroke-width="1" stroke-dasharray="3 3"/>'
    )
    svg.append(
        f'<text x="{x_anchor}" y="{y_bottom + 20}" fill="#f0f6fc" font-size="11" '
        'font-weight="700" text-anchor="middle">v0.4 H-suite</text>'
    )
    svg.append(
        f'<text x="{x_anchor}" y="{y_bottom + 34}" fill="#8b949e" font-size="10" '
        f'text-anchor="middle">{html.escape(baseline_date)}</text>'
    )
    for x, tp in zip(x_positions, merged_time_points):
        svg.append(
            f'<line x1="{x:g}" y1="{y_top}" x2="{x:g}" y2="{y_bottom}" '
            'stroke="#21262d" stroke-width="1" stroke-dasharray="3 3"/>'
        )
        svg.append(
            f'<text x="{x:g}" y="{y_bottom + 20}" fill="#f0f6fc" font-size="11" '
            f'font-weight="700" text-anchor="middle">{html.escape(tp["label"])}</text>'
        )
        svg.append(
            f'<text x="{x:g}" y="{y_bottom + 34}" fill="#8b949e" font-size="10" '
            f'text-anchor="middle">{html.escape(tp["date"])}</text>'
        )

    # Partition engines into retested vs anchor-only and collect measured repeat points only.
    retested_engines = []
    anchor_only_engines = []
    engine_series = {}
    for engine in all_engines:
        base_val = _extract_metric(baseline_summary.get(engine), metric_key)
        measured_pts = []
        for idx, (x, tp) in enumerate(zip(x_positions, merged_time_points)):
            val = _extract_metric(tp["scores"].get(engine), metric_key)
            if val is not None:
                measured_pts.append((idx, x, y_for(val), val, tp["short_tag"]))
        if base_val is None and not measured_pts:
            continue
        has_repeat = bool(measured_pts)
        engine_series[engine] = {
            "base_val": base_val,
            "pts": measured_pts,
            "has_repeat": has_repeat,
        }
        if has_repeat:
            retested_engines.append(engine)
        else:
            anchor_only_engines.append(engine)

    # Core cohort: engines measured across every repeat batch so the batch-difficulty
    # average does not swing when lower-scoring or spelling-only tools enter/leave.
    common_engines = [
        eng
        for eng in retested_engines
        if len(engine_series[eng]["pts"]) == n_pts
    ]
    use_core_cohort = len(common_engines) >= 2

    def _column_stats(scores_dict):
        all_vals = [
            v
            for v in (_extract_metric(sc, metric_key) for sc in scores_dict.values())
            if v is not None
        ]
        if not all_vals:
            return None
        if use_core_cohort:
            core_vals = [
                _extract_metric(scores_dict.get(eng), metric_key)
                for eng in common_engines
            ]
            core_vals = [v for v in core_vals if v is not None]
            avg = sum(core_vals) / len(core_vals) if core_vals else sum(all_vals) / len(all_vals)
        else:
            avg = sum(all_vals) / len(all_vals)
        return avg, min(all_vals), max(all_vals), len(all_vals)

    # Draw spread band + core-average ring on the v0.4 anchor column.
    anchor_stat = _column_stats(baseline_summary)
    anchor_count = _extract_batch_target_count(baseline_summary, metric_key)
    if anchor_stat is not None:
        a_avg, a_lo, a_hi, a_n = anchor_stat
        y_hi, y_lo, y_avg = y_for(a_hi), y_for(a_lo), y_for(a_avg)
        svg.append(
            f'<rect x="{x_anchor - 10:g}" y="{y_hi:g}" width="20" height="{max(1.0, y_lo - y_hi):g}" '
            'fill="#8b949e" opacity="0.12"/>'
        )
        svg.append(
            f'<line x1="{x_anchor - 10:g}" y1="{y_hi:g}" x2="{x_anchor + 10:g}" y2="{y_hi:g}" '
            'stroke="#8b949e" stroke-width="1" opacity="0.5"/>'
        )
        svg.append(
            f'<line x1="{x_anchor - 10:g}" y1="{y_lo:g}" x2="{x_anchor + 10:g}" y2="{y_lo:g}" '
            'stroke="#8b949e" stroke-width="1" opacity="0.5"/>'
        )
        svg.append(
            f'<circle cx="{x_anchor:g}" cy="{y_avg:g}" r="3.2" fill="none" '
            'stroke="#8b949e" stroke-width="1.4"/>'
        )
        avg_prefix = "core" if use_core_cohort else "avg"
        svg.append(
            f'<text x="{x_anchor}" y="{y_bottom + 48}" fill="#8b949e" font-size="9.5" '
            f'text-anchor="middle">{avg_prefix} {a_avg:.1f} | n={a_n}</text>'
        )
        count_lbl = _short_count_label(anchor_count, metric_key)
        if count_lbl:
            svg.append(
                f'<text x="{x_anchor}" y="{y_bottom + 61}" fill="#6e7681" font-size="9" '
                f'text-anchor="middle">{html.escape(count_lbl)}</text>'
            )

    # Draw spread bands + consistent core-average line across repeat batches.
    batch_stats = [_column_stats(tp["scores"]) for tp in merged_time_points]
    for x, stat, tp in zip(x_positions, batch_stats, merged_time_points):
        if stat is None:
            continue
        mean, lo, hi, n = stat
        y_hi, y_lo = y_for(hi), y_for(lo)
        svg.append(
            f'<rect x="{x - 10:g}" y="{y_hi:g}" width="20" height="{max(1.0, y_lo - y_hi):g}" '
            'fill="#8b949e" opacity="0.11"/>'
        )
        svg.append(
            f'<line x1="{x - 10:g}" y1="{y_hi:g}" x2="{x + 10:g}" y2="{y_hi:g}" '
            'stroke="#8b949e" stroke-width="1" opacity="0.5"/>'
        )
        svg.append(
            f'<line x1="{x - 10:g}" y1="{y_lo:g}" x2="{x + 10:g}" y2="{y_lo:g}" '
            'stroke="#8b949e" stroke-width="1" opacity="0.5"/>'
        )
        avg_prefix = "core" if use_core_cohort else "avg"
        svg.append(
            f'<text x="{x:g}" y="{y_bottom + 48}" fill="#8b949e" font-size="9.5" '
            f'text-anchor="middle">{avg_prefix} {mean:.1f} | n={n}</text>'
        )
        batch_count = _extract_batch_target_count(tp["scores"], metric_key)
        count_lbl = _short_count_label(batch_count, metric_key)
        if count_lbl:
            svg.append(
                f'<text x="{x:g}" y="{y_bottom + 61}" fill="#6e7681" font-size="9" '
                f'text-anchor="middle">{html.escape(count_lbl)}</text>'
            )

    mean_pts = [
        (x, y_for(stat[0]))
        for x, stat in zip(x_positions, batch_stats)
        if stat is not None
    ]
    for (x1, y1), (x2, y2) in zip(mean_pts, mean_pts[1:]):
        svg.append(
            f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" '
            'stroke="#8b949e" stroke-width="1.4" stroke-dasharray="2 4" opacity="0.8"/>'
        )
    for x, y in mean_pts:
        svg.append(
            f'<circle cx="{x:g}" cy="{y:g}" r="3.2" fill="none" '
            'stroke="#8b949e" stroke-width="1.4"/>'
        )

    # Compute small tie-breaking x-offsets inside each column so coincident markers never hide.
    anchor_items = [
        (eng, y_for(info["base_val"]))
        for eng, info in engine_series.items()
        if info["base_val"] is not None
    ]
    anchor_x_offsets = _cluster_x_offsets(anchor_items, y_threshold=9.0, step=12.5)

    repeat_x_offsets = []
    for batch_idx in range(n_pts):
        col_items = []
        for eng in retested_engines:
            for pt_idx, _x, y_pt, _val, _tag in engine_series[eng]["pts"]:
                if pt_idx == batch_idx:
                    col_items.append((eng, y_pt))
        repeat_x_offsets.append(_cluster_x_offsets(col_items, y_threshold=6.0, step=9.0))

    # Draw measured repeat segments first (lines join each marker centre cleanly).
    for engine in retested_engines:
        pts = engine_series[engine]["pts"]
        color = CURRENT_ENGINE_COLORS.get(
            engine, EXTRA_ENGINE_COLORS.get(engine, "#8b949e")
        )
        style = _engine_line_style(engine)
        dash_attr = f' stroke-dasharray="{style["dash"]}"' if style["dash"] else ""
        for (i1, x1, y1, _v1, _t1), (i2, x2, y2, _v2, _t2) in zip(pts, pts[1:]):
            mx1 = x1 + repeat_x_offsets[i1].get(engine, 0.0)
            mx2 = x2 + repeat_x_offsets[i2].get(engine, 0.0)
            if i2 == i1 + 1:
                svg.append(
                    f'<line x1="{mx1:g}" y1="{y1:g}" x2="{mx2:g}" y2="{y2:g}" '
                    f'stroke="{color}" stroke-width="2.6"{dash_attr}/>'
                )
            else:
                # Skipped intermediate batch(es): faint bridge without faking intermediate points.
                svg.append(
                    f'<line x1="{mx1:g}" y1="{y1:g}" x2="{mx2:g}" y2="{y2:g}" '
                    f'stroke="{color}" stroke-width="1.5" stroke-dasharray="2 4" opacity="0.4"/>'
                )

    # Draw v0.4 anchor markers (filled for retested engines, hollow for anchor-only tools).
    for engine in anchor_only_engines + retested_engines:
        info = engine_series[engine]
        if info["base_val"] is None:
            continue
        color = CURRENT_ENGINE_COLORS.get(
            engine, EXTRA_ENGINE_COLORS.get(engine, "#8b949e")
        )
        style = _engine_line_style(engine)
        mx = x_anchor + anchor_x_offsets.get(engine, 0.0)
        my = y_for(info["base_val"])
        svg.append(_marker_svg(style["marker"], mx, my, color, filled=info["has_repeat"]))

    # Draw measured repeat markers and collect latest-batch right-edge labels.
    latest_batch_idx = n_pts - 1
    latest_end_labels = []
    for engine in retested_engines:
        pts = engine_series[engine]["pts"]
        color = CURRENT_ENGINE_COLORS.get(
            engine, EXTRA_ENGINE_COLORS.get(engine, "#8b949e")
        )
        style = _engine_line_style(engine)
        for batch_idx, x, y, val, _tag in pts:
            mx = x + repeat_x_offsets[batch_idx].get(engine, 0.0)
            svg.append(_marker_svg(style["marker"], mx, y, color, filled=True))
            if batch_idx == latest_batch_idx:
                latest_end_labels.append((engine, y, val, color))

    adjusted_end_y = _spread_label_ys(
        [(eng, y) for eng, y, _val, _col in latest_end_labels],
        min_gap=16,
        y_min=y_top + 4,
        y_max=y_bottom - 4,
    )
    for engine, _y, val, color in latest_end_labels:
        ly = adjusted_end_y[engine]
        svg.append(
            f'<text x="{repeat_x_end + 14:g}" y="{ly + 4:g}" fill="{color}" '
            f'font-size="11.5" font-weight="700">{val:.1f}%</text>'
        )

    # Right-side scorecard legend (sharp square corners, aligned flush with plot top/bottom).
    legend_x, legend_w = 812, 388
    legend_top, legend_h = y_top, y_range
    col_v04_x = 1104
    col_latest_x = 1188

    svg.append(
        f'<rect x="{legend_x}" y="{legend_top}" width="{legend_w}" height="{legend_h}" '
        'fill="#161b22" stroke="#30363d" stroke-width="1"/>'
    )
    svg.append(
        f'<text x="{legend_x + 14}" y="{legend_top + 18}" fill="#f0f6fc" '
        'font-size="10" font-weight="700" letter-spacing="0.4">RETESTED ON REPEATS</text>'
    )
    svg.append(
        f'<text x="{col_v04_x}" y="{legend_top + 18}" fill="#8b949e" '
        'font-size="10" font-weight="700" text-anchor="end">v0.4</text>'
    )
    svg.append(
        f'<text x="{col_latest_x}" y="{legend_top + 18}" fill="#8b949e" '
        'font-size="10" font-weight="700" text-anchor="end">Latest</text>'
    )
    svg.append(
        f'<line x1="{legend_x + 12}" y1="{legend_top + 25}" '
        f'x2="{legend_x + legend_w - 12}" y2="{legend_top + 25}" '
        'stroke="#30363d" stroke-width="1"/>'
    )

    def _retested_sort_key(eng):
        last_idx, _x, _y, last_val, _tag = engine_series[eng]["pts"][-1]
        score_key = last_val if lower_is_better else -last_val
        return (-last_idx, score_key, eng)

    def _anchor_sort_key(eng):
        val = engine_series[eng]["base_val"]
        if val is None:
            return (1, 0.0, eng)
        return (0, val if lower_is_better else -val, eng)

    ordered_retested = sorted(retested_engines, key=_retested_sort_key)
    ordered_anchor_only = sorted(anchor_only_engines, key=_anchor_sort_key)

    ly = legend_top + 43
    for engine in ordered_retested:
        info = engine_series[engine]
        color = CURRENT_ENGINE_COLORS.get(
            engine, EXTRA_ENGINE_COLORS.get(engine, "#8b949e")
        )
        style = _engine_line_style(engine)
        dash_attr = f' stroke-dasharray="{style["dash"]}"' if style["dash"] else ""
        label = (
            "LanguageTool API / Web"
            if engine == "LanguageTool API"
            else engine
        )
        svg.append(
            f'<line x1="{legend_x + 14}" y1="{ly}" x2="{legend_x + 42}" y2="{ly}" '
            f'stroke="{color}" stroke-width="2.6"{dash_attr}/>'
        )
        svg.append(
            _marker_svg(style["marker"], legend_x + 28, ly, color, filled=True, size=4.2)
        )
        svg.append(
            f'<text x="{legend_x + 50}" y="{ly + 4}" fill="#f0f6fc" font-size="10.5">'
            f'{html.escape(label)}</text>'
        )
        base_str = f'{info["base_val"]:.1f}%' if info["base_val"] is not None else "--"
        svg.append(
            f'<text x="{col_v04_x}" y="{ly + 4}" fill="#8b949e" font-size="10.5" '
            f'text-anchor="end">{base_str}</text>'
        )
        _idx, _x, _y, last_val, last_tag = info["pts"][-1]
        svg.append(
            f'<text x="{col_latest_x}" y="{ly + 4}" fill="{color}" font-size="10.5" '
            f'font-weight="700" text-anchor="end">{last_val:.1f}% '
            f'<tspan fill="#8b949e" font-weight="400" font-size="9.5">({html.escape(last_tag)})</tspan></text>'
        )
        ly += 25

    if ordered_anchor_only:
        div_y = ly - 7
        svg.append(
            f'<line x1="{legend_x + 12}" y1="{div_y}" '
            f'x2="{legend_x + legend_w - 12}" y2="{div_y}" '
            'stroke="#21262d" stroke-width="1"/>'
        )
        ly = div_y + 18
        svg.append(
            f'<text x="{legend_x + 14}" y="{ly}" fill="#8b949e" font-size="9.5" '
            'font-weight="700" letter-spacing="0.4">V0.4 ANCHOR ONLY (NOT RETESTED)</text>'
        )
        ly += 21
        for engine in ordered_anchor_only:
            info = engine_series[engine]
            color = CURRENT_ENGINE_COLORS.get(engine, "#8b949e")
            style = _engine_line_style(engine)
            display_name = (
                engine
                if full_legend_names
                else engine.replace(" Free Grammar Checker", "")
                .replace(" Grammar Checker", "")
                .replace(" Free Web Checker", " (Web)")
            )
            svg.append(
                _marker_svg(
                    style["marker"], legend_x + 28, ly, color, filled=False, size=4.2
                )
            )
            svg.append(
                f'<text x="{legend_x + 50}" y="{ly + 4}" fill="#c9d1d9" font-size="10.5">'
                f'{html.escape(display_name)}</text>'
            )
            base_str = f'{info["base_val"]:.1f}%' if info["base_val"] is not None else "--"
            svg.append(
                f'<text x="{col_v04_x}" y="{ly + 4}" fill="{color}" font-size="10.5" '
                f'font-weight="700" text-anchor="end">{base_str}</text>'
            )
            svg.append(
                f'<text x="{col_latest_x}" y="{ly + 4}" fill="#6e7681" font-size="10.5" '
                'text-anchor="end">--</text>'
            )
            ly += 23

    # Reference row pinned near bottom of legend box.
    ref_div_y = legend_top + legend_h - 36
    ref_y = legend_top + legend_h - 17
    svg.append(
        f'<line x1="{legend_x + 12}" y1="{ref_div_y}" '
        f'x2="{legend_x + legend_w - 12}" y2="{ref_div_y}" '
        'stroke="#21262d" stroke-width="1"/>'
    )
    svg.append(
        f'<rect x="{legend_x + 18}" y="{ref_y - 7}" width="10" height="14" '
        'fill="#8b949e" opacity="0.22" stroke="#8b949e" stroke-width="0.8"/>'
    )
    svg.append(
        f'<line x1="{legend_x + 14}" y1="{ref_y}" x2="{legend_x + 42}" y2="{ref_y}" '
        'stroke="#8b949e" stroke-width="1.4" stroke-dasharray="2 3" opacity="0.85"/>'
    )
    svg.append(
        f'<circle cx="{legend_x + 28}" cy="{ref_y}" r="3" fill="#161b22" '
        'stroke="#8b949e" stroke-width="1.4"/>'
    )
    ref_label = (
        f"Batch spread (n) & {len(common_engines)}-engine core avg"
        if use_core_cohort
        else "Batch spread (n) & batch mean"
    )
    svg.append(
        f'<text x="{legend_x + 50}" y="{ref_y + 4}" fill="#8b949e" font-size="10">'
        f'{html.escape(ref_label)}</text>'
    )

    # Bottom separator rule and clean, non-overlapping footnote + tolerance column.
    rule_y = y_bottom + 74
    svg.append(
        f'<line x1="36" y1="{rule_y}" x2="{width - 20}" y2="{rule_y}" '
        'stroke="#21262d" stroke-width="1"/>'
    )
    if use_core_cohort:
        core_names = ", ".join(_short_engine_name(e) for e in common_engines)
        core_phrase = (
            f"Gray band = batch spread; dotted line = {len(common_engines)}-engine "
            f"core average ({core_names})."
        )
    else:
        core_phrase = "Gray band = batch spread; dotted line = batch average."

    footnote = (
        "Left panel shows the v0.4 fixed anchor (hollow markers = anchor-only tools not "
        "yet retested). Right panel plots measured repeat runs only with no carry-forward "
        "lines (TextGears switched from /spelling to /correct in v2). "
        f"{core_phrase} Batches use different passages: compare engines within each batch."
    )
    footnote_lines = _wrap_text(footnote, max_chars=132)
    first_y = rule_y + 18
    for i, line in enumerate(footnote_lines):
        svg.append(
            f'<text x="36" y="{first_y + i * 15}" fill="#8b949e" '
            f'font-size="10" text-anchor="start">{html.escape(line)}</text>'
        )
    tolerance_svg = html.escape(tolerance_note).replace("+/-", "&#177;")
    svg.append(
        f'<text x="{width - 20}" y="{first_y}" fill="#c9d1d9" font-size="10.5" '
        f'font-weight="600" text-anchor="end">{tolerance_svg}</text>'
    )
    svg.append(
        f'<text x="{width - 20}" y="{first_y + 16}" fill="#6e7681" font-size="9.5" '
        'text-anchor="end">Unique colour, shape &amp; dash per engine</text>'
    )
    _write_svg(filename, svg)


def build_weekly_history_chart(baseline_summary, history_path=WEEKLY_HISTORY_PATH):
    """Generate time-based two-panel charts for overall composite and each v0.4 pillar."""
    path = Path(history_path)
    if not path.exists():
        return
    with path.open("r", encoding="utf-8") as file:
        history = json.load(file)
    entries = history.get("entries", [])
    if not entries:
        return

    site_range = _format_count_range(entries, "quality_composite", "sites")
    spell_range = _format_count_range(entries, "spelling_accuracy", "targets")
    gram_range = _format_count_range(entries, "grammar_accuracy", "targets")
    voice_range = _format_count_range(entries, "voice_preservation", "passages")

    charts = (
        (
            "h_suite_weekly_history.svg",
            "QUALITY COMPOSITE OVER TIME (ALL COMPETITORS)",
            "v0.4 fixed anchor (left) separated from fresh 10-passage repeat batches (right) | 43.75% spelling, 31.25% grammar, 25% voice",
            "quality_composite",
            f"Typical tolerance: ~+/-5% ({site_range})",
        ),
        (
            "h_suite_history_spelling.svg",
            "PILLAR 1: SPELLING ACCURACY OVER TIME",
            f"Target spelling fix rate | v0.4 anchor (left) vs. fresh repeat batches (right; {spell_range} per batch)",
            "spelling_accuracy",
            f"Typical tolerance: ~+/-6% ({spell_range})",
        ),
        (
            "h_suite_history_grammar.svg",
            "PILLAR 2: GRAMMAR ACCURACY OVER TIME",
            f"Target grammar fix rate | v0.4 anchor (left) vs. fresh repeat batches (right; {gram_range} per batch)",
            "grammar_accuracy",
            f"Typical tolerance: ~+/-12% (small sample, {gram_range})",
        ),
        (
            "h_suite_history_voice.svg",
            "PILLAR 3: VOICE PRESERVATION OVER TIME",
            "Writer voice retention (slang, tone, anti-over-editing) | v0.4 anchor (left) vs. fresh repeat batches (right)",
            "voice_preservation",
            f"Typical tolerance: ~+/-6% ({voice_range})",
        ),
    )
    for filename, title, subtitle, metric_key, tolerance_note in charts:
        _build_single_history_line_chart(
            filename,
            title,
            subtitle,
            metric_key,
            baseline_summary,
            entries,
            full_legend_names=True,
            tolerance_note=tolerance_note,
        )


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    summary = _load_results()
    build_quality_chart(summary)
    build_pillars_chart(summary)
    build_pillars_profile_chart(summary)
    build_diagnostic_chart(summary)
    build_latency_chart(summary)
    build_quality_history_chart(_load_quality_history())
    if WEEKLY_HISTORY_PATH.exists():
        build_weekly_history_chart(summary, WEEKLY_HISTORY_PATH)
    if PAIRED_RESULTS_PATH.exists():
        paired_results = _load_paired_results()
        build_paired_locale_quality_chart(paired_results)
        build_paired_locale_pillars_chart(paired_results)
        build_paired_locale_diagnostic_chart(paired_results)
        build_paired_locale_latency_chart(paired_results)
    else:
        print("Skipped paired-locale charts: paired outputs have not been collected.")
