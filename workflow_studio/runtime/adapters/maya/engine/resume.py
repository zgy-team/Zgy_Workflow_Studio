# -*- coding: utf-8 -*-
"""Background-only artifact checkpoints. Maya native exports cannot resume mid-file."""
import hashlib
import json
import os
import stat
import tempfile
import shutil
import time
import uuid
from . import disk_space

SCHEMA = 1

class CheckpointError(RuntimeError):
    pass


def atomic_json(path, value):
    fd, tmp = tempfile.mkstemp(prefix='.state-', dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _stamp(st):
    # 仅用于同一进程、同一次任务中识别文件是否已经发生变化。
    # 不写入断点，不代替续传后的完整 SHA-256 校验。
    return (st.st_dev, st.st_ino, st.st_mode, st.st_size,
            st.st_mtime_ns, st.st_ctime_ns)


def _path_stamp(path):
    st = os.stat(path, follow_symlinks=False)
    if not stat.S_ISREG(st.st_mode):
        raise RuntimeError('拒绝校验非普通文件：' + path)
    return _stamp(st)


def digest(path, report=None):
    before = os.stat(path)
    identity = _stamp(before)
    h = hashlib.sha256()
    done = 0
    if report:
        report("校验文件", 0, before.st_size, os.path.basename(path))
    with open(path, 'rb') as handle:
        if _stamp(os.fstat(handle.fileno())) != identity:
            raise RuntimeError('打开时文件发生变化：' + path)
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b''):
            h.update(chunk)
            done += len(chunk)
            if report:
                report("校验文件", done, before.st_size, os.path.basename(path))
        if _stamp(os.fstat(handle.fileno())) != identity:
            raise RuntimeError('读取期间文件发生变化：' + path)
    after = os.stat(path)
    if _stamp(after) != identity or done != before.st_size:
        raise RuntimeError('读取期间文件发生变化：' + path)
    if before.st_size <= 0:
        raise RuntimeError('文件为空：' + path)
    return [after.st_size, h.hexdigest()]


def dependency_signatures(paths):
    result = {}
    for path in paths:
        path = os.path.realpath(os.path.abspath(path))
        try:
            st = os.stat(path)
            result[path] = [st.st_size, st.st_mtime_ns]
        except FileNotFoundError:
            # 未加载/缺失引用也必须在续传时保持同一状态。
            result[path] = None
    return result


def job_root(project):
    return os.path.join(project, 'config', 'resume_jobs')


def new_directory(project):
    root = job_root(project)
    os.makedirs(root, exist_ok=True)
    return tempfile.mkdtemp(prefix='abcExp_job_', dir=root)


def candidates(project):
    root = job_root(project)
    if not os.path.isdir(root):
        return []
    result = []
    try:
        names=os.listdir(root)
    except OSError:
        return []
    for name in names:
        directory = os.path.join(root, name)
        if not name.startswith('abcExp_job_') or os.path.islink(directory):
            continue
        path = os.path.join(directory, 'job.json')
        if not os.path.isfile(path) or os.path.islink(path):
            continue
        try:
            with open(path, encoding='utf-8') as f:
                job = json.load(f)
            if job.get('resume_version') != SCHEMA or job.get('queued') or not job.get('config'):
                continue
            if os.path.realpath(job.get('snapshot', '')) != os.path.realpath(os.path.join(directory, 'scene.mb')):
                continue
            result.append((os.path.getmtime(path), directory, job))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return sorted(result, reverse=True)


