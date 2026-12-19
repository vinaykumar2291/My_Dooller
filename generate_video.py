#!/usr/bin/env python3
"""
Abhimanyu Chakravyuha — Automated Video Generation Pipeline
Generates 5 shots from storyboard prompts and stitches into final MP4.

Supports: Hugging Face Inference API (default/free), Fal.ai, Replicate, Runway/Kling
"""

import os
import sys
import time
import json
import re
import subprocess
import shutil
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from dotenv import load_dotenv
import requests
from moviepy import VideoFileClip, concatenate_videoclips

# ─── Load Environment ───
load_dotenv()
HF_TOKEN = os.getenv("HF_TOKEN")
FAL_KEY = os.getenv("FAL_KEY")
REPLICATE_API_TOKEN = os.getenv("REPLICATE_API_TOKEN")
RUNWAY_API_KEY = os.getenv("RUNWAY_API_KEY")

# ─── Configuration ───
@dataclass
class ShotConfig:
    name: str
    prompt: str
    negative_prompt: str
    duration: float  # seconds
    width: int = 576
    height: int = 1024  # 9:16 vertical
    fps: int = 24
    model_params: Dict = None

@dataclass
class ProviderConfig:
    name: str
    api_url: str
    headers: Dict
    payload_builder: callable
    response_parser: callable
    status_checker: callable
    poll_interval: float = 5.0
    timeout: float = 300.0

