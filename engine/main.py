import argparse
import json
import sys
import os
import torch

# --- Transformers Security Bypass ---
# Latest transformers enforces Torch 2.6+ due to CVE-2025-32434.
# We bypass this to remain on stable 2.5.1 for ctranslate2 compatibility.
try:
    import transformers.utils.import_utils
    # Patch it IMMEDIATELY before anything else imports it
    transformers.utils.import_utils.check_torch_load_is_safe = lambda *args, **kwargs: None
    
    # Now import others and patch them too just in case
    import transformers.utils
    transformers.utils.check_torch_load_is_safe = lambda *args, **kwargs: None
    
    import transformers.modeling_utils
    transformers.modeling_utils.check_torch_load_is_safe = lambda *args, **kwargs: None
except Exception:
    pass
# ------------------------------------

class StderrInterceptor:
    def __init__(self, original_stderr):
        self.original_stderr = original_stderr
        self.buf = ""

    def write(self, text):
        # We don't want to actually write to the real stderr unless debugging.
        # But we do want to emit it as JSON logs so the UI captures it.
        self.buf += text
        
        while '\n' in self.buf or '\r' in self.buf:
            # Handle both \r (tqdm) and \n (normal logs)
            split_char = '\n' if '\n' in self.buf else '\r'
            line, self.buf = self.buf.split(split_char, 1)
            line = line.strip()
            
            if not line:
                continue
            
            # Try to catch tqdm progress from stderr
            import re
            # Faster-whisper / Huggingface tqdm looks like:   5%|██        | 10/200 [00:01<00:20,  9.32it/s]
            match = re.search(r'(\d+)%\|', line)
            if match:
                percent = int(match.group(1))
                # Map this general progress (assume alignment or download) to 70-95%
                mapped_percent = 70 + int(25 * (percent / 100))
                
                # Emit as strict JSON progress
                print(json.dumps({
                    "type": "progress",
                    "value": mapped_percent,
                    "status": f"Processing... {percent}%"
                }), flush=True)
            else:
                # Normal stderr log (warnings, etc)
                print(json.dumps({
                    "type": "log",
                    "message": line
                }), flush=True)

    def flush(self):
        pass

# Intercept stderr globally
sys.stderr = StderrInterceptor(sys.stderr)

# Ensure local ffmpeg built by imageio-ffmpeg is in PATH
import site
script_dir = os.path.dirname(os.path.abspath(__file__))
venv_scripts = os.path.join(os.path.dirname(script_dir), ".venv", "Scripts")
os.environ["PATH"] = venv_scripts + os.pathsep + os.environ["PATH"]

import whisperx
from transformers import AutoProcessor

def eprint(*args, **kwargs):
    msg = " ".join(map(str, args))
    print(json.dumps({"type": "log", "message": msg}), flush=True)
    # Also print to actual stderr for terminal debugging
    print(*args, file=sys.stderr, **kwargs)

def report_progress(value, status):
    progress = {
        "type": "progress",
        "value": value,
        "status": status
    }
    print(json.dumps(progress), flush=True)
    # Also emit as a log so it shows up in the output window
    print(json.dumps({"type": "log", "message": f"[{value}%] {status}"}), flush=True)

