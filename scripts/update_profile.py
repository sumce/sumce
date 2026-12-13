"""Refresh committed SVG cards using public GitHub data only."""
import datetime as dt
import json
import os
from pathlib import Path
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

USER = "sumce"
ASSETS = Path(__file__).resolve().parents[1] / "assets"
ET.register_namespace("", "http://www.w3.org/2000/svg")


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "sumce-profile-card",
               "X-GitHub-Api-Version": "2022-11-28"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    request = urllib.request.Request("https://api.github.com" + path, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def collect():
    repos = []
    for page in range(1, 101):
        batch = api(f"/users/{USER}/repos?type=owner&per_page=100&page={page}")
        repos.extend(r for r in batch if not r.get("private") and r.get("visibility", "public") == "public")
        if len(batch) < 100:
            break
    else:
        raise RuntimeError("Repository pagination limit reached")
    def count(query):
        result = api("/search/issues?" + urllib.parse.urlencode(
            {"q": f"author:{USER} is:public {query}", "per_page": 1}))
        if result.get("incomplete_results"):
            raise RuntimeError("Incomplete search results; retaining previous cards")
        return result["total_count"]
    return {"repos": len(repos), "stars": sum(r["stargazers_count"] for r in repos if not r.get("fork")),
            "merged": count("is:pr is:merged"), "prs": count("is:pr"), "issues": count("is:issue")}


def render(data):
    outputs = {}
    thresholds = {"repos": [10, 25, 50, 100], "merged": [10, 25, 50, 100],
                  "issues": [5, 10, 25, 50], "stars": [5, 16, 50, 100]}
    for mode in ("light", "dark"):
        stats = ASSETS / f"stats-{mode}.svg"
        root = ET.parse(stats).getroot()
        ids = {el.get("id"): el for el in root.iter() if el.get("id")}
        for key, value in data.items():
            ids[key].text = f"{value:,}"
        ids["updated"].text = "Updated UTC · " + dt.datetime.now(dt.timezone.utc).date().isoformat()
        ids["foot"].text = "Public repositories include forks; earned stars exclude forks."
        outputs[stats] = ET.tostring(root, encoding="unicode") + "\n"
        trophies = ASSETS / f"trophies-{mode}.svg"
        root = ET.parse(trophies).getroot()
        ids = {el.get("id"): el for el in root.iter() if el.get("id")}
        for key, limits in thresholds.items():
            val = data[key]
            level = sum(val >= limit for limit in limits)
            target = limits[min(level, 3)]
            ids[key + "-tier"].text = ["Starter", "Bronze", "Silver", "Gold"][level-1] if level else "In progress"
            ids[key + "-value"].text = f"{val:,} / {target:,}"
            ids[key + "-bar"].set("width", str(178 * min(1, val / target)))
            ids[key + "-cup"].set("stroke", ids[key + "-bar"].get("fill") if level else ids[key + "-tier"].get("fill"))
            ids[key + "-next"].text = "Top tier reached" if level == 4 else "Next milestone"
        outputs[trophies] = ET.tostring(root, encoding="unicode") + "\n"
    for path, content in outputs.items():
        path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    render(collect())
