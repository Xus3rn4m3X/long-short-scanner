# Long/Short Scanner

Standalone GitHub Pages dashboard showing the **Consolidation Breakout/Breakdown Pullback** scanner:
- **LONG Setups** on top (green)
- **SHORT Setups** down below (red)
- Auto-refreshes every **10 minutes** via GitHub Actions during US market hours (`13:00–21:59 UTC`, Mon–Fri) + client-side auto-refresh every 10 minutes.
- Completely separate from `qqq-dashboard`.

## Files
- `index.html` — Single-page dark-mode scanner dashboard with inline SVG pattern previews (showing the consolidation box, breakout/breakdown leg, and circle trigger).
- `scanner.py` — Python scanner mirroring the thinkorswim (thinkScript) Long & Short logic across `15m`, `1h`, and `1d` timeframes.
- `watchlist.txt` — Editable list of stock/ETF tickers to scan (one per line).
- `data.json` — Automatically updated scan output committed by GitHub Actions.
- `.github/workflows/scan.yml` — Scheduled 10-minute GitHub Actions workflow.

## Notes
- Market data comes from Yahoo Finance (`yfinance`). Free intraday data can be slightly delayed and GitHub Actions cron runs are best-effort (typically every 10–15 minutes).
- You can trigger a fresh scan anytime from **Actions → Run Long/Short Scanner → Run workflow**.
- Edit `watchlist.txt` and commit to automatically run a fresh scan on your updated symbols.
