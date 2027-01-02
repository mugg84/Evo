"""Self-contained visual report."""
import html

from reporting import markdown


def report(f):
    return f'<!DOCTYPE html><meta charset="utf-8"><pre>{html.escape(markdown.quick(f))}</pre>'
