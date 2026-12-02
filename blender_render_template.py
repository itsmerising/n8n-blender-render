#!/usr/bin/env python3
"""
Blender render script with optional Manim overlay support.
Run via: blender -b scene.blend -P this_script.py -- --job_id "yt-123" [--manim_script "..."] [--overlay_position "tl|tr|bl|br|center"]
If scene.blend doesn't exist, creates a default animated cube scene.
"""

import bpy
import sys
import argparse
import os
import subprocess
import tempfile
import traceback

def main():
    # Parse args from Blender's argv
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]

    parser = argparse.ArgumentParser()
    parser.add_argument("--job_id", default="render")
    parser.add_argument("--manim_script", default="", help="Manim Python script as string (base64 encoded)")
    parser.add_argument("--overlay_position", default="center", choices=["tl", "tr", "bl", "br", "center"])
    parser.add_argument("--overlay_scale", type=float, default=0.3, help="Overlay scale relative to main video")
    parser.add_argument("--blend_path", default="scene.blend", help="Path to .blend file (optional)")
    args = parser.parse_args(argv)

    print(f"Starting render for job: {args.job_id}")
    print(f"Blend path: {args.blend_path}")
    print(f"Manim script provided: {bool(args.manim_script)}")

    try:
        # ============ RENDER SETTINGS (low RAM, CPU-friendly) ============
        scene = bpy.context.scene
        scene.render.engine = 'BLENDER_EEVEE_NEXT'
        scene.render.resolution_x = 1920
        scene.render.resolution_y = 1080
        scene.render.fps = 30
        scene.render.image_settings.file_format = 'PNG'
        scene.render.image_settings.color_mode = 'RGB'
        scene.render.threads_mode = 'FIXED'
        scene.render.threads = 2

        # Output directory for frames
        frame_dir = f"/tmp/{args.job_id}_frames"
        os.makedirs(frame_dir, exist_ok=True)
        scene.render.filepath = os.path.join(frame_dir, "frame_")

        # ============ EEVEE SETTINGS ============
        scene.eevee.taa_render_samples = 16
        scene.eevee.use_ssr = False
        scene.eevee.use_ssr_refraction = False
        scene.render.use_motion_blur = False

        # ============ LOAD OR CREATE SCENE ============
        blend_path = args.blend_path
        if os.path.exists(blend_path) and os.path.getsize(blend_path) > 1000:
            print(f"Loading scene from {blend_path}")
            bpy.ops.wm.open_mainfile(filepath=blend_path)
            scene = bpy.context.scene
        else:
            print("No valid .blend file found, creating default scene...")
            # Clear default scene
            bpy.ops.object.select_all(action='SELECT')
            bpy.ops.object.delete()
            
            # Create animated cube
            bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
            cube = bpy.context.active_object
            cube.keyframe_insert(data_path="location", frame=1)
            cube.location.x = 5
            cube.keyframe_insert(data_path="location", frame=90)
            cube.keyframe_insert(data_path="rotation_euler", frame=1)
            cube.rotation_euler.z = 3.14159
            cube.keyframe_insert(data_path="rotation_euler", frame=90)
            
            # Add camera and light
            bpy.ops.object.camera_add(location=(7, -7, 5))
            cam = bpy.context.active_object
            cam.rotation_euler = (0.8, 0, 0.8)
            scene.camera = cam
            
            bpy.ops.object.light_add(type='SUN', location=(5, 5, 10))
            light = bpy.context.active_object
            light.data.energy = 5

        # ============ RENDER FRAMES ============
        print(f"Rendering frames to {frame_dir}...")
        bpy.ops.render.render(animation=True, write_still=False)
        print("Frame render done.")

        # ============ COMBINE FRAMES TO MP4 WITH FFMPEG ============
        output_path = f"/tmp/{args.job_id}.mp4"
        print(f"Combining frames to {output_path}...")

        # Find rendered frames
        frame_files = sorted([f for f in os.listdir(frame_dir) if f.endswith('.png')])
        print(f"Found {len(frame_files)} frames")
        if not frame_files:
            print("ERROR: No frames rendered!")
            sys.exit(1)

        # Use FFmpeg to combine frames
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-framerate", "30",
            "-i", os.path.join(frame_dir, "frame_%04d.png"),
            "-c:v", "libx264",
            "-preset", "fast",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            output_path
        ]

        print(f"Running: {' '.join(ffmpeg_cmd)}")
        result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)

        if result.returncode != 0:
            print(f"FFmpeg failed: {result.stderr}")
            sys.exit(1)

        print(f"Main video created: {output_path}")

        # Cleanup frames
        import shutil
        shutil.rmtree(frame_dir, ignore_errors=True)

        # ============ MANIM OVERLAY (if provided) ============
        if args.manim_script:
            import base64
            manim_code = base64.b64decode(args.manim_script).decode('utf-8')
            
            # Write Manim script to temp file
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
                f.write(manim_code)
                manim_file = f.name
            
            # Output for Manim (transparent WebM)
            manim_output = f"/tmp/{args.job_id}_overlay.webm"
            
            # Run Manim with transparent background
            cmd = [
                "manim", "render", manim_file,
                "--format=webm",
                "--transparent",
                "-o", f"{args.job_id}_overlay",
                "--media-dir", "/tmp/manim_media"
            ]
            
            print(f"Running Manim: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True)
            
            if result.returncode != 0:
                print(f"Manim failed: {result.stderr}")
            else:
                # Find the generated WebM
                import glob
                webm_files = glob.glob(f"/tmp/manim_media/**/{args.job_id}_overlay.webm", recursive=True)
                if webm_files:
                    manim_output = webm_files[0]
                    print(f"Manim overlay generated: {manim_output}")
                    
                    # Composite with FFmpeg
                    final_output = f"/tmp/{args.job_id}_final.mp4"
                    
                    # Position mapping
                    pos_map = {
                        "tl": "10:10",
                        "tr": "W-w-10:10",
                        "bl": "10:H-h-10",
                        "br": "W-w-10:H-h-10",
                        "center": "(W-w)/2:(H-h)/2"
                    }
                    overlay_pos = pos_map[args.overlay_position]
                    scale = args.overlay_scale
                    
                    ffmpeg_cmd = [
                        "ffmpeg", "-y",
                        "-i", output_path,
                        "-i", manim_output,
                        "-filter_complex",
                        f"[1:v]scale=iw*{scale}:ih*{scale}[overlay];[0:v][overlay]overlay={overlay_pos}",
                        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                        "-c:a", "copy",
                        final_output
                    ]
                    
                    print(f"Compositing with FFmpeg...")
                    subprocess.run(ffmpeg_cmd, check=True)
                    
                    # Replace original with composited version
                    os.replace(final_output, output_path)
                    print(f"Final video with overlay: {output_path}")
                else:
                    print("No Manim output found")
            
            # Cleanup
            try:
                os.unlink(manim_file)
            except:
                pass

        print("Done.")
        
    except Exception as e:
        print(f"ERROR: {e}")
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()