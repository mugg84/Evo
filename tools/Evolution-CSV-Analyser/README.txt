Evolution CSV analyser

Drop a CSV from the reports folder onto "Analyse Evolution.bat", or double-click
it to select files. Python 3.9+ is required, with no extra packages. The game's
virtual environment is used when present.

The summary is saved beside the CSV as NAME-summary.md. Existing summaries are
kept. The first world snapshot is the baseline; counts cover differences between
world snapshots. Each CSV stands alone.

Columns, thresholds and limits are described in docs/REPORTING.md.
