import PyInstaller.__main__
import os
import shutil

# This script builds a lightweight EchoSeek.exe that DOES NOT include the heavy AI models.
# The executable expects to be placed adjacent to an `engine_env` folder (which is just the python venv)
# so it can sub-process `engine/main.py` with full dependencies.

def main():
    print("Building EchoSeek GUI Executable...")
    
    # Clean previous builds
    for dir_name in ["build", "dist"]:
        if os.path.exists(dir_name):
            shutil.rmtree(dir_name)

    # We need to make sure the app can find the tools directory 
    # (ffmpeg/libmpv) if they exist, but the downloader handles that anyway.
    
    PyInstaller.__main__.run([
        'app_pyside.py',
        '--name=EchoSeek',
        '--windowed', # No console window
        '--onefile',   # Output as a single executable file!
        '--noconfirm',
        '--clean',
        
        # Exclude massive ML libraries from the GUI build
        '--exclude-module=torch',
        '--exclude-module=transformers',
        '--exclude-module=whisperx',
        '--exclude-module=faster_whisper',
        '--exclude-module=optimum',
        '--exclude-module=openvino',
        
        # Include our sub-modules explicitly just in case
        '--hidden-import=ui.control_panel',
        '--hidden-import=ui.video_player',
        '--hidden-import=ui.heatmap_timeline',
        '--hidden-import=utils.downloader',
        '--hidden-import=jaconv',
        '--hidden-import=qdarkstyle',
    ])

    print("\n--- GUI Build Complete ---")
    
    # 2. Package for release
    release_dir = os.path.join("dist", "EchoSeek_Release")
    if os.path.exists(release_dir):
        shutil.rmtree(release_dir)
    os.makedirs(release_dir)
    
    print(f"Packaging files into {release_dir}...")
    
    # Move EXE
    shutil.move(os.path.join("dist", "EchoSeek.exe"), os.path.join(release_dir, "EchoSeek.exe"))
    
    # Copy Engine Scripts
    shutil.copytree("engine", os.path.join(release_dir, "engine"))
    
    # Copy README
    if os.path.exists("README.md"):
        shutil.copy2("README.md", os.path.join(release_dir, "README.md"))
        
    # Copy Engine Requirements (Crucial for on-demand setup!)
    engine_reqs = os.path.join("engine", "requirements.txt")
    if os.path.exists(engine_reqs):
        shutil.copy2(engine_reqs, os.path.join(release_dir, "engine", "requirements.txt"))

    print("\n--- Final Release Package Created ---")
    print(f"Location: {os.path.abspath(release_dir)}")
    print("\nNote: This is a LIGHTWEIGHT build. The AI environment will be built on the first run.")
    print("To distribute, simply ZIP the 'EchoSeek_Release' folder.")

if __name__ == "__main__":
    main()
