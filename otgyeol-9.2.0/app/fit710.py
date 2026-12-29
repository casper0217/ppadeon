import numpy as np, cv2 as cv
import sym692, pants71, shirt71, coat71

def field(marks,width):
    p={}
    cx,cy,w=1296,1944,2592
    src,dst=np.split(np.array(marks,dtype=float)/width,2,axis=1)
    def k(q):
        t=((q[:,None]-dst)**2).sum(2)
        return t*np.log(t+1.e-14)
    L=np.c_[np.ones(len(dst)),dst]
    xy=np.indices((375,250),dtype='f')[::-1].transpose(1,2,0).reshape(-1,2)
    xy=((xy-[124.5,187])*w/250+[cx,cy])/2592
    vv=np.c_[k(xy),np.ones(len(xy)),xy]
    lam=p.get('strength',.00042)
    mask=(xy[:,0]>.03)&(xy[:,0]<.97)&(xy[:,1]>.11)&(xy[:,1]<1.42)
    for _ in range(14):
        A=k(dst)+np.eye(len(dst))*lam
        co=np.linalg.solve(np.block([[A,L],[L.T,np.zeros((3,3))]]),np.vstack([src-dst,np.zeros((3,2))]))
        shift=(vv@co*2592).reshape(375,250,2)
        jac=np.stack(np.gradient(shift,axis=(1,0)),axis=-1)*250/w
        sv=np.linalg.svd(np.eye(2)+jac.reshape(-1,2,2)[mask][::5],compute_uv=False)
        # The residual fit below keeps flat features aligned near the centre.
        if sv.min()>.798 and sv.max()<1.226:break
        lam*=1.42

    if sv.min()<.78 or sv.max()>1.25:return None
    return shift.astype('f')*(width/2592)

def apply(im,group,args):
    if not .66<im.width/im.height<.67:return im,''
    image=im.copy()
    if group.endswith('긴옷'):
        return image,' · 불투명 복원 '+str(coat71.clean(image))
    if not group.endswith(('상의','하의')):return im,''
    note=''
    if group.endswith('상의') and '--pins' in args:
        note=' · 소매 핀 '+str(shirt71.clean(image))
    if '--shape-fit' not in args:return image,note
    marks=(shirt71 if group.endswith('상의') else pants71).landmarks(image)
    delta=field(marks,im.width) if len(marks)>=4 else None
    if delta is None:return image,note+' · 기준점 보류'
    f=cv.resize(delta,im.size,interpolation=cv.INTER_CUBIC)
    f[:,:,0]+=np.arange(im.width,dtype='f')
    f[:,:,1]+=np.arange(im.height,dtype='f')[:,None]
    out=sym692.sample(image,f[:,:,0],f[:,:,1])
    a=np.asarray(out.getchannel('A'))
    if a[[0,-1]].max()>128 or a[:,[0,-1]].max()>128 or abs(float(a.sum())/max(1,np.asarray(image.getchannel('A')).sum())-1)>.03:
        return image,note+' · 변형 보류'
    out.info.update(im.info)
    return out,note+' · 5.0 자동 기준점 '+str(len(marks))