# ─── Default Shot Configurations (from storyboard) ───
SHOTS = [
    ShotConfig(
        name="shot_1_breach",
        prompt=(
            "2D dark-fantasy anime, 9:16 vertical, wide dramatic low-angle shot. "
            "Stormy night battlefield under brooding midnight-blue clouds lit by golden lightning. "
            "Young Indian warrior, messy shoulder-length dark hair, red headband, billowing red scarf, "
            "gold-trimmed navy-blue lamellar armor, stands tall in a chariot pulled by two galloping white horses. "
            "He draws a luminous golden-energy bow, arrow nocked and glowing intensely. "
            "Ahead: massive curved wall of overlapping bronze shields held by faceless armored soldiers, "
            "shields etched with ancient Sanskrit-like glyphs. "
            "The golden arrow releases — impact creates a fiery circular blast radius, shattering shields outward "
            "in a perfect gap, golden sparks and debris flying. "
            "Dramatic volumetric backlighting from explosion illuminates warrior's face and red scarf. "
            "Cinematic composition, rule of thirds, high contrast, masterpiece quality."
        ),
        negative_prompt=(
            "deformed, distorted, disfigured, bad anatomy, extra limbs, extra arms, extra legs, "
            "missing limbs, fused fingers, too many fingers, mutated hands, poorly drawn hands, "
            "poorly drawn feet, malformed face, asymmetrical eyes, cross-eyed, blurry, out of focus, "
            "low quality, worst quality, jpeg artifacts, watermark, signature, text, logo, username, "
            "3d render, cgi, 3d model, octane render, unreal engine, photorealistic, photograph, "
            "live action, realistic, depth of field, bokeh, grain, noise, overexposed, underexposed, "
            "bad composition, cropped, out of frame, duplicate, multiple views, reference sheet, "
            "character sheet, turnaround, sketch, lineart only, flat color, monochrome, grayscale, "
            "stationary chariot, static pose, no arrow, intact shield wall, daytime, bright lighting"
        ),
        duration=4.0,
        model_params={"motion_bucket_id": 127, "camera_control": "tracking_left_right"}
    ),
    ShotConfig(
        name="shot_2_reveal",
        prompt=(
            "2D dark-fantasy anime, 9:16 vertical, smooth camera pull-up and pull-back. "
            "Warrior's chariot at dead center of a colossal circular military formation (Chakravyuha) — "
            "thousands of soldiers in concentric rings, bronze armor and shields glinting in storm-light, "
            "stretching to horizon. Seven distinct gaps in outer rings. "
            "Above: dense volley of thousands of arrows descending like black rain, motion-blurred streaks. "
            "Arrows impact chariot — wood splinters, wheels shatter, horses rear in terror. "
            "Warrior thrown forward from chariot into thick mud, dynamic pose mid-air, red scarf whipping violently. "
            "Camera continues rising to show full spiral scale. Overwhelming scale, tiny protagonist vs. infinite army. "
            "Midnight atmosphere, golden arrow trails fading."
        ),
        negative_prompt=(
            "deformed, distorted, disfigured, bad anatomy, extra limbs, extra arms, extra legs, "
            "missing limbs, fused fingers, too many fingers, mutated hands, poorly drawn hands, "
            "poorly drawn feet, malformed face, asymmetrical eyes, cross-eyed, blurry, out of focus, "
            "low quality, worst quality, jpeg artifacts, watermark, signature, text, logo, username, "
            "3d render, cgi, 3d model, octane render, unreal engine, photorealistic, photograph, "
            "live action, realistic, depth of field, bokeh, grain, noise, overexposed, underexposed, "
            "bad composition, cropped, out of frame, duplicate, multiple views, reference sheet, "
            "character sheet, turnaround, sketch, lineart only, flat color, monochrome, grayscale, "
            "close-up only, no army visible, few soldiers, flat composition, chariot intact"
        ),
        duration=5.0,
        model_params={"motion_bucket_id": 180, "camera_control": "crane_up_pull_back"}
    ),
    ShotConfig(
        name="shot_3_ambush",
        prompt=(
            "2D dark-fantasy anime, 9:16 vertical, medium-low angle close-up. "
            "Warrior on one knee in thick mud, rain hammering down, chest heaving. "
            "Left hand braced on ground, right hand reaching toward broken chariot wheel half-buried beside him. "
            "His eyes suddenly ignite — intense glowing golden pupils, no irises visible, supernatural radiance. "
            "Floating embers and golden motes drift around him like fireflies, caught in slow-motion updraft. "
            "Behind him, emerging from swirling mist: seven towering shadowy silhouettes of enemy commanders, "
            "each 3x his height, crowned helms distinct (crescent, trident, serpent, lotus, skull, sun, moon), "
            "cloaks billowing, massive bows slung. Commanders backlit by storm lightning, faces obscured in shadow. "
            "Warrior's red headband torn at one end, hair plastered to face, gold armor dented. "
            "Tense stillness before violence. High contrast rim lighting on warrior from golden eyes."
        ),
        negative_prompt=(
            "deformed, distorted, disfigured, bad anatomy, extra limbs, extra arms, extra legs, "
            "missing limbs, fused fingers, too many fingers, mutated hands, poorly drawn hands, "
            "poorly drawn feet, malformed face, asymmetrical eyes, cross-eyed, blurry, out of focus, "
            "low quality, worst quality, jpeg artifacts, watermark, signature, text, logo, username, "
            "3d render, cgi, 3d model, octane render, unreal engine, photorealistic, photograph, "
            "live action, realistic, depth of field, bokeh, grain, noise, overexposed, underexposed, "
            "bad composition, cropped, out of frame, duplicate, multiple views, reference sheet, "
            "character sheet, turnaround, sketch, lineart only, flat color, monochrome, grayscale, "
            "standing, clean armor, no embers, commanders in front, bright faces on commanders, calm expression"
        ),
        duration=3.5,
        model_params={"motion_bucket_id": 40, "camera_control": "slow_push_in"}
    ),
    ShotConfig(
        name="shot_4_spin",
        prompt=(
            "2D dark-fantasy anime, 9:16 vertical, dynamic Dutch angle mid-action. "
            "Warrior has seized massive wooden-and-iron chariot wheel (diameter ~2m, heavy spoked rim with iron band). "
            "He spins it horizontally around his body like a chakram/shield — centrifugal force creates "
            "a perfect circular blur of wood and metal. Spinning wheel intercepts charging soldiers: "
            "impact bursts of golden sparks, metal shards, mud flying in radial patterns. "
            "Soldiers' shields dented, bodies thrown backward in exaggerated anime impact frames. "
            "Warrior centered in vortex, red scarf and headband ends streaming radially outward, "
            "golden eyes trailing light streaks. Seven commanders still stationary in background, "
            "observing, bows now drawn halfway. Motion lines, speed lines, impact frames, debris frozen in time. "
            "Fiery orange-gold sparks dominate palette against midnight blue."
        ),
        negative_prompt=(
            "deformed, distorted, disfigured, bad anatomy, extra limbs, extra arms, extra legs, "
            "missing limbs, fused fingers, too many fingers, mutated hands, poorly drawn hands, "
            "poorly drawn feet, malformed face, asymmetrical eyes, cross-eyed, blurry, out of focus, "
            "low quality, worst quality, jpeg artifacts, watermark, signature, text, logo, username, "
            "3d render, cgi, 3d model, octane render, unreal engine, photorealistic, photograph, "
            "live action, realistic, depth of field, bokeh, grain, noise, overexposed, underexposed, "
            "bad composition, cropped, out of frame, duplicate, multiple views, reference sheet, "
            "character sheet, turnaround, sketch, lineart only, flat color, monochrome, grayscale, "
            "slow motion, wheel not spinning, no impact effects, clean background, commanders attacking"
        ),
        duration=2.5,
        model_params={"motion_bucket_id": 255, "camera_control": "rotate_cw"}
    ),
    ShotConfig(
        name="shot_5_defiance",
        prompt=(
            "2D dark-fantasy anime, 9:16 vertical, epic symmetrical low-angle wide shot. "
            "Warrior stands fully upright at exact center, massive chariot wheel hoisted high overhead "
            "with both hands, arms extended, wheel vertical like a halo/shield. "
            "Seven giant shadow commanders form a perfect semi-circle behind him at varying distances, "
            "each drawing massive longbows to full draw, arrows nocked and glowing with dark energy. "
            "Thousands of soldiers in concentric rings beyond, arms raised cheering or watching in silent awe. "
            "Storm clouds swirl in vortex above, centered on warrior. "
            "Golden glow from warrior's eyes and wheel rim illuminates his face — calm, defiant, unbroken. "
            "Red scarf and headband flow upward as if caught in divine wind. "
            "Composition: warrior at golden ratio center, commanders as dark pillars framing, "
            "spiral army leading eye inward. Masterpiece, iconic key visual, high dynamic range."
        ),
        negative_prompt=(
            "deformed, distorted, disfigured, bad anatomy, extra limbs, extra arms, extra legs, "
            "missing limbs, fused fingers, too many fingers, mutated hands, poorly drawn hands, "
            "poorly drawn feet, malformed face, asymmetrical eyes, cross-eyed, blurry, out of focus, "
            "low quality, worst quality, jpeg artifacts, watermark, signature, text, logo, username, "
            "3d render, cgi, 3d model, octane render, unreal engine, photorealistic, photograph, "
            "live action, realistic, depth of field, bokeh, grain, noise, overexposed, underexposed, "
            "bad composition, cropped, out of frame, duplicate, multiple views, reference sheet, "
            "character sheet, turnaround, sketch, lineart only, flat color, monochrome, grayscale, "
            "high angle, looking down on warrior, wheel on ground, commanders not drawing bows, "
            "empty battlefield, peaceful"
        ),
        duration=4.0,
        model_params={"motion_bucket_id": 20, "camera_control": "static"}
    ),
]

