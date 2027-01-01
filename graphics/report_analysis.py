"""Runs the CSV analyser on finished reports in a separate process.

A process, not a thread: analysis is pure Python and would otherwise hold the interpreter lock
while the simulation runs. The CSV is only read. One job runs at a time.
"""
import subprocess
import sys
from pathlib import Path
from time import perf_counter
from typing import NamedTuple

SCRIPT = Path(__file__).resolve().parents[1]/'tools'/'Evolution-CSV-Analyser'/'analyse_evolution.py'
TIMEOUT = 120
# Windows: no console window, and give way to the simulation.
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)


class Result(NamedTuple):
    source: Path
    summary: Path
    error: str  # Empty on success.
    note: str


class ReportAnalysis:
    def __init__(self):
        self.queue = {}  # CSV path: (bytes to read, note). A later request replaces an earlier one.
        self.job = None  # (process, source, summary, size, note, deadline)
        self.done = {}   # CSV path: bytes covered by its last successful summary.
        self.written = set()
        self.failed = []

    def summary_path(self, source):
        """NAME.md beside NAME.csv. A file this session did not write is never replaced."""
        dest, number = source.with_suffix('.md'), 1
        while dest.exists() and dest not in self.written:
            number += 1
            dest = source.with_name(f'{source.stem}-{number}.md')
        return dest

    def request(self, source, note='', quiet=False):
        """quiet: skip when the summary already covers the whole file."""
        source = Path(source)
        try:
            size = source.stat().st_size
        except OSError as exc:
            self.failed.append(Result(source, source.with_suffix('.md'), str(exc), note))
            return
        if self.job and self.job[1] == source and self.job[3] == size:
            return
        if quiet and (self.done.get(source) == size or source in self.queue and self.queue[source][0] == size):
            return
        self.queue[source] = size, note
        self._start()

    def _start(self):
        while self.queue and not self.job:
            source = next(iter(self.queue))
            size, note = self.queue.pop(source)
            dest = self.summary_path(source)
            try:
                process = subprocess.Popen(
                    [sys.executable, '-B', '-X', 'utf8', str(SCRIPT), '--auto', str(source), str(dest), str(size)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    text=True, encoding='utf-8', errors='replace', creationflags=FLAGS)
            except OSError as exc:
                self.failed.append(Result(source, dest, str(exc), note))
                continue
            self.job = process, source, dest, size, note, perf_counter()+TIMEOUT

    def _finish(self, wait=0.):
        """The running job's Result, or None while it is still working."""
        process, source, dest, size, note, deadline = self.job
        try:
            stderr = process.communicate(timeout=wait)[1] if wait else (
                None if process.poll() is None else process.communicate()[1])
        except subprocess.TimeoutExpired:
            stderr = None
        if stderr is None:
            if not wait and perf_counter() < deadline:
                return None
            process.kill()
            process.communicate()
            error = f'Analysis took over {TIMEOUT} seconds and was stopped.'
        elif process.returncode:
            lines = stderr.strip().splitlines()
            error = lines[-1] if lines else f'Analyser exit code {process.returncode}.'
        else:
            error = ''
        self.job = None
        if not error:
            self.done[source] = size
            self.written.add(dest)
        else:
            print(f'Analysis failed for {source}\n{stderr or error}', file=sys.stderr)
        return Result(source, dest, error, note)

    @property
    def busy(self):
        return bool(self.job or self.queue or self.failed)

    def poll(self):
        """Completed results since the last call. Never waits."""
        results, self.failed = self.failed, []
        if self.job:
            result = self._finish()
            if result:
                results.append(result)
        self._start()
        return results

    def flush(self):
        """Wait for everything outstanding. For closing the window."""
        results = []
        self._start()
        while self.job:
            results.append(self._finish(max(.1, self.job[5]-perf_counter())))
            self._start()
        return results+self.poll()
