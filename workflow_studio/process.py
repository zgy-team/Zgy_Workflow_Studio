"""Sequential workflow executor. Trusted built-ins only; stops on uncertainty."""
from pathlib import Path
import copy
import os
import uuid
from zgy_ui.qt import QtCore as c
from export_workbench.editor_model import prepare_run, resolve_program, _replace, _bytes, ROOT
from export_workbench.process import TaskProcess
from .compiler import compile_workflow
from .model import Workflow


class WorkflowProcess(c.QObject):
    statusChanged=c.Signal(str,str)
    nodeChanged=c.Signal(str,str,str)
    logReceived=c.Signal(str)
    busyChanged=c.Signal(bool)

    def __init__(self,parent=None,directory=None,child=None):
        super().__init__(parent)
        self.directory=Path(directory) if directory is not None else ROOT/"config"/"workflow_studio"/"runs"
        self.child=child or TaskProcess(self)
        self.child.statusChanged.connect(self._child_state)
        self.child.logReceived.connect(self.logReceived.emit)
        self.child.busyChanged.connect(self._child_busy)
        self.plan=None;self.index=0;self.current=None;self.state="idle";self.ledger=None
        self.cancel_requested=False;self.last_child=None;self.programs={}
        self.run_path=None;self.ledger_failed=False

    @property
    def busy(self):
        return self.plan is not None

    def _status(self,state,message):
        self.state=state
        self.statusChanged.emit(state,message)

    def _persist(self):
        try:
            if self.directory.is_symlink() or self.run_path.is_symlink():
                raise OSError("Run ledger cannot use a symlink")
            _replace(self.run_path,_bytes(self.ledger))
            return True
        except (OSError,ValueError) as exc:
            self.ledger_failed=True
            self.logReceived.emit("Run ledger failed: "+str(exc)+"\n")
            return False

    def start(self, workflow, executables):
        if self.busy or self.child.busy:
            raise RuntimeError("Workflow is already running")
        wf=Workflow.parse(workflow.document() if isinstance(workflow,Workflow) else workflow)
        plan=compile_workflow(wf)
        if plan.conflicts:
            raise FileExistsError("Workflow output already exists")
        programs={n.draft["host"]:resolve_program(n.draft["host"],executables.get(n.draft["host"],"")) for n in plan.tasks}
        if self.directory.is_symlink():raise OSError("Run ledger cannot use a symlink")
        self.directory.mkdir(parents=True,exist_ok=True)
        path=self.directory/(uuid.uuid4().hex+".json")
        ledger=dict(schema=1,workflow=wf.name,state="running",nodes=[
            dict(path=list(n.path),ref=n.ref,state="pending",message="",outputs=[str(a.path) for a in n.artifacts])
            for n in plan.nodes])
        with path.open("xb") as f:
            f.write(_bytes(ledger));f.flush();os.fsync(f.fileno())
        self.plan=plan;self.programs=programs;self.run_path=path;self.ledger=ledger
        self.cancel_requested=False;self.ledger_failed=False;self.index=0;self.current=None
        self.busyChanged.emit(True)
        self._status("running","Workflow started")
        c.QTimer.singleShot(0,self._advance)

    def _mark(self,index,state,message):
        record=self.ledger["nodes"][index]
        record.update(state=state,message=message)
        self.nodeChanged.emit("/".join(record["path"]),state,message)

    def _finish(self,state,message):
        if not self.busy:return
        for i,row in enumerate(self.ledger["nodes"]):
            if row["state"]=="pending":
                self._mark(i,"skipped","Not run")
        self.ledger["state"]=state
        if not self._persist() or self.ledger_failed:
            state="unknown";message+="; ledger not reliable"
        self.plan=None;self.current=None
        self._status(state,message)
        self.busyChanged.emit(False)

    def _advance(self):
        if not self.busy or self.child.busy:return
        if self.cancel_requested:
            self._finish("cancelled","Workflow stopped; completed outputs retained");return
        if self.ledger_failed:
            self._finish("unknown","Ledger unavailable");return
        while self.index<len(self.plan.nodes):
            n=self.plan.nodes[self.index]
            if n.draft is None:
                self._mark(self.index,"validated","Context planned")
                self.index+=1
                continue
            if not n.source.unchanged():
                self._mark(self.index,"failed","Source changed after preflight")
                self._finish("failed","Source changed after preflight");return
            if any(os.path.lexists(a.path) for a in n.artifacts):
                self._mark(self.index,"failed","Output collision after preflight")
                self._finish("failed","Output collision after preflight");return
            try:
                req=prepare_run(n.draft,self.programs[n.draft["host"]])
                if tuple(req.outputs)!=tuple(a.path for a in n.artifacts):
                    req.close();raise RuntimeError("Plan output changed")
            except (ValueError,OSError,RuntimeError) as exc:
                self._mark(self.index,"failed",str(exc));self._finish("failed",str(exc));return
            self.current=self.index;self.last_child=None
            self._mark(self.index,"starting","Launching trusted executor")
            if not self._persist():
                req.close();self._mark(self.index,"unknown","Ledger write failed")
                self._finish("unknown","Ledger write failed");return
            try:
                self.child.start(req)
            except (OSError,RuntimeError) as exc:
                self.current=None
                req.close();self._mark(self.index,"failed",str(exc));self._finish("failed",str(exc))
            return
        self._finish("succeeded","All planned tasks verified")

    def _child_state(self,state,message):
        if self.busy and self.current is not None:
            self.last_child=(state,message)
            self._mark(self.current,state,message)

    def _child_busy(self,busy):
        if busy or not self.busy or self.current is None:return
        index=self.current;self.current=None
        state,message=self.last_child or ("unknown","No terminal receipt status")
        if state not in {"succeeded","failed","cancelled","unknown"}:
            state="unknown";message="No terminal receipt status"
        self._mark(index,state,message)
        if not self._persist():
            self._finish("unknown","Ledger write failed after child completion");return
        if state!="succeeded":
            self._finish(state,message);return
        self.index=index+1
        c.QTimer.singleShot(0,self._advance)

    def cancel(self):
        if not self.busy or self.cancel_requested:return
        self.cancel_requested=True
        self._status("cancelling","Cancel current task; skip rest")
        if self.child.busy:self.child.cancel()
