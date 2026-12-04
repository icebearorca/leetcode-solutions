#!/usr/bin/env python3
"""Generate LeetCode difficulty/language stats and problem index in root README.md."""

from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

START_MARKER = "<!-- LEETCODE-STATS:START -->"
END_MARKER = "<!-- LEETCODE-STATS:END -->"

LANGUAGE_MAP = {
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".c": "C",
    ".py": "Python",
    ".java": "Java",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".go": "Go",
    ".rs": "Rust",
    ".kt": "Kotlin",
    ".swift": "Swift",
    ".cs": "C#",
    ".rb": "Ruby",
    ".php": "PHP",
    ".scala": "Scala",
    ".sql": "SQL",
}

DIFFICULTY_ORDER = ("Easy", "Medium", "Hard", "Unknown")


@dataclass
class ProblemEntry:
    sort_key: tuple[int, str]
    display_id: str
    title: str
    url: str | None
    difficulty: str
    solutions: list[tuple[str, str]]  # (language, posix_rel_path)


def extract_problem_meta(folder: Path, readme_path: Path) -> tuple[str, str | None, str]:
    """Extract (title, url, difficulty) from a problem folder's README.md."""
    default_title = folder.name.replace("-", " ").title()
    if not readme_path.is_file():
        return default_title, None, infer_difficulty_from_parents(folder)

    content = readme_path.read_text(encoding="utf-8", errors="ignore")
    title = default_title
    url = None
    difficulty = "Unknown"

    link_match = re.search(
        r'<a[^>]+href=["\'](https://leetcode\.com[^"\']+)["\'][^>]*>(.*?)</a>',
        content,
        re.IGNORECASE | re.DOTALL,
    )
    if link_match:
        url = link_match.group(1).strip()
        raw_title = re.sub(r"<[^>]+>", "", link_match.group(2))
        title = html.unescape(raw_title).strip() or default_title
    else:
        md_link = re.search(r"\[([^\]]+)\]\((https://leetcode\.com[^)]+)\)", content)
        if md_link:
            title = md_link.group(1).strip()
            url = md_link.group(2).strip()

    diff_match = re.search(
        r"<h[1-6][^>]*>\s*(Easy|Medium|Hard)\s*</h[1-6]>"
        r"|\*\*Difficulty:\*\*\s*(Easy|Medium|Hard)"
        r"|\bDifficulty\s*[:|-]\s*(Easy|Medium|Hard)\b",
        content,
        re.IGNORECASE,
    )
    if diff_match:
        matched = next(g for g in diff_match.groups() if g)
        difficulty = matched.capitalize()
    else:
        difficulty = infer_difficulty_from_parents(folder)

    return title, url, difficulty


def infer_difficulty_from_parents(folder: Path) -> str:
    for part in folder.parts:
        low = part.lower()
        if low in ("easy", "medium", "hard"):
            return low.capitalize()
    return "Unknown"


def collect_problems(repo_root: Path) -> list[ProblemEntry]:
    entries: list[ProblemEntry] = []
    seen_dirs: set[Path] = set()

    for path in sorted(repo_root.rglob("*")):
        if not path.is_dir():
            continue
        if any(part.startswith(".") for part in path.relative_to(repo_root).parts):
            continue

        solution_files = [
            f
            for f in sorted(path.iterdir())
            if f.is_file() and f.suffix.lower() in LANGUAGE_MAP
        ]
        if not solution_files or path in seen_dirs:
            continue
        seen_dirs.add(path)

        title, url, difficulty = extract_problem_meta(path, path / "README.md")
        num_match = re.match(r"^(\d+)", path.name)
        num = int(num_match.group(1)) if num_match else 10**9
        display_id = str(num) if num_match else "-"

        solutions = [
            (LANGUAGE_MAP[f.suffix.lower()], f.relative_to(repo_root).as_posix())
            for f in solution_files
        ]
        entries.append(
            ProblemEntry(
                sort_key=(num, path.name.lower()),
                display_id=display_id,
                title=title,
                url=url,
                difficulty=difficulty,
                solutions=solutions,
            )
        )

    entries.sort(key=lambda e: e.sort_key)
    return entries


def build_stats_markdown(entries: list[ProblemEntry]) -> str:
    total = len(entries)
    diff_counts = Counter(e.difficulty for e in entries)
    lang_counts = Counter(lang for e in entries for lang, _ in e.solutions)

    easy = diff_counts.get("Easy", 0)
    medium = diff_counts.get("Medium", 0)
    hard = diff_counts.get("Hard", 0)
    unknown = diff_counts.get("Unknown", 0)

    lines = [
        f"![Total Solved](https://img.shields.io/badge/Total%20Solved-{total}-blue?style=flat-square) "
        f"![Easy](https://img.shields.io/badge/Easy-{easy}-brightgreen?style=flat-square) "
        f"![Medium](https://img.shields.io/badge/Medium-{medium}-orange?style=flat-square) "
        f"![Hard](https://img.shields.io/badge/Hard-{hard}-red?style=flat-square)",
        "",
        "### Difficulty Breakdown",
        "",
        "| Difficulty | Solved | Share |",
        "| --- | ---: | ---: |",
    ]

    for diff in DIFFICULTY_ORDER:
        count = diff_counts.get(diff, 0)
        if diff == "Unknown" and count == 0:
            continue
        pct = f"{(count / total * 100):.1f}%" if total > 0 else "0.0%"
        lines.append(f"| {diff} | {count} | {pct} |")
    lines.append(f"| **Total** | **{total}** | **{'100%' if total > 0 else '0.0%'}** |")

    lines.extend(["", "### Languages", ""])
    if lang_counts:
        lines.extend(["| Language | Solutions |", "| --- | ---: |"])
        for lang, count in sorted(lang_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"| {lang} | {count} |")
    else:
        lines.append("_No solution files committed yet._")

    lines.extend(["", "### Solved Problems", ""])
    if entries:
        lines.extend(["| # | Problem | Difficulty | Solution |", "| ---: | --- | --- | --- |"])
        for entry in entries:
            clean_title = re.sub(rf"^{re.escape(entry.display_id)}\.\s*", "", entry.title).replace("|", "\\|")
            title_cell = f"[{clean_title}]({entry.url})" if entry.url else clean_title
            sol_links = ", ".join(
                f"[{lang}]({quote(rel_path, safe='/')})" for lang, rel_path in entry.solutions
            )
            lines.append(
                f"| {entry.display_id} | {title_cell} | {entry.difficulty} | {sol_links} |"
            )
    else:
        lines.append("_Solve your first problem on LeetCode to populate this table automatically._")

    return "\n".join(lines)


def update_readme(repo_root: Path) -> bool:
    readme_path = repo_root / "README.md"
    existing = readme_path.read_text(encoding="utf-8") if readme_path.is_file() else "# LeetCode Solutions\n"

    stats_body = build_stats_markdown(collect_problems(repo_root))
    replacement = f"{START_MARKER}\n{stats_body}\n{END_MARKER}"

    if START_MARKER in existing and END_MARKER in existing:
        updated = re.sub(
            rf"{re.escape(START_MARKER)}.*?{re.escape(END_MARKER)}",
            lambda _: replacement,
            existing,
            flags=re.DOTALL,
        )
    else:
        updated = existing.rstrip() + "\n\n" + replacement + "\n"

    if updated == existing:
        return False

    readme_path.write_text(updated, encoding="utf-8")
    return True


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    changed = update_readme(root)
    print("README.md updated." if changed else "README.md already up to date.")
