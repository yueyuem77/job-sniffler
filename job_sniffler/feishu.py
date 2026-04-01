"""Step 2: Push job data to Feishu spreadsheet via lark-cli."""

from __future__ import annotations

import json
import subprocess

# Default folder for all Job Sniffler spreadsheets
DEFAULT_FOLDER_TOKEN = "YARofjBHNltdI0dJxU7cpADonmg"


def create_spreadsheet(title: str, jobs: list[dict], folder_token: str = DEFAULT_FOLDER_TOKEN) -> str | None:
    """Create a new Feishu spreadsheet with job data via lark-cli.

    Returns the spreadsheet token on success, None on failure.
    """
    headers = ["职位", "公司", "薪资", "城市", "经验", "学历", "技能标签", "JD描述", "状态", "收录日期", "来源"]

    rows = []
    for job in jobs:
        skills = job.get("skills", [])
        if isinstance(skills, list):
            skill_str = ", ".join(skills)
        else:
            skill_str = str(skills)

        # Support both raw (brandName) and normalized (company) field names
        location = job.get("location", "")
        if not location:
            area = job.get("areaDistrict", "")
            biz = job.get("businessDistrict", "")
            location = f"{job.get('cityName', '')} {area} {biz}".strip()

        rows.append([
            job.get("jobName", job.get("title", "")),
            job.get("brandName", job.get("company", "")),
            job.get("salaryDesc", job.get("salary", "")),
            location,
            job.get("jobExperience", job.get("experience", "")),
            job.get("jobDegree", job.get("education", "")),
            skill_str,
            job.get("jd", ""),
            "has_jd" if job.get("jd") else "no_jd",
            job.get("collected_at", ""),
            job.get("source", "boss直聘"),
        ])

    data_json = json.dumps(rows, ensure_ascii=False)
    headers_json = json.dumps(headers, ensure_ascii=False)

    cmd = [
        "lark-cli", "sheets", "+create",
        "--title", title,
        "--headers", headers_json,
        "--data", data_json,
        "--folder-token", folder_token,
    ]

    print(f"[feishu] Creating spreadsheet: {title} ({len(jobs)} rows)")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            print(f"[feishu] ERROR: {result.stderr[:500]}")
            return None

        # Try to extract token from output
        output = result.stdout.strip()
        print(f"[feishu] Created successfully!")
        print(output)
        return _extract_token(output)
    except subprocess.TimeoutExpired:
        print("[feishu] ERROR: lark-cli timed out")
        return None


def append_to_spreadsheet(token: str, jobs: list[dict]) -> bool:
    """Append job rows to an existing Feishu spreadsheet."""
    rows = []
    for job in jobs:
        rows.append([
            job.get("title", ""),
            job.get("company", ""),
            job.get("salary", ""),
            job.get("location", ""),
            job.get("experience", ""),
            job.get("education", ""),
            ", ".join(job.get("skills", [])),
            job.get("status", "pending"),
            job.get("collected_at", ""),
            job.get("source", "boss直聘"),
        ])

    data_json = json.dumps(rows, ensure_ascii=False)

    cmd = [
        "lark-cli", "sheets", "+append",
        "--spreadsheet-token", token,
        "--data", data_json,
    ]

    print(f"[feishu] Appending {len(jobs)} rows to {token}")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            print(f"[feishu] ERROR: {result.stderr[:500]}")
            return False
        print("[feishu] Appended successfully!")
        return True
    except subprocess.TimeoutExpired:
        print("[feishu] ERROR: lark-cli timed out")
        return False


def _extract_token(output: str) -> str | None:
    """Try to parse spreadsheet token from lark-cli output."""
    # lark-cli typically outputs JSON with the token
    try:
        data = json.loads(output)
        if isinstance(data, dict):
            return data.get("spreadsheet_token") or data.get("token") or data.get("spreadsheetToken")
    except json.JSONDecodeError:
        pass
    # Fallback: look for token-like string in output
    for line in output.split("\n"):
        line = line.strip()
        if "token" in line.lower() and ":" in line:
            return line.split(":")[-1].strip().strip('"')
    return None