class Checkpoint:
    def __init__(self, directory, job, dependencies, report=None):
        self.directory = directory
        self.report = report
        # 只复用当前 worker 已完成的全文件验证；重启后为空。
        self._verified = {}
        self.path = os.path.join(directory, 'checkpoint.json')
        self.output = os.path.realpath(job['config']['output_dir'])
        token = job['resume_id']
        if not isinstance(token, str) or len(token)!=32 or any(c not in '0123456789abcdef' for c in token):
            raise ValueError('续传标识无效')
        self.stage = os.path.join(self.output, '.abcExp_resume', token)
        for path in (os.path.dirname(self.stage), self.stage):
            if os.path.islink(path):
                raise RuntimeError('拒绝续传目录符号链接')
        os.makedirs(self.stage, exist_ok=True)
        signature = {
            'config': job['config'], 'snapshot': digest(job['snapshot'],report),
            'reference_replace': job.get('reference_replace'), 'fps': job.get('fps'),
            'timeline': job.get('timeline'), 'evaluation_mode': job.get('evaluation_mode'),
            'workspace': job.get('workspace'), 'current_time': job.get('current_time'),
            'fbx_settings': job.get('fbx_settings'), 'dependencies': dependency_signatures(dependencies),
        }
        if job['config'].get('enable_abc') and job['config'].get('abc_exact'):
            # The selected node paths already live in config. Include the
            # resolved geometry set after reference replacement as well.
            signature['abc_shape_paths'] = job.get('abc_shape_paths')
        # Round-trip tuples before comparing JSON.
        signature = json.loads(json.dumps(signature, sort_keys=True))
        self.data = {'schema': SCHEMA, 'signature': signature, 'artifacts': {}, 'names': None, 'published': {}, 'publishing': {}}
        if os.path.isfile(self.path):
            with open(self.path, encoding='utf-8') as f:
                loaded = json.load(f)
            if loaded.get('schema') != SCHEMA or loaded.get('signature') != signature:
                raise RuntimeError('场景、引用或导出配置已经变化，不能混用旧断点；请新建导出任务。')
            self.data = loaded
        self.data.setdefault("publishing",{})
        # 仅清理本任务私有目录内上次中断留下的临时文件，绝不清理最终目录。
        for name in os.listdir(self.stage):
            candidate=os.path.join(self.stage,name)
            if name.startswith(".abcExp_") and os.path.isfile(candidate) and not os.path.islink(candidate):
                os.unlink(candidate)
        self.save()

    def save(self):
        atomic_json(self.path, self.data)

    def names(self, base, final_base):
        if self.data['names'] is None:
            self.data['names'] = [base, final_base]
            self.save()
        return tuple(self.data['names'])

    def _name(self, path):
        name = os.path.basename(path)
        if not name or os.path.realpath(path) != os.path.realpath(os.path.join(self.stage, name)) or os.path.islink(path):
            raise RuntimeError('不合法的任务文件路径')
        return name

    def _verify(self, path):
        before = _path_stamp(path)
        fingerprint = digest(path, self.report)
        if _path_stamp(path) != before:
            raise CheckpointError('校验期间文件发生变化：' + path)
        self._verified[path] = (fingerprint, before)
        return fingerprint

    def _publish_fingerprint(self, path):
        name = self._name(path)
        # 已完成的 ABC/CSV/FBX 必须始终与持久化断点摘要一致。
        # 不允许发布阶段重新计算摘要后把被改写的文件当作成功。
        expected = next((row['digest'] for row in self.data['artifacts'].values()
                         if row['name'] == name), None)
        cached = self._verified.get(path)
        if cached and expected is not None and cached[0] == expected and _path_stamp(path) == cached[1]:
            # 真正发布时复制流仍会逐字节计算 SHA-256 并与此值核对。
            return expected
        fingerprint = self._verify(path)
        if expected is not None and fingerprint != expected:
            raise CheckpointError('已完成的断点文件已变更：' + name)
        return fingerprint

    def reuse(self, kind, path):
        row = self.data['artifacts'].get(kind)
        if not row:
            return False
        name = self._name(path)
        try:
            if row['name'] != name or not os.path.isfile(path) or self._verify(path) != row['digest']:
                raise CheckpointError('已完成的断点文件已变更或缺失：' + name)
        except (OSError, ValueError) as exc:
            raise CheckpointError('无法校验断点文件：'+name) from exc
        return True

    def record(self, kind, path):
        try:
            self.data['artifacts'][kind] = {'name': self._name(path), 'digest': self._verify(path)}
            self.save()
        except Exception as exc:
            raise CheckpointError('无法记录已完成断点：'+kind) from exc

    def publish(self, paths, no_overwrite=False, report=None):
        # All paths must come from this job. Retain staging copies until the entire job completed.
        checked = []
        for path in paths:
            if path:
                name = self._name(path)
                fingerprint = self._publish_fingerprint(path)
                destination = os.path.join(self.output, name)
                if os.path.islink(destination):
                    raise RuntimeError('拒绝覆盖输出链接：' + destination)
                actual = digest(destination,self.report) if os.path.isfile(destination) else None
                identical = actual == fingerprint
                old = self.data['published'].get(name)
                intent = self.data['publishing'].get(name)
                # 进程可能在原子发布后、记录完成前退出；仅凭持久化的意图及精确哈希恢复所有权。
                if intent and actual == intent:
                    old = intent
                    self.data['published'][name] = intent
                    self.data['publishing'].pop(name,None)
                    self.save()
                owned = bool(old and actual == old)
                if old and os.path.exists(destination) and not identical and not owned:
                    raise RuntimeError('已发布文件在外部被修改：' + destination)
                if no_overwrite and os.path.lexists(destination) and not identical and not owned:
                    raise FileExistsError('队列不允许覆盖已有输出：' + destination)
                checked.append((path, destination, fingerprint, identical, old if owned else None))
        disk_space.check(self.output, sum(fingerprint[0] for _,_,fingerprint,identical,_ in checked if not identical),
                         "发布实际容量预检")
        for i, (path, destination, fingerprint, identical, owned) in enumerate(checked, 1):
            if report:
                report('发布', i-1, len(checked), os.path.basename(destination))
            if identical and (not os.path.isfile(destination) or digest(destination) != fingerprint):
                raise RuntimeError('已发布文件在发布过程中变化')
            if not identical:
                disk_space.check(self.output, fingerprint[0], "发布文件空间检查")
                self.data['publishing'][os.path.basename(destination)] = fingerprint
                self.save()
                fd, tmp = tempfile.mkstemp(prefix='.abcExp_publish_', suffix=os.path.splitext(destination)[1], dir=self.stage)
                os.close(fd)
                try:
                    done = 0
                    hasher=hashlib.sha256()
                    if self.report:
                        self.report("复制文件",0,fingerprint[0],os.path.basename(destination))
                    checked_at=0.0
                    before = _path_stamp(path)
                    with open(path,"rb") as src, open(tmp,"wb") as dst:
                        if _stamp(os.fstat(src.fileno())) != before:
                            raise RuntimeError('复制时文件发生变化：' + path)
                        for chunk in iter(lambda:src.read(4*1024*1024),b""):
                            now=time.monotonic()
                            if now-checked_at>=0.25:
                                disk_space.check(self.output,purpose="复制文件空间检查")
                                checked_at=now
                            dst.write(chunk)
                            hasher.update(chunk)
                            done+=len(chunk)
                            if self.report:
                                self.report("复制文件",done,fingerprint[0],os.path.basename(destination))
                        if _stamp(os.fstat(src.fileno())) != before:
                            raise RuntimeError('复制时文件发生变化：' + path)
                        dst.flush()
                        os.fsync(dst.fileno())
                    if _path_stamp(path) != before or [done,hasher.hexdigest()] != fingerprint:
                        raise RuntimeError('发布文件校验失败')
                    if no_overwrite and not os.path.exists(destination):
                        if os.name == 'nt':
                            os.rename(tmp, destination)
                        else:
                            os.link(tmp, destination)
                    elif no_overwrite:
                        actual = digest(destination)
                        if owned and actual == owned:
                            os.replace(tmp, destination)
                        elif actual != fingerprint:
                            raise FileExistsError('输出已被其他任务占用：'+destination)
                    else:
                        os.replace(tmp, destination)
                finally:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
            self.data['published'][os.path.basename(destination)] = fingerprint
            self.data['publishing'].pop(os.path.basename(destination),None)
            self.save()
            if report:
                report('发布', i, len(checked), os.path.basename(destination))
        return [os.path.join(self.output, self._name(path)) if path else None for path in paths]

    def cleanup(self):
        # Only the explicitly owned stage directory.
        shutil.rmtree(self.stage)


