"""Tools → Omni-Overlay: Text Size… — the only settings window."""
from aqt.qt import (QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout,
                    QHeaderView, QLabel, QPushButton, QSpinBox, QTableWidget, QVBoxLayout)
from aqt.utils import showWarning, tooltip

from . import config

SELECT_DECK = "Select a deck…"


def size_box(value, allow_default):
    """Percentage spin box; with allow_default, 0 reads 'Default'."""
    box = QSpinBox()
    box.setSuffix(" %")
    if allow_default:
        box.setRange(0, 400)
        box.setSingleStep(10)
        box.setSpecialValueText("Default")
        box.setValue(int(value) if config.is_positive_number(value) else 0)
    else:
        box.setRange(25, 400)
        box.setSingleStep(10)
        box.setValue(int(value) if config.is_positive_number(value) else 100)
    return box


class SettingsDialog(QDialog):
    COL_DECK, COL_FRONT, COL_BACK = 0, 1, 2

    def __init__(self, parent):
        super().__init__(parent)
        self.mw = parent
        self.setWindowTitle("Omni-Overlay — Text Size")
        self.resize(640, 460)
        self.conf = config.get()
        self.decks = sorted(d.name for d in self.mw.col.decks.all_names_and_ids())

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.front = size_box(self.conf.get("front_size"), False)
        self.back = size_box(self.conf.get("back_size"), False)
        form.addRow("Front (question) size:", self.front)
        form.addRow("Back (answer) size:", self.back)
        layout.addLayout(form)

        info = QLabel("Per-deck sizes override these for a deck and its subdecks. "
                      "<i>Default</i> uses the size above. Sizes also scale pictures, "
                      "Markdown and LaTeX.")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Deck", "Front", "Back"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(self.COL_DECK, QHeaderView.ResizeMode.Stretch)
        for col in (self.COL_FRONT, self.COL_BACK):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        for name, sizes in self.conf.get("deck_sizes", {}).items():
            self.add_row(name, sizes.get("front"), sizes.get("back"))
        layout.addWidget(self.table)

        row_buttons = QHBoxLayout()
        add = QPushButton("Add deck")
        add.clicked.connect(lambda: self.add_row())
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_selected)
        row_buttons.addWidget(add)
        row_buttons.addWidget(remove)
        row_buttons.addStretch(1)
        layout.addLayout(row_buttons)

        more = QLabel("Hotkeys, window size and position, opacity, click-through and the review "
                      "reminder: Tools → Add-ons → Omni-Overlay → Config.")
        more.setWordWrap(True)
        layout.addWidget(more)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def add_row(self, deck=None, front=None, back=None):
        row = self.table.rowCount()
        self.table.insertRow(row)
        combo = QComboBox()
        combo.addItems([SELECT_DECK] + self.decks)
        if deck:
            if combo.findText(deck) < 0:  # deck renamed/deleted: keep the setting
                combo.addItem(deck)
            combo.setCurrentText(deck)
        self.table.setCellWidget(row, self.COL_DECK, combo)
        self.table.setCellWidget(row, self.COL_FRONT, size_box(front, True))
        self.table.setCellWidget(row, self.COL_BACK, size_box(back, True))
        return row

    def remove_selected(self):
        rows = sorted({i.row() for i in self.table.selectionModel().selectedRows()}, reverse=True)
        if not rows and self.table.currentRow() >= 0:
            rows = [self.table.currentRow()]
        for row in rows:
            self.table.removeRow(row)

    def collect(self):
        """(deck_sizes dict, list of decks that appear more than once)."""
        sizes, dups = {}, []
        for row in range(self.table.rowCount()):
            deck = self.table.cellWidget(row, self.COL_DECK).currentText()
            if deck == SELECT_DECK:
                continue
            if deck in sizes and deck not in dups:
                dups.append(deck)
            front = self.table.cellWidget(row, self.COL_FRONT).value()
            back = self.table.cellWidget(row, self.COL_BACK).value()
            if front or back:  # a row left at Default/Default changes nothing
                sizes[deck] = {"front": front, "back": back}
            else:
                sizes.setdefault(deck, None)
        return {d: s for d, s in sizes.items() if s}, dups

    def save(self):
        sizes, dups = self.collect()
        if dups:
            showWarning("These decks are listed more than once: " + ", ".join(dups)
                        + ".\nRemove the extra rows, then save again.", parent=self)
            return
        conf = dict(self.conf)
        conf["hotkeys"] = dict(self.conf.get("hotkeys", {}))
        conf.update(front_size=self.front.value(), back_size=self.back.value(), deck_sizes=sizes)
        config.save(conf)
        from . import controller
        controller.apply_settings()
        tooltip("Omni-Overlay: text sizes saved", period=1500)
        self.accept()