# ─── Provider Implementations ───

def build_hf_payload(shot: ShotConfig) -> Dict:
    """Build payload for Hugging Face Inference API (Wan2.1 / LTX-Video)."""
    return {
        "inputs": shot.prompt,
        "parameters": {
            "negative_prompt": shot.negative_prompt,
            "num_inference_steps": 30,
            "guidance_scale": 7.5,
            "width": shot.width,
            "height": shot.height,
            "num_frames": int(shot.duration * shot.fps),
            "fps": shot.fps,
            **shot.model_params
        }
    }

def parse_hf_response(response: requests.Response) -> Tuple[str, Optional[str]]:
    """Parse HF response - returns (status, video_url_or_path)."""
    if response.status_code == 200:
        # HF inference API returns video directly as binary
        return "completed", response.content
    elif response.status_code == 202:
        # Queued - need to poll
        return "queued", None
    elif response.status_code == 503:
        # Model loading
        return "loading", None
    else:
        raise Exception(f"HF API error {response.status_code}: {response.text}")

def check_hf_status(task_url: str, headers: Dict) -> Tuple[str, Optional[bytes]]:
    """Poll HF for completion."""
    resp = requests.get(task_url, headers=headers)
    return parse_hf_response(resp)

# Hugging Face provider config
HF_PROVIDER = ProviderConfig(
    name="huggingface",
    api_url="https://api-inference.huggingface.co/models/Wan-AI/Wan2.1-T2V-1.3B",
    headers={"Authorization": f"Bearer {HF_TOKEN}"} if HF_TOKEN else {},
    payload_builder=build_hf_payload,
    response_parser=parse_hf_response,
    status_checker=check_hf_status,
    poll_interval=10.0,
    timeout=600.0
)

