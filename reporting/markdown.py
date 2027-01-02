"""Markdown reports."""
from reporting.data import clock


def quick(f):
    return '\n'.join([
        f'# Evolution report: {f.name}', '',
        f'- Covered: {clock(f.start_t)} to {clock(f.end_t)} simulated ({f.state})',
        f'- Population: {f.start["alive"]} to {f.now["alive"]}',
        f'- Births {f.total("births")}, deaths {f.total("deaths")}', ''])


detailed = quick
