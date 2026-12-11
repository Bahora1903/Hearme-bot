"""Async FFmpeg/FFprobe wrapper for video notes (/round) and audio extraction."""

from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path

from bot.services.base import FFmpegMissingError, FFmpegProcessError

logger = logging.getLogger(__name__)


class FFmpegTools:
    """Bounded async wrapper around ffmpeg and ffprobe subprocesses."""

    def __init__(
        self,
        ffmpeg_path: str = "ffmpeg",
        ffprobe_path: str = "ffprobe",
        max_concurrent: int = 3,
        timeout_sec: int = 90,
    ) -> None:
        self._ffmpeg_path = ffmpeg_path
        self._ffprobe_path = ffprobe_path
        self._semaphore = asyncio.Semaphore(max(1, max_concurrent))
        self._timeout_sec = timeout_sec

    @staticmethod
    def _resolve_binary(configured: str, binary_name: str) -> str | None:
        if Path(configured).is_file():
            return str(Path(configured).resolve())
        found = shutil.which(configured)
        if found:
            return found
        for suffix in (".exe", ""):
            local_candidate = Path("tools") / "ffmpeg" / "bin" / f"{binary_name}{suffix}"
            if local_candidate.is_file():
                return str(local_candidate.resolve())
        return None

    def resolve_ffmpeg(self) -> str | None:
        """Return resolved ffmpeg executable path or None if missing."""
        return self._resolve_binary(self._ffmpeg_path, "ffmpeg")

    def resolve_ffprobe(self) -> str | None:
        return self._resolve_binary(self._ffprobe_path, "ffprobe")

    def is_available(self) -> bool:
        return self.resolve_ffmpeg() is not None

    async def _run_process(self, cmd: list[str]) -> tuple[bytes, bytes]:
        async with self._semaphore:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(), timeout=self._timeout_sec
                )
            except asyncio.TimeoutError as exc:
                proc.kill()
                await proc.wait()
                raise FFmpegProcessError("FFmpeg timed out") from exc

            if proc.returncode != 0:
                err_text = stderr.decode("utf-8", errors="ignore")[-500:]
                raise FFmpegProcessError(
                    f"FFmpeg exited with code {proc.returncode}: {err_text}"
                )
            return stdout, stderr

    async def has_audio_stream(self, input_path: Path) -> bool:
        """Check whether input media contains an audio stream."""
        ffprobe = self.resolve_ffprobe()
        if not ffprobe:
            return True
        proc = await asyncio.create_subprocess_exec(
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=index",
            "-of",
            "csv=p=0",
            str(input_path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        return bool(stdout.decode("utf-8", errors="ignore").strip())

    async def probe_video_metadata(
        self, input_path: Path
    ) -> tuple[int | None, int | None, int | None]:
        """Return (width, height, duration_sec) via ffprobe, or Nones on failure."""
        ffprobe = self.resolve_ffprobe()
        if not ffprobe:
            return None, None, None
        try:
            proc = await asyncio.create_subprocess_exec(
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height:format=duration",
                "-of",
                "default=noprint_wrappers=1",
                str(input_path),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15)
        except Exception:
            return None, None, None

        width: int | None = None
        height: int | None = None
        duration: int | None = None
        for line in stdout.decode("utf-8", errors="ignore").splitlines():
            if "=" not in line:
                continue
            key, _, raw_val = line.partition("=")
            key = key.strip()
            raw_val = raw_val.strip()
            if not raw_val or raw_val == "N/A":
                continue
            try:
                if key == "width":
                    width = int(float(raw_val))
                elif key == "height":
                    height = int(float(raw_val))
                elif key == "duration":
                    duration = max(1, int(round(float(raw_val))))
            except ValueError:
                continue
        return width, height, duration

    async def convert_to_video_note(self, input_path: Path, output_path: Path) -> Path:
        """Convert arbitrary video into a 480x480 1:1 <=60s H.264/AAC MP4 for Telegram video_note."""
        ffmpeg = self.resolve_ffmpeg()
        if not ffmpeg:
            raise FFmpegMissingError("ffmpeg executable not found")

        has_audio = await self.has_audio_stream(input_path)
        vf = "crop='min(iw,ih)':'min(iw,ih)',scale=480:480,setsar=1"

        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-t",
            "60",
            "-vf",
            vf,
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "24",
            "-pix_fmt",
            "yuv420p",
            "-profile:v",
            "main",
            "-movflags",
            "+faststart",
        ]
        if has_audio:
            cmd.extend(["-c:a", "aac", "-b:a", "128k", "-ac", "2"])
        else:
            cmd.append("-an")
        cmd.append(str(output_path))

        await self._run_process(cmd)
        if not output_path.exists() or output_path.stat().st_size == 0:
            raise FFmpegProcessError("Output video note file was not created")
        return output_path

    async def extract_audio_snippet(
        self, input_path: Path, output_path: Path, duration_sec: int = 15
    ) -> Path:
        """Extract a short mono/stereo audio snippet suitable for Shazam recognition."""
        ffmpeg = self.resolve_ffmpeg()
        if not ffmpeg:
            raise FFmpegMissingError("ffmpeg executable not found")

        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-vn",
            "-t",
            str(duration_sec),
            "-acodec",
            "libmp3lame",
            "-ar",
            "44100",
            "-ac",
            "2",
            "-b:a",
            "128k",
            str(output_path),
        ]
        await self._run_process(cmd)
        return output_path

    async def extract_full_audio(self, input_path: Path, output_path: Path) -> Path:
        """Extract full audio track as MP3 from a video/media file."""
        ffmpeg = self.resolve_ffmpeg()
        if not ffmpeg:
            raise FFmpegMissingError("ffmpeg executable not found")

        cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(input_path),
            "-vn",
            "-acodec",
            "libmp3lame",
            "-b:a",
            "192k",
            str(output_path),
        ]
        await self._run_process(cmd)
        return output_path
