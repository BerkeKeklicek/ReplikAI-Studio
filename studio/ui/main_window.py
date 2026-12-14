"""Main Window for ReplikAI Türkçe Yama Stüdyosu (Qt6 / PySide6).

Provides:
1. Yama Üretim Merkezi: Auto-detects GTA 5 / RDR 2 / UE4-5 / RE Engine games, 1-click RPF7/Locres
   extraction, Zero-Token high-speed batch translation with Pause/Resume, 1-click Authentic NG
   installation, and 1-click SHA-256 verified Restore to Vanilla.
2. Canlı Metin Editörü (CAT): Searchable, filterable localization table where every line can be
   edited manually and exported/imported as JSON.
3. Evren Sözlüğü & Güvenlik: Custom glossary manager + local open-source C# compiler status.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, List, Optional

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from studio import __app_name__, __version__
from studio.core.batch_translator import BatchProgress, ZeroTokenBatchTranslator
from studio.core.glossary import EXACT_UI_TRANSLATIONS, UNIVERSE_PROPER_NOUNS
from studio.core.native_builder import RAGE_CLI_EXE, ensure_rage_cli_built, find_dotnet_exe
from studio.core.project_db import LocalizationRow, ProjectDatabase
from studio.core.ue_pak_reader import parse_aes_key_string, save_ue_aes_key
from studio.engines.base_engine import BasePatchEngine, DetectedGame, discover_installed_games
from studio.engines.other_engines import CapcomReEnginePlugin, UnrealLocresEngine
from studio.engines.rage_gta5 import RageGta5Engine
from studio.engines.rage_rdr2 import RDR2_GLOBAL_YLDB, RageRdr2Engine


DARK_STUDIO_QSS = """
QMainWindow, QWidget {
    background-color: #0d1117;
    color: #e6edf3;
    font-family: 'Segoe UI', sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #21262d;
    border-radius: 8px;
    background-color: #161b22;
}
QTabBar::tab {
    background-color: #161b22;
    color: #8b949e;
    padding: 10px 20px;
    margin-right: 4px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #1f6feb;
    color: #ffffff;
}
QFrame#Card {
    background-color: #161b22;
    border: 1px solid #30363d;
    border-radius: 10px;
}
QFrame#Banner {
    background-color: #0f2419;
    border: 1px solid #238636;
    border-radius: 8px;
}
QPushButton {
    background-color: #21262d;
    border: 1px solid #30363d;
    border-radius: 7px;
    padding: 9px 16px;
    color: #e6edf3;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #30363d;
}
QPushButton:disabled {
    background-color: #161b22;
    color: #484f58;
    border-color: #21262d;
}
QPushButton#PrimaryBtn {
    background-color: #238636;
    border-color: #2ea043;
    color: #ffffff;
}
QPushButton#PrimaryBtn:hover {
    background-color: #2ea043;
}
QPushButton#AccentBtn {
    background-color: #1f6feb;
    border-color: #388bfd;
    color: #ffffff;
}
QPushButton#AccentBtn:hover {
    background-color: #388bfd;
}
QPushButton#DangerBtn {
    background-color: #8b1e24;
    border-color: #da3633;
    color: #ffffff;
}
QPushButton#DangerBtn:hover {
    background-color: #b62324;
}
QComboBox, QLineEdit {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 6px;
    padding: 7px 10px;
    color: #e6edf3;
}
QPlainTextEdit, QTableWidget {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 8px;
    gridline-color: #21262d;
}
QHeaderView::section {
    background-color: #161b22;
    color: #8b949e;
    padding: 7px;
    border: none;
    border-bottom: 1px solid #30363d;
    font-weight: 600;
}
QProgressBar {
    background-color: #0d1117;
    border: 1px solid #30363d;
    border-radius: 7px;
    text-align: center;
    height: 22px;
    font-weight: 600;
}
QProgressBar::chunk {
    background-color: #2ea043;
    border-radius: 6px;
}
"""


class GenericTaskWorker(QThread):
    log_line = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[Callable[[str], None]], object]) -> None:
        super().__init__()
        self._fn = fn

    def run(self) -> None:
        try:
            res = self._fn(self.log_line.emit)
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class TranslationWorker(QThread):
    progress = Signal(object)

    def __init__(
        self,
        translator: ZeroTokenBatchTranslator,
        core_only: bool,
    ) -> None:
        super().__init__()
        self.translator = translator
        self.core_only = core_only

    def run(self) -> None:
        self.translator.run(
            core_only=self.core_only,
            on_progress=self.progress.emit,
        )

    def cancel(self) -> None:
        self.translator.cancel()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(1240, 820)
        self.setStyleSheet(DARK_STUDIO_QSS)

        self.rage_engine = RageGta5Engine()
        self.rdr2_engine = RageRdr2Engine()
        self.ue_engine = UnrealLocresEngine()
        self.re_engine = CapcomReEnginePlugin()
        self.engines: List[BasePatchEngine] = [
            self.rage_engine,
            self.rdr2_engine,
            self.ue_engine,
            self.re_engine,
        ]

        self.detected_games: List[DetectedGame] = []
        self.active_game: Optional[DetectedGame] = None
        self.active_db: Optional[ProjectDatabase] = None
        self._task_worker: Optional[GenericTaskWorker] = None
        self._tr_worker: Optional[TranslationWorker] = None
        self._updating_table = False
        self._table_page = 0
        self._page_size = 400

        self._build_ui()
        self.refresh_detected_games()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # Top Header Bar
        hdr = QFrame()
        hdr.setObjectName("Card")
        hdr_lay = QHBoxLayout(hdr)
        hdr_lay.setContentsMargins(16, 12, 16, 12)

        title_col = QVBoxLayout()
        lbl_title = QLabel(f"🎬 {__app_name__}")
        lbl_title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        lbl_sub = QLabel(
            "Oyun Kapalıyken Doğal Dosya Yaması Üretir • Oyun İçi %0 FPS Kaybı • 0 Gemini API Token • %100 Açık Kaynak"
        )
        lbl_sub.setStyleSheet("color: #58a6ff; font-size: 12px;")
        title_col.addWidget(lbl_title)
        title_col.addWidget(lbl_sub)

        self.lbl_stats_pill = QLabel("Hazır • Oyun seçin")
        self.lbl_stats_pill.setStyleSheet(
            "background-color: #0d1117; border: 1px solid #30363d; border-radius: 8px; "
            "padding: 8px 14px; color: #3fb950; font-weight: 700;"
        )

        hdr_lay.addLayout(title_col, 1)
        hdr_lay.addWidget(self.lbl_stats_pill)
        root.addWidget(hdr)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_dashboard_tab(), "🎮 1. Yama Üretim & Kurulum Merkezi")
        self.tabs.addTab(self._build_editor_tab(), "✏️ 2. Canlı Metin Editörü (CAT Tablosu)")
        self.tabs.addTab(self._build_glossary_tab(), "📚 3. Evren Sözlüğü & Yerel Derleyici")
        root.addWidget(self.tabs, 1)

    def _build_dashboard_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        # Game Selection Card
        card_game = QFrame()
        card_game.setObjectName("Card")
        cg_lay = QVBoxLayout(card_game)
        cg_lay.setContentsMargins(14, 12, 14, 12)

        row_sel = QHBoxLayout()
        row_sel.addWidget(QLabel("🎯 Hedef Oyun:"))
        self.cmb_games = QComboBox()
        self.cmb_games.currentIndexChanged.connect(self._on_game_selected)
        row_sel.addWidget(self.cmb_games, 1)

        btn_browse = QPushButton("📂 Oyun Klasörü Seç...")
        btn_browse.clicked.connect(self._browse_game_folder)
        btn_rescan = QPushButton("🔄 Bilgisayarı Tara")
        btn_rescan.clicked.connect(self.refresh_detected_games)
        self.btn_ue_aes = QPushButton("🔑 UE AES Anahtarı")
        self.btn_ue_aes.setToolTip("Şifreli Unreal Engine 4/5 .pak oyunları için 256-bit AES (0x...) anahtarı tanımlayın")
        self.btn_ue_aes.clicked.connect(self._prompt_ue_aes_key)
        row_sel.addWidget(self.btn_ue_aes)
        row_sel.addWidget(btn_browse)
        row_sel.addWidget(btn_rescan)
        cg_lay.addLayout(row_sel)

        self.lbl_engine_info = QLabel("Motor bilgisi bekleniyor...")
        self.lbl_engine_info.setStyleSheet("color: #8b949e; margin-top: 4px;")
        cg_lay.addWidget(self.lbl_engine_info)
        lay.addWidget(card_game)

        # Configuration Card
        card_cfg = QFrame()
        card_cfg.setObjectName("Card")
        cfg_lay = QHBoxLayout(card_cfg)
        cfg_lay.setContentsMargins(14, 12, 14, 12)
        cfg_lay.setSpacing(14)

        col1 = QVBoxLayout()
        col1.addWidget(QLabel("📦 Çeviri Kapsamı:"))
        self.cmb_scope = QComboBox()
        self.cmb_scope.addItem(
            "⚡ Ana Menü + Telefon + Ana Hikaye Görevleri (Hızlı Test Önerilen)",
            "core",
        )
        self.cmb_scope.addItem(
            "📖 Tüm Ana Oyun (1.213 Dosya — Yan Diyaloglar, İnternet & Radyo Dahil)",
            "full",
        )
        self.cmb_scope.addItem(
            "🌍 %100 Tam Kapsam + Tüm DLC Paketleri (42 Arşiv / 1.504 Dosya — Her Şey)",
            "full_dlc",
        )
        col1.addWidget(self.cmb_scope)

        col2 = QVBoxLayout()
        col2.addWidget(QLabel("🧠 Çeviri Motoru (Token Harcamaz):"))
        self.cmb_backend = QComboBox()
        self.cmb_backend.addItem(
            "🚀 Sıfır-Token Çoklu-Sunucu Nöral Motor (0 Gemini Token)",
            "gtx_zero_token",
        )
        self.cmb_backend.addItem(
            "🏠 Yerel Ollama Yapay Zeka (localhost:11434 — Çevrimdışı)",
            "ollama_local",
        )
        col2.addWidget(self.cmb_backend)

        col3 = QVBoxLayout()
        col3.addWidget(QLabel("🔤 Oyun Font & Türkçe Karakter Modu:"))
        self.cmb_font_mode = QComboBox()
        self.cmb_font_mode.addItem(
            "🛡️ Güvenli EFIGS (ö,ü,ç Tam + ğ,ş,ı Kutucuksuz — %100 Çökmesiz)",
            "efigs_safe",
        )
        self.cmb_font_mode.addItem(
            "🔤 Tam UTF-8 Türkçe (Özel .gfx Font Yaması Kuruluysa)",
            "full_utf8",
        )
        col3.addWidget(self.cmb_font_mode)

        cfg_lay.addLayout(col1, 1)
        cfg_lay.addLayout(col2, 1)
        cfg_lay.addLayout(col3, 1)
        lay.addWidget(card_cfg)

        # Safety Banner
        banner = QFrame()
        banner.setObjectName("Banner")
        b_lay = QHBoxLayout(banner)
        b_lay.setContentsMargins(12, 8, 12, 8)
        lbl_safe = QLabel(
            "🛡️ Güvenlik Garantisi: İnternetten hiçbir hazır .exe/.dll indirilmez. Orijinal dil arşivi ilk kurulumdan "
            "önce SHA-256 doğrulamalı yedeklenir ve 'Orijinale Dön' ile 1 saniyede İngilizceye geri döner."
        )
        lbl_safe.setWordWrap(True)
        lbl_safe.setStyleSheet("color: #7ee787; font-size: 12px;")
        b_lay.addWidget(lbl_safe)
        lay.addWidget(banner)

        # 4 Step Action Bar
        act_row = QHBoxLayout()
        act_row.setSpacing(10)

        self.btn_extract = QPushButton("1️⃣ Dil Dosyalarını Ayıkla")
        self.btn_extract.setObjectName("AccentBtn")
        self.btn_extract.clicked.connect(self._start_extraction)

        self.btn_translate = QPushButton("2️⃣ Türkçeye Çevir (Başlat / Devam Et)")
        self.btn_translate.setObjectName("PrimaryBtn")
        self.btn_translate.clicked.connect(self._start_translation)

        self.btn_pause = QPushButton("⏸️ Duraklat")
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self._pause_translation)

        self.btn_install = QPushButton("3️⃣ Türkçe Yamayı Oyuna Kur")
        self.btn_install.setObjectName("PrimaryBtn")
        self.btn_install.clicked.connect(self._start_install_patch)

        self.btn_restore = QPushButton("↩️ Tek Tıkla Orijinale Dön")
        self.btn_restore.setObjectName("DangerBtn")
        self.btn_restore.clicked.connect(self._start_restore_vanilla)

        act_row.addWidget(self.btn_extract)
        act_row.addWidget(self.btn_translate)
        act_row.addWidget(self.btn_pause)
        act_row.addWidget(self.btn_install)
        act_row.addWidget(self.btn_restore)
        lay.addLayout(act_row)

        # Shareable .replikai Patch Package Bar (Friend-to-Friend 1-Click Sharing)
        share_row = QHBoxLayout()
        share_row.setSpacing(10)
        lbl_share = QLabel("🤝 Arkadaşla Paylaşılabilir Yama Paketi (Telifsiz Sadece Çeviri):")
        lbl_share.setStyleSheet("color: #8b949e; font-size: 12px;")
        btn_pkg_export = QPushButton("📦 .replikai Yama Paketi Dışa Aktar")
        btn_pkg_export.clicked.connect(self._export_replikai_pkg)
        btn_pkg_import = QPushButton("📥 .replikai Yama Paketi İçe Aktar")
        btn_pkg_import.clicked.connect(self._import_replikai_pkg)
        share_row.addWidget(lbl_share, 1)
        share_row.addWidget(btn_pkg_export)
        share_row.addWidget(btn_pkg_import)
        lay.addLayout(share_row)

        # Progress + Sample
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        lay.addWidget(self.progress_bar)

        self.lbl_live_sample = QLabel("Durum: Hazır.")
        self.lbl_live_sample.setStyleSheet("color: #8b949e; font-size: 12px;")
        lay.addWidget(self.lbl_live_sample)

        # Console Log
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setPlaceholderText("İşlem kayıtları burada görünecek...")
        lay.addWidget(self.txt_log, 1)

        return page

    def _build_editor_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)

        filter_row = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 İngilizce veya Türkçe metin ara (örn: Story Mode, Lamar, ~y~)...")
        self.txt_search.returnPressed.connect(self._reset_and_load_table)

        self.cmb_file_filter = QComboBox()
        self.cmb_file_filter.addItem("Tüm Dosyalar", "")
        self.cmb_file_filter.currentIndexChanged.connect(self._reset_and_load_table)

        self.cmb_status_filter = QComboBox()
        self.cmb_status_filter.addItem("Tüm Durumlar", "all")
        self.cmb_status_filter.addItem("Çevrilmiş", "translated")
        self.cmb_status_filter.addItem("Çevrilmemiş", "untranslated")
        self.cmb_status_filter.addItem("Elle Düzenlenmiş", "human_edited")
        self.cmb_status_filter.currentIndexChanged.connect(self._reset_and_load_table)

        btn_search = QPushButton("Ara / Yenile")
        btn_search.clicked.connect(self._reset_and_load_table)

        btn_export = QPushButton("📤 Paket / JSON Dışa Aktar")
        btn_export.clicked.connect(self._export_replikai_pkg)
        btn_import = QPushButton("📥 Paket / JSON İçe Aktar")
        btn_import.clicked.connect(self._import_replikai_pkg)

        filter_row.addWidget(self.txt_search, 2)
        filter_row.addWidget(self.cmb_file_filter, 1)
        filter_row.addWidget(self.cmb_status_filter)
        filter_row.addWidget(btn_search)
        filter_row.addWidget(btn_export)
        filter_row.addWidget(btn_import)
        lay.addLayout(filter_row)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Dosya", "Hash / ID", "Orijinal İngilizce", "Türkçe Çeviri (Çift Tıkla Düzenle)", "Durum"]
        )
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemChanged.connect(self._on_table_cell_edited)
        lay.addWidget(self.table, 1)

        page_row = QHBoxLayout()
        btn_prev = QPushButton("◀ Önceki Sayfa")
        btn_prev.clicked.connect(self._prev_table_page)
        btn_next = QPushButton("Sonraki Sayfa ▶")
        btn_next.clicked.connect(self._next_table_page)
        self.lbl_page_info = QLabel("Sayfa 1")
        page_row.addWidget(btn_prev)
        page_row.addWidget(self.lbl_page_info)
        page_row.addWidget(btn_next)
        page_row.addStretch(1)
        lay.addLayout(page_row)

        return page

    def _build_glossary_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(12)

        native_card = QFrame()
        native_card.setObjectName("Card")
        nc_lay = QHBoxLayout(native_card)
        nc_lay.setContentsMargins(14, 12, 14, 12)

        dotnet_path = find_dotnet_exe()
        cli_status = "Hazır (Yerel Derlenmiş)" if RAGE_CLI_EXE.exists() else "İlk Çalıştırmada Derlenecek"
        self.lbl_native_status = QLabel(
            f"🔧 Yerel Açık Kaynak RPF7 Motoru: {cli_status}  |  .NET SDK: {dotnet_path or 'Bulunamadı'}"
        )
        btn_rebuild = QPushButton("🔨 Açık Kaynak C# Motorunu Yeniden Derle")
        btn_rebuild.clicked.connect(self._rebuild_native_cli)
        nc_lay.addWidget(self.lbl_native_status, 1)
        nc_lay.addWidget(btn_rebuild)
        lay.addWidget(native_card)

        add_row = QHBoxLayout()
        self.txt_gloss_src = QLineEdit()
        self.txt_gloss_src.setPlaceholderText("İngilizce terim / özel isim (örn: Los Santos Customs)")
        self.txt_gloss_dst = QLineEdit()
        self.txt_gloss_dst.setPlaceholderText("Türkçe karşılığı (örn: Los Santos Customs)")
        btn_add_gloss = QPushButton("➕ Sözlüğe Ekle / Güncelle")
        btn_add_gloss.setObjectName("PrimaryBtn")
        btn_add_gloss.clicked.connect(self._add_custom_glossary)
        add_row.addWidget(self.txt_gloss_src, 1)
        add_row.addWidget(self.txt_gloss_dst, 1)
        add_row.addWidget(btn_add_gloss)
        lay.addLayout(add_row)

        self.txt_glossary_preview = QPlainTextEdit()
        self.txt_glossary_preview.setReadOnly(True)
        lay.addWidget(self.txt_glossary_preview, 1)
        self._refresh_glossary_preview()

        return page

    def append_log(self, msg: str) -> None:
        self.txt_log.appendPlainText(msg)

    def refresh_detected_games(self) -> None:
        self.cmb_games.blockSignals(True)
        self.cmb_games.clear()
        self.detected_games = discover_installed_games(self.engines)
        for g in self.detected_games:
            self.cmb_games.addItem(f"{g.title}  —  {g.install_dir}")
        self.cmb_games.blockSignals(False)

        if self.detected_games:
            self.cmb_games.setCurrentIndex(0)
            self._on_game_selected(0)
        else:
            self.lbl_engine_info.setText(
                "Otomatik oyun bulunamadı. '📂 Oyun Klasörü Seç...' butonundan oyun dizinini gösterin."
            )

    def _browse_game_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Oyun Kurulum Klasörünü Seçin")
        if not folder:
            return
        p = Path(folder)
        for eng in self.engines:
            det = eng.detect(p)
            if det is not None:
                self.detected_games.insert(0, det)
                self.cmb_games.insertItem(0, f"{det.title}  —  {det.install_dir}")
                self.cmb_games.setCurrentIndex(0)
                return
        QMessageBox.warning(
            self,
            "Desteklenmeyen Klasör",
            "Seçilen klasörde desteklenen bir oyun motoru (GTA5.exe, RDR2.exe, Unreal Paks, RE .pak) bulunamadı.",
        )

    def _get_engine_for(self, game: DetectedGame) -> BasePatchEngine:
        for eng in self.engines:
            if eng.engine_id == game.engine_id:
                return eng
        return self.rage_engine

    def _update_scope_choices(self, engine_id: str) -> None:
        self.cmb_scope.blockSignals(True)
        self.cmb_scope.clear()
        if engine_id == "rage_rdr2":
            self.cmb_scope.addItem(
                "⚡ Ana Menü + Harita + Kamp + HUD + Günlük (global.yldb — Hızlı Test Önerilen)",
                "core",
            )
            self.cmb_scope.addItem(
                "🌍 %100 Tam Kapsam — Tüm Hikaye + Altyazılar + Yan Görevler (4.249 .yldb Dosya)",
                "full",
            )
        elif engine_id == "unreal_locres":
            self.cmb_scope.addItem(
                "⚡ Ana Oyun — Tüm Menü + Hikaye + Altyazılar (Game.locres — Önerilen)",
                "core",
            )
            self.cmb_scope.addItem(
                "🌍 %100 Tam Kapsam — Motor & Üçüncü Parti Eklentiler Dahil (Tüm .locres)",
                "full",
            )
        else:
            self.cmb_scope.addItem(
                "⚡ Ana Menü + Telefon + Ana Hikaye Görevleri (Hızlı Test Önerilen)",
                "core",
            )
            self.cmb_scope.addItem(
                "📖 Tüm Ana Oyun (1.213 Dosya — Yan Diyaloglar, İnternet & Radyo Dahil)",
                "full",
            )
            self.cmb_scope.addItem(
                "🌍 %100 Tam Kapsam + Tüm DLC Paketleri (42 Arşiv / 1.504 Dosya — Her Şey)",
                "full_dlc",
            )
        self.cmb_scope.blockSignals(False)

        # Unreal Engine 4/5 games ship Unicode TrueType/OpenType fonts -> default to Full UTF-8;
        # Rockstar RAGE uses scaleform EFIGS bitmap/vector fonts -> default to Safe EFIGS.
        target_font = "full_utf8" if engine_id == "unreal_locres" else "efigs_safe"
        f_idx = self.cmb_font_mode.findData(target_font)
        if f_idx >= 0:
            self.cmb_font_mode.setCurrentIndex(f_idx)

    def _on_game_selected(self, idx: int) -> None:
        if idx < 0 or idx >= len(self.detected_games):
            return
        self.active_game = self.detected_games[idx]
        self._update_scope_choices(self.active_game.engine_id)
        if hasattr(self, "btn_ue_aes"):
            self.btn_ue_aes.setEnabled(self.active_game.engine_id == "unreal_locres")
        self.lbl_engine_info.setText(
            f"Motor: {self.active_game.engine_label}  |  Evren Sözlüğü: {self.active_game.universe_profile.upper()}  |  "
            f"{self.active_game.notes}"
        )
        eng = self._get_engine_for(self.active_game)
        if hasattr(eng, "get_db"):
            self.active_db = eng.get_db(self.active_game.install_dir)
            self._refresh_stats_ui()
            self._populate_file_filter()
            self._reset_and_load_table()
            self._refresh_glossary_preview()

    def _refresh_stats_ui(self) -> None:
        if not self.active_db:
            return
        st = self.active_db.get_stats()
        total = st["total"]
        tr = st["translated"]
        pct = (tr * 100.0 / total) if total > 0 else 0.0
        installed = self.active_db.get_meta("patch_installed") == "1"
        patch_badge = "✅ YAMA KURULU" if installed else "⚪ YAMA KURULU DEĞİL"
        self.lbl_stats_pill.setText(
            f"{st['files']} Dosya • {tr:,} / {total:,} Satır (%{pct:.1f}) • "
            f"Ana Hikaye/Menü: {st['core_done']:,}/{st['core_total']:,} • {patch_badge}"
        )

    def _populate_file_filter(self) -> None:
        if not self.active_db:
            return
        self.cmb_file_filter.blockSignals(True)
        self.cmb_file_filter.clear()
        self.cmb_file_filter.addItem("Tüm Dosyalar", "")
        files = self.active_db.list_distinct_files()
        if "global.gxt2" in files:
            self.cmb_file_filter.addItem("⭐ global.gxt2 (Ana Menü / Telefon / HUD)", "global.gxt2")
        if RDR2_GLOBAL_YLDB in files:
            self.cmb_file_filter.addItem(
                f"⭐ {RDR2_GLOBAL_YLDB} (global.yldb — Ana Menü / Kamp / Harita / HUD)",
                RDR2_GLOBAL_YLDB,
            )
        ue_game_locres = [f for f in files if f.lower().endswith("/game.locres")]
        for gf in ue_game_locres:
            self.cmb_file_filter.addItem(f"⭐ {gf} (Ana Oyun Metinleri)", gf)
        pinned = {"global.gxt2", RDR2_GLOBAL_YLDB, *ue_game_locres}
        for f in files:
            if f not in pinned:
                self.cmb_file_filter.addItem(f, f)
        self.cmb_file_filter.blockSignals(False)

    def _set_busy(self, busy: bool, translating: bool = False) -> None:
        self.btn_extract.setEnabled(not busy)
        self.btn_translate.setEnabled(not busy)
        self.btn_install.setEnabled(not busy)
        self.btn_restore.setEnabled(not busy)
        self.btn_pause.setEnabled(translating)

    def _start_extraction(self) -> None:
        if not self.active_game:
            return
        eng = self._get_engine_for(self.active_game)
        game_dir = self.active_game.install_dir
        include_dlc = self.cmb_scope.currentData() == "full_dlc"
        self._set_busy(True)
        self.progress_bar.setRange(0, 0)
        dlc_note = " (42 Arşiv + Tüm DLC'ler Dahil)" if include_dlc else ""
        self.append_log(f"--- [1/3] Dil Dosyaları Ayıklanıyor{dlc_note}: {game_dir} ---")

        def _job(log_cb: Callable[[str], None]) -> object:
            if hasattr(eng, "extract_to_db") and eng.engine_id == "rage_gta5":
                return eng.extract_to_db(game_dir, include_dlc=include_dlc, on_log=log_cb)
            return eng.extract_to_db(game_dir, on_log=log_cb)

        self._task_worker = GenericTaskWorker(_job)
        self._task_worker.log_line.connect(self.append_log)
        self._task_worker.finished_ok.connect(self._on_extract_done)
        self._task_worker.failed.connect(self._on_task_failed)
        self._task_worker.start()

    def _on_extract_done(self, _res: object) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_busy(False)
        self._refresh_stats_ui()
        self._populate_file_filter()
        self._reset_and_load_table()
        self.lbl_live_sample.setText("Ayıklama tamamlandı! Şimdi '2️⃣ Türkçeye Çevir' adımına geçebilirsiniz.")

    def _start_translation(self) -> None:
        if not self.active_db or not self.active_game:
            return
        st = self.active_db.get_stats()
        if st["total"] == 0:
            QMessageBox.information(
                self,
                "Önce Dil Dosyalarını Ayıklayın",
                "Veritabanında henüz oyun metni yok. Lütfen önce '1️⃣ Dil Dosyalarını Ayıkla' butonuna tıklayın.",
            )
            return

        core_only = self.cmb_scope.currentData() == "core"
        backend = str(self.cmb_backend.currentData())
        translator = ZeroTokenBatchTranslator(
            db=self.active_db,
            universe_profile=self.active_game.universe_profile,
            backend=backend,
        )
        self._set_busy(True, translating=True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        scope_lbl = "Ana Menü + Telefon + Hikaye Paketi" if core_only else "Tam Oyun"
        self.append_log(f"--- [2/3] Sıfır-Token Toplu Çeviri Başladı ({scope_lbl}) ---")

        self._tr_worker = TranslationWorker(translator=translator, core_only=core_only)
        self._tr_worker.progress.connect(self._on_translation_progress)
        self._tr_worker.start()

    def _pause_translation(self) -> None:
        if self._tr_worker:
            self.append_log("[Duraklatılıyor] Mevcut paket tamamlanıp SQLite'a kaydediliyor...")
            self._tr_worker.cancel()

    def _on_translation_progress(self, prog: BatchProgress) -> None:
        if prog.total_unique > 0:
            pct = int(prog.done_unique * 100 / prog.total_unique)
            self.progress_bar.setValue(pct)
            self.lbl_live_sample.setText(
                f"Hız: {prog.speed_per_sec:.1f} benzersiz cümle/sn • "
                f"İlerleme: {prog.done_unique:,}/{prog.total_unique:,} (Tabloda {prog.applied_rows:,} satır güncellendi) • "
                f"Örnek: {prog.current_sample}"
            )
        if prog.finished:
            self._set_busy(False)
            self._refresh_stats_ui()
            self._load_table_rows()
            if prog.error:
                self.append_log(f"[HATA] Çeviri durdu: {prog.error}")
            elif prog.cancelled:
                self.append_log(
                    f"[Duraklatıldı] İlerleme SQLite'a kaydedildi ({prog.done_unique:,}/{prog.total_unique:,}). "
                    "İstediğiniz an devam edebilir veya mevcut haliyle yamayı kurup oyunda test edebilirsiniz!"
                )
            else:
                self.progress_bar.setValue(100)
                self.append_log(
                    f"[Tamamlandı] Seçilen kapsamdaki tüm metinler Türkçeye çevrildi! "
                    "Şimdi '3️⃣ Türkçe Yamayı Oyuna Kur' butonuna tıklayabilirsiniz."
                )

    def _start_install_patch(self) -> None:
        if not self.active_game:
            return
        eng = self._get_engine_for(self.active_game)
        game_dir = self.active_game.install_dir
        font_mode = str(self.cmb_font_mode.currentData())

        self._set_busy(True)
        self.progress_bar.setRange(0, 0)
        self.append_log(f"--- [3/3] Türkçe Yama Derleniyor ve Kuruluyor ({font_mode}) ---")

        def _job(log_cb: Callable[[str], None]) -> object:
            return eng.compile_and_install_patch(
                game_dir=game_dir,
                font_mode=font_mode,
                install_mode="direct",
                on_log=log_cb,
            )

        self._task_worker = GenericTaskWorker(_job)
        self._task_worker.log_line.connect(self.append_log)
        self._task_worker.finished_ok.connect(self._on_install_done)
        self._task_worker.failed.connect(self._on_task_failed)
        self._task_worker.start()

    def _on_install_done(self, _res: object) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_busy(False)
        self._refresh_stats_ui()
        self.lbl_live_sample.setText(
            "✅ Türkçe Yama kuruldu! Bu programı kapatıp oyuna doğrudan girebilirsiniz (%0 FPS kaybı)."
        )

    def _start_restore_vanilla(self) -> None:
        if not self.active_game:
            return
        eng = self._get_engine_for(self.active_game)
        game_dir = self.active_game.install_dir

        self._set_busy(True)
        self.progress_bar.setRange(0, 0)
        self.append_log("--- [Orijinale Dön] SHA-256 Yedekten İngilizce Arşivler Geri Yükleniyor ---")

        def _job(log_cb: Callable[[str], None]) -> object:
            return eng.restore_vanilla(game_dir=game_dir, on_log=log_cb)

        self._task_worker = GenericTaskWorker(_job)
        self._task_worker.log_line.connect(self.append_log)
        self._task_worker.finished_ok.connect(self._on_restore_done)
        self._task_worker.failed.connect(self._on_task_failed)
        self._task_worker.start()

    def _on_restore_done(self, _res: object) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100)
        self._set_busy(False)
        self._refresh_stats_ui()
        self.lbl_live_sample.setText("↩️ Oyun %100 orijinal İngilizce dosyalarına geri döndürüldü.")

    def _on_task_failed(self, err: str) -> None:
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self._set_busy(False)
        self.append_log(f"[HATA] {err}")
        if "AES-256" in err and self.active_game and self.active_game.engine_id == "unreal_locres":
            if self._prompt_ue_aes_key():
                self._start_extraction()
                return
        QMessageBox.critical(self, "İşlem Hatası", err)

    def _prompt_ue_aes_key(self) -> bool:
        if not self.active_game:
            return False
        raw, ok = QInputDialog.getText(
            self,
            "🔑 Unreal Engine 4/5 AES-256 Anahtarı",
            f"'{self.active_game.title}' için 64 haneli (0x...) AES-256 Pak anahtarını girin:\n"
            "(Anahtar yerel bilgisayarınıza kaydedilir, bir daha sorulmaz.)",
        )
        if not ok or not raw.strip():
            return False
        try:
            key_bytes = parse_aes_key_string(raw)
        except ValueError as exc:
            QMessageBox.warning(self, "Geçersiz Anahtar", str(exc))
            return False
        slug = self.ue_engine.slug_for(self.active_game.install_dir)
        save_ue_aes_key(slug, key_bytes)
        det = self.ue_engine.detect(self.active_game.install_dir)
        if det is not None:
            self.active_game.notes = det.notes
            self.lbl_engine_info.setText(
                f"Motor: {self.active_game.engine_label}  |  Evren Sözlüğü: {self.active_game.universe_profile.upper()}  |  "
                f"{self.active_game.notes}"
            )
        self.append_log(f"[UE AES] '{self.active_game.title}' için AES-256 anahtarı yerel olarak kaydedildi.")
        return True

    def _export_replikai_pkg(self) -> None:
        if not self.active_db or not self.active_game:
            return
        slug = self.active_game.title.lower().replace(" ", "_").replace(":", "")
        default_name = f"{slug}_turkce_yama.replikai"
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Paylaşılabilir Türkçe Yama Paketini Kaydet",
            default_name,
            "ReplikAI Yama Paketi (*.replikai);;JSON Çeviri Dosyası (*.json)",
        )
        if not path:
            return
        if path.lower().endswith(".json") or "JSON" in selected_filter and not path.lower().endswith(".replikai"):
            cnt = self.active_db.export_json(path)
        else:
            if not path.lower().endswith(".replikai"):
                path += ".replikai"
            cnt = self.active_db.export_replikai_package(
                path,
                game_title=self.active_game.title,
                engine_id=self.active_game.engine_id,
            )
        QMessageBox.information(
            self,
            "Yama Paketi Hazır",
            f"{cnt:,} Türkçe satır telifsiz paket olarak kaydedildi:\n{path}\n\n"
            "Bu dosyayı arkadaşınıza gönderebilirsiniz; arkadaşınız '1️⃣ Ayıkla' sonrası bu paketi "
            "içe aktarıp beklemeden '3️⃣ Oyuna Kur' yapabilir!",
        )

    def _import_replikai_pkg(self) -> None:
        if not self.active_db:
            return
        path, _ = QFileDialog.getOpenFileName(
            self,
            "ReplikAI Yama Paketi veya JSON İçe Aktar",
            "",
            "Yama Paketleri (*.replikai *.json);;Tüm Dosyalar (*.*)",
        )
        if not path:
            return
        try:
            res = self.active_db.import_replikai_package(path)
        except Exception as exc:
            QMessageBox.critical(self, "İçe Aktarma Hatası", str(exc))
            return
        self._refresh_stats_ui()
        self._load_table_rows()
        self._refresh_glossary_preview()
        QMessageBox.information(
            self,
            "Yama Paketi Yüklendi",
            f"Paket başarıyla uygulandı ({res['updated']:,} eşleşen satır güncellendi, "
            f"{res['glossary_added']} özel sözlük terimi eklendi).\n\n"
            "Şimdi doğrudan '3️⃣ Türkçe Yamayı Oyuna Kur' butonuna tıklayabilirsiniz!",
        )

    # --- Tab 2: Live CAT Table Editor ---
    def _reset_and_load_table(self) -> None:
        self._table_page = 0
        self._load_table_rows()

    def _prev_table_page(self) -> None:
        if self._table_page > 0:
            self._table_page -= 1
            self._load_table_rows()

    def _next_table_page(self) -> None:
        self._table_page += 1
        self._load_table_rows()

    def _load_table_rows(self) -> None:
        if not self.active_db:
            return
        rows: List[LocalizationRow] = self.active_db.query_rows(
            search=self.txt_search.text(),
            status_filter=str(self.cmb_status_filter.currentData() or "all"),
            file_filter=str(self.cmb_file_filter.currentData() or ""),
            limit=self._page_size,
            offset=self._table_page * self._page_size,
        )
        self._updating_table = True
        self.table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            it_file = QTableWidgetItem(row.file_name)
            it_file.setFlags(it_file.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_file.setData(Qt.ItemDataRole.UserRole, row.row_id)

            it_key = QTableWidgetItem(row.key_label or f"0x{row.key_hash & 0xFFFFFFFF:08X}")
            it_key.setFlags(it_key.flags() & ~Qt.ItemFlag.ItemIsEditable)

            it_src = QTableWidgetItem(row.source_text)
            it_src.setFlags(it_src.flags() & ~Qt.ItemFlag.ItemIsEditable)

            it_tr = QTableWidgetItem(row.translated_text)
            it_st = QTableWidgetItem(row.status)
            it_st.setFlags(it_st.flags() & ~Qt.ItemFlag.ItemIsEditable)

            if row.status == "human_edited":
                it_st.setForeground(QColor("#58a6ff"))
            elif row.status in ("ai_translated", "glossary"):
                it_st.setForeground(QColor("#3fb950"))
            else:
                it_st.setForeground(QColor("#8b949e"))

            self.table.setItem(r_idx, 0, it_file)
            self.table.setItem(r_idx, 1, it_key)
            self.table.setItem(r_idx, 2, it_src)
            self.table.setItem(r_idx, 3, it_tr)
            self.table.setItem(r_idx, 4, it_st)

        self._updating_table = False
        self.lbl_page_info.setText(f"Sayfa {self._table_page + 1} ({len(rows)} satır gösteriliyor)")

    def _on_table_cell_edited(self, item: QTableWidgetItem) -> None:
        if self._updating_table or not self.active_db or item.column() != 3:
            return
        id_item = self.table.item(item.row(), 0)
        if not id_item:
            return
        row_id = int(id_item.data(Qt.ItemDataRole.UserRole))
        new_text = item.text().strip()
        self.active_db.update_single_row(row_id, new_text, status="human_edited")
        self._updating_table = True
        st_item = self.table.item(item.row(), 4)
        if st_item:
            st_item.setText("human_edited")
            st_item.setForeground(QColor("#58a6ff"))
        self._updating_table = False
        self._refresh_stats_ui()

    def _export_json(self) -> None:
        if not self.active_db:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Çevirileri JSON Olarak Dışa Aktar", "replikai_yama_ceviriler.json", "JSON (*.json)"
        )
        if path:
            cnt = self.active_db.export_json(path)
            QMessageBox.information(self, "Dışa Aktarıldı", f"{cnt:,} çevrilmiş satır kaydedildi:\n{path}")

    def _import_json(self) -> None:
        if not self.active_db:
            return
        path, _ = QFileDialog.getOpenFileName(
            self, "JSON Çeviri Dosyası İçe Aktar", "", "JSON (*.json)"
        )
        if path:
            cnt = self.active_db.import_json(path)
            self._refresh_stats_ui()
            self._load_table_rows()
            QMessageBox.information(self, "İçe Aktarıldı", f"{cnt:,} satır güncellendi.")

    # --- Tab 3: Glossary & Native Compiler ---
    def _add_custom_glossary(self) -> None:
        if not self.active_db:
            return
        src = self.txt_gloss_src.text().strip()
        dst = self.txt_gloss_dst.text().strip()
        if not src or not dst:
            return
        self.active_db.upsert_glossary_term(src, dst)
        self.txt_gloss_src.clear()
        self.txt_gloss_dst.clear()
        self._refresh_glossary_preview()

    def _refresh_glossary_preview(self) -> None:
        lines = ["=== KULLANICI ÖZEL SÖZLÜĞÜ ==="]
        if self.active_db:
            custom = self.active_db.get_custom_glossary()
            if custom:
                for k, v in custom.items():
                    lines.append(f"  {k}  ->  {v}")
            else:
                lines.append("  (Henüz özel terim eklenmedi)")
        lines.append("\n=== YERLEŞİK OYUN ARAYÜZÜ & TELEFON SÖZLÜĞÜ ===")
        for k, v in list(EXACT_UI_TRANSLATIONS.items())[:35]:
            lines.append(f"  {k}  ->  {v}")

        profile = self.active_game.universe_profile if self.active_game else "gta5"
        lines.append(f"\n=== KORUNAN EVREN ÖZEL İSİMLERİ ({profile.upper()}) ===")
        lines.append("  " + ", ".join(UNIVERSE_PROPER_NOUNS.get(profile, [])[:60]))
        self.txt_glossary_preview.setPlainText("\n".join(lines))

    def _rebuild_native_cli(self) -> None:
        try:
            exe = ensure_rage_cli_built(force=True)
            self.lbl_native_status.setText(f"🔧 Yerel Açık Kaynak RPF7 Motoru: Derlendi ({exe.name})")
            QMessageBox.information(
                self,
                "Derleme Başarılı",
                f"Açık kaynak C# RPF7 motoru yerel .NET SDK ile başarıyla derlendi:\n{exe}",
            )
        except Exception as exc:
            QMessageBox.critical(self, "Derleme Hatası", str(exc))
