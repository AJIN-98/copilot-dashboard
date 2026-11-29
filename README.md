# Copilot Repo Dashboard

Pick a month and repository to see total lines, AI vs human lines, Copilot
generated/accepted (estimated), an AI-share trend and per-contributor usage.

## Files
- `index.html` - the dashboard (opens with sample data until you load yours)
- `build_copilot_data.py` - pulls GitHub data and writes `data.json`
- `serve.py` - serves this folder locally so `data.json` loads automatically

## Run it
1. Make a GitHub token and set it:
   - macOS/Linux: `export GITHUB_TOKEN=ghp_xxx`
   - Windows PowerShell: `$env:GITHUB_TOKEN="ghp_xxx"`
2. Build the data (needs Python 3, no packages).
   - Organization (full Copilot metrics; token needs Copilot metrics read + repo read):
     `python3 build_copilot_data.py --org YOUR_ORG --month 2026-11 --history 3`
   - Personal account (git data only; no Copilot generated/accepted numbers):
     `python3 build_copilot_data.py --org YOUR_USERNAME --personal --month 2026-11 --history 3`
   - Optional: `--repos repo1,repo2` to limit repos.
3. Start the dashboard: `python3 serve.py` (opens http://127.0.0.1:8000/).
   If you open `index.html` directly instead, use "Your data" to choose `data.json`.

## Notes
- AI lines = commits authored by Copilot (coding agent) or co-authored by Copilot.
  Accepted inline completions that a person commits count as human.
- Copilot reports have no repository field, so generated/accepted per repo are
  estimates: each person's monthly total shared by their lines in each repo.
- The script assumes the per-user report names the user `user_login` (falls back
  to `login` or `user`). If no Copilot rows appear, check that field in a report.
- Month-end: re-run step 2 with the new `--month`, then reload.
