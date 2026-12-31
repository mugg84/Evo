// Evolution 16.6. No allocator, Python ABI, or external runtime required.
// All buffers belong to the caller. Build without fast-math or contraction.
#ifdef _WIN32
int _fltused=0;
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif
typedef long long I;
typedef double D;
static inline D absolute(D v){return v<0?-v:v;}

// In the small case the old dense matrix used original target order.
// Otherwise enumerate the same three sorted copies virtually, with a binary
// search per observer. This avoids allocating a dense mask or repeated arrays.
API I nearby(I n,I m,D width,D height,const D*x,const D*y,const D*fx,const D*fy,
             const D*limit,const I*order,I bands,I*scratch,I cap,I*r,I*c){
    I used=0;
    const I total=m;
    I *offset=scratch,*cursor=scratch+bands+1,*items=cursor+bands;
    if(bands>1){
        // Counting sort by y cell, preserving sorted x order in each band.
        // Store each target three times to avoid merging lists per query.
        for(I j=0;j<=bands;j++)offset[j]=0;
        for(I pass=0;pass<2;pass++){
            for(I k=0;k<total;k++){
                I j=order[k], b=(I)(fy[j]*(bands/height));
                if(b<0 || b>=bands)b=0;
                for(I t=b-1;t<=b+1;t++){
                    I cell=t<0?bands-1:t==bands?0:t;
                    if(!pass) offset[cell+1]++;
                    else items[cursor[cell]++]=j;
                }
            }
            if(!pass)for(I j=0;j<bands;j++){
                cursor[j]=offset[j];
                offset[j+1]+=offset[j];
            }
        }
    }
    for(I i=0;i<n;++i){
        if(bands>1){
            I b=(I)(y[i]*(bands/height));
            if(b<0 || b>=bands)b=0;
            order=items+offset[b];m=offset[b+1]-offset[b];
        }
        D a=limit[i], low=x[i]-a, high=x[i]+a;
        I start=0;
        if(order){
            if(a>=width*.5){low=x[i]-width*.5;high=x[i]+width*.5;}
            I end=m*3;
            while(start<end){
                I k=(start+end)/2;
                D pos=k<m?fx[order[k]]-width:k<2*m?fx[order[k-m]]:fx[order[k-2*m]]+width;
                if(pos<low) start=k+1; else end=k;
            }
        }
        for(I k=start;k<start+m && k<3*m;++k){
            I j=k;
            if(order){
                j=order[k<m?k:k<2*m?k-m:k-2*m];
                D pos=k<m?fx[j]-width:k<2*m?fx[j]:fx[j]+width;
                if(pos>high && a<width*.5)break;
            }else{
                D dx=absolute(x[i]-fx[j]);
                if(dx>a && dx<width-a)continue;
            }
            D dy=absolute(y[i]-fy[j]);
            if(dy>a && height-dy>a)continue;
            if(used==cap)return -1;
            r[used]=i;c[used]=j;++used;
        }
    }
    return used;
}

// Gather the nearest visible neighbour for each observer and each retinal
// sector. Preserve lower target index on ties, independent of spatial order.
API I nearest(I n,const I*idx,const I*rows,const I*cols,const D*dist,
              const I*sector,I*best,I*pick,I*chosen){
    for(I t=0;t<n;t++){
        I a=idx[t], r=rows[a], k=r*8, s=k+1+sector[t];
        I b=best[k], d=best[s];
        if(b<0 || dist[a]<dist[b] || (dist[a]==dist[b] && cols[a]<cols[b]))best[k]=a;
        if(d<0 || dist[a]<dist[d] || (dist[a]==dist[d] && cols[a]<cols[d]))best[s]=a;
    }
    I p=0,q=0;
    for(I t=0;t<n;t++){
        I a=idx[t],k=rows[a]*8;
        if(best[k]==a)pick[p++]=a;
        if(best[k+1+sector[t]]==a)chosen[q++]=t;
    }
    return (p<<32)|q;
}

// Reduce visible food by kind and update all seven directional channels.
API I food(I n,const I*idx,const I*rows,const I*cols,const D*dist,const D*limit,
           const I*sector,const I*kind,I categories,I stride,D*signals,I*best,I*pick){
    for(I t=0;t<n;t++){
        I a=idx[t], r=rows[a], j=cols[a], type=kind[j];
        I slot=r*stride+sector[t]*7+type;
        D value=1.-.99*dist[a]/limit[a];
        if(value>signals[slot])signals[slot]=value;
        I key=r*categories+(categories==1?0:type), b=best[key];
        if(b<0 || dist[a]<dist[b] || (dist[a]==dist[b] && j<cols[b]))best[key]=a;
    }
    I p=0;
    for(I t=0;t<n;t++){
        I a=idx[t], key=rows[a]*categories+(categories==1?0:kind[cols[a]]);
        if(best[key]==a)pick[p++]=a;
    }
    return p;
}

// Reject impossible sightings before NumPy computes distances. Retain all
// potential contacts even outside sight. A margin leaves edge cases to NumPy.
API I screen(I n, I*r,I*c,const D*x,const D*y,const D*reach,const D*size,
             const D*vx,const D*vy,const D*view,D width,D height,D*dx,D*dy){
    I used=0;
    for(I i=0;i<n;++i){
        I a=r[i], b=c[i];
        if(a==b)continue;
        D u=x[b]-x[a], v=y[b]-y[a];
        if(u>width*.5)u-=width;else if(u< -width*.5)u+=width;
        if(v>height*.5)v-=height;else if(v< -height*.5)v+=height;
        D d2=u*u+v*v, contact=4.*(size[a]+size[b])+1e-8;
        if(d2>contact*contact){
            D radius=reach[a]+1e-8;
            if(d2>radius*radius)continue;
            D forward=u*vx[a]+v*vy[a]+1e-8;
            D t=view[a], bound=t*t*d2;
            if(t>=0 ? (forward<0 || forward*forward<bound) :
                       (forward<0 && forward*forward>bound)) continue;
        }
        r[used]=a;c[used]=b;dx[used]=u;dy[used]=v;
        ++used;
    }
    return used;
}
