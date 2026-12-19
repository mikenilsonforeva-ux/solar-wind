"""Интерфейс многомесячного импорта исторических индексов."""
from __future__ import annotations
from threading import Event
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
from solar_wind.data.database import Database
from solar_wind.data.historical_archive import HistoricalIndexArchive

class _ImportWorker(QThread):
    progress = Signal(str, int, int)
    finished_result = Signal(str)
    def __init__(self, database, start, end):
        super().__init__(); self.database=database; self.start_month=start; self.end_month=end; self.cancel_event=Event()
    def cancel(self): self.cancel_event.set()
    def run(self):
        archive=HistoricalIndexArchive(self.database); sy,sm=self.start_month; ey,em=self.end_month
        total=(ey*12+em)-(sy*12+sm)+1; done=0
        for offset in range(total):
            if self.cancel_event.is_set():
                self.finished_result.emit(f"Импорт остановлен после {done} из {total} месяцев."); return
            absolute=sy*12+sm-1+offset; year,month0=divmod(absolute,12); month=month0+1
            try: archive.import_month(year,month)
            except Exception as exc:
                self.finished_result.emit(f"Ошибка {year:04d}-{month:02d}: {exc}"); return
            done+=1; self.progress.emit(f"{year:04d}-{month:02d}",done,total)
        self.finished_result.emit(f"Импорт завершён: {done} месяцев.")

class HistoricalArchivePage(QWidget):
    def __init__(self,database:Database,parent=None):
        super().__init__(parent); self.database=database; self.worker=None
        layout=QVBoxLayout(self); title=QLabel("Исторический архив F10.7, Ap и SYM-H"); title.setObjectName("pageTitle"); layout.addWidget(title)
        note=QLabel("Импорт идёт в отдельном потоке, последовательно по месяцам. Данные сохраняются отдельно от оперативных измерений. Повторный запуск безопасен; остановка действует после текущего запроса."); note.setWordWrap(True); layout.addWidget(note)
        controls=QHBoxLayout(); self.start_year=QSpinBox(); self.start_year.setRange(1932,2100); self.start_year.setValue(2020)
        self.start_month=QComboBox(); self.end_year=QSpinBox(); self.end_year.setRange(1932,2100); self.end_year.setValue(2026); self.end_month=QComboBox()
        for combo in (self.start_month,self.end_month):
            for m in range(1,13): combo.addItem(f"{m:02d}",m)
        self.end_month.setCurrentIndex(11)
        for label,widget in (("С:",self.start_year),("",self.start_month),("По:",self.end_year),("",self.end_month)): controls.addWidget(QLabel(label)); controls.addWidget(widget)
        self.start_button=QPushButton("Начать импорт"); self.start_button.clicked.connect(self.start_import); controls.addWidget(self.start_button)
        self.cancel_button=QPushButton("Остановить"); self.cancel_button.setEnabled(False); self.cancel_button.clicked.connect(self.cancel_import); controls.addWidget(self.cancel_button)
        refresh=QPushButton("Обновить архив"); refresh.clicked.connect(self.refresh); controls.addWidget(refresh); controls.addStretch(); layout.addLayout(controls)
        self.status=QLabel("Выберите период от 1 до 24 месяцев."); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.table=QTableWidget(0,8); self.table.setHorizontalHeaderLabels(["Месяц UTC","Индекс","Источник","Точек","Минимум","Среднее","Максимум","Получено UTC"]); self.table.setAlternatingRowColors(True); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); self.table.horizontalHeader().setStretchLastSection(True); layout.addWidget(self.table,1); self.refresh()
    def start_import(self):
        start=(self.start_year.value(),self.start_month.currentData()); end=(self.end_year.value(),self.end_month.currentData()); count=(end[0]*12+end[1])-(start[0]*12+start[1])+1
        if count<1 or count>24: self.status.setText("Некорректный диапазон: выберите от 1 до 24 месяцев."); return
        self.worker=_ImportWorker(self.database,start,end); self.worker.progress.connect(self._progress); self.worker.finished_result.connect(self._finished)
        self.start_button.setEnabled(False); self.cancel_button.setEnabled(True); self.status.setText("Подключение к историческим источникам…"); self.worker.start()
    def cancel_import(self):
        if self.worker is not None: self.worker.cancel(); self.cancel_button.setEnabled(False); self.status.setText("Остановка после текущего месячного запроса…")
    def _progress(self,month,done,total): self.status.setText(f"Импортировано месяцев: {done}/{total} · последний: {month}"); self.refresh()
    def _finished(self,message): self.start_button.setEnabled(True); self.cancel_button.setEnabled(False); self.status.setText(message); self.refresh()
    def refresh(self):
        rows=self.database.list_historical_months(limit=1200); self.table.setRowCount(len(rows))
        for i,item in enumerate(rows):
            vals=(item["month"],item["metric"],item["source"],item["count"],f'{item["minimum"]:.4g}',f'{item["average"]:.4g}',f'{item["maximum"]:.4g}',item["retrieved_at"])
            for j,value in enumerate(vals): self.table.setItem(i,j,QTableWidgetItem(str(value)))
    def closeEvent(self,event):
        if self.worker is not None and self.worker.isRunning(): self.worker.cancel(); self.worker.wait(35_000)
        super().closeEvent(event)
