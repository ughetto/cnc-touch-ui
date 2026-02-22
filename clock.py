import sys
from dataclasses import dataclass
from typing import Dict, Optional, Callable

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QFrame, QMessageBox, QStackedWidget, QSizePolicy
)


# -----------------------------
# Helpers / Model
# -----------------------------

def fmt_3_3(value: float) -> str:
    """
    3 digits before decimal + 3 after decimal.
    Example: 5.2 -> 005.200
    """
    try:
        return f"{float(value):07.3f}"
    except Exception:
        return "000.000"


@dataclass
class Param:
    key: str
    label: str
    unit: str = ""
    value: float = 0.0
    lockable: bool = False
    locked: bool = False


class AppState:
    def __init__(self) -> None:
        # Manual/Servo
        self.motors_engaged: bool = True  # engaged = motori "agganciati" (non liberi)

        # Spianatura top
        self.spianatura: Dict[str, Param] = {
            "start_point": Param("start_point", "Punto di inizio", "mm", 0.000, lockable=True, locked=True),
            "end_point":   Param("end_point",   "Punto di fine",   "mm", 0.000, lockable=True, locked=True),
            "tot_depth":   Param("tot_depth",   "Profondità totale", "mm", 1.000),
            "pass_depth":  Param("pass_depth",  "Profondità di passata", "mm", 0.200),
            "speed":       Param("speed",       "Velocità utensile", "mm/s", 5.000),
            "tool_diam":   Param("tool_diam",   "Diametro utensile", "mm", 6.000),
        }

        # Foro largo
        self.foro_largo: Dict[str, Param] = {
            "center_fix":  Param("center_fix", "Fix sul centro del foro", "mm", 0.000, lockable=True, locked=True),
            "hole_diam":   Param("hole_diam",  "Diametro del foro", "mm", 20.000),
            "tot_depth":   Param("tot_depth",  "Profondità totale", "mm", 5.000),
            "pass_depth":  Param("pass_depth", "Profondità di passata", "mm", 0.500),
            "speed":       Param("speed",      "Velocità utensile", "mm/s", 4.000),
            "tool_diam":   Param("tool_diam",  "Diametro utensile", "mm", 6.000),
        }


# -----------------------------
# UI Widgets
# -----------------------------

class BigButton(QPushButton):
    def __init__(self, text: str, on_click: Optional[Callable] = None) -> None:
        super().__init__(text)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumHeight(90)
        font = QFont()
        font.setPointSize(18)
        font.setBold(True)
        self.setFont(font)
        if on_click:
            self.clicked.connect(on_click)


class ParamRow(QWidget):
    """
    A row: label + value field (touch) + optional lock button.
    """
    def __init__(
        self,
        param: Param,
        on_edit: Callable[[Param], None],
        on_toggle_lock: Optional[Callable[[Param], None]] = None,
    ) -> None:
        super().__init__()
        self.param = param
        self.on_edit = on_edit
        self.on_toggle_lock = on_toggle_lock

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(10)

        self.lbl = QLabel(param.label)
        f = QFont()
        f.setPointSize(14)
        self.lbl.setFont(f)
        self.lbl.setMinimumWidth(340)

        self.value_btn = QPushButton()
        self.value_btn.setMinimumHeight(52)
        self.value_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        f2 = QFont()
        f2.setPointSize(16)
        f2.setBold(True)
        self.value_btn.setFont(f2)
        self.value_btn.clicked.connect(self._edit_clicked)

        self.lock_btn: Optional[QPushButton] = None
        if param.lockable:
            self.lock_btn = QPushButton()
            self.lock_btn.setFixedSize(QSize(60, 52))
            self.lock_btn.clicked.connect(self._lock_clicked)

        layout.addWidget(self.lbl)
        layout.addWidget(self.value_btn)
        if self.lock_btn:
            layout.addWidget(self.lock_btn)

        self.refresh()

    def _edit_clicked(self) -> None:
        if self.param.lockable and self.param.locked:
            QMessageBox.information(self, "Bloccato", "Parametro bloccato (lucchetto attivo).")
            return
        self.on_edit(self.param)

    def _lock_clicked(self) -> None:
        if not self.on_toggle_lock:
            return
        self.on_toggle_lock(self.param)
        self.refresh()

    def refresh(self) -> None:
        unit = f" {self.param.unit}" if self.param.unit else ""
        self.value_btn.setText(f"{fmt_3_3(self.param.value)}{unit}")

        if self.lock_btn:
            # Simple text icon; puoi sostituire con PNG/SVG quando vuoi
            self.lock_btn.setText("🔒" if self.param.locked else "🔓")
            self.lock_btn.setToolTip("Blocca/Sblocca parametro")


