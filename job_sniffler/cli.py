"""CLI entry point for job-sniffler."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import click
import yaml

from .feishu import append_to_spreadsheet, create_spreadsheet
from .scraper import apply_filters, load_profile, normalize_jobs, run_scrape_pipeline


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """job-sniffler: sniff out your dream AI PM role."""
    pass


@cli.command()
@click.option("-p", "--profile", default="config/profile.yaml", help="Path to profile.yaml")
@click.option("-o", "--output", "output_file", default=None, help="Save results to JSON file")
@click.option("--feishu-title", default=None, help="Create Feishu spreadsheet with this title")
@click.option("--feishu-token", default=None, help="Append to existing Feishu spreadsheet")
def sniff(profile: str, output_file: str | None, feishu_title: str | None, feishu_token: str | None):
    """Run the full scrape → filter → output pipeline."""
    jobs = run_scrape_pipeline(profile)

    if not jobs:
        click.echo("[sniffler] No jobs found after filtering. Try adjusting your profile.")
        return

    click.echo(f"\n[sniffler] Found {len(jobs)} matching jobs!")

    # Save to local JSON
    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(jobs, f, ensure_ascii=False, indent=2)
        click.echo(f"[sniffler] Saved to {output_file}")
    else:
        # Default: save to data/
        Path("data").mkdir(exist_ok=True)
        default_path = f"data/jobs_{date.today().isoformat()}.json"
        with open(default_path, "w", encoding="utf-8") as f:
            json.dump(jobs, f, ensure_ascii=False, indent=2)
        click.echo(f"[sniffler] Saved to {default_path}")

    # Push to Feishu
    if feishu_title:
        create_spreadsheet(feishu_title, jobs)
    elif feishu_token:
        append_to_spreadsheet(feishu_token, jobs)


@cli.command()
@click.argument("json_file")
@click.option("--title", default=None, help="Spreadsheet title (default: auto-generated)")
def push(json_file: str, title: str | None):
    """Push a local JSON file to Feishu spreadsheet."""
    with open(json_file, encoding="utf-8") as f:
        jobs = json.load(f)

    if not title:
        title = f"Job Sniffler - {date.today().isoformat()}"

    click.echo(f"[sniffler] Pushing {len(jobs)} jobs to Feishu...")
    create_spreadsheet(title, jobs)


@cli.command()
@click.option("-p", "--profile", default="config/profile.yaml", help="Path to profile.yaml")
def show_profile(profile: str):
    """Display current profile settings."""
    p = load_profile(profile)
    click.echo(yaml.dump(p, allow_unicode=True, default_flow_style=False))


@cli.command()
@click.argument("json_file")
@click.option("-p", "--profile", default="config/profile.yaml", help="Path to profile.yaml")
def refilter(json_file: str, profile: str):
    """Re-apply filters to an existing JSON file (no scraping)."""
    prof = load_profile(profile)
    with open(json_file, encoding="utf-8") as f:
        jobs = json.load(f)

    # Jobs might already be normalized or raw
    if jobs and "brandName" in jobs[0]:
        filtered = apply_filters(jobs, prof)
        jobs = normalize_jobs(filtered)
    else:
        click.echo(f"[sniffler] File has {len(jobs)} normalized jobs (re-filter not applicable to normalized data)")
        return

    Path("data").mkdir(exist_ok=True)
    out = f"data/jobs_refiltered_{date.today().isoformat()}.json"
    with open(out, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)
    click.echo(f"[sniffler] Refiltered: {len(jobs)} jobs -> {out}")
