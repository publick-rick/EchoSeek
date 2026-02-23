import sys
import os

def setup_dll_paths():
    """Ensure libmpv is found in the project root, executable directory, or tools folder."""
    if getattr(sys, 'frozen', False):
        # Running in a PyInstaller bundle
        base_dir = os.path.dirname(sys.executable)
        meipass_dir = getattr(sys, '_MEIPASS', base_dir)
        tools_dir = os.path.join(base_dir, "tools")
        
        # Update PATH for both the EXE dir and tools dir
        os.environ["PATH"] = (base_dir + os.pathsep + 
                              tools_dir + os.pathsep + 
                              meipass_dir + os.pathsep + 
                              os.environ.get("PATH", ""))
        
        if hasattr(os, 'add_dll_directory'):
            for d in [base_dir, tools_dir, meipass_dir]:
                if os.path.exists(d):
                    try:
                        os.add_dll_directory(d)
                    except Exception:
                        pass
    else:
        # Development mode
        base_dir = os.path.dirname(os.path.abspath(__file__))
        tools_dir = os.path.join(base_dir, "tools")
        os.environ["PATH"] = base_dir + os.pathsep + tools_dir + os.pathsep + os.environ.get("PATH", "")
        
        if hasattr(os, 'add_dll_directory'):
            for d in [base_dir, tools_dir]:
                if os.path.exists(d):
                    try:
                        os.add_dll_directory(d)
                    except Exception:
                        pass

# Initial attempt at loading DLL paths
setup_dll_paths()

import json
import subprocess
from datetime import timedelta
import jaconv
import re
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, 
                             QHBoxLayout, QSplitter, QLabel, QListWidgetItem,
                             QDialog, QProgressBar, QPlainTextEdit)
from PySide6.QtCore import Qt, QTimer, Signal, Slot, QProcess, QThread
from PySide6.QtGui import QColor
# Lazy imports for UI components moved to MainWindow.__init__ to avoid startup crashes

class SetupThread(QThread):
    progress = Signal(int)
    status = Signal(str)
    log = Signal(str)
    finished = Signal(bool)

    def run(self):
        try:
            from utils.downloader import setup_dependencies, setup_engine_env
            
            # 1. Download FFmpeg / libmpv
            self.status.emit("Downloading core components...")
            success = setup_dependencies(
                progress_callback=self.progress.emit,
                status_callback=self.status.emit,
                log_callback=self.log.emit
            )
            if not success:
                self.finished.emit(False)
                return

            # 2. Setup AI Engine Environment
            self.status.emit("Initializing AI Engine (this may take 5-10 minutes)...")
            success = setup_engine_env(
                progress_callback=self.progress.emit,
                status_callback=self.status.emit,
                log_callback=self.log.emit
            )
            
            self.finished.emit(success)
        except Exception as e:
            self.status.emit(f"Setup Error: {str(e)}")
            self.log.emit(f"FATAL ERROR: {str(e)}")
            self.finished.emit(False)

class SetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("EchoSeek First Setup")
        self.resize(500, 400) # Increased size for log view
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowCloseButtonHint) # Prevent closing
        
        layout = QVBoxLayout(self)
        
        self.info_label = QLabel("Setting up EchoSeek for the first time.\nDownloading FFmpeg and initializing the AI environment.\nNote: libmpv-2.dll must be provided manually in the app folder.")
        self.info_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.info_label)
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        layout.addWidget(self.progress_bar)
        
        self.status_label = QLabel("Initializing...")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setStyleSheet("color: #aaa; font-size: 11px;")
        layout.addWidget(self.status_label)

        # Log Console
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setStyleSheet("background-color: #1e1e1e; color: #00ff00; font-family: Consolas, monospace; font-size: 10px;")
        layout.addWidget(self.log_view)
        
        self.thread = SetupThread()
        self.thread.progress.connect(self.progress_bar.setValue)
        self.thread.status.connect(self.status_label.setText)
        self.thread.log.connect(self.log_view.appendPlainText)
        self.thread.finished.connect(self.on_finished)
        
    def start_setup(self):
        self.thread.start()
        
    def on_finished(self, success):
        if success:
            self.accept()
        else:
            self.status_label.setStyleSheet("color: red; font-size: 11px;")
            self.status_label.setText("Setup failed. Please check your connection or install manually.")
            # We don't close, forcing user to see error.

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        
        # Lazy imports to avoid OSError: Cannot find libmpv-2.dll during startup setup
        from ui.video_player import VideoPlayer
        from ui.control_panel import ControlPanel
        from ui.heatmap_timeline import HeatmapTimeline
        import qdarkstyle
        
        self.setWindowTitle("EchoSeek Pro (Native Engine)")
        self.resize(1200, 800)
        
        # Central Hub
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        
        # Workspace
        self.workspace = QWidget()
        self.workspace_layout = QHBoxLayout(self.workspace)
        self.workspace_layout.setContentsMargins(10, 10, 10, 10)
        self.workspace_layout.setSpacing(10)
        
        # Left Side (Player and Timeline)
        self.left_container = QWidget()
        self.left_layout = QVBoxLayout(self.left_container)
        self.left_layout.setContentsMargins(0, 0, 0, 0)
        self.left_layout.setSpacing(10)
        
        self.video_player = VideoPlayer()
        self.video_player.setStyleSheet("background-color: #000; border-radius: 8px;")
        self.left_layout.addWidget(self.video_player, 4) # 80% height
        
        self.heatmap = HeatmapTimeline()
        self.heatmap.setStyleSheet("background-color: #1a1a1a; border-radius: 8px; border: 1px solid #333;")
        self.left_layout.addWidget(self.heatmap, 1) # 20% height
        
        # Right Side (Controls)
        self.control_panel = ControlPanel()
        self.control_panel.setMinimumWidth(320)
        self.control_panel.setMaximumWidth(400)
        
        # Splitter
        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(self.left_container)
        self.splitter.addWidget(self.control_panel)
        self.splitter.setStretchFactor(0, 1)
        self.splitter.setStretchFactor(1, 0) # Don't stretch controls
        
        self.workspace_layout.addWidget(self.splitter)
        self.main_layout.addWidget(self.workspace)
        
        # Process Handling
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.handle_stdout)
        
        # Connect Control Panel signals
        self.control_panel.speaker_filter_changed.connect(self.update_filtered_views)
        self.control_panel.transcript_item_double_clicked.connect(self.on_transcript_double_clicked)
        self.process.readyReadStandardError.connect(self.handle_stderr)
        self.process.finished.connect(self.on_analysis_finished)
        
        # Signal Connections
        self.control_panel.run_analysis.connect(self.start_analysis)
        self.heatmap.time_clicked.connect(self.on_timeline_clicked)
        self.video_player.time_updated.connect(self.heatmap.set_current_time)
        self.video_player.duration_changed.connect(self.heatmap.set_duration)
        
        # Transcript & Keyword Connections
        self.raw_segments = []
        from PySide6.QtWidgets import QAbstractItemView
        self.control_panel.transcript_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.control_panel.keywords_list.model().dataChanged.connect(self.update_filtered_views)
        self.control_panel.add_kw_btn.clicked.connect(self.update_filtered_views)
        self.control_panel.keywords_edit.returnPressed.connect(self.update_filtered_views)
        self.control_panel.transcript_list.itemClicked.connect(self.on_transcript_clicked)
        
        # Drag and Drop Support
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if urls and urls[0].isLocalFile():
            file_path = urls[0].toLocalFile()
            # Inform the control panel indirectly (for running analysis)
            self.control_panel.video_path = file_path
            self.on_file_selected(file_path)

    @Slot(str)
    def on_file_selected(self, path):
        # Update Window Title
        self.setWindowTitle(f"EchoSeek - {os.path.basename(path)}")
        
        # Read the auto-play preference from the UI
        autoplay = self.control_panel.autoplay_checkbox.isChecked()
        self.video_player.load_video(path, autoplay=autoplay)
        
        json_path = f"{path}.echoseek.json"
        srt_path = f"{path}.echoseek.srt"
        
        if os.path.exists(json_path):
            self.control_panel.log_view.append(f"Auto-loading existing transcription from {json_path}")
            self.load_json(json_path)
        elif os.path.exists(srt_path):
            self.control_panel.log_view.append(f"Auto-loading existing transcription from {srt_path}")
            self.load_srt(srt_path)
            self.control_panel.status_label.setText("Finished (Loaded from SRT)")
            self.control_panel.analyze_btn.setEnabled(False)
            self.control_panel.progress_bar.setVisible(False)
        else:
            self.control_panel.transcript_list.clear() # Clear old ones if new video
            self.heatmap.set_segments([])
            self.raw_segments = []
            self.control_panel.status_label.setText("Ready for analysis")
            self.control_panel.analyze_btn.setEnabled(True)
            self.control_panel.progress_bar.setVisible(False)
        
    @Slot(float)
    def on_timeline_clicked(self, timestamp):
        self.video_player.seek(timestamp)

    @Slot(str, str, str)
    def start_analysis(self, video_path, model, device):
        if getattr(sys, 'frozen', False):
            # Running in a PyInstaller bundle
            app_dir = os.path.dirname(sys.executable)
            python_exe = os.path.join(app_dir, "engine_env", "Scripts", "python.exe")
            script_path = os.path.join(app_dir, "engine", "main.py")
        else:
            # Running in normal development mode
            app_dir = os.path.dirname(__file__)
            python_exe = sys.executable
            script_path = os.path.join(app_dir, "engine", "main.py")
        
        if not os.path.exists(python_exe):
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error: Expected AI engine environment at {python_exe} not found.</span>')
            return
            
        args = [script_path, video_path, "--model", model, "--device", device]
        
        # Add Diarization args if enabled
        if self.control_panel.diarize_checkbox.isChecked():
            token = self.control_panel.hf_token_edit.text().strip()
            if token:
                args.extend(["--diarize", "--hf_token", token])
            else:
                self.control_panel.log_view.append('<span style="color:#fca311;">Warning: Diarization enabled but no HF Token provided. Skipping diarization.</span>')
                
        self.control_panel.log_view.append(f"Starting analysis on {device} with {model} model...")
        self.process.start(python_exe, args)

    def handle_stdout(self):
        data = self.process.readAllStandardOutput().data().decode()
        for line in data.splitlines():
            if not line: continue
            try:
                msg = json.loads(line)
                if msg.get("type") == "progress":
                    self.control_panel.progress_bar.setValue(msg["value"])
                    self.control_panel.status_label.setText(msg["status"])
                elif msg.get("type") == "log":
                    self.control_panel.log_view.append(msg["message"])
                elif msg.get("type") == "complete":
                    # Load the JSON results instead of SRT
                    self.load_json(msg.get("path", ""))
                elif msg.get("type") == "error":
                    self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error: {msg.get("message")}</span>')
            except json.JSONDecodeError:
                # Fallback for non-JSON stdout
                self.control_panel.log_view.append(line)

    def handle_stderr(self):
        data = self.process.readAllStandardError().data().decode()
        for line in data.split('\r'): # tqdm uses \r heavily
            for subline in line.split('\n'):
                subline = subline.strip()
                if not subline: continue
                
                # Check for tqdm progress (e.g. " 45%|████")
                import re
                match = re.search(r'(\d+)%\|', subline)
                if match:
                    percent = int(match.group(1))
                    # Map faster-whisper (30% to 60%) or alignment (70% to 95%)
                    # We can guess base on current progress state, but simply showing 
                    # the engine's internal % in the log is good. 
                    # For the main progress bar, we'll just push it if it's > current
                    current_val = self.control_panel.progress_bar.value()
                    
                    # Assume if we are between 30 and 60, it's transcription
                    if 30 <= current_val < 60:
                        mapped = 30 + int(30 * (percent / 100))
                        self.control_panel.progress_bar.setValue(mapped)
                        self.control_panel.status_label.setText(f"Transcribing... {percent}%")
                    # Assume if we are between 70 and 95, it's alignment
                    elif 70 <= current_val < 95:
                        mapped = 70 + int(25 * (percent / 100))
                        self.control_panel.progress_bar.setValue(mapped)
                        self.control_panel.status_label.setText(f"Aligning... {percent}%")
                else:
                    # Some libraries log to stderr instead of stdout; keep it grey/distinct
                    self.control_panel.log_view.append(f'<span style="color:#888;">[Engine] {subline}</span>')

    def on_analysis_finished(self):
        self.control_panel.analyze_btn.setEnabled(True)
        self.control_panel.status_label.setText("Finished")

    def load_json(self, path):
        if not path or not os.path.exists(path):
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error: Cannot load results. File not found: {path}</span>')
            return
            
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
            self.raw_segments = []
            speaker_set = set()
            
            for seg in data.get("segments", []):
                speaker = seg.get("speaker", None)
                if speaker:
                    speaker_set.add(speaker)
                    
                self.raw_segments.append({
                    "start": seg.get("start", 0.0),
                    "end": seg.get("end", 0.0),
                    "text": seg.get("text", ""),
                    "speaker": speaker
                })
                
            # Keep original raw segments reference for restoring if needed
            self._original_segments = self.raw_segments.copy()
            
            # Update Speaker Management UI with all found speakers
            if speaker_set:
                self.control_panel.update_speakers(list(speaker_set))
            
            # Immediately show all segments
            self.update_filtered_views()
            
            # Update UI state
            self.control_panel.status_label.setText("Finished")
            self.control_panel.analyze_btn.setEnabled(True)
            self.control_panel.progress_bar.setVisible(False)
            
        except Exception as e:
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error loading {path}: {str(e)}</span>')

    def load_srt(self, srt_path):
        if not os.path.exists(srt_path):
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error: Cannot load transcription. File not found: {srt_path}</span>')
            return
            
        try:
            self.raw_segments = self.parse_srt(srt_path)
            self._original_segments = self.raw_segments.copy()
            
            # Immediately show all segments
            self.update_filtered_views()
            
            # Update UI state
            self.control_panel.status_label.setText("Finished")
            self.control_panel.analyze_btn.setEnabled(True)
            self.control_panel.progress_bar.setVisible(False)
        except Exception as e:
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error parsing SRT: {e}</span>')

    def parse_srt(self, file_path):
        import re
        segments = []
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        blocks = content.strip().split('\n\n')
        for block in blocks:
            lines = block.split('\n')
            if len(lines) >= 3:
                # Parse timestamp
                time_line = lines[1]
                match = re.search(r'(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)', time_line)
                if match:
                    sh, sm, ss, sms, eh, em, es, ems = map(int, match.groups())
                    start_sec = sh * 3600 + sm * 60 + ss + sms / 1000.0
                    end_sec = eh * 3600 + em * 60 + es + ems / 1000.0
                    
                    text = " ".join(lines[2:])
                    segments.append({
                        "start": start_sec,
                        "end": end_sec,
                        "text": text,
                        "speaker": None
                    })
        return segments

    @Slot()
    def update_filtered_views(self):
        from PySide6.QtGui import QColor # Ensure QColor is available here
        # 1. Get active keywords and normalize them (Katakana)
        active_kws = self.control_panel.get_active_keywords()
        normalized_kws = [{"text": jaconv.hira2kata(kw["text"]).lower(), "color": kw["color"]} for kw in active_kws]
        
        # 2. Update Transcript List and Heatmap Segments
        self.control_panel.transcript_list.clear()
        heatmap_segments = []
        active_speakers = self.control_panel.get_active_speakers()
        
        for seg in self.raw_segments:
            # Check for speaker mapping visibility
            speaker_id = seg.get('speaker')
            if speaker_id and speaker_id not in active_speakers:
                continue
                
            text = seg['text']
            normalized_text = jaconv.hira2kata(text).lower()
            
            is_match = False
            match_color = "#007bff"
            
            if not active_kws:
                # No keywords active: show all in list, but leave heatmap empty
                is_match = True
            else:
                # Keywords active: only match if text contains any normalized keyword
                for nkw in normalized_kws:
                    if nkw["text"] in normalized_text:
                        is_match = True
                        match_color = nkw["color"]
                        break # First match defines the color
            
            # Populate heatmap ONLY if keywords are active and it's a match
            if active_kws and is_match:
                heatmap_segments.append({
                    "start": seg['start'],
                    "end": seg['end'],
                    "score": 1.0, # Fully bright
                    "color": match_color
                })
            
            # Add to list only if it's a match (or no keywords active)
            if is_match:
                # Format time string nice
                m, s = divmod(int(seg['start']), 60)
                h, m = divmod(m, 60)
                if h > 0:
                    time_str = f"[{h:02d}:{m:02d}:{s:02d}]"
                else:
                    time_str = f"[{m:02d}:{s:02d}]"
                    
                speaker_prefix = ""
                item_color = None
                
                # Check for speaker mapping
                speaker_id = seg.get('speaker')
                if speaker_id and speaker_id in self.control_panel.speaker_map:
                    s_data = self.control_panel.speaker_map[speaker_id]
                    speaker_prefix = f" [{s_data['name']}]"
                    item_color = QColor(s_data['color'])
                    
                display_text = f"{time_str}{speaker_prefix} {text}"
                item = QListWidgetItem(display_text)
                
                # Apply color hierarchy: Keyword override > Speaker Color
                if active_kws:
                    item.setForeground(QColor(match_color))
                elif item_color:
                    item.setForeground(item_color)
                
                # Store the full segment data down in UserRole
                item.setData(Qt.UserRole, seg)
                self.control_panel.transcript_list.addItem(item)
                
        self.heatmap.set_segments(heatmap_segments)

    @Slot(QListWidgetItem)
    def on_transcript_clicked(self, item):
        items = self.control_panel.transcript_list.selectedItems()
        if not items:
            self.selected_segments_queue = []
            return
            
        padding = 3.0
        
        # Extract and pad segments
        spans = []
        for i in items:
            seg = i.data(Qt.UserRole)
            if seg:
                spans.append({
                    'start': max(0.0, seg['start'] - padding),
                    'end': seg['end'] + padding
                })
                
        spans.sort(key=lambda x: x['start'])
        
        # Merge overlapping spans to prevent stuttering/jumping backwards
        merged_spans = []
        if spans:
            current_span = spans[0].copy()
            for i in range(1, len(spans)):
                next_span = spans[i]
                if next_span['start'] <= current_span['end']:
                    # Overlapping, extend the current span
                    current_span['end'] = max(current_span['end'], next_span['end'])
                else:
                    merged_spans.append(current_span)
                    current_span = next_span.copy()
            merged_spans.append(current_span)
        
        if merged_spans:
            self.selected_segments_queue = merged_spans
            # Start playing the first selected segment
            self.current_playing_segment_idx = 0
            self.video_player.seek(merged_spans[0]['start'])
            if self.video_player.mpv:
                self.video_player.mpv.pause = False
                self.video_player.play_btn.setText("⏸")

    @Slot(float)
    def on_time_updated(self, t):
        self.heatmap.set_current_time(t)
        
        # Selected Segments Playback Logic
        segs = getattr(self, 'selected_segments_queue', [])
        idx = getattr(self, 'current_playing_segment_idx', -1)
        
        if segs and 0 <= idx < len(segs):
            current_seg = segs[idx]
            
            # Check if we passed the end of the current segment
            if t >= current_seg['end']:
                next_idx = idx + 1
                if next_idx < len(segs):
                    # Jump to next selected segment
                    self.current_playing_segment_idx = next_idx
                    self.video_player.seek(segs[next_idx]['start'])
                else:
                    # Reached end of all selected segments
                    if self.video_player.loop_btn.isChecked():
                        # Loop back to first segment
                        self.current_playing_segment_idx = 0
                        self.video_player.seek(segs[0]['start'])
                    else:
                        # Stop playback
                        if self.video_player.mpv:
                            self.video_player.mpv.pause = True
                            self.video_player.play_btn.setText("▶")
                        self.current_playing_segment_idx = -1 # Clear active state

    @Slot(QListWidgetItem)
    def on_transcript_double_clicked(self, item):
        seg = item.data(Qt.UserRole)
        if not seg: return
        
        from PySide6.QtWidgets import QInputDialog
        old_text = seg.get('text', '')
        new_text, ok = QInputDialog.getMultiLineText(self, "Edit Transcript", "Text:", text=old_text)
        
        if ok:
            # Update internal model
            seg['text'] = new_text
            # Trigger view refresh
            self.update_filtered_views()
            # Auto-save both JSON and SRT
            self.save_results()

    def save_results(self):
        # Determine paths based on current video
        video_path = getattr(self.control_panel, 'video_path', None)
        if not video_path: return
        
        json_path = f"{video_path}.echoseek.json"
        srt_path = f"{video_path}.echoseek.srt"
        
        # 1. Save JSON
        try:
            output_data = {"segments": self.raw_segments}
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(output_data, f, ensure_ascii=False, indent=2)
            self.control_panel.log_view.append(f"Auto-saved results to {os.path.basename(json_path)}")
        except Exception as e:
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error saving JSON: {e}</span>')
            
        # 2. Save SRT
        try:
            with open(srt_path, 'w', encoding='utf-8') as f:
                for i, seg in enumerate(self.raw_segments, 1):
                    start = self.format_srt_time(seg['start'])
                    end = self.format_srt_time(seg['end'])
                    text = seg['text']
                    # Optional: Include speaker in SRT
                    speaker = seg.get('speaker')
                    if speaker:
                        s_name = self.control_panel.speaker_map.get(speaker, {}).get('name', speaker)
                        text = f"[{s_name}] {text}"
                    
                    f.write(f"{i}\n{start} --> {end}\n{text}\n\n")
            self.control_panel.log_view.append(f"Auto-saved SRT to {os.path.basename(srt_path)}")
        except Exception as e:
            self.control_panel.log_view.append(f'<span style="color:#ff4444;">Error saving SRT: {e}</span>')

    def format_srt_time(self, seconds):
        td = timedelta(seconds=seconds)
        total_sec = int(td.total_seconds())
        ms = int(td.microseconds / 1000)
        h = total_sec // 3600
        m = (total_sec % 3600) // 60
        s = total_sec % 60
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    
    app = QApplication(sys.argv)
    
    # Check if we need to run first-time setup for GPL binaries
    from utils.downloader import check_dependencies
    ffmpeg_ok, libmpv_ok = check_dependencies()
    
    if not ffmpeg_ok or not libmpv_ok:
        dialog = SetupDialog()
        # Start the background thread once the dialog shows up
        QTimer.singleShot(100, dialog.start_setup)
        
        # execution blocks until the dialog accepts (success) or is killed
        if dialog.exec() != QDialog.Accepted:
            print("Setup failed or cancelled. Proceeding may result in errors.")
            sys.exit(1)
        
        # Re-run DLL path setup after download
        setup_dll_paths()
            
    # Apply style after potential setup
    import qdarkstyle
    app.setStyleSheet(qdarkstyle.load_stylesheet(qt_api='pyside6'))
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
