"""Tables whose rows are updated in place, so that the selection and the scroll position stay."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QFrame, QHeaderView, QTreeWidget, QTreeWidgetItem

Role = Qt.ItemDataRole


class Row(QTreeWidgetItem):
    """A row that sorts by its values and not by their text."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values = ()
        self.lock = ""

    def show(self, values, texts):
        self.values = values
        for i, text in enumerate(texts):
            if self.text(i) != text:
                self.setText(i, text)

    def __lt__(self, other):
        i = self.treeWidget().sortColumn()
        a, b = self.values[i], other.values[i]
        return a < b if a != b else self.values[0] > other.values[0]


def table(name, columns, wide=0):
    """name says what it lists, for screen readers."""
    t = QTreeWidget()
    t.setAccessibleName(name)
    t.setHeaderLabels(columns)
    t.setFrameShape(QFrame.Shape.NoFrame)
    t.setUniformRowHeights(True)
    t.setAllColumnsShowFocus(True)
    t.setSortingEnabled(True)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.header().setStretchLastSection(False)
    for i in range(len(columns)):
        t.header().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch if i == wide else QHeaderView.ResizeMode.Interactive)
    return t
