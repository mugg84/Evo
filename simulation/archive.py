"""Immutable death records. Only the unfinished page and last lookup stay decoded."""
import json
import zlib
from dataclasses import fields
import numpy as np
from simulation.predation import Hunter

PAGE = 128
HUNTER_FIELDS = tuple(f.name for f in fields(Hunter))


class Archive:
    def __init__(self):
        self.pages = []
        self.pending = {}
        self.cached_page = None
        self.cache = {}

    def add(self, uid, life, hunter):
        stats = None if hunter is None else [getattr(hunter,k) for k in HUNTER_FIELDS]
        self.pending[uid] = (vars_for_life(life), stats)
        number = len(self.pages)
        if len(self.pending) == PAGE:
            self.pages.append(self.encode())
            self.pending = {}
        return number

    def encode(self):
        # The ID index lets a load skip decompressing the archived records.
        ids = np.fromiter(self.pending, dtype='<u4')
        raw = json.dumps(list(self.pending.values()), allow_nan=False, separators=(',',':'))
        return ids.tobytes() + zlib.compress(raw.encode(), 1)

    @staticmethod
    def decode(blob, count):
        ids = np.frombuffer(blob, dtype='<u4', count=count).tolist()
        rows = json.loads(zlib.decompress(blob[4*count:]))
        return dict(zip(ids, rows, strict=True))

    def lookup(self, number, uid):
        if number == len(self.pages):
            return self.pending[uid]
        if self.cached_page != number:
            self.cache = self.decode(self.pages[number], PAGE)
            self.cached_page = number
        return self.cache[uid]

    def write(self, file):
        for i, blob in enumerate(self.pages):
            file.writestr(f'lives/{i}', blob)
        if self.pending:
            file.writestr(f'lives/{len(self.pages)}', self.encode())

    def read(self, file, records, deaths):
        for start in range(0, deaths, PAGE):
            number = start // PAGE
            blob = file.read(f'lives/{number}')
            count = min(PAGE, deaths-start)
            for uid in np.frombuffer(blob, dtype='<u4', count=count).tolist():
                if not 0 < uid < len(records) or records[uid] is not None:
                    raise ValueError('Invalid archived ID')
                records[uid] = number
            if count == PAGE:
                self.pages.append(blob)
            else:
                self.pending = self.decode(blob, count)


def vars_for_life(r):
    return (r.parent, r.born, r.genes, r.digestion, r.swim, r.death, r.wet,
            r.meals, r.aquatic, r.hypoxia, r.thermal, r.children, r.generation, r.root, r.second_parent)