class KeypadPage(QWidget):
    """
    Full-page keypad (not modal dialog) as requested.
    INVIO saves value; INDIETRO discards.
    """
    def __init__(self, on_done: Callable[[bool, str], None]) -> None:
        super().__init__()
        self.on_done = on_done
        self.current_param_name = ""
        self.buffer = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        self.title = QLabel("Parametro")
        ft = QFont()
        ft.setPointSize(18)
        ft.setBold(True)
        self.title.setFont(ft)

        self.display = QLabel("000.000")
        fd = QFont()
        fd.setPointSize(28)
        fd.setBold(True)
        self.display.setFont(fd)
        self.display.setFrameShape(QFrame.Panel)
        self.display.setFrameShadow(QFrame.Sunken)
        self.display.setAlignment(Qt.AlignVCenter | Qt.AlignRight)
        self.display.setMinimumHeight(70)
        self.display.setStyleSheet("padding: 10px;")

        root.addWidget(self.title)
        root.addWidget(self.display)

        grid = QGridLayout()
        grid.setSpacing(10)

        def mk_btn(txt: str, r: int, c: int, rs: int = 1, cs: int = 1) -> None:
            b = QPushButton(txt)
            b.setMinimumSize(QSize(90, 70))
            ff = QFont()
            ff.setPointSize(18)
            ff.setBold(True)
            b.setFont(ff)
            b.clicked.connect(lambda: self._key(txt))
            grid.addWidget(b, r, c, rs, cs)

        # Keypad layout
        keys = [
            ("7", 0, 0), ("8", 0, 1), ("9", 0, 2),
            ("4", 1, 0), ("5", 1, 1), ("6", 1, 2),
            ("1", 2, 0), ("2", 2, 1), ("3", 2, 2),
            ("0", 3, 0), (".", 3, 1), ("⌫", 3, 2),
        ]
        for k, r, c in keys:
            mk_btn(k, r, c)

        root.addLayout(grid)

        actions = QHBoxLayout()
        actions.setSpacing(10)

        self.back_btn = BigButton("INDIETRO", lambda: self.on_done(False, ""))
        self.ok_btn = BigButton("INVIO", self._commit)

        actions.addWidget(self.back_btn)
        actions.addWidget(self.ok_btn)
        root.addLayout(actions)

        self._render()

    def open_for(self, param_label: str, current_value: float) -> None:
        self.current_param_name = param_label
        self.buffer = fmt_3_3(current_value)  # start from current value
        self.title.setText(param_label)
        self._render()

    def _key(self, k: str) -> None:
        if k == "⌫":
            self.buffer = self.buffer[:-1]
        elif k == ".":
            if "." not in self.buffer:
                self.buffer = (self.buffer if self.buffer else "0") + "."
        else:
            # digit
            self.buffer += k

        # Keep reasonable length (prevents silly long input)
        if len(self.buffer) > 12:
            self.buffer = self.buffer[:12]

        self._render()

    def _render(self) -> None:
        self.display.setText(self.buffer if self.buffer else "0")

    def _commit(self) -> None:
        # Basic parse validation
        try:
            v = float(self.buffer)
        except Exception:
            QMessageBox.warning(self, "Valore non valido", "Inserisci un numero valido.")
            return

        # Optional: clamp to 0..999.999 if you want strict 3 digits before decimal
        if v < 0 or v > 999.999:
            QMessageBox.warning(self, "Fuori range", "Valore fuori range (0.000 - 999.999).")
            return

        self.on_done(True, fmt_3_3(v))


