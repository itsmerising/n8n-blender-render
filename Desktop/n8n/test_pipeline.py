#!/usr/bin/env python3
"""
Quick test script for YT Automation pipeline.
Run with: python test_pipeline.py
"""

import base64
import json
import requests
import os
from pathlib import Path

# Load .env if exists
env_file = Path(".env")
if env_file.exists():
    for line in env_file.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            key, _, value = line.partition("=")
            os.environ[key.strip()] = value.strip()

GITHUB_PAT = os.getenv("GITHUB_PAT")
GITHUB_OWNER = os.getenv("GITHUB_OWNER")
GITHUB_REPO = os.getenv("GITHUB_REPO")
GIST_USER = os.getenv("GIST_USER")

if not all([GITHUB_PAT, GITHUB_OWNER, GITHUB_REPO, GIST_USER]):
    print("❌ Missing required env vars. Copy .env.example to .env and fill in.")
    exit(1)

headers = {
    "Authorization": f"Bearer {GITHUB_PAT}",
    "Accept": "application/vnd.github+json"
}

# 1. Test: Create a simple Blender script
blender_script = '''
import bpy
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.render.resolution_x = 1920
scene.render.resolution_y = 1080
scene.render.fps = 30

# Simple animated cube
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
cube = bpy.context.active_object
cube.keyframe_insert(data_path="location", frame=1)
cube.location.x = 5
cube.keyframe_insert(data_path="location", frame=90)
cube.keyframe_insert(data_path="rotation_euler", frame=1)
cube.rotation_euler.z = 3.14159
cube.keyframe_insert(data_path="rotation_euler", frame=90)
'''

# 2. Test: Create a simple Manim overlay script
manim_script = '''
from manim import *

class MathOverlay(Scene):
    def construct(self):
        # Simple math formula overlay
        formula = MathTex(r"E = mc^2")
        formula.scale(2)
        formula.set_color(YELLOW)
        self.play(Write(formula))
        self.wait(1)
        self.play(FadeOut(formula))
'''

# 3. Create Gist with both files
print("📝 Creating Gist...")
gist_data = {
    "description": "YT Automation test assets",
    "public": False,
    "files": {
        "render.py": {"content": blender_script},
        "manim_overlay.py": {"content": manim_script}
    }
}

resp = requests.post("https://api.github.com/gists", headers=headers, json=gist_data)
if resp.status_code != 201:
    print(f"❌ Gist creation failed: {resp.status_code} - {resp.text}")
    exit(1)

gist = resp.json()
gist_id = gist["id"]
print(f"✅ Gist created: {gist_id}")
print(f"   URL: {gist['html_url']}")

# 4. Dispatch GitHub Actions workflow
print("\n🚀 Dispatching GitHub Actions workflow...")
job_id = f"yt-test-{int(__import__('time').time())}"
manim_b64 = base64.b64encode(manim_script.encode()).decode()

dispatch_data = {
    "ref": "main",
    "inputs": {
        "script_url": f"https://gist.githubusercontent.com/{GIST_USER}/{gist_id}/raw/render.py",
        "job_id": job_id,
        "blend_url": f"https://gist.githubusercontent.com/{GIST_USER}/{gist_id}/raw/scene.blend",  # Will 404 but that's ok for test
        "manim_script_b64": manim_b64,
        "overlay_position": "center",
        "overlay_scale": "0.3"
    }
}

resp = requests.post(
    f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/actions/workflows/blender-render.yml/dispatches",
    headers=headers,
    json=dispatch_data
)

if resp.status_code != 204:
    print(f"❌ Dispatch failed: {resp.status_code} - {resp.text}")
    exit(1)

print(f"✅ Workflow dispatched for job: {job_id}")
print(f"   Check: https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}/actions")

print("\n📋 Next steps:")
print("1. Wait for workflow to complete (check GitHub Actions)")
print("2. Download artifact from workflow run")
print("3. Verify MP4 plays correctly")
print("4. Test n8n webhook endpoints after importing workflows")