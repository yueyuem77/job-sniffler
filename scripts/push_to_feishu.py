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
    "技能标签", "JD描述", "状态", "收录日期", "来源",
]


def push(jobs: list[dict], title: str) -> str | None:
    """Create spreadsheet in the Job Sniffler folder. Returns URL."""
    rows = []
    for job in jobs:
        skills = job.get("skills", [])
        if isinstance(skills, list):
            skill_str = ", ".join(skills)
        else:
            skill_str = str(skills)

        # Build location from raw fields or normalized
        location = job.get("location", "")
        if not location:
            area = job.get("areaDistrict", "")
            biz = job.get("businessDistrict", "")
            location = f"{job.get('cityName', '')} {area} {biz}".strip()

        jd = job.get("jd", "")

        rows.append([
            job.get("jobName", job.get("title", "")),
            job.get("brandName", job.get("company", "")),
            job.get("salaryDesc", job.get("salary", "")),
            location,
            job.get("jobExperience", job.get("experience", "")),
            job.get("jobDegree", job.get("education", "")),
            skill_str,
            jd,
            "has_jd" if jd else "no_jd",
            date.today().isoformat(),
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

    with_jd = sum(1 for j in jobs if j.get("jd"))
    print(f"[feishu] Loaded {len(jobs)} jobs ({with_jd} with JD) from {json_file}")

    url = push(jobs, title)
    if url:
        print(f"\n[done] Spreadsheet: {url}")
    else:
        print("\n[!] Push failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()