class JobPageBase(QWidget):
    """
    Base page with:
    - list of ParamRows
    - START + MAIN MENU buttons
    """
    def __init__(
        self,
        title: str,
        params: Dict[str, Param],
        go_main_menu: Callable[[], None],
        open_keypad: Callable[[Param], None],
    ) -> None:
        super().__init__()
        self.params = params
        self.open_keypad = open_keypad

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        header = QLabel(title)
        fh = QFont()
        fh.setPointSize(20)
        fh.setBold(True)
        header.setFont(fh)

        root.addWidget(header)

        # Params container
        self.rows: Dict[str, ParamRow] = {}
        for key, p in self.params.items():
            row = ParamRow(
                p,
                on_edit=self._on_edit_param,
                on_toggle_lock=self._toggle_lock,
            )
            self.rows[key] = row
            root.addWidget(row)

        root.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setSpacing(10)

        start_btn = BigButton("START", self._start_clicked)
        main_btn = BigButton("MAIN MENU", go_main_menu)

        buttons.addWidget(start_btn)
        buttons.addWidget(main_btn)
        root.addLayout(buttons)

    def _on_edit_param(self, param: Param) -> None:
        self.open_keypad(param)

    def _toggle_lock(self, param: Param) -> None:
        if not param.lockable:
            return
        param.locked = not param.locked

    def _start_clicked(self) -> None:
        # Placeholder: qui più avanti chiameremo il layer che dialoga col Teensy
        QMessageBox.information(self, "START", "Avvio lavorazione (placeholder).")

    def refresh(self) -> None:
        for row in self.rows.values():
            row.refresh()


class ManualServoPage(QWidget):
    def __init__(self, state: AppState, go_main_menu: Callable[[], None]) -> None:
        super().__init__()
        self.state = state

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        header = QLabel("Manuale / Servo")
        fh = QFont()
        fh.setPointSize(20)
        fh.setBold(True)
        header.setFont(fh)
        root.addWidget(header)

        info = QLabel(
            "Quando è acceso devi poter “sganciare” i motori per uso libero (volantini)\n"
            "o comando locale.\n\n"
            "Qui per ora è solo UI (nessun comando reale ai driver)."
        )
        fi = QFont()
        fi.setPointSize(14)
        info.setFont(fi)
        root.addWidget(info)

        self.toggle_btn = BigButton("", self._toggle)
        root.addWidget(self.toggle_btn)

        root.addStretch(1)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)

        # START anche qui, come richiesto (placeholder)
        start_btn = BigButton("START", self._start_clicked)
        main_btn = BigButton("MAIN MENU", go_main_menu)
        bottom.addWidget(start_btn)
        bottom.addWidget(main_btn)
        root.addLayout(bottom)

        self.refresh()

    def _toggle(self) -> None:
        self.state.motors_engaged = not self.state.motors_engaged
        self.refresh()

    def refresh(self) -> None:
        if self.state.motors_engaged:
            self.toggle_btn.setText("MOTORI: AGGANCIATI (tocca per SGANCIARE)")
        else:
            self.toggle_btn.setText("MOTORI: SGANCIATI (tocca per AGGANCIARE)")

    def _start_clicked(self) -> None:
        QMessageBox.information(self, "START", "Manuale/Servo START (placeholder).")