# Fal.ai provider (Wan2.1 / LTX-Video / CogVideoX)
def build_fal_payload(shot: ShotConfig) -> Dict:
    return {
        "prompt": shot.prompt,
        "negative_prompt": shot.negative_prompt,
        "duration": shot.duration,
        "aspect_ratio": "9:16",
        "resolution": "576x1024",
        **shot.model_params
    }

def parse_fal_response(response: requests.Response) -> Tuple[str, Optional[str]]:
    data = response.json()
    if "video" in data and "url" in data["video"]:
        return "completed", data["video"]["url"]
    elif data.get("status") in ["IN_PROGRESS", "IN_QUEUE"]:
        return "queued", data.get("request_id")
    return "failed", None

def check_fal_status(request_id: str, headers: Dict) -> Tuple[str, Optional[str]]:
    resp = requests.get(f"https://queue.fal.ai/v1/requests/{request_id}/status", headers=headers)
    data = resp.json()
    if data.get("status") == "COMPLETED":
        # Fetch result
        result_resp = requests.get(f"https://queue.fal.ai/v1/requests/{request_id}/result", headers=headers)
        result = result_resp.json()
        return "completed", result.get("video", {}).get("url")
    elif data.get("status") in ["IN_PROGRESS", "IN_QUEUE"]:
        return "queued", None
    return "failed", None

FAL_PROVIDER = ProviderConfig(
    name="fal",
    api_url="https://queue.fal.ai/v1/fal-ai/wan-video",
    headers={"Authorization": f"Key {FAL_KEY}", "Content-Type": "application/json"} if FAL_KEY else {},
    payload_builder=build_fal_payload,
    response_parser=parse_fal_response,
    status_checker=check_fal_status,
    poll_interval=5.0,
    timeout=300.0
)

# Replicate provider
def build_replicate_payload(shot: ShotConfig) -> Dict:
    return {
        "input": {
            "prompt": shot.prompt,
            "negative_prompt": shot.negative_prompt,
            "duration": shot.duration,
            "aspect_ratio": "9:16",
            "width": shot.width,
            "height": shot.height,
            **shot.model_params
        }
    }

def parse_replicate_response(response: requests.Response) -> Tuple[str, Optional[str]]:
    data = response.json()
    if data.get("status") == "succeeded":
        return "completed", data.get("output", [None])[0]
    elif data.get("status") in ["starting", "processing"]:
        return "queued", data.get("id")
    return "failed", None

def check_replicate_status(prediction_id: str, headers: Dict) -> Tuple[str, Optional[str]]:
    resp = requests.get(f"https://api.replicate.com/v1/predictions/{prediction_id}", headers=headers)
    data = resp.json()
    if data.get("status") == "succeeded":
        return "completed", data.get("output", [None])[0]
    elif data.get("status") in ["starting", "processing"]:
        return "queued", None
    return "failed", None

