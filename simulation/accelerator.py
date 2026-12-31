"""Optional x64 spatial kernels. Use the regular NumPy code on other hosts."""
import ctypes as ct
import os
from pathlib import Path
import platform
import numpy as np


def _load():
    if (os.getenv("EVOLUTION_NUMPY") or np.dtype(np.intp).itemsize != 8
            or platform.machine().lower() not in ("amd64","x86_64")):
        return None
    filename = "kernels166.dll" if os.name == "nt" else "kernels166.so"
    try:
        lib = ct.CDLL(str(Path(__file__).with_name(filename)))
        I,D,P = ct.c_int64,ct.c_double,ct.c_void_p
        lib.nearby.argtypes = [I,I,D,D]+[P]*6+[I,P,I,P,P]
        lib.screen.argtypes = [I]+[P]*9+[D,D,P,P]
        lib.screen.restype = I
        lib.nearest.argtypes = [I]+[P]*8
        lib.food.argtypes = [I]+[P]*7+[I,I,P,P,P]
        lib.nearby.restype = lib.nearest.restype = lib.food.restype = I
        return lib
    except (OSError,AttributeError):
        return None

lib = _load()
status = "native x64" if lib else "NumPy"


def nearby(w,x,y,fx,fy,limit):
    n,m = len(x),len(fx)
    x,y,fx,fy,limit = (np.ascontiguousarray(v,dtype=np.float64) for v in (x,y,fx,fy,limit))
    if (x.shape!=y.shape or limit.shape!=x.shape or fx.shape!=fy.shape
            or x.ndim!=1 or fx.ndim!=1):
        raise ValueError("Invalid spatial coordinate shapes")
    order = np.argsort(fx) if n*m>65536 else None
    bands=1
    if order is not None:
        radius=float(limit.max())
        if 0<radius<w.height/5:
            bands=int(w.height/max(radius*1.0001,w.height/512))
    scratch=np.empty(2*bands+1+(3*m if bands>1 else 0),np.intp)
    args = (n,m,w.width,w.height,x.ctypes.data,y.ctypes.data,fx.ctypes.data,
            fy.ctypes.data,limit.ctypes.data,order.ctypes.data if order is not None else None,bands,scratch.ctypes.data)
    capacity = min(n*m,max(256,n*(64 if bands>1 else 32)))
    while True:
        r,c = np.empty((2,capacity),dtype=np.intp)
        count = lib.nearby(*args,capacity,r.ctypes.data,c.ctypes.data)
        if count>=0:
            return r[:count],c[:count]
        capacity = min(n*m,capacity*2)


def nearest(idx,rows,cols,distance,sectors,count):
    best = np.full(count*8,-1,np.intp)
    pick,chosen = np.empty((2,len(idx)),np.intp)
    result = lib.nearest(len(idx),idx.ctypes.data,rows.ctypes.data,cols.ctypes.data,
                         distance.ctypes.data,sectors.ctypes.data,best.ctypes.data,
                         pick.ctypes.data,chosen.ctypes.data)
    return pick[:result>>32],chosen[:result&0xffffffff]


def food(idx,rows,cols,distance,limit,sectors,kinds,groups,signals,start):
    best = np.full(len(signals)*groups,-1,np.intp)
    pick = np.empty(len(idx),np.intp)
    n = lib.food(len(idx),idx.ctypes.data,rows.ctypes.data,cols.ctypes.data,
             distance.ctypes.data,limit.ctypes.data,sectors.ctypes.data,kinds.ctypes.data,
             groups,signals.shape[1],signals.ctypes.data+8*start,best.ctypes.data,pick.ctypes.data)
    return pick[:n]


def screen(w,r,c,x,y,reach,size,cosine,sine,view):
    dx,dy=np.empty((2,len(r)))
    vectors=[np.ascontiguousarray(v,dtype=np.float64) for v in (x,y,reach,size,cosine,sine,view)]
    n=lib.screen(len(r),r.ctypes.data,c.ctypes.data,*(v.ctypes.data for v in vectors),
                 w.width,w.height,dx.ctypes.data,dy.ctypes.data)
    return r[:n],c[:n],dx[:n],dy[:n]