class MainMenuPage(QWidget):
    def __init__(
        self,
        go_manual: Callable[[], None],
        go_spianatura: Callable[[], None],
        go_foro: Callable[[], None],
        go_x: Callable[[], None],
        go_y: Callable[[], None],
    ) -> None:
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        header = QLabel("SEMIAUTOMATICO CNC - Main Menu")
        fh = QFont()
        fh.setPointSize(20)
        fh.setBold(True)
        header.setFont(fh)
        root.addWidget(header)

        grid = QGridLayout()
        grid.setSpacing(12)

        b1 = BigButton("1) Manuale / Servo", go_manual)
        b2 = BigButton("2) Spianatura (Top)", go_spianatura)
        b3 = BigButton("3) Foro largo", go_foro)

        b4 = BigButton("4) Spianatura faccia X", go_x)
        b4.setEnabled(False)  # come richiesto: presente ma non attiva

        b5 = BigButton("5) Spianatura faccia Y", go_y)
        b5.setEnabled(False)  # come richiesto: presente ma non attiva

        grid.addWidget(b1, 0, 0)
        grid.addWidget(b2, 0, 1)
        grid.addWidget(b3, 1, 0)
        grid.addWidget(b4, 1, 1)
        grid.addWidget(b5, 2, 0, 1, 2)

        root.addLayout(grid)
        root.addStretch(1)


# -----------------------------
# Main Window with navigation
# -----------------------------

class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Semiautomatico CNC - UI")

        self.state = AppState()
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Keypad page (single instance)
        self.keypad = KeypadPage(self._on_keypad_done)
        self._keypad_target_param: Optional[Param] = None
        self._keypad_return_index: int = 0

        # Pages
        self.page_main = MainMenuPage(
            go_manual=lambda: self._go(self.page_manual),
            go_spianatura=lambda: self._go(self.page_spianatura),
            go_foro=lambda: self._go(self.page_foro),
            go_x=lambda: QMessageBox.information(self, "Non disponibile", "Da sviluppare successivamente."),
            go_y=lambda: QMessageBox.information(self, "Non disponibile", "Da sviluppare successivamente."),
        )

        self.page_manual = ManualServoPage(self.state, go_main_menu=lambda: self._go(self.page_main))

        self.page_spianatura = JobPageBase(
            "Spianatura - Superficie Top",
            self.state.spianatura,
            go_main_menu=lambda: self._go(self.page_main),
            open_keypad=self._open_keypad_for_param,
        )

        self.page_foro = JobPageBase(
            "Foro largo",
            self.state.foro_largo,
            go_main_menu=lambda: self._go(self.page_main),
            open_keypad=self._open_keypad_for_param,
        )

        # Add to stack (order matters for index tracking)
        self.stack.addWidget(self.page_main)
        self.stack.addWidget(self.page_manual)
        self.stack.addWidget(self.page_spianatura)
        self.stack.addWidget(self.page_foro)
        self.stack.addWidget(self.keypad)

        self._go(self.page_main)

        # Touch-friendly
        self.setMinimumSize(1024, 600)

    def _go(self, page: QWidget) -> None:
        self.stack.setCurrentWidget(page)
        # refresh where needed
        if page is self.page_manual:
            self.page_manual.refresh()
        if page is self.page_spianatura:
            self.page_spianatura.refresh()
        if page is self.page_foro:
            self.page_foro.refresh()

    def _open_keypad_for_param(self, param: Param) -> None:
        self._keypad_target_param = param
        self._keypad_return_index = self.stack.currentIndex()
        self.keypad.open_for(param.label, param.value)
        self.stack.setCurrentWidget(self.keypad)

    def _on_keypad_done(self, accepted: bool, text_value: str) -> None:
        # Return back
        if accepted and self._keypad_target_param is not None:
            try:
                self._keypad_target_param.value = float(text_value)
            except Exception:
                pass

        # Back to previous page
        self.stack.setCurrentIndex(self._keypad_return_index)

        # Refresh current job page if needed
        cur = self.stack.currentWidget()
        if cur is self.page_spianatura:
            self.page_spianatura.refresh()
        elif cur is self.page_foro:
            self.page_foro.refresh()


def main() -> int:
    app = QApplication(sys.argv)

    w = MainWindow()
    # Fullscreen is typical on Raspberry touch UI:
    w.showFullScreen()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
