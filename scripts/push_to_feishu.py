"""Push job data to Feishu spreadsheet in the Job Sniffler folder.

Usage:
    python3 scripts/push_to_feishu.py data/jobs_with_jd.json
    python3 scripts/push_to_feishu.py data/jobs_with_jd.json --title "Custom Title"
"""

import json
import subprocess
import sys
from datetime import date

FOLDER_TOKEN = "YARofjBHNltdI0dJxU7cpADonmg"

HEADERS = [
    "职位", "公司", "薪资", "城市", "经验", "学历",
    "技能标签", "JD描述", "福利", "行业", "规模", "融资阶段",
    "招聘者", "活跃时间", "链接", "来源",
]


def push(jobs: list[dict], title: str) -> str | None:
    """Create spreadsheet in the Job Sniffler folder. Returns URL."""
    rows = []
    for job in jobs:
        # Support both opencli (name/company/area) and boss-cli (jobName/brandName) fields
        jd = job.get("description", job.get("jd", ""))

        rows.append([
            job.get("name", job.get("jobName", job.get("title", ""))),
            job.get("company", job.get("brandName", "")),
            job.get("salary", job.get("salaryDesc", "")),
            job.get("area", job.get("location", "")),
            job.get("experience", job.get("jobExperience", "")),
            job.get("degree", job.get("jobDegree", "")),
            job.get("skills", ""),
            jd,
            job.get("welfare", ""),
            job.get("industry", ""),
            job.get("scale", ""),
            job.get("stage", ""),
            job.get("boss_name", job.get("boss", "")),
            job.get("active_time", ""),
            job.get("url", ""),
            "boss直聘",
        ])

    headers_json = json.dumps(HEADERS, ensure_ascii=False)
    data_json = json.dumps(rows, ensure_ascii=False)

    cmd = [
        "lark-cli", "sheets", "+create",
        "--title", title,
        "--headers", headers_json,
        "--data", data_json,
        "--folder-token", FOLDER_TOKEN,
    ]

    print(f"[feishu] Creating: {title} ({len(rows)} rows, folder: {FOLDER_TOKEN})")
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

    if result.returncode != 0:
        print(f"[feishu] ERROR: {result.stderr[:500]}")
        return None

    try:
        resp = json.loads(result.stdout)
        url = resp.get("data", {}).get("url", "")
        token = resp.get("data", {}).get("spreadsheet_token", "")
        print(f"[feishu] Created: {url}")
        return url
    except json.JSONDecodeError:
        print(f"[feishu] Output: {result.stdout[:300]}")
        return None


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/push_to_feishu.py <json_file> [--title 'Custom Title']")
        sys.exit(1)

    json_file = sys.argv[1]

    # Parse optional --title
    title = f"Job Sniffler - {date.today().isoformat()}"
    if "--title" in sys.argv:
        idx = sys.argv.index("--title")
        if idx + 1 < len(sys.argv):
            title = sys.argv[idx + 1]

    with open(json_file, encoding="utf-8") as f:
        jobs = json.load(f)

    with_jd = sum(1 for j in jobs if j.get("description") or j.get("jd"))
    print(f"[feishu] Loaded {len(jobs)} jobs ({with_jd} with JD) from {json_file}")

    url = push(jobs, title)
    if url:
        print(f"\n[done] Spreadsheet: {url}")
    else:
        print("\n[!] Push failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
