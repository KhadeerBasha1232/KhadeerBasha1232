"""Refresh the open-source section of README.md from the GitHub API.

Rewrites everything between <!-- oss:start --> and <!-- oss:end -->:
the stat badges, the per-project table and the recently merged list.
Display names and notes for each project live in scripts/projects.json;
a project missing from that file still shows up, with its repo name.

Needs GITHUB_TOKEN in the environment. Standard library only.
"""

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

USER = "KhadeerBasha1232"
ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
PROJECTS = ROOT / "scripts" / "projects.json"
TABLE_COUNT = 6
RECENT_COUNT = 4
START, END = "<!-- oss:start -->", "<!-- oss:end -->"

SEARCH_QUERY = f"author:{USER} type:pr is:merged -user:{USER}"
ALL_PRS_URL = "https://github.com/search?" + urllib.parse.urlencode(
    {"q": f"author:{USER} is:pr is:merged -user:{USER}", "type": "pullrequests"}
)


def api(path, params=None):
    url = "https://api.github.com" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)


def merged_prs():
    items, page = [], 1
    while True:
        data = api("/search/issues", {"q": SEARCH_QUERY, "per_page": 100, "page": page})
        items += data["items"]
        if len(items) >= data["total_count"] or not data["items"] or page == 10:
            return items
        page += 1


def short_number(n):
    return f"{n // 1000}k" if n >= 1000 else str(n)


def badge(label, value):
    value = urllib.parse.quote(value.replace("-", "--"), safe="")
    return (f'  <a href="{ALL_PRS_URL}"><img src="https://img.shields.io/badge/'
            f'{label}-{value}-c6f24e?style=for-the-badge&labelColor=111113" '
            f'alt="{label.replace("_", " ")}"></a>')


def build_section(prs, notes):
    by_repo = {}
    for pr in prs:
        repo = pr["repository_url"].split("/repos/", 1)[1]
        by_repo.setdefault(repo, []).append(pr)

    stars = {repo: api(f"/repos/{repo}")["stargazers_count"] for repo in by_repo}
    total_stars = sum(stars.values())

    lines = [
        "<p>",
        badge("merged_PRs", str(len(prs))),
        badge("projects", str(len(by_repo))),
        badge("combined_stars", short_number(total_stars) + "+"),
        "</p>",
        "",
    ]
    header = ["| Project | Stars | Merged | What I worked on |", "|---|---|---:|---|"]
    # Show the most-starred projects, but always keep the one with the most
    # merged PRs visible; fold the rest so the profile stays short.
    by_stars = sorted(by_repo, key=lambda r: -stars[r])
    shown = by_stars[:TABLE_COUNT]
    busiest = max(by_repo, key=lambda r: len(by_repo[r]))
    if busiest not in shown:
        shown = shown[:TABLE_COUNT - 1] + [busiest]
    order = [r for r in by_stars if r in shown] + [r for r in by_stars if r not in shown]
    rows = []
    for repo in order:
        info = notes.get(repo, {})
        name = info.get("name", repo.split("/")[1])
        note = info.get("note", "")
        pulls = (f"https://github.com/{repo}/pulls?q=is%3Apr+author%3A{USER}+is%3Amerged")
        star_img = (f'<img src="https://img.shields.io/github/stars/{repo}?style=flat-square'
                    f'&label=%E2%98%85&labelColor=111113&color=111113" alt="stars">')
        rows.append(f"| **[{name}](https://github.com/{repo})** | {star_img} | "
                    f"[**{len(by_repo[repo])}**]({pulls}) | {note} |")

    lines += header + rows[:TABLE_COUNT]
    if rows[TABLE_COUNT:]:
        more = len(rows) - TABLE_COUNT
        lines += ["", f"<details><summary>{more} more project{'s' if more > 1 else ''}</summary>",
                  "", *header, *rows[TABLE_COUNT:], "", "</details>"]

    # Latest merged PRs, at most one per project so the list stays varied.
    def merged_at(pr):
        return (pr.get("pull_request") or {}).get("merged_at") or pr["closed_at"]

    recent, seen = [], set()
    for pr in sorted(prs, key=merged_at, reverse=True):
        repo = pr["repository_url"].split("/repos/", 1)[1]
        if repo in seen:
            continue
        seen.add(repo)
        # Drop a conventional-commit prefix such as "fix:" or "feat(commit):".
        title = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", pr["title"]).replace("|", "\\|")
        recent.append(f"- [{repo.split('/')[1]}#{pr['number']}]({pr['html_url']}): {title}")
        if len(recent) == RECENT_COUNT:
            break

    lines += ["", "**Recently merged**", "", *recent, "",
              f'<sub>→ <a href="{ALL_PRS_URL}">every merged PR on GitHub</a></sub>']
    return "\n".join(lines)


def main():
    readme = README.read_text(encoding="utf-8")
    if START not in readme or END not in readme:
        sys.exit(f"README.md needs {START} and {END} markers")
    notes = json.loads(PROJECTS.read_text(encoding="utf-8"))
    section = build_section(merged_prs(), notes)
    updated = re.sub(
        re.escape(START) + r".*?" + re.escape(END),
        lambda _: f"{START}\n{section}\n{END}",
        readme,
        flags=re.S,
    )
    README.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
