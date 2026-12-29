# -*- coding: utf-8 -*-
"""Real Qt 5/6 drag events delivered to the queue's viewport, no Maya GUI."""
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from abc_hair_exporter.qt_layout import QtCore, QtGui, QtWidgets, QueueDropList
from test_queue_drop import QueueDropTests

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

def drop(target, urls):
    data = QtCore.QMimeData()
    data.setUrls(urls)
    enter = QtGui.QDragEnterEvent(QtCore.QPoint(12,12),QtCore.Qt.CopyAction,data,
                                  QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    app.sendEvent(target.viewport(),enter)
    assert enter.isAccepted(), "viewport must accept local files without Maya scene opening"
    move = QtGui.QDragMoveEvent(QtCore.QPoint(15,15),QtCore.Qt.CopyAction,data,
                                QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    app.sendEvent(target.viewport(),move)
    assert move.isAccepted()
    event = QtGui.QDropEvent(QtCore.QPointF(15,15),QtCore.Qt.CopyAction,data,
                              QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    app.sendEvent(target.viewport(),event)
    assert event.isAccepted()
    assert not target.property("dqDropActive")
    app.processEvents()

fixture = QueueDropTests()
fixture.setUp()
try:
    a=fixture.make("A 空格.ma")
    b=fixture.make("B.mb")
    bad=fixture.make("not-scene.txt")
    target = QueueDropList(fixture.window._queue_add_paths)
    target.resize(360,190)
    target.show()
    app.processEvents()
    drop(target,[QtCore.QUrl.fromLocalFile(a),QtCore.QUrl.fromLocalFile(b),QtCore.QUrl.fromLocalFile(a),
                 QtCore.QUrl.fromLocalFile(bad),QtCore.QUrl("https://example.invalid/test.ma")])
    assert [e.job["source_file"] for e in fixture.window.batch.entries] == [a,b]
    assert fixture.prepare_mock.call_count==2
    drop(target,[QtCore.QUrl.fromLocalFile(b)])
    assert len(fixture.window.batch.entries)==2
    # A disabled drop is consumed inside the UI, and the controller rejects it.
    from abc_hair_exporter import core
    fixture.window.running=core._EXPORT_RUNNING=True
    target.set_drop_enabled(False)
    c=fixture.make("C.ma")
    drop(target,[QtCore.QUrl.fromLocalFile(c)])
    assert len(fixture.window.batch.entries)==2
    target.close()
    print("Qt viewport dragEnter/dragMove/drop, Chinese path, mixed inputs, duplicates and busy drop PASS")
finally:
    fixture.doCleanups()
