"""One-page run report. Iterate the existing archive once, in storage order."""
from functools import lru_cache
import math
from PIL import Image, ImageChops, ImageDraw, ImageFont
from simulation.archive import PAGE
from simulation.genetics import Genes
from simulation.lineage import Life
from simulation.predation import Hunter
from version import VERSION
from graphics import visuals

BG='#08141e'
CARD='#112432'
LINE='#284354'
INK='#eff6fa'
DIM='#a4bdca'
MINT='#5ae3b8'
GOLD='#ffcc77'
ROSE='#ff9390'


def duration(seconds):
    m,s=divmod(int(seconds),60)
    h,m=divmod(m,60)
    return f'{h:02}:{m:02}:{s:02}' if seconds>=1 else f'{seconds:.3f} s'


def individuals(world):
    archive=world.lineage.archive
    for page in archive.pages:
        for uid,(life,hunter) in archive.decode(page,PAGE).items():
            yield uid,Life(*life),Hunter(*hunter) if hunter else None
    for uid,(life,hunter) in archive.pending.items():
        yield uid,Life(*life),Hunter(*hunter) if hunter else None
    for uid in world.lineage.living:
        yield uid,*world.lineage.inspect(uid,world.web)


def records(world):
    best=[None]*3
    generation=0
    for uid,life,hunter in individuals(world):
        end=world.history.tick if life.death is None else life.death
        generation=max(generation,life.generation)
        scores=(end-life.born,len(life.children),hunter.kills if hunter else 0)
        for i,v in enumerate(scores):
            if not v and i: continue
            if best[i] is None or (v,-uid)>best[i][:2]:
                best[i]=(v,-uid,life,hunter)
    return best,generation


def portrait(world,life,hunter,colour):
    g=Genes(*(life.genes or ()))
    affinity=[x for x in (life.swim,life.aquatic) if x is not None]
    score=sum(affinity)/len(affinity) if affinity else .5
    rgb=colour(round(score*100))
    tail=round(g.tail*6)/6 if world.genetics and world.genetics.appendages else None
    img=visuals.generate_organism_frames(frame_count=1,tail=tail,fins=round(g.fins*6)/6)[0]
    img=ImageChops.multiply(img,Image.new('RGBA',img.size,(*rgb,255)))
    if hunter:
        img.alpha_composite(visuals.armour_image(round(10*hunter.armour)))
        img.alpha_composite(visuals.mouth_image(round(10*hunter.attack),round(10*hunter.meat)))
    if world.sensory_range and world.base_angle:
        img.alpha_composite(visuals.sensor_image(max(0,min(12,round(8*(g.senses-.5)))),
                                                min(12,round(world.base_angle*g.vision/30))))
    img.alpha_composite(visuals.generate_nucleus_image(20),(46,14))
    stretch=math.sqrt(g.aspect)
    scale=min(3.35*g.size,364/(96*stretch),172*stretch/48)
    return img.resize((max(1,round(96*scale*stretch)),max(1,round(48*scale/stretch))),Image.Resampling.LANCZOS)


@lru_cache(None)
def font(size,bold):
    for name in (('arialbd.ttf','DejaVuSans-Bold.ttf') if bold else ('arial.ttf','DejaVuSans.ttf')):
        try: return ImageFont.truetype(name,size)
        except OSError: pass
    return ImageFont.load_default(size=size)


def sheet(world,colour):
    h=world.history
    elapsed=h.tick/h.hz
    winners,generation=records(world)
    rows=[(r[0],r[1]) for r in h.rows]
    if rows[-1][0]!=elapsed: rows.append((elapsed,len(world.organisms)))
    peak=max(v for _,v in rows)
    image=Image.new('RGB',(1600,1120),BG)
    d=ImageDraw.Draw(image)
    def text(x,y,value,size=22,fill=INK,bold=False,anchor='lm',width=1400):
        while size>11 and d.textlength(str(value),font(size,bold))>width: size-=1
        d.text((x,y),str(value),fill,font(size,bold),anchor=anchor)
    def panel(x,y,w,height):
        d.rounded_rectangle((x,y,x+w,y+height),18,CARD,LINE,2)
    s=world.survey
    extinct=not world.organisms
    text(60,55,f'EVOLUTION    /    {VERSION:<40}EXPERIMENT REPORT',19,MINT,True)
    text(60,119,'Population extinct' if extinct else 'Population snapshot',54,INK,True)
    text(1540,70,duration(elapsed),46,GOLD,True,'rm')
    text(1540,122,'SIMULATED DURATION',17,DIM,True,'rm')
    d.line((60,175,1540,175),LINE,2)
    for i,(label,value) in enumerate([('ALIVE',len(world.organisms)),('BIRTHS',h.births),('DEATHS',h.deaths),
                                       ('SAMPLED PEAK',peak),('DEEPEST GENERATION',generation)]):
        x=60+i*300
        text(x,219,label,17,DIM,True)
        text(x,270,f'{value:,}',41,INK,True,width=267)
    panel(60,325,1480,303)
    text(92,368,'Population history',27,INK,True)
    text(1508,368,'5-second samples + final count',19,DIM,False,'rm')
    maximum=max(2,math.ceil(peak/2)*2)
    for j in range(3):
        y=416+j*77
        text(169,y,f'{maximum*(2-j)//2:,}',17,DIM,False,'rm',74)
        d.line((190,y,1500,y),LINE,1)
    points=[]
    for t,v in rows:
        x=190+round(1310*t/(elapsed or 1))
        points.append((x,570-round(154*v/maximum)))
    if len(points)>1:
        d.polygon([(190,570),*points,(1500,570)],'#173e41')
        d.line(points,MINT,4)
    for x,y in (points[0],points[-1]):
        d.ellipse((x-6,y-6,x+6,y+6),fill=MINT)
    for i in range(5):
        text(190+327*i,600,duration(elapsed*i/4) if i else 'Start',17,DIM,False,'mm')
    text(60,680,'Individual records',30,INK,True)
    text(1540,680,'Lifetime totals   /   Lowest ID breaks ties',19,DIM,False,'rm')
    for i,(name,accent) in enumerate(zip(('LONGEST LIVED','MOST OFFSPRING','MOST KILLS'),(MINT,GOLD,ROSE))):
        x=60+i*500
        panel(x,720,480,310)
        text(x+24,758,name,18,accent,True)
        entry=winners[i]
        if not entry:
            text(x+240,880,'No offspring recorded' if i==1 else 'No kills recorded' if i==2 else 'No lives recorded',23,DIM,False,'mm')
            continue
        score,neg,life,hunter=entry
        text(x+456,758,f'#{-neg}',20,INK,True,'rm',205)
        icon=portrait(world,life,hunter,colour)
        image.paste(icon,(x+240-icon.width//2,852-icon.height//2),icon)
        value=duration(score/h.hz) if i==0 else f'{score:,} '+('offspring' if i==1 else 'kill' if score==1 else 'kills')
        text(x+240,943,value,32,accent,True,'mm',428)
        size=Genes(*(life.genes or ())).size
        text(x+240,992,f'Generation {life.generation:,}    /    Size {size:.2f}',20,DIM,False,'mm',432)
    seed=s.config['world']['random_seed']
    text(60,1074,f'World seed {seed}     /     {sum(h.eaten.values()):,} non-meat meals',19,DIM,width=710)
    text(1540,1074,f'{s.total:,} living species     /     {s.extinctions:,} species extinctions since tracking began',19,DIM,False,'rm',740)
    return image