REPLICATE_PROVIDER = ProviderConfig(
    name="replicate",
    api_url="https://api.replicate.com/v1/predictions",
    headers={"Authorization": f"Token {REPLICATE_API_TOKEN}", "Content-Type": "application/json"} if REPLICATE_API_TOKEN else {},
    payload_builder=build_replicate_payload,
    response_parser=parse_replicate_response,
    status_checker=check_replicate_status,
    poll_interval=5.0,
    timeout=300.0
)

# Runway provider (Gen-3 Alpha)
def build_runway_payload(shot: ShotConfig) -> Dict:
    return {
        "model": "gen3a_turbo",
        "promptText": shot.prompt,
        "ratio": "9:16",
        "duration": min(int(shot.duration), 10),  # Runway max 10s
        "negativePrompt": shot.negative_prompt
    }

def parse_runway_response(response: requests.Response) -> Tuple[str, Optional[str]]:
    data = response.json()
    if data.get("status") == "SUCCEEDED":
        return "completed", data.get("output", [None])[0]
    elif data.get("status") in ["PENDING", "RUNNING"]:
        return "queued", data.get("id")
    return "failed", None

def check_runway_status(task_id: str, headers: Dict) -> Tuple[str, Optional[str]]:
    resp = requests.get(f"https://api.runwayml.com/v1/tasks/{task_id}", headers=headers)
    data = resp.json()
    if data.get("status") == "SUCCEEDED":
        return "completed", data.get("output", [None])[0]
    elif data.get("status") in ["PENDING", "RUNNING"]:
        return "queued", None
    return "failed", None

RUNWAY_PROVIDER = ProviderConfig(
    name="runway",
    api_url="https://api.runwayml.com/v1/tasks",
    headers={"Authorization": f"Bearer {RUNWAY_API_KEY}", "Content-Type": "application/json"} if RUNWAY_API_KEY else {},
    payload_builder=build_runway_payload,
    response_parser=parse_runway_response,
    status_checker=check_runway_status,
    poll_interval=5.0,
    timeout=300.0
)

# ─── Provider Selection ───
def get_available_providers() -> List[ProviderConfig]:
    providers = []
    if HF_TOKEN:
        providers.append(HF_PROVIDER)
    if FAL_KEY:
        providers.append(FAL_PROVIDER)
    if REPLICATE_API_TOKEN:
        providers.append(REPLICATE_PROVIDER)
    if RUNWAY_API_KEY:
        providers.append(RUNWAY_PROVIDER)
    return providers

def select_provider() -> ProviderConfig:
    providers = get_available_providers()
    
    # Prefer Fal.ai if available (more reliable for video)
    if FAL_KEY:
        print("✅ Using provider: fal (recommended for video generation)")
        return FAL_PROVIDER
    
    if not providers:
        print("\n❌ No API keys configured!")
        print("Please set at least one of these in your .env file:")
        print("  FAL_KEY           - Fal.ai (FREE tier, Wan2.1, LTX-Video, CogVideoX) ← RECOMMENDED")
        print("  HF_TOKEN          - Hugging Face (free, but video models limited)")
        print("  REPLICATE_API_TOKEN - Replicate (pay-per-use, many models)")
        print("  RUNWAY_API_KEY    - Runway Gen-3 Alpha (paid)")
        
        # Prompt for Fal key interactively (best free option)
        print("\n🔑 Enter your Fal.ai key (get free at fal.ai/dashboard):")
        token = input("FAL_KEY: ").strip()
        if token:
            os.environ["FAL_KEY"] = token
            return FAL_PROVIDER
        
        print("\n🔑 Or enter your Hugging Face token (get free at huggingface.co/settings/tokens):")
        token = input("HF_TOKEN: ").strip()
        if token:
            os.environ["HF_TOKEN"] = token
            return HF_PROVIDER
        else:
            sys.exit(1)
    
    if len(providers) == 1:
        print(f"✅ Using provider: {providers[0].name}")
        return providers[0]
    
    print("\n📦 Multiple providers available:")
    for i, p in enumerate(providers):
        print(f"  {i+1}. {p.name}")
    choice = input("Select provider (1-{}): ".format(len(providers))).strip()
    try:
        idx = int(choice) - 1
        return providers[idx]
    except:
        print("Invalid choice, using first available.")
        return providers[0]

