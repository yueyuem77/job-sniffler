"""Phase 1 pipeline: search → detail → output via opencli Browser Bridge.

No token expiry. No re-login. opencli runs requests through the browser's live session.

Usage:
    python3 scripts/fetch_with_details.py "AI产品经理" 深圳 4
    python3 scripts/fetch_with_details.py "AI产品经理" 深圳 4 data/output.json
"""

import json
import subprocess
import sys
import time
from pathlib import Path

DATA_DIR = Path("data")
CACHE_FILE = DATA_DIR / "jd_cache.json"


# ── Persistent JD cache ───────────────────────────────────────────

def load_cache() -> dict[str, dict]:
    """Load JD cache: {securityId: detail_dict}."""
    if CACHE_FILE.exists():
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                cache = json.load(f)
            print(f"  [cache] Loaded {len(cache)} cached details")
            return cache
        except (json.JSONDecodeError, KeyError):
            pass
    return {}


def save_cache(cache: dict[str, dict]) -> None:
    """Save detail cache to disk."""
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


# ── opencli search ─────────────────────────────────────────────────

def _parse_json_output(output: str) -> list[dict] | None:
    """Extract JSON array from opencli output (may have verbose lines before it)."""
    json_start = output.find("[")
    if json_start == -1:
        return None
    try:
        return json.loads(output[json_start:])
    except json.JSONDecodeError:
        return None


def search_page(keyword: str, city: str, page: int, retries: int = 2) -> list[dict]:
    """Fetch a single page of job listings via opencli."""
    cmd = [
        "opencli", "boss", "search", keyword,
        "--city", city,
        "--page", str(page),
        "--limit", "15",
        "-f", "json",
        "--verbose",
    ]
    for attempt in range(retries + 1):
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        # Combine stdout + stderr for verbose output, JSON is in stdout
        data = _parse_json_output(result.stdout)
        if data is not None:
            return data
        if attempt < retries:
            print(f"  [!] Page {page} attempt {attempt+1} failed, retrying...")
            time.sleep(2)
    print(f"  [!] Page {page} failed after {retries+1} attempts")
    return []


def search_all_pages(keyword: str, city: str, pages: int) -> list[dict]:
    """Fetch all pages, dedup by security_id."""
    all_jobs = []
    seen_ids: set[str] = set()
    listings_file = DATA_DIR / "listings.json"

    print(f"\n[search] {keyword} @ {city}, {pages} pages")
    for p in range(1, pages + 1):
        jobs = search_page(keyword, city, p)
        for job in jobs:
            sid = job.get("security_id", "")
            if sid and sid not in seen_ids:
                seen_ids.add(sid)
                all_jobs.append(job)
        # Save listings incrementally
        with open(listings_file, "w", encoding="utf-8") as f:
            json.dump(all_jobs, f, ensure_ascii=False, indent=2)
        print(f"  [ok] Page {p}: {len(jobs)} jobs (total: {len(all_jobs)} unique)")
        if not jobs:
            break
        time.sleep(1)

    print(f"[search] {len(all_jobs)} unique listings saved to {listings_file}")
    return all_jobs


# ── opencli detail ─────────────────────────────────────────────────

def fetch_detail(security_id: str, retries: int = 2) -> dict | None:
    """Fetch full job detail via opencli. Returns detail dict or None."""
    cmd = [
        "opencli", "boss", "detail", security_id,
        "-f", "json",
        "--verbose",
    ]
    for attempt in range(retries + 1):
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        data = _parse_json_output(result.stdout)
        if data and isinstance(data, list) and data:
            return data[0]
        if attempt < retries:
            time.sleep(2)
    return None


def fetch_all_details(jobs: list[dict], cache: dict[str, dict]) -> dict[str, dict]:
    """Fetch detail for all jobs, using cache. Sequential to be safe."""
    to_fetch = [j for j in jobs if j.get("security_id", "") not in cache]
    cached = len(jobs) - len(to_fetch)
    print(f"\n[detail] {len(jobs)} jobs total, {cached} cached, {len(to_fetch)} to fetch")

    if not to_fetch:
        print("[detail] All details cached!")
        return cache

    fetched = 0
    failed = 0

    for i, job in enumerate(to_fetch):
        sid = job["security_id"]
        name = f"{job.get('name', '?')} @ {job.get('company', '?')}"
        print(f"  [{cached + i + 1}/{len(jobs)}] {name}", end="")

        detail = fetch_detail(sid)
        if detail:
            cache[sid] = detail
            save_cache(cache)
            fetched += 1
            desc_len = len(detail.get("description", ""))
            print(f" — {desc_len} chars")
        else:
            failed += 1
            print(" — FAILED")

        time.sleep(0.5)  # Be polite

    print(f"\n[detail] Fetched {fetched} new, {failed} failed")
    return cache


# ── Merge & output ─────────────────────────────────────────────────

def merge_and_save(jobs: list[dict], cache: dict[str, dict], output: Path) -> None:
    """Merge listings with cached details and save."""
    merged = []
    for job in jobs:
        sid = job.get("security_id", "")
        detail = cache.get(sid, {})

        merged.append({
            # From search
            "name": job.get("name", ""),
            "salary": job.get("salary", ""),
            "company": job.get("company", ""),
            "area": job.get("area", ""),
            "experience": job.get("experience", ""),
            "degree": job.get("degree", ""),
            "skills": detail.get("skills", job.get("skills", "")),
            "security_id": sid,
            "url": job.get("url", ""),
            # From detail
            "description": detail.get("description", ""),
            "welfare": detail.get("welfare", ""),
            "boss_name": detail.get("boss_name", job.get("boss", "")),
            "boss_title": detail.get("boss_title", ""),
            "active_time": detail.get("active_time", ""),
            "industry": detail.get("industry", ""),
            "scale": detail.get("scale", ""),
            "stage": detail.get("stage", ""),
            "address": detail.get("address", ""),
            "source": "boss直聘",
        })

    with open(output, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)

    with_jd = sum(1 for m in merged if m["description"])
    print(f"[output] {len(merged)} jobs ({with_jd} with JD) → {output}")


# ── Main ───────────────────────────────────────────────────────────

def main():
    keyword = sys.argv[1] if len(sys.argv) > 1 else "AI产品经理"
    city = sys.argv[2] if len(sys.argv) > 2 else "深圳"
    pages = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    output = Path(sys.argv[4]) if len(sys.argv) > 4 else DATA_DIR / "jobs_with_jd.json"

    DATA_DIR.mkdir(exist_ok=True)

    # Check opencli connectivity
    print("[pipeline] Checking opencli browser bridge...")
    doctor = subprocess.run(["opencli", "doctor"], capture_output=True, text=True, timeout=10)
    if "Everything looks good" not in doctor.stdout:
        print("[!] opencli browser bridge not connected. Make sure:")
        print("    1. Chrome/Arc is running with the opencli extension")
        print("    2. You're logged into zhipin.com")
        print(doctor.stdout)
        sys.exit(1)
    print("  [ok] Browser bridge connected")

    # Load cache
    cache = load_cache()

    # Step 1: Search
    print("\n[pipeline] Step 1: Search job listings")
    jobs = search_all_pages(keyword, city, pages)
    if not jobs:
        print("[!] No jobs found.")
        sys.exit(1)

    # Step 2: Detail (sequential, cached)
    print("\n[pipeline] Step 2: Fetch JD details")
    cache = fetch_all_details(jobs, cache)

    # Step 3: Merge and save
    print("\n[pipeline] Step 3: Merge and save")
    merge_and_save(jobs, cache, output)

    print("\n[pipeline] Done!")


if __name__ == "__main__":
    main()
