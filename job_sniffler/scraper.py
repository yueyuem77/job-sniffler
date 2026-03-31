"""Step 1: Scrape BOSS直聘 using boss-cli export, then apply soft filters."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import date
from pathlib import Path

import yaml


def load_profile(path: str | Path = "config/profile.yaml") -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def scrape_jobs(profile: dict) -> list[dict]:
    """Run boss-cli export for each keyword+city combo, return merged raw jobs."""
    all_jobs: list[dict] = []
    seen_ids: set[str] = set()

    keywords = profile.get("keywords", [])
    cities = profile.get("cities", ["全国"])
    max_n = profile.get("max_per_search", 30)

    for kw in keywords:
        for city in cities:
            cmd = [
                "boss", "export", kw,
                "--city", city,
                "-n", str(max_n),
                "--format", "json",
            ]
            # Add optional filters
            if profile.get("salary"):
                cmd += ["--salary", profile["salary"]]
            if profile.get("experience"):
                cmd += ["--exp", profile["experience"]]
            if profile.get("degree"):
                cmd += ["--degree", profile["degree"]]
            if profile.get("job_type"):
                cmd += ["--job-type", profile["job_type"]]
            if profile.get("company_scale"):
                cmd += ["--scale", profile["company_scale"]]

            for ind in profile.get("industries", []):
                # boss-cli only takes one industry at a time, run each
                ind_cmd = cmd + ["--industry", ind]
                jobs = _run_export(ind_cmd, kw, city)
                for job in jobs:
                    sid = job.get("securityId", "")
                    if sid and sid not in seen_ids:
                        seen_ids.add(sid)
                        all_jobs.append(job)

            # If no industries specified, run without filter
            if not profile.get("industries"):
                jobs = _run_export(cmd, kw, city)
                for job in jobs:
                    sid = job.get("securityId", "")
                    if sid and sid not in seen_ids:
                        seen_ids.add(sid)
                        all_jobs.append(job)

    return all_jobs


def _run_export(cmd: list[str], kw: str, city: str) -> list[dict]:
    """Execute a single boss export command, return job list."""
    print(f"  [scrape] {kw} @ {city} ...")
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=120,
        )
        if result.returncode != 0:
            stderr = result.stderr.strip()
            print(f"  [scrape] WARNING: boss export failed for {kw}@{city}: {stderr[:200]}")
            return []
        raw = result.stdout.strip()
        if not raw:
            return []
        data = json.loads(raw)
        if isinstance(data, list):
            return data
        # boss-cli envelope format
        if isinstance(data, dict) and "data" in data:
            return data["data"] if isinstance(data["data"], list) else []
        return []
    except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
        print(f"  [scrape] ERROR: {e}")
        return []


def apply_filters(jobs: list[dict], profile: dict) -> list[dict]:
    """Apply soft filters from profile to scraped jobs."""
    soft = profile.get("soft_filters", {})
    exclude_companies = [s.lower() for s in soft.get("exclude_companies", [])]
    exclude_titles = [s.lower() for s in soft.get("exclude_titles", [])]
    min_salary = soft.get("min_salary_k", 0)
    prefer_skills = [s.lower() for s in soft.get("prefer_skills", [])]

    filtered = []
    for job in jobs:
        company = (job.get("brandName") or "").lower()
        title = (job.get("jobName") or "").lower()
        salary_desc = job.get("salaryDesc", "")
        skills = [s.lower() for s in job.get("skills", [])]

        # Exclude companies
        if any(exc in company for exc in exclude_companies):
            continue

        # Exclude titles
        if any(exc in title for exc in exclude_titles):
            continue

        # Min salary check (parse "20-30K" -> 20)
        if min_salary > 0:
            low = _parse_salary_low(salary_desc)
            if low is not None and low < min_salary:
                continue

        # Prefer skills (at least one match in title or skills list)
        if prefer_skills:
            combined = title + " " + " ".join(skills)
            if not any(ps in combined for ps in prefer_skills):
                continue

        filtered.append(job)

    return filtered


def _parse_salary_low(desc: str) -> int | None:
    """Parse lower bound from salary like '20-30K' or '20-30K·13薪'."""
    m = re.match(r"(\d+)-", desc)
    return int(m.group(1)) if m else None


def normalize_jobs(jobs: list[dict]) -> list[dict]:
    """Normalize raw boss-cli job dicts into a clean flat structure."""
    today = date.today().isoformat()
    result = []
    for job in jobs:
        skills = job.get("skills", [])
        area = job.get("areaDistrict", "")
        biz = job.get("businessDistrict", "")
        location = f"{job.get('cityName', '')} {area} {biz}".strip()

        result.append({
            "title": job.get("jobName", ""),
            "company": job.get("brandName", ""),
            "salary": job.get("salaryDesc", ""),
            "location": location,
            "experience": job.get("jobExperience", ""),
            "education": job.get("jobDegree", ""),
            "skills": skills,
            "security_id": job.get("securityId", ""),
            "source": "boss直聘",
            "collected_at": today,
            "status": "pending",
        })
    return result


def run_scrape_pipeline(profile_path: str = "config/profile.yaml") -> list[dict]:
    """Full scrape pipeline: load profile → scrape → filter → normalize."""
    profile = load_profile(profile_path)
    print(f"[sniffler] Loaded profile: {len(profile.get('keywords', []))} keywords x {len(profile.get('cities', []))} cities")

    raw = scrape_jobs(profile)
    print(f"[sniffler] Scraped {len(raw)} raw jobs (deduplicated)")

    filtered = apply_filters(raw, profile)
    print(f"[sniffler] After filters: {len(filtered)} jobs remaining")

    normalized = normalize_jobs(filtered)
    return normalized
