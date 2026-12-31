"""Append-only family records. Dead relatives retain traits, never brain matrices."""
from simulation.archive import Archive, vars_for_life, PAGE
from simulation.predation import Hunter
from dataclasses import dataclass, field


@dataclass(slots=True)
class Life:
    parent: int
    born: int
    genes: tuple | None
    digestion: tuple | None
    swim: float | None
    death: int | None = None
    wet: int = 0
    meals: list = field(default_factory=lambda: [0, 0, 0])
    aquatic: float | None = None
    hypoxia: bool = False
    thermal: tuple | None = None
    children: list = field(default_factory=list)
    generation: int = 0
    root: int = 0
    second_parent: int = 0


class Lineage:
    def __init__(self, world):
        self.archive = Archive()
        self.start = world.history.tick
        self.records = [None]  # zero means no recorded parent
        self.living = {}
        for organism in world.organisms:
            self.add(organism, bool(world.mobility))

    def register(self, entry):
        number = len(self.records)
        entry.root = number
        if entry.parent:
            parent = self.records[entry.parent]
            parent.children.append(number)
            entry.generation = parent.generation + 1
            entry.root = parent.root
        if entry.second_parent:
            other = self.records[entry.second_parent]
            other.children.append(number)
            entry.generation = max(entry.generation,other.generation+1)
        self.records.append(entry)
        return number

    def add(self, organism, motion, parent=0, second_parent=0):
        genes = organism.body.genes if organism.body else None
        entry = Life(parent, organism.born_tick, genes, organism.digestion,
                     organism.swim if motion else None, second_parent=second_parent)
        organism.uid = self.register(entry)
        self.living[organism.uid] = organism

    def retire(self, uid, web):
        hunter = web.records.pop(uid, None) if web else None
        self.records[uid] = self.archive.add(uid, self.records[uid], hunter)

    def inspect(self, uid, web):
        entry = self.records[uid]
        if isinstance(entry, int):
            row, stats = self.archive.lookup(entry, uid)
            return Life(*row), Hunter(*stats) if stats else None
        return entry, web.records.get(uid) if web else None

    def snapshot(self, organisms):
        ids = [o.uid for o in organisms]
        return dict(start=self.start, ids=ids, count=len(self.records)-1,
                    active=[vars_for_life(self.records[i]) for i in ids])

    @classmethod
    def from_archive(cls, world, data, file):
        book = cls.__new__(cls)
        book.start = data["start"]
        book.archive = Archive()
        book.living = {}
        count = data['count']
        deaths = count - len(world.organisms)
        if deaths < 0 or deaths > world.history.deaths or deaths > PAGE * len(file.filelist):
            raise ValueError('Invalid archive count')
        book.records = [None]*(count+1)
        for o, uid, row in zip(world.organisms, data['ids'], data['active'], strict=True):
            life = Life(*row)
            if (not 0 < uid <= count or uid in book.living or life.death is not None
                    or life.born != o.born_tick or not 0 <= life.parent < uid or not 0 <= life.second_parent < uid
                    or (life.second_parent and life.parent == life.second_parent)):
                raise ValueError('Invalid active family record')
            o.uid = uid
            book.records[uid] = life
            book.living[uid] = o
        book.archive.read(file, book.records, deaths)
        return book

    @classmethod
    def restore(cls, world, data):
        book = cls.__new__(cls)
        book.start = data["start"]
        book.archive = Archive()
        book.records = [None]
        book.living = {}
        for row in data["lives"]:
            entry = Life(*row)
            if not 0 <= entry.parent < len(book.records) or len(entry.meals) != 3:
                raise ValueError("Invalid family record")
            book.register(entry)
        for organism, uid in zip(world.organisms, data["ids"], strict=True):
            if not 0 < uid < len(book.records) or uid in book.living:
                raise ValueError("Invalid organism ID")
            entry = book.records[uid]
            if entry.death is not None or entry.born != organism.born_tick:
                raise ValueError("Inconsistent lifespan")
            organism.uid = uid
            book.living[uid] = organism
        return book
