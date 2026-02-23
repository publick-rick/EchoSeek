import os
import sys
import urllib.request
import zipfile
import subprocess
from pathlib import Path

# URLs for reliable, pre-compiled Windows open-source binaries
FFMPEG_URL = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"

# Paths
if getattr(sys, 'frozen', False):
    # When frozen, BASE_DIR should be the directory where the EXE is located, not the temp folder
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # In development, it's the project root
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

TOOLS_DIR = os.path.join(BASE_DIR, "tools")
FFMPEG_EXE = os.path.join(TOOLS_DIR, "ffmpeg.exe")
LIBMPV_DLL = os.path.join(BASE_DIR, "libmpv-2.dll")

def check_dependencies():
    """Checks if required GPL binaries are present."""
    # First, check if they are in standard PATH
    try:
        subprocess.run(["ffmpeg", "-version"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ffmpeg_ok = True
    except FileNotFoundError:
        ffmpeg_ok = os.path.exists(FFMPEG_EXE)

    # libmpv check - usually we just look in local `tools/` or roots
    libmpv_ok = os.path.exists(LIBMPV_DLL) or os.path.exists(os.path.join(BASE_DIR, "libmpv-2.dll"))

    return ffmpeg_ok, libmpv_ok

def download_file(url, dest_path, progress_callback=None):
    """Downloads a file with an optional progress callback."""
    def reporthook(blocknum, blocksize, totalsize):
        if progress_callback:
            readsofar = blocknum * blocksize
            if totalsize > 0:
                percent = readsofar * 100 / totalsize
                progress_callback(min(int(percent), 100))

    urllib.request.urlretrieve(url, dest_path, reporthook)

def setup_dependencies(progress_callback=None, status_callback=None, log_callback=None):
    """Downloads and extracts dependencies into standard locations."""
    if not os.path.exists(TOOLS_DIR):
        os.makedirs(TOOLS_DIR)
        
    if log_callback: log_callback(f"Checking dependencies in {TOOLS_DIR}...")
    ffmpeg_ok, libmpv_ok = check_dependencies()
    
    if not ffmpeg_ok:
        msg = "Processing FFmpeg (GPL build)..."
        if status_callback: status_callback(msg)
        if log_callback: log_callback(msg)
        
        zip_path = os.path.join(TOOLS_DIR, "ffmpeg.zip")
        if log_callback: log_callback(f"Downloading FFmpeg from {FFMPEG_URL}...")
        download_file(FFMPEG_URL, zip_path, progress_callback)
        
        if log_callback: log_callback("Extracting FFmpeg...")
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                # Finding ffmpeg.exe inside the varying zip folder structure
                for file_info in zip_ref.infolist():
                    if file_info.filename.endswith("ffmpeg.exe"):
                        zip_ref.extract(file_info, TOOLS_DIR)
                        extracted_path = os.path.join(TOOLS_DIR, file_info.filename)
                        if log_callback: log_callback(f"Found ffmpeg.exe at {file_info.filename}, moving to {FFMPEG_EXE}")
                        if os.path.exists(FFMPEG_EXE): os.remove(FFMPEG_EXE)
                        os.rename(extracted_path, FFMPEG_EXE)
                        break
            os.remove(zip_path)
            # Cleanup intermediate folders
            for d in os.listdir(TOOLS_DIR):
                temp_dir = os.path.join(TOOLS_DIR, d)
                if os.path.isdir(temp_dir) and "ffmpeg" in d.lower():
                    import shutil
                    shutil.rmtree(temp_dir, ignore_errors=True)
            if log_callback: log_callback("FFmpeg setup complete.")
        except Exception as e:
            if log_callback: log_callback(f"FFmpeg Error: {str(e)}")
            return False

    # libmpv check - We no longer download it automatically as per user request.
    if not libmpv_ok:
        if log_callback: log_callback("Notice: libmpv-2.dll not found. Please place it in the application root directory.")
        # We don't return False here because the user will provide it manually.
        # But the app might fail later if it's still missing when MainWindow starts.
            
    if log_callback: log_callback("FFmpeg check/setup verified.")
    return True

def find_base_python():
    """Finds a real Python interpreter on the system, avoiding the bundled EXE."""
def find_base_python():
    """Finds a real Python interpreter on the system, avoiding the bundled EXE and broken shims."""
    def is_valid_python(path):
        if not path or not os.path.exists(path):
            return False
        try:
            # Run a simple command to verify it's a working Python 3 environment
            res = subprocess.run([path, "-c", "import sys; print(sys.version_info.major)"], 
                                 capture_output=True, text=True, timeout=2)
            if res.returncode == 0 and "3" in res.stdout:
                return True
        except Exception:
            pass
        return False

    if not getattr(sys, 'frozen', False):
        if is_valid_python(sys.executable):
            return sys.executable
        
    # If frozen, sys.executable is EchoSeek.exe. We need a real python.
    import shutil
    for cmd in ["python", "python3", "py"]:
        path = shutil.which(cmd)
        if path and "EchoSeek" not in path:
            if is_valid_python(path):
                return path
            
    # Check standard install paths
    fallbacks = [
        r"C:\Windows\py.exe",
        os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python310\python.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python311\python.exe"),
        os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Programs\Python\Python312\python.exe"),
        r"C:\Python310\python.exe",
        r"C:\Python311\python.exe",
        r"C:\Python312\python.exe",
    ]
    for f in fallbacks:
        if is_valid_python(f):
            return f
            
    return None

def setup_engine_env(progress_callback=None, status_callback=None, log_callback=None):
    """Creates a local venv for the AI engine and installs dependencies."""
    engine_env_dir = os.path.join(BASE_DIR, "engine_env")
    requirements_path = os.path.join(BASE_DIR, "engine", "requirements.txt")
    
    if os.path.exists(engine_env_dir):
        python_exe = os.path.join(engine_env_dir, "Scripts", "python.exe")
        if os.path.exists(python_exe):
            if log_callback: log_callback("AI Engine environment already exists.")
            return True
            
    if status_callback: status_callback("Initializing AI Engine Environment (engine_env)...")
    if log_callback: log_callback("Start initializing engine_env...")
    if progress_callback: progress_callback(0)
    
    base_python = find_base_python()
    if not base_python:
        msg = "Error: No Python interpreter found on this system. Please install Python (3.10+) to continue."
        if status_callback: status_callback(msg)
        if log_callback: log_callback(msg)
        return False

    if log_callback: log_callback(f"Found base python: {base_python}")

    try:
        # 1. Create venv
        if status_callback: status_callback("Creating Virtual Environment...")
        if log_callback: log_callback(f"Running: {base_python} -m venv engine_env")
        result = subprocess.run([base_python, "-m", "venv", engine_env_dir], 
                                capture_output=True, text=True, check=True)
        if log_callback and result.stdout: log_callback(result.stdout)
        if log_callback and result.stderr: log_callback(result.stderr)
        
        if progress_callback: progress_callback(20)
        
        # 2. Install requirements
        if status_callback: status_callback("Installing AI libraries (this will take several minutes)...")
        python_exe = os.path.join(engine_env_dir, "Scripts", "python.exe")
        
        if log_callback: log_callback("Upgrading pip...")
        res = subprocess.run([python_exe, "-m", "pip", "install", "--upgrade", "pip"], 
                             capture_output=True, text=True, check=True)
        if log_callback and res.stdout: log_callback(res.stdout)
        
        if progress_callback: progress_callback(30)
        
        if log_callback: log_callback(f"Installing dependencies from {requirements_path}...")
        process = subprocess.Popen(
            [python_exe, "-m", "pip", "install", "-r", requirements_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace'
        )
        
        count = 0
        while True:
            if not process.stdout: break
            line = process.stdout.readline()
            if not line and process.poll() is not None:
                break
                
            if line:
                if log_callback: log_callback(line.strip())
                count += 1
                if count % 10 == 0:
                    p = 30 + min(65, count // 10)
                    if progress_callback: progress_callback(p)
                    if status_callback:
                        clean_line = line.strip()[:50]
                        if clean_line:
                            status_callback(f"Installing: {clean_line}...")

        if process.returncode != 0:
            raise subprocess.CalledProcessError(process.returncode, "pip install")
            
        if progress_callback: progress_callback(100)
        if status_callback: status_callback("AI Engine Environment ready.")
        if log_callback: log_callback("Environment setup successful.")
        return True
        
    except Exception as e:
        err_msg = f"Error setting up environment: {str(e)}"
        if status_callback: status_callback(err_msg)
        if log_callback: log_callback(err_msg)
        return False
