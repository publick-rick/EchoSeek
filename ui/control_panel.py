from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, 
                             QFileDialog, QProgressBar, QTextEdit, QComboBox, 
                             QLineEdit, QFrame, QListWidget, QListWidgetItem, QTabWidget, QToolButton,
                             QCheckBox, QInputDialog)
from PySide6.QtCore import Qt, Signal, Slot, QSize

class ControlPanel(QWidget):
    file_selected = Signal(str)
    run_analysis = Signal(str, str, str) # video_path, model, device
    transcript_item_double_clicked = Signal(QListWidgetItem)
    speaker_filter_changed = Signal()
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.video_path = ""
        self.speaker_map = {} # speaker_id -> {name, color, visible}
        self.layout = QVBoxLayout(self)
        
        # Styling for ControlPanel
        self.setStyleSheet("""
            QLabel { font-size: 13px; font-weight: bold; color: #e0e0e0; margin-top: 10px; }
            QPushButton { 
                background-color: #2a2a35; color: white; border: 1px solid #444; 
                border-radius: 4px; padding: 8px; font-weight: bold; 
            }
            QPushButton:hover { background-color: #3a3a45; border: 1px solid #555; }
            QLineEdit, QComboBox, QTextEdit { 
                background-color: #1e1e24; border: 1px solid #333; 
                border-radius: 4px; padding: 6px; color: white; 
            }
            QComboBox::drop-down { border: none; }
        """)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #333; border-radius: 4px; }
            QTabBar::tab { background: #1e1e24; color: #aaa; padding: 8px 12px; border: 1px solid #333; }
            QTabBar::tab:selected { background: #2a2a35; color: #fff; font-weight: bold; border-bottom-color: #2a2a35; }
        """)
        self.layout.addWidget(self.tabs)
        
        # --- TAB 1: Analysis Config ---
        self.tab_analysis = QWidget()
        self.layout_analysis = QVBoxLayout(self.tab_analysis)
        
        # General Settings (Auto-Play)
        from PySide6.QtWidgets import QCheckBox
        self.autoplay_checkbox = QCheckBox("Auto-Play on Load")
        self.autoplay_checkbox.setChecked(False)  # User pref: 'off by default or configurable'
        self.autoplay_checkbox.setStyleSheet("color: white; font-weight: bold; margin-bottom: 5px;")
        self.layout_analysis.addWidget(self.autoplay_checkbox)
        
        self.line = QFrame()
        self.line.setFrameShape(QFrame.HLine)
        self.line.setStyleSheet("color: #333;")
        self.layout_analysis.addWidget(self.line)
        
        # Diarization Settings
        self.diarize_checkbox = QCheckBox("Enable Speaker Diarization")
        self.diarize_checkbox.setToolTip("Requires Hugging Face token. Splits transcript by speaker.")
        self.diarize_checkbox.setStyleSheet("color: white; font-weight: bold;")
        self.layout_analysis.addWidget(self.diarize_checkbox)
        
        self.hf_token_edit = QLineEdit()
        self.hf_token_edit.setPlaceholderText("Hugging Face Token (hf_...)")
        self.hf_token_edit.setEchoMode(QLineEdit.Password)
        self.hf_token_edit.setEnabled(False) # Disabled by default
        self.layout_analysis.addWidget(self.hf_token_edit)
        
        self.diarize_checkbox.stateChanged.connect(
            lambda state: self.hf_token_edit.setEnabled(bool(state))
        )
        
        # Another separator
        self.line2 = QFrame()
        self.line2.setFrameShape(QFrame.HLine)
        self.line2.setStyleSheet("color: #333;")
        self.layout_analysis.addWidget(self.line2)
        
        # Model Selection
        self.model_combo = QComboBox()
        self.model_combo.addItems(["turbo (Fastest)", "base", "small", "medium", "large-v3 (Most Accurate)"])
        self.layout_analysis.addWidget(QLabel("Whisper Model"))
        self.layout_analysis.addWidget(self.model_combo)
        
        # Device Selection
        self.device_combo = QComboBox()
        self.device_combo.addItems(["openvino (Intel NPU/GPU/CPU)", "cuda (NVIDIA GPU)", "cpu (Standard CPU)"])
        self.layout_analysis.addWidget(QLabel("Compute Device"))
        self.layout_analysis.addWidget(self.device_combo)
        
        # Analysis Actions
        self.analyze_btn = QPushButton("Run AI Analysis")
        self.analyze_btn.setStyleSheet("""
            QPushButton { 
                background-color: #fca311; color: #000; 
                font-size: 14px; padding: 12px; border-radius: 6px; 
            }
            QPushButton:hover { background-color: #ffb703; }
            QPushButton:disabled { background-color: #555; color: #888; }
        """)
        self.analyze_btn.clicked.connect(self.on_analyze_clicked)
        self.layout_analysis.addWidget(self.analyze_btn)
        
        # Progress
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet("""
            QProgressBar { border: none; background-color: #222; border-radius: 4px; text-align: center; color: white; }
            QProgressBar::chunk { background-color: #fca311; border-radius: 4px; }
        """)
        self.status_label = QLabel("")
        self.status_label.setStyleSheet("font-weight: normal; color: #aaa; margin-top: 0; font-size: 11px;")
        self.layout_analysis.addWidget(self.progress_bar)
        self.layout_analysis.addWidget(self.status_label)
        
        # Log Output
        self.log_view = QTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setStyleSheet("font-family: monospace; font-size: 11px; margin-top: 0;")
        self.layout_analysis.addWidget(QLabel("Engine Output"))
        self.layout_analysis.addWidget(self.log_view)
        
        self.tabs.addTab(self.tab_analysis, "Analysis Config")
        
        # --- TAB 2: Results & Keywords ---
        self.tab_results = QWidget()
        self.layout_results = QVBoxLayout(self.tab_results)
        
        # Keyword Management
        self.layout_results.addWidget(QLabel("Target Keywords"))
        
        kw_input_layout = QHBoxLayout()
        self.keywords_edit = QLineEdit()
        self.keywords_edit.setPlaceholderText("e.g. error, test, keyword")
        self.keywords_edit.returnPressed.connect(self.add_keyword)
        kw_input_layout.addWidget(self.keywords_edit)
        
        self.add_kw_btn = QPushButton("Add")
        self.add_kw_btn.setStyleSheet("padding: 6px; font-size: 12px;")
        self.add_kw_btn.clicked.connect(self.add_keyword)
        kw_input_layout.addWidget(self.add_kw_btn)
        self.layout_results.addLayout(kw_input_layout)
        
        self.keywords_list = QListWidget()
        self.keywords_list.setFixedHeight(120)
        self.keywords_list.setStyleSheet("""
            QListWidget { background-color: #1e1e24; border: 1px solid #333; border-radius: 4px; color: white; }
            QListWidget::item { padding: 0px; border-bottom: 1px solid #2a2a35; }
        """)
        self.layout_results.addWidget(self.keywords_list)
        
        # Transcript List
        self.layout_results.addWidget(QLabel("Transcript"))
        self.transcript_list = QListWidget()
        self.transcript_list.setStyleSheet("""
            QListWidget { background-color: #1a1a1a; border: 1px solid #333; border-radius: 4px; color: #ddd; font-size: 12px;}
            QListWidget::item { padding: 8px; border-bottom: 1px solid #222; }
            QListWidget::item:hover { background-color: #2a2a35; }
            QListWidget::item:selected { background-color: #4a90e2; color: white; }
        """)
        self.layout_results.addWidget(self.transcript_list)
        
        self.tabs.addTab(self.tab_results, "Results & Text")
        
        # --- TAB 3: Filters & Speakers ---
        self.tab_filters = QWidget()
        self.layout_filters = QVBoxLayout(self.tab_filters)
        
        self.layout_filters.addWidget(QLabel("Speaker Management"))
        self.speaker_list = QListWidget()
        self.speaker_list.setStyleSheet("""
            QListWidget { background-color: #1e1e24; border: 1px solid #333; border-radius: 4px; color: white; }
            QListWidget::item { padding: 0px; border-bottom: 1px solid #2a2a35; }
        """)
        self.speaker_list.itemDoubleClicked.connect(self.rename_speaker)
        self.layout_filters.addWidget(self.speaker_list)
        
        self.layout_filters.addStretch()
        self.tabs.addTab(self.tab_filters, "Filters & Speakers")
        
        # Connect Transcript Double Click for editing
        self.transcript_list.itemDoubleClicked.connect(self.transcript_item_double_clicked.emit)
        
        self.layout.addStretch()

    def open_file_dialog(self):
        file_path, _ = QFileDialog.getOpenFileName(self, "Open Video", "", 
                                                  "Media Files (*.mp4 *.mkv *.avi *.mp3 *.wav)")
        if file_path:
            self.video_path = file_path
            self.file_label.setText(file_path)
            self.file_selected.emit(file_path)

    def hook_keyword_events(self):
        # We call this from init or just connect them directly in init.
        # Let's do it directly here for cleaner code injection
        pass

    def add_keyword(self):
        text = self.keywords_edit.text().strip()
        if text:
            # Check if it already exists by looking at custom data
            for i in range(self.keywords_list.count()):
                existing_item = self.keywords_list.item(i)
                data = existing_item.data(Qt.UserRole)
                if isinstance(data, dict) and data.get("text") == text:
                    self.keywords_edit.clear()
                    return
            
            # Generate a random distinct color
            import random
            hue = random.random()
            saturation = 0.7 + random.random() * 0.3 # 0.7 to 1.0 (vibrant)
            value = 0.8 + random.random() * 0.2 # 0.8 to 1.0 (bright)
            color_hex = self._hsv_to_hex(hue, saturation, value)
            
            # Create list item
            item = QListWidgetItem()
            # Store both text and color in UserRole
            item.setData(Qt.UserRole, {"text": text, "color": color_hex})
            
            # Custom widget for the item
            widget = QWidget()
            widget.setMinimumHeight(44)
            layout = QHBoxLayout(widget)
            layout.setContentsMargins(5, 5, 5, 5) # Increased padding
            layout.setSpacing(10)
            layout.setAlignment(Qt.AlignVCenter)
            
            # Color indicator block
            color_label = QLabel()
            color_label.setFixedSize(12, 12)
            color_label.setStyleSheet(f"background-color: {color_hex}; border-radius: 2px;")
            layout.addWidget(color_label)
            
            # Checkbox that looks like text
            from PySide6.QtWidgets import QCheckBox
            checkbox = QCheckBox(text)
            checkbox.setChecked(True)
            # Re-emit model change when checked/unchecked
            checkbox.stateChanged.connect(lambda state: self.keywords_list.model().dataChanged.emit(self.keywords_list.indexFromItem(item), self.keywords_list.indexFromItem(item)))
            layout.addWidget(checkbox)
            
            layout.addStretch()
            
            # Delete button
            del_btn = QToolButton()
            del_btn.setText("✖")
            del_btn.setStyleSheet("""
                QToolButton { background-color: transparent; border: none; color: #ff5555; font-size: 16px; font-weight: bold; }
                QToolButton:hover { color: #ff0000; background-color: #331111; border-radius: 4px; }
            """)
            del_btn.clicked.connect(lambda _, i=item: self.remove_keyword(i))
            layout.addWidget(del_btn)
            
            # Adjust item size to fit widget, enforcing minimum height
            from PySide6.QtCore import QSize
            item.setSizeHint(QSize(widget.sizeHint().width(), 44))
            
            self.keywords_list.addItem(item)
            self.keywords_list.setItemWidget(item, widget)
            self.keywords_edit.clear()
            
            # Tell app_pyside that something changed
            self.keywords_list.model().dataChanged.emit(self.keywords_list.indexFromItem(item), self.keywords_list.indexFromItem(item))

    def _hsv_to_hex(self, h, s, v):
        import colorsys
        r, g, b = colorsys.hsv_to_rgb(h, s, v)
        return f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}"

    def remove_keyword(self, item):
        row = self.keywords_list.row(item)
        self.keywords_list.takeItem(row)
        # Notify that data changed so the heatmap/list update
        self.keywords_list.model().dataChanged.emit(self.keywords_list.model().index(0,0), self.keywords_list.model().index(row,0))

    def get_active_keywords(self):
        active = []
        for i in range(self.keywords_list.count()):
            item = self.keywords_list.item(i)
            widget = self.keywords_list.itemWidget(item)
            if widget:
                # Find the checkbox in the custom widget
                from PySide6.QtWidgets import QCheckBox
                checkbox = widget.findChild(QCheckBox)
                if checkbox and checkbox.isChecked():
                    active.append(item.data(Qt.UserRole))
        return active

    def on_analyze_clicked(self):
        if self.video_path:
            model_text = self.model_combo.currentText()
            model = model_text.split(" ")[0] # Extract just the ID
            
            device_text = self.device_combo.currentText()
            device = device_text.split(" ")[0] # Extract just openvino, cuda, or cpu
            
            self.run_analysis.emit(self.video_path, model, device)
            self.analyze_btn.setEnabled(False)
            self.progress_bar.setVisible(True)

    def update_speakers(self, speaker_ids):
        self.speaker_list.clear()
        
        # Predefined colors for speakers
        colors = ["#4a90e2", "#e24a4a", "#4ae24a", "#e2e24a", "#e24ae2", "#4ae2e2"]
        
        for i, sid in enumerate(speaker_ids):
            if sid not in self.speaker_map:
                color = colors[i % len(colors)]
                self.speaker_map[sid] = {"name": sid, "color": color, "visible": True}
            
            sdata = self.speaker_map[sid]
            item = QListWidgetItem()
            item.setData(Qt.UserRole, sid)
            
            widget = QWidget()
            widget.setMinimumHeight(44)
            layout = QHBoxLayout(widget)
            layout.setContentsMargins(5, 5, 5, 5)
            layout.setSpacing(10)
            
            # Color block
            color_label = QLabel()
            color_label.setFixedSize(14, 14)
            color_label.setStyleSheet(f"background-color: {sdata['color']}; border-radius: 3px;")
            layout.addWidget(color_label)
            
            # Visibility Checkbox
            checkbox = QCheckBox(sdata['name'])
            checkbox.setChecked(sdata['visible'])
            checkbox.setStyleSheet("color: white; font-weight: bold;")
            checkbox.stateChanged.connect(lambda state, s=sid: self.on_speaker_visibility_changed(s, state))
            layout.addWidget(checkbox)
            
            layout.addStretch()
            
            item.setSizeHint(QSize(widget.sizeHint().width(), 44))
            self.speaker_list.addItem(item)
            self.speaker_list.setItemWidget(item, widget)

    def on_speaker_visibility_changed(self, speaker_id, state):
        if speaker_id in self.speaker_map:
            self.speaker_map[speaker_id]['visible'] = bool(state)
            self.speaker_filter_changed.emit()

    def rename_speaker(self, item):
        sid = item.data(Qt.UserRole)
        if not sid: return
        
        from PySide6.QtWidgets import QInputDialog
        old_name = self.speaker_map[sid]['name']
        new_name, ok = QInputDialog.getText(self, "Rename Speaker", f"Name for {sid}:", text=old_name)
        
        if ok and new_name:
            self.speaker_map[sid]['name'] = new_name
            # Update the widget
            widget = self.speaker_list.itemWidget(item)
            if widget:
                checkbox = widget.findChild(QCheckBox)
                if checkbox:
                    checkbox.setText(new_name)
            self.speaker_filter_changed.emit() # Refresh transcript view to show new name

    def get_active_speakers(self):
        return [sid for sid, data in self.speaker_map.items() if data['visible']]
