"""Responsive layouts: a column grid that reflows with width, and a horizontal shelf."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, QVariantAnimation, QEasingCurve
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLayout, QScrollArea, QSizePolicy, QWidget

from novatube.ui.components.common import IconButton

DENSITY_WIDTH = {"compact": 220, "comfortable": 272, "spacious": 340}


class GridFlowLayout(QLayout):
    """Lays children out in equal-width columns; column count follows the available width."""

    def __init__(self, parent: QWidget | None = None, min_item_width: int = 272, hspacing: int = 18,
                 vspacing: int = 26, max_columns: int = 8):
        super().__init__(parent)
        self._items: list = []
        self.min_item_width = min_item_width
        self.hspacing = hspacing
        self.vspacing = vspacing
        self.max_columns = max_columns
        self.setContentsMargins(0, 0, 0, 0)

    # QLayout API
    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int):  # noqa: N802
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, apply=True)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.min_item_width, self.heightForWidth(self.min_item_width * 3))

    def minimumSize(self) -> QSize:  # noqa: N802
        return QSize(self.min_item_width // 2, 0)

    def set_min_item_width(self, width: int) -> None:
        if width != self.min_item_width:
            self.min_item_width = width
            self.invalidate()

    def columns_for(self, width: int) -> int:
        cols = max(1, (width + self.hspacing) // (self.min_item_width + self.hspacing))
        return min(cols, self.max_columns)

    def _do_layout(self, rect: QRect, apply: bool) -> int:
        items = [it for it in self._items if not it.isEmpty()]
        if not items:
            return 0
        m = self.contentsMargins()
        inner = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        cols = self.columns_for(inner.width())
        col_w = (inner.width() - (cols - 1) * self.hspacing) / cols
        y = inner.y()
        for row_start in range(0, len(items), cols):
            row = items[row_start:row_start + cols]
            heights = []
            for item in row:
                if item.hasHeightForWidth():
                    heights.append(item.heightForWidth(int(col_w)))
                else:
                    heights.append(item.sizeHint().height())
            row_h = max(heights)
            if apply:
                for i, item in enumerate(row):
                    x = inner.x() + round(i * (col_w + self.hspacing))
                    item.setGeometry(QRect(x, y, int(col_w), row_h))
            y += row_h + self.vspacing
        return y - self.vspacing - inner.y() + m.top() + m.bottom()


class GridWidget(QWidget):
    """Container hosting a GridFlowLayout, with helpers to fill/clear it."""

    def __init__(self, min_item_width: int = 272, hspacing: int = 18, vspacing: int = 26, parent: QWidget | None = None):
        super().__init__(parent)
        self.grid = GridFlowLayout(self, min_item_width, hspacing, vspacing)
        sp = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        sp.setHeightForWidth(True)
        self.setSizePolicy(sp)

    def add(self, widget: QWidget) -> None:
        self.grid.addWidget(widget)

    def clear(self) -> None:
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item and item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def widgets(self) -> list[QWidget]:
        return [self.grid.itemAt(i).widget() for i in range(self.grid.count()) if self.grid.itemAt(i).widget()]

    def set_density(self, density: str) -> None:
        self.grid.set_min_item_width(DENSITY_WIDTH.get(density, 272))

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self.grid.heightForWidth(width)


class Shelf(QWidget):
    """Horizontal row of fixed-width items with scroll arrows (chapters, continue watching…)."""

    def __init__(self, spacing: int = 14, parent: QWidget | None = None):
        super().__init__(parent)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(6)
        self.left = IconButton("chevron-left", "Scroll left", 32, 18, circle=True)
        self.right = IconButton("chevron-right", "Scroll right", 32, 18, circle=True)
        self.area = QScrollArea()
        self.area.setProperty("transparent", True)
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.content = QWidget()
        self.row = QHBoxLayout(self.content)
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(spacing)
        self.row.addStretch(1)
        self.area.setWidget(self.content)
        outer.addWidget(self.left, 0, Qt.AlignmentFlag.AlignVCenter)
        outer.addWidget(self.area, 1)
        outer.addWidget(self.right, 0, Qt.AlignmentFlag.AlignVCenter)
        self.left.clicked.connect(lambda: self.scroll_by(-1))
        self.right.clicked.connect(lambda: self.scroll_by(1))
        self.area.horizontalScrollBar().rangeChanged.connect(lambda *_: self._update_arrows())
        self.area.horizontalScrollBar().valueChanged.connect(lambda *_: self._update_arrows())
        self._anim = QVariantAnimation(self, duration=260, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda v: self.area.horizontalScrollBar().setValue(int(v)))

    def add(self, widget: QWidget) -> None:
        self.row.insertWidget(self.row.count() - 1, widget)
        self._fit_height()

    def clear(self) -> None:
        while self.row.count() > 1:
            item = self.row.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()

    def items(self) -> list[QWidget]:
        return [self.row.itemAt(i).widget() for i in range(self.row.count() - 1)]

    def _fit_height(self) -> None:
        h = max((w.sizeHint().height() for w in self.items()), default=0)
        self.area.setFixedHeight(h + 6)

    def scroll_by(self, direction: int) -> None:
        bar = self.area.horizontalScrollBar()
        target = max(0, min(bar.maximum(), bar.value() + direction * int(self.area.viewport().width() * 0.8)))
        self._anim.stop()
        self._anim.setStartValue(bar.value())
        self._anim.setEndValue(target)
        self._anim.start()

    def ensure_visible(self, widget: QWidget) -> None:
        self.area.ensureWidgetVisible(widget, 60, 0)

    def _update_arrows(self) -> None:
        bar = self.area.horizontalScrollBar()
        self.left.setEnabled(bar.value() > 0)
        self.right.setEnabled(bar.value() < bar.maximum())
        overflow = bar.maximum() > 0
        self.left.setVisible(overflow)
        self.right.setVisible(overflow)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_arrows()