def assign(job):
    job['resume_version'] = SCHEMA
    job.setdefault('resume_id', uuid.uuid4().hex)
    return job

def cleanup_stage(job):
    token = job.get("resume_id")
    if not isinstance(token,str) or len(token)!=32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("续传标识无效")
    parent = os.path.join(os.path.realpath(job["config"]["output_dir"]), ".abcExp_resume")
    target = os.path.join(parent,token)
    if os.path.isdir(target) and not os.path.islink(parent) and not os.path.islink(target):
        shutil.rmtree(target)


def cleanup_incomplete(job):
    """After the owned worker exits, release interrupted temporary bytes only.
    Never remove a checkpoint artifact, destination file, snapshot, or symlink.
    """
    token=job.get("resume_id")
    if not isinstance(token,str) or len(token)!=32 or any(c not in "0123456789abcdef" for c in token):
        raise ValueError("续传标识无效")
    parent=os.path.join(os.path.realpath(job["config"]["output_dir"]),".abcExp_resume")
    stage=os.path.join(parent,token)
    if not os.path.isdir(stage) or os.path.islink(parent) or os.path.islink(stage):
        return
    for name in os.listdir(stage):
        path=os.path.join(stage,name)
        if name.startswith(".abcExp_") and os.path.isfile(path) and not os.path.islink(path):
            os.unlink(path)
