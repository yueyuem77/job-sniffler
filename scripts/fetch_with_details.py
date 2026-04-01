"""Phase 1 pipeline: search → detail (with persistent JD cache) → output.

Usage:
    python3 scripts/fetch_with_details.py "AI产品经理" 深圳 4
    python3 scripts/fetch_with_details.py "AI产品经理" 深圳 4 data/output.json arc
"""

import json
import platform
import subprocess
import sys
import time
from pathlib import Path

DATA_DIR = Path("data")
CACHE_FILE = DATA_DIR / "jd_cache.json"


# ── Persistent JD cache ───────────────────────────────────────────

def load_cache() -> dict[str, str]:
    """Load JD cache: {securityId: jd_text}."""
    if CACHE_FILE.exists():
        try:
            with open(CACHE_FILE, encoding="utf-8") as f:
                cache = json.load(f)
            print(f"  [cache] Loaded {len(cache)} cached JDs")
            return cache
        except (json.JSONDecodeError, KeyError):
            pass
    return {}


def save_cache(cache: dict[str, str]) -> None:
    """Save JD cache to disk."""
    with open(CACHE_FILE, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)


# ── Browser refresh automation ─────────────────────────────────────

def refresh_browser() -> bool:
    """Refresh zhipin.com tab in Arc/Chrome via AppleScript (macOS only)."""
    if platform.system() != "Darwin":
        print("  [refresh] Skipping: not macOS")
        return False

    for app, script in [
        ("Arc", '''
            tell application "Arc"
                tell front window
                    repeat with t in tabs
                        if URL of t contains "zhipin.com" then
                            tell t to reload
                            return "refreshed"
                        end if
                    end repeat
                end tell
            end tell
            return "not found"
        '''),
        ("Google Chrome", '''
            tell application "Google Chrome"
                repeat with w in windows
                    repeat with t in tabs of w
                        if URL of t contains "zhipin.com" then
                            tell t to reload
                            return "refreshed"
                        end if
                    end repeat
                end repeat
            end tell
            return "not found"
        '''),
    ]:
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                capture_output=True, text=True, timeout=10,
            )
            if result.stdout.strip() == "refreshed":
                print(f"  [refresh] Refreshed zhipin.com in {app}, waiting 12s for JS cookies...")
                time.sleep(12)
                return True
        except (subprocess.TimeoutExpired, Exception):
            continue

    print("  [refresh] No zhipin.com tab found in Arc or Chrome")
    return False


def fresh_login(cookie_source: str = "arc") -> bool:
    """Refresh browser + extract cookies. Retries up to 3 times."""
    for attempt in range(3):
        refresh_browser()
        cmd = ["boss", "login", "--cookie-source", cookie_source]
        print(f"  [login] Extracting cookies from {cookie_source}...", end="")
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode == 0:
                print(" OK")
                return True
            print(f" FAILED")
        except subprocess.TimeoutExpired:
            print(f" TIMEOUT (Keychain prompt?)")
        if attempt < 2:
            print(f"  [login] Retrying in 8s... ({attempt+1}/3)")
            time.sleep(8)
    return False


# ── Job search ─────────────────────────────────────────────────────