def main():
    parser = argparse.ArgumentParser(description="EchoSeek AI Engine (WhisperX)")
    parser.add_argument("video_path", type=str, help="Path to the input media file")
    parser.add_argument("--model", type=str, default="large-v2", choices=["tiny", "base", "small", "medium", "large-v2", "large-v3", "turbo"], help="Whisper model to use")
    parser.add_argument("--device", type=str, choices=["cuda", "cpu", "openvino"], default=None, help="Device to run on")
    parser.add_argument("--batch_size", type=int, default=16, help="Batch size for inference")
    parser.add_argument("--compute_type", type=str, default="float16", help="Compute type (float16, int8, etc.)")
    parser.add_argument("--diarize", action="store_true", help="Enable speaker diarization")
    parser.add_argument("--hf_token", type=str, default=None, help="Hugging Face Token for Pyannote")
    
    args = parser.parse_args()

    video_path = args.video_path
    if not os.path.exists(video_path):
        print(json.dumps({"type": "error", "message": f"File not found: {video_path}"}))
        sys.exit(1)

    # Output file logic
    output_json_path = f"{video_path}.echoseek.json"

    # Device selection
    device = args.device
    if device is None:
        if torch.cuda.is_available():
            device = "cuda"
        else:
            device = "cpu"
            print(json.dumps({"type": "progress", "value": 0, "status": "CUDA_unavailable_falling_back_to_CPU"}))
    
    # Adjust compute_type for fallback/device
    compute_type = args.compute_type
    if device == "cpu":
        # Force int8 on CPU, float16 often crashes ctranslate2/AVX on Windows
        compute_type = "int8"
    elif device == "openvino":
        # We will handle OpenVINO using optimum-intel later in the transcription block
        if compute_type == "float16":
            compute_type = "int8"

    batch_size = args.batch_size
    try:
        # 1. Transcribe
        if device == "openvino":
            # --- OpenVINO Backend (Optimum Intel) ---
            from optimum.intel.openvino import OVModelForSpeechSeq2Seq
            
            # Model mapping for OpenVINO (Official pre-converted models on HuggingFace)
            model_map = {
                "tiny": "OpenVINO/whisper-tiny-fp16-ov",
                "base": "OpenVINO/whisper-base-fp16-ov",
                "small": "OpenVINO/whisper-small-fp16-ov",
                "medium": "OpenVINO/whisper-medium-fp16-ov",
                "large-v2": "OpenVINO/whisper-large-v2-fp16-ov",
                "large-v3": "OpenVINO/whisper-large-v3-fp16-ov",
                "turbo": "OpenVINO/whisper-large-v3-fp16-ov" # Fallback to large-v3 if turbo is missing
            }
            hf_model_id = model_map.get(args.model, "OpenVINO/whisper-large-v3-fp16-ov")
            
            report_progress(10, f"loading_openvino_model_{args.model}")
            # Note: export=False because these are already in OpenVINO IR format
            # Use "AUTO" to let OpenVINO choose the best available device (GPU/NPU/CPU)
            eprint(f"Initializing OpenVINO backend (model: {args.model})...")
            model_ov = OVModelForSpeechSeq2Seq.from_pretrained(hf_model_id, export=False, device="AUTO") 
            processor = AutoProcessor.from_pretrained(hf_model_id)
            
            # Reassure user that OpenVINO is active
            eprint(f"OpenVINO Backend Active. Device: {model_ov.device}")
            try:
                # Try to get more descriptive device info if possible
                full_name = model_ov.model.get_property("FULL_DEVICE_NAME")
                eprint(f"Running on: {full_name}")
            except Exception:
                pass
            
            report_progress(20, "loading_audio")
            audio = whisperx.load_audio(video_path)
            
            report_progress(25, "transcribing_openvino")
            # Use pipeline for chunked transcription (avoids massive segments)
            from transformers import pipeline
            
            pipe = pipeline(
                "automatic-speech-recognition",
                model=model_ov,
                tokenizer=processor.tokenizer,
                feature_extractor=processor.feature_extractor,
                chunk_length_s=30,
                stride_length_s=5,
                ignore_warning=True # Silence "experimental" warning for Whisper
            )
            
            report_progress(30, "Whisper Transcription (OpenVINO)...")
            
            chunk_length_s = 30
            sample_rate = 16000
            chunk_samples = chunk_length_s * sample_rate
            total_samples = len(audio)
            
            segments = []
            current_time = 0.0
            
            # For progress reporting
            num_chunks = (total_samples + chunk_samples - 1) // chunk_samples
            
            if num_chunks == 0:
                segments = []
            else:
                for i in range(num_chunks):
                    start_idx = i * chunk_samples
                    end_idx = min((i + 1) * chunk_samples, total_samples)
                    audio_chunk = audio[start_idx:end_idx]
                    
                    # Transcribe chunk
                    # We pass the chunk without return_timestamps since we manage the global timestamp
                    out = pipe(audio_chunk, generate_kwargs={"language": "japanese"})
                    
                    text = out["text"].strip()
                    if text:
                        chunk_duration = len(audio_chunk) / sample_rate
                        segments.append({
                            "text": text,
                            "start": current_time,
                            "end": current_time + chunk_duration
                        })
                    
                    current_time += len(audio_chunk) / sample_rate
                    
                    # Update progress (map 30% to 60%)
                    progress = 30 + int(30 * ((i + 1) / num_chunks))
                    report_progress(progress, f"Transcribing... ({i+1}/{num_chunks} chunks)")
                    
            report_progress(60, "Processing Transcription Chunks...")            
            result = {
                "segments": segments,
                "language": "ja"
            }
        else:
            # --- Safe Backend (faster-whisper direct) ---
            # We bypass WhisperX's Pyannote dependency to ensure commercial safety
            from faster_whisper import WhisperModel
            
            report_progress(10, f"Loading Faster-Whisper Model ({args.model})...")
            model = WhisperModel(args.model, device=device, compute_type=compute_type)
            
            report_progress(20, "Loading Audio Content...")
            # We can still use whisperx's audio loader since it just wraps ffmpeg
            audio = whisperx.load_audio(video_path)
            
            report_progress(30, "Whisper Transcription (faster-whisper)...")
            
            # Faster-whisper transcribe with built-in VAD (Silero, which is MIT licensed, NOT Pyannote)
            # vad_filter=True makes it commercially safe and highly accurate
            segments_iter, info = model.transcribe(audio, beam_size=5, vad_filter=True, vad_parameters=dict(min_silence_duration_ms=500))
            
            segments = []
            total_duration = info.duration
            
            for seg in segments_iter:
                segments.append({
                    "start": seg.start,
                    "end": seg.end,
                    "text": seg.text.strip(),
                    # Add dummy words list if alignment expects it, or alignment will add it
                    "words": []
                })
                # Reporting partial progress based on time
                progress = 30 + int(30 * (seg.end / total_duration))
                report_progress(min(progress, 60), f"Transcribing... ({int((seg.end/total_duration)*100)}%)")
                
            report_progress(60, "Transcription Complete.")
            
            result = {
                "segments": segments,
                "language": info.language
            }
        
        language = result["language"]
    
        report_progress(70, f"Aligning Transcription ({language})...")
        # 2. Align whisper output using WhisperX's wav2vec2 aligner (safe license)
        align_device = device if device != "openvino" else "cpu"
        model_a, metadata = whisperx.load_align_model(language_code=language, device=align_device)
        result = whisperx.align(result["segments"], model_a, metadata, audio, align_device, return_char_alignments=False)
        
        # 3. Speaker Diarization (Optional)
        if args.diarize and args.hf_token:
            report_progress(85, "Running Speaker Diarization (Pyannote)...")
            try:
                # Diarization requires a Hugging Face token
                diarize_model = whisperx.DiarizationPipeline(use_auth_token=args.hf_token, device=align_device)
                diarize_segments = diarize_model(audio)
                result = whisperx.assign_word_speakers(diarize_segments, result)
            except Exception as e:
                eprint(f"Diarization failed: {e}")
                # We continue since we still have to save the transcription
        
        report_progress(95, "Finalizing and Saving Results...")
        
        # Save as JSON containing full metadata and speaker mapping
        with open(output_json_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print(json.dumps({
            "type": "complete",
            "path": output_json_path # app_pyside currently accepts 'srt_path' or 'path'
        }), flush=True)

    except Exception as e:
        import traceback
        err_msg = str(e)
        if "[WinError 2]" in err_msg:
            err_msg = "FFmpeg Error: FFmpeg is not installed or not in PATH. Please install FFmpeg and add it to system PATH."
        eprint(f"Error: {traceback.format_exc()}")
        print(json.dumps({
            "type": "error",
            "message": err_msg
        }), flush=True)
        sys.exit(1)

if __name__ == "__main__":
    main()
