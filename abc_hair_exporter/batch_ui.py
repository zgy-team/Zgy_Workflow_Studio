# -*- coding: utf-8 -*-
"""UI actions for the session queue; worker jobs run one at a time."""
import copy
import os
import shutil
import time
from . import core
from .batch_queue import Entry, Queue


def collect_scene_paths(paths):
    """Validate local inputs; folders add only immediate .ma/.mb children."""
    result, skipped, seen = [], [], set()
    for raw in paths:
        try:
            if not raw:
                raise ValueError("不是本地文件")
            path = os.path.realpath(os.path.abspath(os.fspath(raw)))
            if os.path.isdir(path):
                with os.scandir(path) as entries:
                    candidates = sorted((e.path for e in entries
                                         if os.path.splitext(e.name)[1].lower() in (".ma", ".mb")
                                         and e.is_file()), key=str.casefold)
                if not candidates:
                    skipped.append((path, "目录没有 Maya 场景（仅扫描当前层）"))
                    continue
            else:
                candidates = [path]
        except (OSError, TypeError, ValueError) as exc:
            skipped.append((str(raw), str(exc)))
            continue
        for name in candidates:
            candidate = os.path.realpath(name)
            identity = os.path.normcase(candidate).casefold()
            if os.path.splitext(candidate)[1].lower() not in (".ma", ".mb") or not os.path.isfile(candidate):
                skipped.append((candidate, "不是有效的 .ma/.mb 文件"))
            elif identity in seen:
                skipped.append((candidate, "重复文件"))
            else:
                seen.add(identity)
                result.append(candidate)
    return result, skipped


