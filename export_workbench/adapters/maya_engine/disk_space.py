# -*- coding: utf-8 -*-
"""Read-only geometry planning and disk protection. Sizes are estimates, not quotas."""
import os
import shutil
import time
import threading

MiB = 1024 ** 2
GiB = 1024 ** 3


class SpaceError(RuntimeError):
    pass


def human(value):
    if value is None:
        return '未知'
    value = max(0, int(value))
    if value >= GiB:
        return '{:.2f} GiB'.format(value / GiB)
    if value >= MiB:
        return '{:.1f} MiB'.format(value / MiB)
    return '{:.1f} KiB'.format(value / 1024)


def usage(path):
    # Resolve the actual existing directory, not just the Windows drive letter.
    # This also handles UNC paths and junctions when disk_usage supports them.
    path = os.path.abspath(path)
    while not os.path.exists(path):
        parent = os.path.dirname(path)
        if parent == path:
            raise SpaceError('无法检查磁盘空间：' + path)
        path = parent
    try:
        return shutil.disk_usage(os.path.realpath(path))
    except OSError as exc:
        raise SpaceError('无法检查磁盘空间：{}'.format(path)) from exc


def reserve(total):
    # Keep disk headroom; larger drives get a larger margin (not an absolute
    # guarantee when a native exporter writes a single very large block).
    return min(4 * GiB, max(256 * MiB, int(total * 0.02)))


def check(path, additional=0, purpose='导出'):
    u = usage(path)
    margin = reserve(u.total)
    additional = max(0, int(additional))
    if u.free < additional + margin:
        raise SpaceError('{}：空间不足，预计新增 {}，保留 {}，可用 {}。请更换目录或释放空间后续传。'.format(
            purpose, human(additional), human(margin), human(u.free)))
    return u.free, margin


def preflight(path, plan, allow_risk=False):
    """Return true only when user explicitly allows the low planning value.
    Real volume reserve, ZIP and publication checks cannot be bypassed.
    """
    try:
        check(path,plan['peak'][1],'导出容量预检')
        return False
    except SpaceError:
        if not allow_risk:
            raise
    check(path,plan['peak'][0],'较小估算容量预检')
    return True


def _count(cmds, shape, flag, fallback=None):
    try:
        v = cmds.polyEvaluate(shape, **{flag: True})
        if isinstance(v, bool) or not isinstance(v, (int,float)) or v < 0:
            raise ValueError(flag)
        return int(v)
    except Exception:
        if fallback is None:
            raise
        return fallback


def _sum_ranges(ranges):
    values=list(ranges)
    return (sum(x[0] for x in values), sum(x[1] for x in values))


def geometry(cmds, root, frames, exact_shapes=None):
    """At current evaluation time only. No time change or sample export."""
    low = high = 128 * 1024
    unknown = 0
    shapes = list(exact_shapes) if exact_shapes is not None else []
    try:
        if exact_shapes is None:
            shapes = cmds.ls(root, dag=True, shapes=True, long=True,
                         noIntermediate=True, allPaths=True) or []
            if cmds.nodeType(root) in ('mesh','nurbsCurve','nurbsSurface') and root not in shapes:
                shapes.append(root)
        if not shapes:
            return (0, 0), 1, 0
    except Exception:
        return (0, 0), 1, 0
    count = 0
    for shape in dict.fromkeys(shapes):
        try:
            kind = cmds.nodeType(shape)
            if kind == 'mesh':
                v = _count(cmds, shape, 'vertex')
                f = _count(cmds, shape, 'face')
                # A polygon with n corners triangulates to n-2 triangles.
                # Approximate face-vertices from triangle + 2*face counts.
                tri = _count(cmds, shape, 'triangle', max(v, f * 4))
                fv = max(v, tri + 2*f)
                uv = _count(cmds, shape, 'uvcoord', fv)
                # Positions + static face topology. Upper plan additionally
                # budgets normals, topology/UV/color samples every frame.
                static = 4*(fv+f)+8*uv+16*fv
                lo = 12*v*frames + static
                hi = (12*v + 12*fv + 4*(fv+f) + 12*max(uv,fv) + 16*fv + 256)*frames + static
                try:
                    # Maya may export multiple UV and color sets.
                    us = len(cmds.polyUVSet(shape, query=True, allUVSets=True) or [])
                    cs = len(cmds.polyColorSet(shape, query=True, allColorSets=True) or [])
                    hi += frames*(12*max(uv,fv)*max(0,us-1)+16*fv*max(0,cs-1))
                except Exception:
                    unknown += 1
            elif kind in ('nurbsCurve','nurbsSurface'):
                try:
                    cv = int(cmds.getAttr(shape+'.controlPoints', size=True))
                except Exception:
                    cv=0
                if cv < 1:
                    if kind=='nurbsCurve':
                        cv=int(cmds.getAttr(shape+'.spans'))+int(cmds.getAttr(shape+'.degree'))
                    else:
                        cv=(int(cmds.getAttr(shape+'.spansU'))+int(cmds.getAttr(shape+'.degreeU')))*(int(cmds.getAttr(shape+'.spansV'))+int(cmds.getAttr(shape+'.degreeV')))
                if cv<1:
                    raise ValueError('CV count')
                lo = 12*cv*frames + 16*cv
                hi = (32*cv+256)*frames + 32*cv
            else:
                # Unsupported or changing topology is not guessed as zero.
                unknown += 1
                continue
            low += lo + 128*frames
            high += hi + 256*frames
            count += 1
        except Exception:
            unknown += 1
    if not count:
        return (0,0), max(1,unknown), 0
    return (low, int(high*1.20)), unknown, count


