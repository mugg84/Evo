import sys, glob, os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,ROOT); sys.dont_write_bytecode=True
import numpy as np
from simulation import checkpoint, accelerator
from simulation.species import Survey
from profile_evolution import create_world
def load(path):
    w,cfg,_=checkpoint.load(__import__('pathlib').Path(path),create_world)
    cfg['evolution']['csv_auto']=0
    w.survey=Survey(w,cfg,vars(w).pop('survey_state',None))
    w.survey.finish_recording=lambda world:None   # never write reports
    return w,cfg
def saves(): return sorted(glob.glob(ROOT+'/saves/*.evo'))