# ─── Video Generation ───
def generate_video(shot: ShotConfig, provider: ProviderConfig, output_dir: Path) -> Path:
    """Generate a single video clip using the selected provider."""
    output_path = output_dir / f"{shot.name}.mp4"
    
    print(f"\n🎬 Generating {shot.name} ({provider.name})...")
    print(f"   Duration: {shot.duration}s | Resolution: {shot.width}x{shot.height}")
    
    # Build and send request
    payload = provider.payload_builder(shot)
    headers = provider.headers
    
    try:
        if provider.name == "huggingface":
            # HF Inference API - direct POST returns video or 202
            response = requests.post(provider.api_url, headers=headers, json=payload, timeout=60)
            status, result = provider.response_parser(response)
            
            if status == "completed" and isinstance(result, bytes):
                # Direct video binary
                output_path.write_bytes(result)
                print(f"   ✅ Completed directly")
                return output_path
            elif status in ["queued", "loading"]:
                # Poll for completion - HF doesn't give task URL easily for inference API
                # For HF inference API, we just wait and retry
                print(f"   ⏳ Model loading/queued, polling...")
                start_time = time.time()
                while time.time() - start_time < provider.timeout:
                    time.sleep(provider.poll_interval)
                    response = requests.post(provider.api_url, headers=headers, json=payload, timeout=60)
                    status, result = provider.response_parser(response)
                    if status == "completed" and isinstance(result, bytes):
                        output_path.write_bytes(result)
                        print(f"   ✅ Completed after polling")
                        return output_path
                    elif status == "failed":
                        raise Exception("Generation failed")
                raise Exception("Timeout waiting for generation")
            else:
                raise Exception(f"Unexpected status: {status}")
                
        else:
            # Async providers (Fal, Replicate, Runway) - submit then poll
            response = requests.post(provider.api_url, headers=headers, json=payload, timeout=30)
            status, task_id = provider.response_parser(response)
            
            if status == "completed" and task_id:
                video_url = task_id
            elif status == "queued" and task_id:
                print(f"   ⏳ Queued (task: {task_id}), polling...")
                start_time = time.time()
                while time.time() - start_time < provider.timeout:
                    time.sleep(provider.poll_interval)
                    status, video_url = provider.status_checker(task_id, headers)
                    if status == "completed" and video_url:
                        break
                    elif status == "failed":
                        raise Exception("Generation failed")
                else:
                    raise Exception("Timeout waiting for generation")
            else:
                raise Exception(f"Failed to queue: {status}")
            
            # Download video
            print(f"   📥 Downloading from {video_url}...")
            video_resp = requests.get(video_url, timeout=120)
            video_resp.raise_for_status()
            output_path.write_bytes(video_resp.content)
            print(f"   ✅ Completed")
            return output_path
            
    except Exception as e:
        print(f"   ❌ Error: {e}")
        # Create a placeholder error video so pipeline doesn't break
        create_placeholder_video(output_path, shot, str(e))
        return output_path

def create_placeholder_video(path: Path, shot: ShotConfig, error_msg: str):
    """Create a simple placeholder video with error text using ffmpeg."""
    try:
        # Use ffmpeg to create a colored video with text
        cmd = [
            "ffmpeg", "-y", "-f", "lavfi", "-i",
            f"color=c=#0A0E1A:size={shot.width}x{shot.height}:duration={shot.duration}:rate={shot.fps}",
            "-vf", f"drawtext=text='{shot.name}\\nERROR: {error_msg[:50]}':fontcolor=white:fontsize=24:x=(w-text_w)/2:y=(h-text_h)/2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)
        ]
        subprocess.run(cmd, capture_output=True, check=False)
    except:
        # Last resort: write empty file
        path.write_bytes(b"")