def estimate(cmds, config, start, end, root, csv_columns=None, background=True,
             reuse=None, published=None, exact_shapes=None):
    """Calculate output range and conservative additional peak on the output volume.

    Reuse entries are existing completed stage sizes (already allocated); publish
    entries are only verified identical final files, not unrelated existing files.
    """
    if end < start:
        raise ValueError('帧范围无效')
    samples = end-start+1
    pre = max(0,int(config.get('pre_roll_frames',0))) if config.get('enable_abc') and config.get('enable_pre_roll') else 0
    parts = {}
    unknown = 0
    shape_count = 0
    if config.get('enable_abc'):
        parts['ABC'], unknown, shape_count = geometry(cmds, root, samples+pre, exact_shapes)
    if config.get('enable_hair_ctrl'):
        # Actual Hair export is a single animated control cube, not the rig.
        frames = samples+max(pre,1)
        parts['FBX'] = (64*1024+frames*128, 2*MiB+frames*4096)
    if config.get('enable_csv'):
        step = config.get('csv_step',1)
        valid_step=isinstance(step,int) and not isinstance(step,bool) and step>=1
        rows = (samples-1)//step+1 if valid_step else 0
        if csv_columns is None or not valid_step:
            unknown += 1
            parts['CSV'] = (0,0)
        else:
            # Cells may contain arbitrary-length strings, so never claim exact.
            parts['CSV'] = (rows*(12+max(1,csv_columns)*12)+4096,
                            rows*(24+max(1,csv_columns)*96)+65536)
    parts['TXT'] = (4096, 256*1024)
    reuse = reuse or {}
    published = published or {}
    for key,size in reuse.items():
        if key in parts and isinstance(size,int) and size >= 0:
            parts[key]=(size,size)
    if config.get('enable_zip'):
        low,high = _sum_ranges(parts.values())
        # Compression is content-dependent. Deflate can expand; plan for
        # uncompressed inputs plus overhead (including ZIP64 bookkeeping).
        parts['ZIP']=(max(4096, int(low*0.45)), zip_budget(high))
    final = _sum_ranges(parts.values())
    remaining = _sum_ranges(v for k,v in parts.items() if k not in reuse)
    publish = _sum_ranges(v for k,v in parts.items() if k not in published)
    peak = (remaining[0]+publish[0],remaining[1]+publish[1]) if background else remaining
    if config.get('enable_hair_ctrl') and 'FBX' not in reuse:
        peak=(peak[0]+parts['FBX'][0],peak[1]+parts['FBX'][1])
    return {'parts':parts, 'final':final, 'peak':peak, 'unknown':unknown,
            'shapes':shape_count, 'frames':samples+pre if config.get('enable_abc') else samples,
            'background':background}


def zip_budget(size):
    return int(size*1.03)+MiB


def describe(plan, path):
    ranges = lambda r: '{} ~ {}'.format(human(r[0]),human(r[1]))
    lines = ['预计成品：{}（{} 形状 / {} 帧）'.format(ranges(plan['final']),plan['shapes'],plan['frames']),
             '各文件：'+' / '.join('{} {}'.format(k, '未知' if v==(0,0) else ranges(v)) for k,v in plan['parts'].items() if k!='TXT'),
             '额外峰值空间（含暂存 / 发布）：{}'.format(ranges(plan['peak']))]
    if plan['unknown']:
        lines.append('部分节点 / 属性无法估算，以上仅为已知部分。实际大小取决于帧间变化和压缩率。')
    if path:
        try:
            u=usage(path); margin=reserve(u.total)
            lines.append('磁盘可用 {} · 保留 {}'.format(human(u.free),human(margin)))
            lines.append('预计空间不足' if u.free < plan['peak'][1]+margin else '已知预算通过（非精确保证）')
        except SpaceError as exc:
            lines.append(str(exc))
    return '\n'.join(lines)


class Watchdog:
    """Monitor without Maya/Qt calls. Stop only the child process we own."""
    def __init__(self, process, paths, interval=0.25, stage=None):
        self.process=process
        self.paths=tuple(dict.fromkeys(p for p in paths if p))
        self.interval=interval
        self.stage=stage
        self.status=None
        self.stop_event=threading.Event()
        self.reason=''
        self.thread=None

    def _run(self):
        last_sample=0.0
        while not self.stop_event.is_set() and self.process.poll() is None:
            try:
                free=None
                for idx,path in enumerate(self.paths):
                    available,_=check(path, purpose='运行时磁盘保护')
                    if idx==0:
                        free=available
                now=time.monotonic()
                if now-last_sample>=1:
                    last_sample=now
                    stage_size=staged_bytes(self.stage) if self.stage else None
                    self.status=(free,stage_size)
            except SpaceError as exc:
                if self.stop_event.is_set() or self.process.poll() is not None:
                    return
                self.reason=str(exc)
                try:
                    self.process.terminate()
                    try:
                        self.process.wait(timeout=3)
                    except Exception:
                        if self.process.poll() is None:
                            self.process.kill()
                except OSError:
                    pass
                return
            self.stop_event.wait(self.interval)

    def start(self):
        self.thread=threading.Thread(target=self._run, name='abc-disk-guard',daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()


def staged_bytes(path):
    if not os.path.isdir(path) or os.path.islink(path):
        return 0
    total=0
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    if entry.is_file(follow_symlinks=False):
                        total+=entry.stat(follow_symlinks=False).st_size
                except OSError:
                    pass
    except OSError:
        pass
    return total
