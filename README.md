# job-sniffler

A CLI pipeline that sniffs out AI Product Manager roles on BOSS直聘, fetches full JD details, and pushes a clean dashboard to Feishu (飞书) — all from the terminal.

## How it works

```
opencli boss search        fetch_with_details.py       lark-cli sheets +create
  (Browser Bridge)   --->    (cache + merge)       --->   (Feishu spreadsheet)
```

1. **Search** — Uses opencli Browser Bridge to search BOSS直聘 through your browser's live session. No token expiry.
2. **Detail** — Fetches full JD for each job via `opencli boss detail`. Results are cached in `data/jd_cache.json` so re-runs skip already-fetched jobs.
3. **Push** — Creates a Feishu spreadsheet with all job data in a dedicated folder.

## Quick start

### Prerequisites

- Node.js 18+ with npm
- Python 3.12+ with [uv](https://github.com/astral-sh/uv)
- Chrome or Arc browser
- A BOSS直聘 account (logged in via browser)
- A Feishu account

### 1. Install

```bash
git clone https://github.com/yueyuem77/job-sniffler.git
cd job-sniffler
uv sync

# Install opencli (Browser Bridge for BOSS直聘)
npm install -g @jackwener/opencli

# Install lark-cli (Feishu)
npm install -g @larksuite/cli
npx skills add larksuite/cli -y -g
```

### 2. Set up Browser Bridge

1. Download `opencli-extension.zip` from [opencli releases](https://github.com/jackwener/opencli/releases)
2. Open `chrome://extensions/` → Enable Developer Mode
3. Click "Load unpacked" → select the extension folder
4. Verify: `opencli doctor` should show all green

### 3. Authenticate

**BOSS直聘** — Just log into [zhipin.com](https://www.zhipin.com) in your browser. That's it. opencli reuses the browser session directly.

**Feishu:**
```bash
lark-cli config init --new       # Creates app, opens browser for setup
lark-cli auth login --recommend  # OAuth login
```

### 4. Run

```bash
# Search 4 pages of AI PM jobs in Shenzhen + fetch JD details
python3 scripts/fetch_with_details.py "AI产品经理" 深圳 4

# Push results to Feishu spreadsheet
python3 scripts/push_to_feishu.py data/jobs_with_jd.json --title "AI PM 深圳"
```

Output files:
- `data/listings.json` — raw search results
- `data/jd_cache.json` — persistent JD cache (keyed by security_id)
- `data/jobs_with_jd.json` — merged final output

### 5. Customize search

Edit `config/profile.yaml` for keywords, cities, salary range, and filters.

The fetch script accepts arguments directly:

```bash
python3 scripts/fetch_with_details.py <keyword> <city> <pages> [output_file]

# Examples
python3 scripts/fetch_with_details.py "AIGC产品经理" 北京 2
python3 scripts/fetch_with_details.py "AI Product Manager" 上海 3 data/shanghai.json
```

## Feishu spreadsheet columns

| Column | Source |
|--------|--------|
| 职位 | search |
| 公司 | search |
| 薪资 | search |
| 城市 | search |
| 经验 | search |
| 学历 | search |
| 技能标签 | detail |
| JD描述 | detail |
| 福利 | detail |
| 行业 | detail |
| 规模 | detail |
| 融资阶段 | detail |
| 招聘者 | detail |
| 活跃时间 | detail |
| 链接 | search |

## Project structure

```
job-sniffler/
├── config/
│   └── profile.yaml              # Search filters and preferences
├── data/                          # Output (gitignored)
│   ├── listings.json              # Raw search results
│   ├── jd_cache.json              # Persistent JD detail cache
│   └── jobs_with_jd.json          # Final merged output
├── scripts/
│   ├── fetch_with_details.py      # Main pipeline: search → detail → save
│   └── push_to_feishu.py          # Push JSON to Feishu spreadsheet
├── job_sniffler/                  # Python package (CLI + modules)
│   ├── cli.py
│   ├── scraper.py
│   └── feishu.py
└── pyproject.toml
```

## Troubleshooting

### opencli doctor shows "Extension: not connected"

Make sure Chrome/Arc is running with the opencli Browser Bridge extension enabled. The extension must be loaded unpacked from the release zip.

### Search returns 0 jobs

- Verify you're logged into zhipin.com in your browser
- Run `opencli doctor` to check connectivity
- Try a direct test: `opencli boss search "产品经理" --city 深圳 --limit 3 -f json --verbose`

### Some detail fetches fail

A few failures per run are normal (rate limiting or missing pages). The cache means re-running the script will only fetch the missing ones. Failed jobs still appear in the output — just without JD.

### lark-cli package confusion

The correct package is `@larksuite/cli`, **not** `@lark-opdev/cli`.

### macOS Keychain prompts (boss-cli legacy)

If using the old `boss-cli` approach: click "Always Allow" when Keychain prompts appear. The opencli approach avoids this entirely.

## Roadmap

- [x] **Phase 1:** Search + JD detail + Feishu spreadsheet
- [ ] **Phase 2:** AI scoring (role fit, tech stack, clarity — A-F grades)
- [ ] **Phase 3:** Company research subagent (funding, news, team size)
- [ ] **Phase 4:** Auto-apply with greeting customization
- [ ] Scheduled daily runs
- [ ] Feishu Base (多维表格) dashboard with charts

## Dependencies

| Tool | Purpose | Install |
|------|---------|---------|
| [opencli](https://github.com/jackwener/opencli) | Browser Bridge for BOSS直聘 | `npm install -g @jackwener/opencli` |
| [lark-cli](https://github.com/larksuite/cli) | Feishu spreadsheet output | `npm install -g @larksuite/cli` |
| [boss-cli](https://github.com/jackwener/boss-cli) | Legacy BOSS直聘 scraper | `uv tool install kabi-boss-cli` |

## License

MIT
