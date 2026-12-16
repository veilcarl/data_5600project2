
import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

solver_audit = {
    'sparse_fits': 0,
    'polished_fits': 0,
    'max_sparse_kkt': 0.0
}

def fit_model(A, target, method, C, ratio):
    # Identical ridge objective and Newton solver to archived Phase 4.
    X=np.column_stack([np.ones(len(A)),A]); n=A.shape[1]
    w=np.zeros(n+1); w[0]=np.log(target.mean()/(1-target.mean()))
    if method=='ridge':
        pen=np.r_[0.,np.full(n,1/C)]
        def obj(v):
            eta=X@v
            return np.logaddexp(0,eta).sum()-target@eta+.5*(pen*v)@v
        for _ in range(100):
            p=expit(X@w); g=X.T@(p-target)+pen*w
            if np.max(np.abs(g))<1e-7: break
            step=np.linalg.solve((X.T*(p*(1-p)))@X+np.diag(pen),g)
            f=obj(w); t=1.
            while obj(w-t*step)>f-1e-4*t*(g@step)+1e-12:
                t*=.5
                if t<1e-9: raise RuntimeError('Ridge line search failed')
            w-=t*step
        error=np.max(np.abs(X.T@(expit(X@w)-target)+pen*w))
        assert error<1e-5, ('Ridge convergence',error)
        return w,True,float(error)
    if method=='unpenalized':
        def obj(v):
            eta=X@v
            return np.logaddexp(0,eta).sum()-target@eta,X.T@(expit(eta)-target)
        fit=minimize(obj,w,jac=True,method='L-BFGS-B',options={'maxiter':2000,'ftol':1e-12,'gtol':1e-7})
        error=float(np.max(np.abs(obj(fit.x)[1])))
        # Numerical success is not proof of a finite, identifiable MLE.
        H=(X.T*(expit(X@fit.x)*expit(-X@fit.x)))@X
        stable=bool(fit.success and error<1e-4 and np.max(np.abs(fit.x))<25 and np.linalg.matrix_rank(H)==len(fit.x) and np.linalg.cond(H)<1e10)
        return fit.x,stable,error
    # Split slopes for a fast initial fit, then polish the original
    # nonsmooth objective if the independent optimality check fails.
    lam1=ratio/C; lam2=(1-ratio)/C
    def smooth(v):
        eta=X@v
        r=expit(eta)-target
        loss=np.logaddexp(0.,(1.-2.*target)*eta).sum()+.5*lam2*(v[1:]@v[1:])
        g=X.T@r; g[1:]+=lam2*v[1:]
        return float(loss),g
    def objective(v):
        return smooth(v)[0]+lam1*np.abs(v[1:]).sum()
    def unpack(v):
        return np.r_[v[0],v[1:n+1]-v[n+1:]]
    def split_obj(v):
        loss,g=smooth(unpack(v))
        return loss+lam1*v[1:].sum(),np.r_[g[0],g[1:]+lam1,-g[1:]+lam1]
    def kkt(v):
        _,g=smooth(v)
        b=v[1:]
        err=np.where(np.abs(b)>1e-7,np.abs(g[1:]+lam1*np.sign(b)),np.maximum(np.abs(g[1:])-lam1,0.))
        return float(max(abs(g[0]),np.max(err)))
    def soft(x,t):
        return np.sign(x)*max(abs(x)-t,0.)
    def canonical(v):
        v=v.copy(); v[1:][np.abs(v[1:])<=1e-7]=0.
        return v
    init=np.r_[w[0],np.zeros(2*n)]
    bounds=[(None,None)]+[(0,None)]*(2*n)
    fit=minimize(split_obj,init,jac=True,method='L-BFGS-B',bounds=bounds,options={'maxiter':3000,'ftol':1e-12,'gtol':1e-7})
    v=canonical(unpack(fit.x))
    error=kkt(v)
    solver_audit['sparse_fits']+=1
    if not np.isfinite(v).all():
        v=w.copy(); error=kkt(v)
    if error>1e-3:
        solver_audit['polished_fits']+=1
        # Proximal Newton: solve the local convex quadratic + L1
        # subproblem by coordinate descent, then line-search the exact
        # logistic objective. The tiny damping is only in the search
        # Hessian; it does not change the fitted objective or KKT check.
        for outer in range(150):
            if error<=1e-3: break
            eta=X@v; weight=expit(eta)*expit(-eta)
            _,g=smooth(v)
            H=(X.T*weight)@X
            H.flat[::n+2]+=np.r_[1e-9,np.full(n,lam2+1e-9)]
            z=v.copy(); qg=g.copy(); diag=np.diag(H)
            inner_tol=max(1e-7,min(1e-4,.05*error))
            for sweep in range(2500):
                largest=0.
                for j in range(n+1):
                    t=z[j]-qg[j]/diag[j]
                    new=t if j==0 else soft(t,lam1/diag[j])
                    change=new-z[j]
                    if change:
                        z[j]=new; qg+=change*H[:,j]
                        largest=max(largest,abs(change)*diag[j])
                if largest<inner_tol:
                    qe=np.where(np.abs(z[1:])>1e-9,np.abs(qg[1:]+lam1*np.sign(z[1:])),np.maximum(np.abs(qg[1:])-lam1,0.))
                    if max(abs(qg[0]),np.max(qe))<=inner_tol: break
            d=z-v; old=objective(v)
            descent=g@d+lam1*(np.abs(z[1:]).sum()-np.abs(v[1:]).sum())
            t=1.
            for _ in range(50):
                trial=canonical(v+t*d)
                if objective(trial)<=old+1e-4*t*min(descent,0.)+1e-12:
                    break
                t*=.5
            else:
                break
            v=trial; error=kkt(v)
    if not np.isfinite(v).all() or not np.isfinite(error) or error>1e-3:
        raise RuntimeError(f'{method} convergence failed after polishing: C={C}, ratio={ratio}, KKT={error}')
    solver_audit['max_sparse_kkt']=max(solver_audit['max_sparse_kkt'],error)
    return v,True,error