class BatchMixin:
    def _queue_refresh(self):
        if "queueList" not in self.controls or not core.cmds.window(self.WINDOW, exists=True):
            return
        control = self.controls["queueList"]
        previous = getattr(self, "_queue_displayed", [])
        selected = {previous[i] for i in self._queue_indices() if 0 <= i < len(previous)}
        self._control("textScrollList",control,edit=True,removeAll=True)
        self._queue_displayed = [e.directory for e in self.batch.entries]
        decorate = getattr(self, "_queue_decorate_row", None)
        for number,item in enumerate(self.batch.entries,1):
            kinds="/".join(name for key,name in (("enable_abc","ABC"),("enable_hair_ctrl","FBX"),("enable_csv","CSV")) if item.config.get(key))
            if item.config.get("enable_abc") and item.config.get("abc_exact"):
                kinds += " · 精确 {} 项".format(len(item.config.get("abc_models") or []))
            error = (" · " + item.error.strip().splitlines()[-1][:100]) if item.error.strip() else ""
            self._control("textScrollList",control,edit=True,append="{}. {} | {} | {}{}".format(number,item.state,item.label,kinds,error))
            if callable(decorate):
                decorate(control, number-1, item)
        restore = [i+1 for i,item in enumerate(self.batch.entries) if item.directory in selected]
        if restore:
            self._control("textScrollList",control,edit=True,selectIndexedItem=restore)
        counts = self.batch.counts()
        total = len(self.batch.entries)
        processed = total - counts["等待"] - counts["导出中"]
        text = "共 {} 项 · 等待 {} · 导出中 {} · 完成 {} · 部分 {} · 失败 {}".format(
            total,counts["等待"],counts["导出中"],counts["完成"],counts["部分完成"],counts["失败"])
        if counts["中断"]:
            text += " · 中断 {}".format(counts["中断"])
        if self.batch.error:
            text += " · " + self.batch.error
        if self.batch.active:
            text += " · 本项后暂停" if self.batch.pause_requested else " · 正在导出"
        summary = getattr(self,"_queue_summary",None)
        if callable(summary):
            summary(counts,total,processed)
        else:
            self._control("text",self.controls["queueStatus"],edit=True,label=text)
        idle = not self.running and not self.batch.running and not core._EXPORT_RUNNING and not core._PIPELINE_RUNNING and core._BACKGROUND_JOB is None
        can_append = idle or (self.batch.running and self.running)
        for key in ("queueAddCurrent","queueRemove","queueReload","queueUp","queueDown"):
            self._control("button",self.controls[key],edit=True,enable=idle)
        self._control("button",self.controls["queueAddFiles"],edit=True,enable=can_append)
        if "queueClearCompleted" in self.controls:
            self._control("button",self.controls["queueClearCompleted"],edit=True,enable=idle and bool(counts["完成"]))
        if "queueDropHint" in self.controls:
            self._control("text",self.controls["queueDropHint"],edit=True,label=
                          "拖入 .ma / .mb 或文件夹（当前层）" if can_append else "当前为单次导出，结束后可追加任务")
        if hasattr(control, "set_drop_enabled"):
            control.set_drop_enabled(can_append)
        if "queueProgress" in self.controls:
            paint = getattr(self, "_queue_paint_progress", None)
            if callable(paint):
                paint(processed,total)
        self._control("button",self.controls["queueStart"],edit=True,enable=idle and bool(counts["等待"]))
        self._control("button",self.controls["queuePause"],edit=True,enable=self.batch.running and not self.batch.pause_requested)
        if "queueResume" in self.controls:
            self._control("button",self.controls["queueResume"],edit=True,enable=idle and any(counts[k] for k in ("中断","失败","部分完成")))
        refresh = getattr(self,"_refresh_resume_controls",None)
        if callable(refresh):
            refresh()
        self._control("checkBox",self.controls["queueContinue"],edit=True,enable=idle)
        self._control("checkBox",self.controls["queueOverwrite"],edit=True,enable=idle)

    def _queue_config(self,require_current_reference=True,allow_running_files=False):
        busy = self.running or self.batch.running or core._EXPORT_RUNNING or core._PIPELINE_RUNNING or core._BACKGROUND_JOB is not None
        own_queue = allow_running_files and not require_current_reference and self.batch.running and self.running
        if busy and not own_queue:
            raise RuntimeError("导出正在运行，不能添加队列")
        replacement = self._reference_request()
        if replacement is not None:
            if require_current_reference:
                replacement = core.reference_swap.prepare(core.cmds,replacement)
            else:
                replacement = core.reference_swap.validate_saved(replacement)
        config = self._capture_export_config(replacement)
        if not any(config[k] for k in ("enable_abc","enable_hair_ctrl","enable_csv")):
            raise ValueError("请先在总览选择至少一种输出格式")
        if config["enable_abc"] and config.get("abc_exact"):
            config["abc_models"] = core.abc_selection.normalized_paths(config.get("abc_models"))
        elif config["enable_abc"] and not config["group_name"]:
            raise ValueError("请填写 ABC 根节点")
        error = core._output_dir_error(config["output_dir"])
        if error:
            raise ValueError(error)
        if not config["use_auto_timeline"] and config["manual_end"] < config["manual_start"]:
            raise ValueError("手动帧范围无效")
        return copy.deepcopy(config)

    def _queue_key(self,config,scene):
        base = config["custom_name"] or (os.path.splitext(os.path.basename(scene))[0] if scene else "")
        if not base:
            raise ValueError("未保存场景加入队列前，请设置自定义输出文件名")
        base = core.sanitize_filename(base) or "Alembic_export"
        return os.path.normcase(os.path.realpath(os.path.join(config["output_dir"],base))).casefold()

    def _queue_prepare_entry(self,config,source=None):
        config = copy.deepcopy(config)
        scene = source or core.cmds.file(query=True,sceneName=True) or ""
        key = self._queue_key(config,scene)
        directory = self.batch.new_directory()
        try:
            if source:
                job = core._prepare_file_job(config,source,directory)
            else:
                if not config.get("reference_replace"):
                    core._validate_replacement_targets(config)
                job = core._prepare_background_job(config,directory)
            job["queued"] = True
            job["queue_allow_overwrite"] = bool(self._get("queueOverwrite"))
            if self.batch.jobs_root:
                job["queue_worker_lock"] = os.path.join(self.batch.jobs_root,"worker.lock")
            label = os.path.basename(scene) if scene else config["custom_name"] + "（未保存快照）"
            label += " [文件]" if source else " [快照]"
            return Entry(label,key,directory,config,job)
        except Exception:
            shutil.rmtree(directory,ignore_errors=True)
            raise

    def _queue_add(self,config,source=None):
        scene = source or core.cmds.file(query=True,sceneName=True) or ""
        key = self._queue_key(config,scene)
        if any(e.output_key == key for e in self.batch.entries):
            raise ValueError("输出目录和名称重复： " + key)
        entry = self._queue_prepare_entry(config,source)
        try:
            self.batch.add(entry)
        except Exception:
            shutil.rmtree(entry.directory,ignore_errors=True)
            raise

    def _queue_add_current(self,*args):
        try:
            self._set_status("正在保存入队场景副本...")
            self._queue_add(self._queue_config())
            self._set_status("当前场景快照已入队")
        except Exception as exc:
            self._set_status("未能添加队列")
            core.cmds.warning("[QUEUE] " + str(exc))
        self._queue_refresh()

    def _queue_feedback(self,message):
        self._set_status(message)
        if "queueAddFeedback" in self.controls:
            self._control("text",self.controls["queueAddFeedback"],edit=True,label=message)

    def _queue_add_files(self,*args):
        try:
            files = core.cmds.fileDialog2(fileMode=4,dialogStyle=2,caption="选择批量导出场景",
                                          fileFilter="Maya scenes (*.ma *.mb)") or []
            if files:
                self._queue_add_paths(files)
        except Exception as exc:
            self._queue_feedback("无法添加文件：" + str(exc))

    def _queue_add_paths(self, paths):
        # File picker and drag-and-drop use the exact same validation and transaction.
        entries, skipped = [], []
        committed = False
        try:
            files, skipped = collect_scene_paths(paths)
            if not files:
                self._queue_feedback("没有可添加的 Maya 场景 · 跳过 {} 项".format(len(skipped)))
                return 0
            config = self._queue_config(require_current_reference=False,allow_running_files=True)
            if len(files)>1 and config["custom_name"]:
                raise ValueError("多文件批量需要清空固定文件名，按各场景名称输出，避免覆盖")
            used = {e.output_key for e in self.batch.entries}
            for path in files:
                try:
                    key = self._queue_key(config,path)
                    if key in used:
                        raise ValueError("队列已有相同输出目录和名称")
                    entries.append(self._queue_prepare_entry(config,path))
                    used.add(key)
                except Exception as exc:
                    skipped.append((path,str(exc)))
            count = self.batch.add_many(entries,allow_running=True)
            committed = True
            self._queue_feedback("已添加 {} 项 · 跳过 {} 项{}".format(
                count,len(skipped)," · 正在运行的队列会依次处理" if self.batch.running else ""))
            return count
        except Exception as exc:
            if not committed:
                for entry in entries:
                    shutil.rmtree(entry.directory,ignore_errors=True)
            self._queue_feedback("未能添加队列：" + str(exc))
            core.cmds.warning("[QUEUE] " + str(exc))
            return 0
        finally:
            for path,reason in skipped[:20]:
                core.cmds.warning("[QUEUE] 跳过 {}：{}".format(path,reason))
            if len(skipped)>20:
                core.cmds.warning("[QUEUE] 另有 {} 项未列出".format(len(skipped)-20))
            self._queue_refresh()

    def _queue_indices(self):
        return [int(i)-1 for i in (self._control("textScrollList",self.controls["queueList"],query=True,selectIndexedItem=True) or [])]

    def _queue_reload(self,*args):
        if self.running or self.batch.running:
            core.cmds.warning("队列运行时不能重新读取")
            return
        self.batch = Queue(core.preferences._project_root())
        self._queue_refresh()

    def _queue_move(self,direction):
        selected=self._queue_indices()
        if len(selected)!=1:
            core.cmds.warning("请选择一个等待任务进行排序。")
            return
        try:
            self.batch.move(selected[0],direction)
        except Exception as exc:
            core.cmds.warning("[QUEUE] "+str(exc))
        self._queue_refresh()

    def _queue_up(self,*args):
        self._queue_move(-1)

    def _queue_down(self,*args):
        self._queue_move(1)

    def _queue_remove(self,*args):
        try:
            self.batch.remove(self._queue_indices())
        except Exception as exc:
            core.cmds.warning("[QUEUE] " + str(exc))
        self._queue_refresh()

    def _queue_clear_completed(self,*args):
        try:
            indexes = [i for i,item in enumerate(self.batch.entries) if item.state=="完成"]
            if indexes:
                self.batch.remove(indexes)
                self._queue_feedback("已清理 {} 个完成记录，输出和日志保留".format(len(indexes)))
        except Exception as exc:
            core.cmds.warning("[QUEUE] " + str(exc))
        self._queue_refresh()

    def _queue_log(self,*args):
        picks = self._queue_indices()
        if len(picks)!=1 or not 0<=picks[0]<len(self.batch.entries):
            core.cmds.warning("请选中一项查看其后台日志。")
            return
        item = self.batch.entries[picks[0]]
        if not item.log or not os.path.isfile(item.log):
            core.cmds.warning("所选任务暂无日志。")
            return
        core.cmds.launch(directory=os.path.dirname(item.log))

    def _queue_resume(self,*args):
        picks=self._queue_indices()
        if len(picks)!=1:
            core.cmds.warning("请选择一项失败、中断或部分完成的任务")
            return
        try:
            self.batch.retry(picks[0])
            self._set_status("已加入等待队列，开始 / 继续即可从断点导出")
        except Exception as exc:
            self._set_status("不能续传："+str(exc))
            core.cmds.warning("[QUEUE] "+str(exc))
        self._queue_refresh()

    def _queue_start(self,*args):
        if self.running or core._EXPORT_RUNNING or core._PIPELINE_RUNNING or core._BACKGROUND_JOB is not None:
            core.cmds.warning("已有导出在进行，请稍候。")
            return
        try:
            if not self.batch.begin(self._get("queueContinue")):
                core.cmds.warning("队列没有等待任务。")
                return
        except Exception as exc:
            core.cmds.warning("[QUEUE] 无法启动：" + str(exc))
            self._set_status("队列未启动，检查项目 config 权限或其他 Maya")
            return
        self.running = core._EXPORT_RUNNING = True
        for key in ("export","close"):
            self._control("button",self.controls[key],edit=True,enable=False)
        self._queue_launch_next()

    def _queue_pause(self,*args):
        self.batch.request_pause()
        self._queue_refresh()
        self._set_status("已请求暂停，当前任务结束后停止")

    def _queue_progress(self,item,event):
        if self.batch.active is item:
            idx = self.batch.entries.index(item)+1
            event = dict(event,eta_detail=event.get("detail",""),detail="队列 {}/{} · {}".format(idx,len(self.batch.entries),event.get("detail","")))
            self._progress_update(event)

    def _queue_launch_next(self):
        if not core.cmds.window(self.WINDOW,exists=True):
            self.batch.request_pause()
        item = self.batch.next()
        if item is None:
            self.running = core._EXPORT_RUNNING = False
            if core.cmds.window(self.WINDOW,exists=True):
                for key in ("export","close"):
                    self._control("button",self.controls[key],edit=True,enable=True)
                counts = self.batch.counts()
                message = "队列已暂停" if counts["等待"] else "队列已结束"
                self._set_status(self.batch.error or (message + " · 完成 {} · 部分 {} · 失败 {}".format(counts["完成"],counts["部分完成"],counts["失败"])))
                self._queue_refresh()
                self._refresh_resume_controls()
            return
        self.progress_started = time.monotonic()
        self._start_eta(item.config,item.job.get("source_scene",""),continuing=os.path.isfile(os.path.join(item.directory,"job.json")))
        self._queue_refresh()
        self._queue_progress(item,{"stage":"准备后台","detail":item.label})
        job = core._BackgroundJob(item.config,lambda result,error,log: self._queue_done(item,job,result,error,log))
        job.directory = item.directory
        job.prepared_job = item.job
        if os.path.isfile(os.path.join(item.directory,"job.json")):
            job.resuming = True
        job.on_progress = lambda event:self._queue_progress(item,event)
        core._BACKGROUND_JOB = job
        try:
            job.start()
            self.last_background_log = job.log_path
            self._refresh_resume_controls()
            self._control("button",self.controls["backgroundLog"],edit=True,enable=True)
            self._set_status("队列正在处理：" + item.label)
        except Exception as exc:
            # Never advance if a spawned process might still be alive.
            if job.process is not None and job.process.poll() is None:
                self.batch.request_pause()
                self._set_status("后台进程已启动但监控异常，暂停后续任务；请检查日志")
                try:
                    job.timer.start()
                except Exception:
                    core.cmds.warning("[QUEUE] 监控启动失败，当前后台可能仍运行。")
                return
            self.batch.request_pause()
            # 启动失败保留原快照及日志，不能误删此前完成的断点。
            self._queue_done(item,job,None,str(exc),job.log_path)

    def _queue_done(self,item,job,result,error,log):
        if core._BACKGROUND_JOB is not job or self.batch.active is not item:
            return
        core._BACKGROUND_JOB = None
        partial = False
        if result:
            lines,partial = self._result_lines(result,item.config)
            self.last_output_dir = item.config["output_dir"]
        else:
            lines = [error or "后台未返回结果"]
        # Space protection is a systemic condition, not a per-scene failure.
        # Pause even when the user selected continue-on-error.
        if getattr(job,"space_reason","") or "空间不足" in (error or "") or "无法检查磁盘空间" in (error or ""):
            self.batch.request_pause()
        if self.batch.finish(item,result,error or ("部分输出未生成" if partial else ""),partial,log,
                             cancelled=getattr(job,"cancel_requested",False)):
            self.last_background_log = log
            if core.cmds.window(self.WINDOW,exists=True):
                self._progress_finish(result,partial)
                self._show_result(item.state + "：" + item.label,"\n".join(lines + (["[LOG] "+log] if log else [])))
                if result:
                    self._control("button",self.controls["openDirectory"],edit=True,enable=True)
                self._queue_refresh()
            self._queue_launch_next()

    def _queue_window_closed(self,*args):
        # Window-manager close cannot cancel reliably on all Maya versions.
        # Pause between jobs and retain queue in the existing UI object for reopen.
        self.save()
        if self.batch.running:
            self.batch.request_pause()

    def _queue_confirm_close(self):
        # All pending entries/snapshots have already been saved to the local
        # project, so closing a paused or idle queue does not discard them.
        return not self.batch.running and self.batch.active is None
