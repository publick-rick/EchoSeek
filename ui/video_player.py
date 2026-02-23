import os
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QSlider, QLabel
from PySide6.QtCore import Qt, Signal, QTimer, Slot
from PySide6.QtGui import QIcon
import mpv

class MpvWidget(QWidget):
    """The actual widget that mpv renders into."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow)
        self.setAttribute(Qt.WA_DontCreateNativeAncestors)
        # It's important that this widget has no layout and no children,
        # otherwise rendering might glitch or controls might be hidden.

class VideoPlayer(QWidget):
    time_updated = Signal(float)
    duration_changed = Signal(float)
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        # 1. The Rendering Surface
        self.video_surface = MpvWidget(self)
        self.layout.addWidget(self.video_surface, 1) # Take all available space
        
        # 2. Controls Bar
        self.controls_container = QWidget(self)
        self.controls_container.setFixedHeight(70)
        self.controls_container.setStyleSheet("background-color: #1a1a1a; border-top: 1px solid #333;")
        self.controls_vlayout = QVBoxLayout(self.controls_container)
        self.controls_vlayout.setContentsMargins(10, 5, 10, 5)
        self.controls_vlayout.setSpacing(2)
        
        # Seek Slider
        self.seek_slider = QSlider(Qt.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.setStyleSheet("""
            QSlider::groove:horizontal { border: 1px solid #444; height: 4px; background: #333; margin: 2px 0; border-radius: 2px; }
            QSlider::handle:horizontal { background: #4a90e2; border: 1px solid #555; width: 12px; margin: -4px 0; border-radius: 6px; }
            QSlider::sub-page:horizontal { background: #4a90e2; border-radius: 2px; }
        """)
        self.seek_slider.sliderMoved.connect(self.on_slider_moved)
        self.controls_vlayout.addWidget(self.seek_slider)
        
        self.controls_layout = QHBoxLayout()
        self.controls_vlayout.addLayout(self.controls_layout)
        
        # Transport Controls
        btn_style = """
            QPushButton { background-color: transparent; border: none; color: white; font-size: 16px; padding: 4px; }
            QPushButton:hover { background-color: #333; border-radius: 4px; }
        """
        
        self.btn_start = QPushButton("⏮")
        self.btn_start.setStyleSheet(btn_style)
        self.btn_start.clicked.connect(self.seek_start)
        self.controls_layout.addWidget(self.btn_start)
        
        self.btn_rewind = QPushButton("⏪")
        self.btn_rewind.setStyleSheet(btn_style)
        self.btn_rewind.clicked.connect(self.seek_backward)
        self.controls_layout.addWidget(self.btn_rewind)
        
        self.play_btn = QPushButton("⏸") # Default to pause since autplay is on
        self.play_btn.setFixedSize(36, 36)
        self.play_btn.setStyleSheet("""
            QPushButton { background-color: #333; border: none; border-radius: 18px; color: white; font-size: 16px; }
            QPushButton:hover { background-color: #444; }
        """)
        self.play_btn.clicked.connect(self.toggle_play)
        self.controls_layout.addWidget(self.play_btn)

        self.btn_forward = QPushButton("⏩")
        self.btn_forward.setStyleSheet(btn_style)
        self.btn_forward.clicked.connect(self.seek_forward)
        self.controls_layout.addWidget(self.btn_forward)
        
        self.btn_end = QPushButton("⏭")
        self.btn_end.setStyleSheet(btn_style)
        self.btn_end.clicked.connect(self.seek_end)
        self.controls_layout.addWidget(self.btn_end)
        
        # Segment Loop Button
        self.loop_btn = QPushButton("🔁")
        self.loop_btn.setCheckable(True)
        self.loop_btn.setToolTip("Loop Segment")
        self.loop_btn.setStyleSheet("""
            QPushButton { background-color: transparent; border: 1px solid #555; color: #aaa; font-size: 14px; padding: 4px; border-radius: 4px; margin-left: 10px; }
            QPushButton:hover { background-color: #333; }
            QPushButton:checked { background-color: #4a90e2; color: white; border: 1px solid #2a70c2; }
        """)
        self.controls_layout.addWidget(self.loop_btn)
        
        self.time_label = QLabel("00:00 / 00:00")
        self.time_label.setStyleSheet("color: #ccc; font-family: monospace; margin-left: 10px;")
        self.controls_layout.addWidget(self.time_label)
        
        self.controls_layout.addStretch()
        
        self.volume_label = QLabel("🔊")
        self.controls_layout.addWidget(self.volume_label)
        
        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(100)
        self.volume_slider.setFixedWidth(100)
        self.volume_slider.valueChanged.connect(self.set_volume)
        self.controls_layout.addWidget(self.volume_slider)

        self.layout.addWidget(self.controls_container)

        # 3. Initialize mpv on the rendering surface
        self.mpv = None
        try:
            self.mpv = mpv.MPV(wid=str(int(self.video_surface.winId())),
                             log_handler=print,
                             loglevel='debug')
            self.error_label = None
        except Exception as e:
            self.error_label = QLabel("ERROR: mpv-1.dll or libmpv-2.dll not found.\nPlease install libmpv and add it to PATH.")
            self.error_label.setAlignment(Qt.AlignCenter)
            self.error_label.setStyleSheet("color: #ff4444; font-weight: bold; background: #222;")
            self.layout.addWidget(self.error_label)
            print(f"Failed to initialize mpv: {e}")

        # Timer for polling
        self.timer = QTimer(self)
        self.timer.setInterval(100) # 10Hz
        self.timer.timeout.connect(self.poll_time)
        self.timer.start()
        
        self._is_slider_pressed = False
        self.seek_slider.sliderPressed.connect(self.slider_pressed)
        self.seek_slider.sliderReleased.connect(self.slider_released)

    def slider_pressed(self):
        self._is_slider_pressed = True

    def slider_released(self):
        self._is_slider_pressed = False
        self.on_slider_moved(self.seek_slider.value())

    def on_slider_moved(self, value):
        if self.mpv and self.mpv.duration:
            target_time = (value / 1000.0) * self.mpv.duration
            self.seek(target_time)

    def poll_time(self):
        if self.mpv:
            try:
                t = self.mpv.time_pos
                d = self.mpv.duration
                if t is not None:
                    self.time_updated.emit(t)
                if d is not None:
                    self.duration_changed.emit(d)
                
                if t is not None and d is not None:
                    self.time_label.setText(f"{self.format_time(t)} / {self.format_time(d)}")
                    if not self._is_slider_pressed and d > 0:
                        slider_val = int((t / d) * 1000)
                        self.seek_slider.blockSignals(True)
                        self.seek_slider.setValue(slider_val)
                        self.seek_slider.blockSignals(False)
            except Exception:
                pass # mpv property access can occasionally throw if state changes rapidly

    def format_time(self, seconds):
        if seconds is None: return "00:00"
        m, s = divmod(int(seconds), 60)
        h, m = divmod(m, 60)
        if h > 0:
            return f"{h:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    def load_video(self, path, autoplay=False):
        if self.mpv:
            self.mpv.play(path)
            self.mpv.pause = not autoplay
            self.play_btn.setText("▶" if self.mpv.pause else "⏸")

    def toggle_play(self):
        if self.mpv:
            self.mpv.pause = not self.mpv.pause
            self.play_btn.setText("▶" if self.mpv.pause else "⏸")

    def seek(self, seconds):
        if self.mpv:
            # Need to use 'absolute' and handle potential string conversion issues
            try:
                self.mpv.command('seek', str(seconds), 'absolute')
            except Exception as e:
                print(f"Seek error: {e}")

    def seek_start(self):
        self.seek(0)
        
    def seek_end(self):
        if self.mpv and self.mpv.duration:
            self.seek(self.mpv.duration - 1) # Go near the end
            
    def seek_backward(self):
        if self.mpv and self.mpv.time_pos:
            self.seek(max(0, self.mpv.time_pos - 10))
            
    def seek_forward(self):
        if self.mpv and self.mpv.time_pos and self.mpv.duration:
            self.seek(min(self.mpv.duration, self.mpv.time_pos + 10))

    def set_volume(self, value):
        if self.mpv:
            self.mpv.volume = value

    def closeEvent(self, event):
        if self.mpv:
            self.mpv.terminate()
        super().closeEvent(event)
