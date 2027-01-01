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
    def __init__(self,directory=None,*,artifact_witness=None,managed_stage=False):
        self.directory=Path(directory) if directory else ROOT/"config"/"workflow_studio"/"native_runs"
        self.plan=None;self.child=None;self.request=None;self.stream=None
        self.state="idle";self.message="";self.ledger=None;self.index=0;self.deadline=None
        self.artifact_witness=artifact_witness  # Trusted optional Web result proof, never a renderer callback.
        self.managed_stage=managed_stage is True  # Explicit trusted Web opt-in, not a draft field.
        self._launch_uncertain=False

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
        self.plan=plan;self.programs=programs;self.index=0;self.deadline=None;self._launch_uncertain=False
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

    def _managed_node(self,node):
        draft=node.draft
        formats={"builtin.blender.export.fbx@1.0.0":["fbx"],
                 "builtin.blender.export.obj-snapshot@1.0.0":["obj-snapshot"]}
        return bool(self.managed_stage and node.ref in formats and node.executor=="export.cli" and
                    draft["host"]=="blender" and draft["formats"]==formats[node.ref] and draft["options"]=={})

    def _stage_message(self,req,state,message):
        stage=req.managed_stage if req is not None else None
        if stage is None:return state,message
        if state=="unknown":
            return state,message+"；已保留本次暂存目录待核实："+stage.path.name+"；请勿重复导出"
        try:
            stage.cleanup(req.outputs,success=state=="succeeded")
        except (OSError,ValueError,RuntimeError):
            # A valid receipt still identifies the final files, but retained
            # private stage ownership is not confirmed. Never mark this run
            # safely retryable or automatically start the next task.
            reason="最终产物回执已核对，但暂存清理未确认" if state=="succeeded" else "本次暂存清理未确认"
            return "unknown",message+"；"+reason+"："+stage.path.name+"；请勿重复导出"
        return state,message

    def _cleanup(self):
        # All actual process exit/launch admission belongs to poll/start.
        # Generic request.close must never own the output staging directory.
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
            current="succeeded" if proof else ("unknown" if present or code==0 else ("cancelled" if cancelled else "failed"))
            message="Verified receipt" if proof else "No verified receipt; exit "+str(code)
            if self._launch_uncertain:
                current="unknown";message="Host launch bookkeeping unconfirmed; exit "+str(code)
            # poll() returned a real exit code. Managed stages intentionally
            # survive the worker: release only after classifying its receipt
            # and published files, never while the direct child may be alive.
            current,message=self._stage_message(req,current,message)
            if current=="succeeded" and proof and not cancelled and self.artifact_witness is not None:
                # The verified original receipt remains present. The managed
                # stage publication hardlink is gone before witness capture.
                try:
                    self.artifact_witness.capture(self.index,self.plan.nodes[self.index],req)
                except Exception:
                    pass  # Optional digest proof is unavailable, not execution failure.
            self._cleanup()
            self._mark(current,message)
            if not self._persist():self._finish("unknown","Ledger unavailable");return self.state
            if current!="succeeded":self._finish(current,message if req.managed_stage is not None else "Child "+current);return self.state
            self.index+=1
        if self.deadline is not None:
            self._finish("cancelled","Stopped; verified outputs retained");return self.state
        while self.index<len(self.plan.nodes):
            node=self.plan.nodes[self.index]
            if node.draft is None:
                self._mark("validated","Context planned");self.index+=1;continue
            attempted_spawn=False;preparing_managed=False
            try:
                if not node.source.unchanged():raise RuntimeError("Source changed after preflight")
                if any(os.path.lexists(a.path) for a in node.artifacts):raise FileExistsError("Output collision")
                preparing_managed=self._managed_node(node)
                if preparing_managed:
                    req=prepare_run(node.draft,self.programs[node.draft["host"]],managed_stage=True)
                else:
                    req=prepare_run(node.draft,self.programs[node.draft["host"]])
                self.request=req
                if tuple(req.outputs)!=tuple(a.path for a in node.artifacts):raise RuntimeError("Plan changed")
                self._mark("starting","Launching");
                if not self._persist():
                    state,message=self._stage_message(req,"unknown","Ledger unavailable")
                    self._cleanup();self._mark(state,message);self._finish(state,message);return self.state
                self.stream=self.log_path.open("ab")
                env=os.environ.copy();env.update(req.env)
                attempted_spawn=True
                self.child=subprocess.Popen([req.program]+req.args,cwd=str(req.directory),env=env,
                                            stdin=subprocess.DEVNULL,stdout=self.stream,stderr=subprocess.STDOUT,
                                            shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                self._mark("running","Host process started")
                return self.state
            except (ValueError,OSError,RuntimeError) as exc:
                if self.child is not None:
                    # A launch bookkeeping exception is not proof that the
                    # returned process handle stopped. Retain it until poll.
                    self._launch_uncertain=True
                    self.cancel();self.message="Host launch bookkeeping unconfirmed";return self.state
                state="unknown" if preparing_managed and (attempted_spawn or isinstance(exc,ReservationUnconfirmed)) else "failed"
                message=str(exc)
                if self.request is not None:state,message=self._stage_message(self.request,state,message)
                elif state=="unknown":message+="；本次暂存目录可能不完整，请勿重复导出"
                self._cleanup();self._mark(state,message);self._finish(state,message);return self.state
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
