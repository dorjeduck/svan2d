"""HTML that plays a scene's frames."""

from __future__ import annotations

import re
import uuid

from svan2d.vscene.base_vscene import BaseVScene
from svan2d.vscene.render_session import RenderSession


def playing_html(scene: BaseVScene, times: list[float], play_interval_ms: int) -> str:
    """The frames at the given times, playing in a loop, without controls."""
    preview_id = str(uuid.uuid4())[:8]
    num_frames = len(times)

    # Generate all SVG frames
    frames_html = []
    session = RenderSession()
    for i, t in enumerate(times):
        svg = scene.to_svg(frame_time=t, log=False, session=session)
        active = "active" if i == 0 else ""
        frames_html.append(
            f"""
            <div class="frame-{preview_id} {active}" id="frame-{preview_id}-{i}">
                {svg}
            </div>
        """
        )

    # Build complete HTML with minimal styling and auto-play
    return f"""
        <style>
            .animation-container-{preview_id} {{
                display: inline-block;
            }}
            .frame-{preview_id} {{
                display: none;
            }}
            .frame-{preview_id}.active {{
                display: block;
            }}
        </style>
        <div class="animation-container-{preview_id}">
            {''.join(frames_html)}
        </div>
        <script>
            (function() {{
                let currentFrame = 0;
                const totalFrames = {num_frames};
                const interval = {play_interval_ms};

                function showFrame(index) {{
                    const frames = document.querySelectorAll('.frame-{preview_id}');
                    frames.forEach(f => f.classList.remove('active'));
                    if (frames[index]) {{
                        frames[index].classList.add('active');
                    }}
                }}

                function nextFrame() {{
                    currentFrame = (currentFrame + 1) % totalFrames;
                    showFrame(currentFrame);
                }}

                // Auto-start animation
                setInterval(nextFrame, interval);
            }})();
        </script>
    """


def without_page(html: str) -> str:
    """The content of a page, without any html, head or body tags around it."""
    if not any(tag in html.lower() for tag in ("<!doctype", "<html", "<body", "<head")):
        return html
    html = re.sub(r"<!DOCTYPE[^>]*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"</?html[^>]*>", "", html, flags=re.IGNORECASE)
    html = re.sub(r"<head>.*?</head>", "", html, flags=re.IGNORECASE | re.DOTALL)
    html = re.sub(r"</?body[^>]*>", "", html, flags=re.IGNORECASE)
    return html.strip()


def html_page(content: str) -> str:
    """A complete page around the content."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Svan2D Animation</title>
    <style>
        body {{
            margin: 0;
            padding: 20px;
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
            background: #f5f5f5;
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
        }}
    </style>
</head>
<body>
    {content}
</body>
</html>
"""
