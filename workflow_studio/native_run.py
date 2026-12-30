"""Host-neutral polling runner; Blender UI timers call poll without blocking."""
import os
import subprocess
import time
import uuid
from pathlib import Path
from .paths import PROJECT_ROOT as ROOT
from .runtime.task_profile import prepare_run, resolve_program, _replace, _bytes
from workflow_studio.runtime.receipt import verified
from .compiler import compile_workflow
from .model import Workflow
from .graph import parse_document

class NativeWorkflowRun:
    def __init__(self,directory=None,*,artifact_witness=None):
        self.directory=Path(directory) if directory else ROOT/"config"/"workflow_studio"/"native_runs"
        self.plan=None;self.child=None;self.request=None;self.stream=None
        self.state="idle";self.message="";self.ledger=None;self.index=0;self.deadline=None
        self.artifact_witness=artifact_witness  # Trusted optional Web result proof, never a renderer callback.

    @property
    def busy(self):return self.plan is not None

    def start(self,wf,executables):
        if self.busy:raise RuntimeError("Workflow already running")
        wf=parse_document(wf)
        plan=compile_workflow(wf)
        if plan.conflicts:raise FileExistsError("Output already exists")
        programs={n.draft["host"]:resolve_program(n.draft["host"],executables.get(n.draft["host"],"")) for n in plan.tasks}
        if self.directory.is_symlink():raise OSError("Run directory cannot use symlink")
        self.directory.mkdir(parents=True,exist_ok=True)
        run=self.directory/uuid.uuid4().hex;run.mkdir()
        self.run_path=run/"ledger.json";self.log_path=run/"worker.log"
        self.ledger=dict(schema=1,workflow=wf.name,state="running",nodes=[
            dict(path=list(n.path),ref=n.ref,state="pending",outputs=[str(a.path) for a in n.artifacts],message="")
            for n in plan.nodes])
        with self.run_path.open("xb") as f:f.write(_bytes(self.ledger));f.flush();os.fsync(f.fileno())
        self.plan=plan;self.programs=programs;self.index=0;self.deadline=None
        self.state="running";self.message="Workflow started"

    def _persist(self):
        try:
            if self.run_path.is_symlink():raise OSError("Ledger cannot use symlink")
            _replace(self.run_path,_bytes(self.ledger));return True
        except (OSError,ValueError) as exc:
            self.message="Ledger unavailable: "+str(exc);return False

    def _mark(self,state,message):
        self.ledger["nodes"][self.index].update(state=state,message=message)

    def _finish(self,state,message):
        for row in self.ledger["nodes"]:
            if row["state"]=="pending":row.update(state="skipped",message="Not run")
        self.ledger["state"]=state
        self.state=state;self.message=message
        if not self._persist():self.state="unknown"
        self.plan=None

    def _cleanup(self):
        try:
            if self.stream:self.stream.close()
            if self.request:self.request.close()
        except OSError:pass
        self.stream=None;self.request=None;self.child=None

    def poll(self):
        if not self.busy:return self.state
        if self.child is not None:
            code=self.child.poll()
            if code is None:
                if self.deadline is not None and time.monotonic()>=self.deadline:
                    try:self.child.kill()
                    except OSError:pass
                return self.state
            req=self.request
            proof=code==0 and verified(req.token,req.receipt,req.outputs)
            present=any(os.path.lexists(p) for p in req.outputs)
            cancelled=self.deadline is not None
            if proof and not cancelled and self.artifact_witness is not None:
                # The verified original receipt is still present. Hash only a
                # bounded allowlisted output, before temporary request cleanup.
                try:
                    self.artifact_witness.capture(self.index,self.plan.nodes[self.index],req)
                except Exception:
                    pass  # Optional digest proof is unavailable, not execution failure.
            self._cleanup()
            current="succeeded" if proof else ("unknown" if present or code==0 else ("cancelled" if cancelled else "failed"))
            self._mark(current,"Verified receipt" if proof else "No verified receipt; exit "+str(code))
            if not self._persist():self._finish("unknown","Ledger unavailable");return self.state
            if current!="succeeded":self._finish(current,"Child "+current);return self.state
            self.index+=1
        if self.deadline is not None:
            self._finish("cancelled","Stopped; verified outputs retained");return self.state
        while self.index<len(self.plan.nodes):
            node=self.plan.nodes[self.index]
            if node.draft is None:
                self._mark("validated","Context planned");self.index+=1;continue
            try:
                if not node.source.unchanged():raise RuntimeError("Source changed after preflight")
                if any(os.path.lexists(a.path) for a in node.artifacts):raise FileExistsError("Output collision")
                req=prepare_run(node.draft,self.programs[node.draft["host"]]);self.request=req
                if tuple(req.outputs)!=tuple(a.path for a in node.artifacts):raise RuntimeError("Plan changed")
                self._mark("starting","Launching");
                if not self._persist():
                    self._cleanup();self._mark("unknown","Ledger unavailable");self._finish("unknown","Ledger unavailable");return self.state
                self.stream=self.log_path.open("ab")
                env=os.environ.copy();env.update(req.env)
                self.child=subprocess.Popen([req.program]+req.args,cwd=str(req.directory),env=env,
                                            stdin=subprocess.DEVNULL,stdout=self.stream,stderr=subprocess.STDOUT,
                                            shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                self._mark("running","Host process started")
                return self.state
            except (ValueError,OSError,RuntimeError) as exc:
                self._cleanup();self._mark("failed",str(exc));self._finish("failed",str(exc));return self.state
        self._finish("succeeded","All task receipts verified")
        return self.state

    def cancel(self):
        if not self.busy or self.deadline is not None:return
        self.deadline=time.monotonic()+2.5;self.state="cancelling"
        if self.child:
            try:self.child.terminate()
            except OSError:pass

    def shutdown(self):
        self.cancel()
        until=time.monotonic()+5
        while self.busy and time.monotonic()<until:
            self.poll()
            if self.busy:time.sleep(.05)
        if self.busy:raise RuntimeError("Worker still active; cannot unload safely")