# ─── Video Stitching ───
def stitch_videos(shot_paths: List[Path], output_path: Path) -> bool:
    """Concatenate videos using moviepy (fallback to ffmpeg)."""
    print(f"\n🔗 Stitching {len(shot_paths)} clips into {output_path.name}...")
    
    # Filter existing files
    valid_paths = [p for p in shot_paths if p.exists() and p.stat().st_size > 1000]
    if not valid_paths:
        print("❌ No valid video clips to stitch")
        return False
    
    try:
        # Try moviepy first
        clips = []
        for p in valid_paths:
            try:
                clip = VideoFileClip(str(p))
                clips.append(clip)
            except Exception as e:
                print(f"   ⚠️  Could not load {p.name}: {e}")
        
        if not clips:
            raise Exception("No clips loaded")
        
        final = concatenate_videoclips(clips, method="compose")
        final.write_videofile(
            str(output_path),
            codec="libx264",
            audio_codec="aac",
            fps=24,
            preset="medium",
            threads=4
        )
        
        # Cleanup
        for clip in clips:
            clip.close()
        final.close()
        
        print(f"✅ Final video saved: {output_path} ({output_path.stat().st_size / 1e6:.1f} MB)")
        return True
        
    except Exception as e:
        print(f"   ⚠️  MoviePy failed: {e}, trying ffmpeg...")
        return stitch_videos_ffmpeg(valid_paths, output_path)

def stitch_videos_ffmpeg(shot_paths: List[Path], output_path: Path) -> bool:
    """Fallback: concatenate using ffmpeg concat demuxer."""
    try:
        # Create concat file list
        list_file = output_path.parent / "concat_list.txt"
        with open(list_file, "w") as f:
            for p in shot_paths:
                f.write(f"file '{p.absolute()}'\n")
        
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", str(list_file),
            "-c", "copy", str(output_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        
        if result.returncode != 0:
            # Try re-encoding if copy fails
            print("   🔄 Re-encoding during concat...")
            cmd = [
                "ffmpeg", "-y", "-f", "concat", "-safe", "0",
                "-i", str(list_file),
                "-c:v", "libx264", "-preset", "medium", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k", str(output_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
        
        list_file.unlink(missing_ok=True)
        
        if result.returncode == 0 and output_path.exists():
            print(f"✅ Final video saved: {output_path} ({output_path.stat().st_size / 1e6:.1f} MB)")
            return True
        else:
            print(f"❌ FFmpeg failed: {result.stderr}")
            return False
            
    except Exception as e:
        print(f"❌ FFmpeg concat failed: {e}")
        return False

# ─── Main Pipeline ───
def main():
    print("=" * 60)
    print("🎬 Abhimanyu Chakravyuha — Video Generation Pipeline")
    print("=" * 60)
    
    # Setup paths
    workspace = Path.cwd()
    output_dir = workspace / "output"
    output_dir.mkdir(exist_ok=True)
    
    final_output = output_dir / "final_abhimanyu_video.mp4"
    
    # Select provider
    provider = select_provider()
    
    # Generate all shots
    shot_paths = []
    for shot in SHOTS:
        path = generate_video(shot, provider, output_dir)
        shot_paths.append(path)
        time.sleep(1)  # Small delay between requests
    
    # Stitch
    success = stitch_videos(shot_paths, final_output)
    
    if success:
        print("\n" + "=" * 60)
        print("🎉 PIPELINE COMPLETE!")
        print(f"📁 Output: {final_output}")
        print("=" * 60)
    else:
        print("\n❌ Pipeline completed with errors")
        sys.exit(1)

if __name__ == "__main__":
    main()