def search_page(keyword: str, city: str, page: int) -> list[dict]:
    """Fetch a single page of job listings."""
    cmd = ["boss", "search", keyword, "--city", city, "-p", str(page), "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        print(f"  [!] Page {page} failed: {result.stderr.strip()[:200]}")
        return []
    try:
        raw = json.loads(result.stdout)
        # Unwrap envelope: {"ok": true, "data": {"jobList": [...]}}
        if isinstance(raw, dict) and "data" in raw:
            data = raw["data"]
            if isinstance(data, dict):
                return data.get("jobList", [])
            if isinstance(data, list):
                return data
        if isinstance(raw, dict) and "jobList" in raw:
            return raw["jobList"]
        if isinstance(raw, list):
            return raw
        return []
    except json.JSONDecodeError:
        print(f"  [!] Page {page}: invalid JSON")
        return []


def search_all_pages(keyword: str, city: str, pages: int) -> list[dict]:
    """Fetch all pages, dedup by securityId. Saves listings incrementally."""
    all_jobs = []
    seen_ids: set[str] = set()
    listings_file = DATA_DIR / "listings.json"

    print(f"\n[search] {keyword} @ {city}, {pages} pages")
    for p in range(1, pages + 1):
        jobs = search_page(keyword, city, p)
        for job in jobs:
            sid = job.get("securityId", "")
            if sid and sid not in seen_ids:
                seen_ids.add(sid)
                all_jobs.append(job)
        # Save listings incrementally (separate from final output)
        with open(listings_file, "w", encoding="utf-8") as f:
            json.dump(all_jobs, f, ensure_ascii=False, indent=2)
        print(f"  [ok] Page {p}: {len(jobs)} jobs (total: {len(all_jobs)} unique)")
        if not jobs:
            break
        time.sleep(1)

    print(f"[search] {len(all_jobs)} unique listings saved to {listings_file}")
    return all_jobs


# ── JD detail fetch ────────────────────────────────────────────────

def fetch_detail(security_id: str) -> str:
    """Fetch JD text for a single job."""
    cmd = ["boss", "detail", security_id, "--json"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if result.returncode != 0:
        return ""
    try:
        raw = json.loads(result.stdout)
        data = raw.get("data", raw) if isinstance(raw, dict) else raw
        return (
            data.get("postDescription")
            or data.get("jobDesc")
            or data.get("jobInfo", {}).get("postDescription")
            or data.get("jobInfo", {}).get("jobDesc")
            or ""
        )
    except json.JSONDecodeError:
        return ""


def fetch_all_details(
    jobs: list[dict], cache: dict[str, str], cookie_source: str,
) -> dict[str, str]:
    """Fetch JD for all jobs, using cache and auto-relogin.

    Returns updated cache dict.
    """
    to_fetch = [j for j in jobs if j.get("securityId", "") not in cache]
    cached = len(jobs) - len(to_fetch)
    print(f"\n[detail] {len(jobs)} jobs total, {cached} cached, {len(to_fetch)} to fetch")

    if not to_fetch:
        print("[detail] All JDs cached, nothing to fetch!")
        return cache

    consecutive_fails = 0
    relogins = 0
    max_relogins = 25
    fetched = 0

    i = 0
    while i < len(to_fetch):
        job = to_fetch[i]
        sid = job["securityId"]
        name = f"{job.get('jobName', '?')} @ {job.get('brandName', '?')}"
        print(f"  [{cached + i + 1}/{len(jobs)}] {name}", end="")

        desc = fetch_detail(sid)

        if desc:
            cache[sid] = desc
            save_cache(cache)  # Save after every success
            fetched += 1
            consecutive_fails = 0
            print(f" — {len(desc)} chars")
            i += 1
        else:
            consecutive_fails += 1
            print(f" — FAIL ({consecutive_fails}/3)")
            if consecutive_fails >= 3:
                if relogins >= max_relogins:
                    print("  [!] Max relogins reached, stopping.")
                    break
                relogins += 1
                print(f"  [!] Token expired — re-login ({relogins}/{max_relogins})...")
                if fresh_login(cookie_source):
                    consecutive_fails = 0
                    continue  # Retry same job
                else:
                    print("  [!] Re-login failed. Saving progress.")
                    break
            else:
                i += 1  # Skip, might work on next
        time.sleep(0.5)

    print(f"\n[detail] Fetched {fetched} new JDs, {relogins} re-logins")
    return cache


# ── Merge & output ─────────────────────────────────────────────────

def merge_and_save(jobs: list[dict], cache: dict[str, str], output: Path) -> None:
    """Merge job listings with cached JDs and save final output."""
    for job in jobs:
        sid = job.get("securityId", "")
        if sid in cache:
            job["jd"] = cache[sid]
        else:
            job["jd"] = ""

    with open(output, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)

    with_jd = sum(1 for j in jobs if j["jd"])
    print(f"[output] {len(jobs)} jobs ({with_jd} with JD) → {output}")


# ── Main ───────────────────────────────────────────────────────────

def main():
    keyword = sys.argv[1] if len(sys.argv) > 1 else "AI产品经理"
    city = sys.argv[2] if len(sys.argv) > 2 else "深圳"
    pages = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    output = Path(sys.argv[4]) if len(sys.argv) > 4 else DATA_DIR / "jobs_with_jd.json"
    cookie_source = sys.argv[5] if len(sys.argv) > 5 else "arc"

    DATA_DIR.mkdir(exist_ok=True)

    # Load persistent cache
    cache = load_cache()

    # Step 1: Login
    print("[pipeline] Step 1: Authenticate")
    if not fresh_login(cookie_source):
        print("[!] Login failed. Exiting.")
        sys.exit(1)

    # Step 2: Search all pages (listings saved separately)
    print("\n[pipeline] Step 2: Search job listings")
    jobs = search_all_pages(keyword, city, pages)
    if not jobs:
        print("[!] No jobs found.")
        sys.exit(1)

    # Step 3: Fetch JD details (with cache + auto-relogin)
    print("\n[pipeline] Step 3: Fetch JD details")
    cache = fetch_all_details(jobs, cache, cookie_source)

    # Step 4: Merge and save
    print("\n[pipeline] Step 4: Merge and save")
    merge_and_save(jobs, cache, output)

    print("\n[pipeline] Done!")


if __name__ == "__main__":
    main()
