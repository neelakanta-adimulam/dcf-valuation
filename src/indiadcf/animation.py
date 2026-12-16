"""Animated value bridge GIF: the waterfall builds one step at a time."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from matplotlib.ticker import FuncFormatter
from PIL import Image

from . import plotting as P
from .dcf import DCFResult, value_bridge
from .fmt import pct, rupees


def _render(fig) -> Image.Image:
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())
    return Image.fromarray(buf[..., :3].copy())


def _draw_frame(fig, result: DCFResult, bridge, progress: np.ndarray, share_p: float) -> None:
    fig.clf()
    inp = result.inputs
    ax = fig.add_axes([0.075, 0.17, 0.62, 0.62])
    P.draw_waterfall(ax, bridge, progress, label_size=7)

    method = "Gordon growth" if result.method == "gordon" else "exit multiple"
    fig.text(0.075, 0.935, f"{inp.company}: value bridge", fontsize=13, fontweight="bold", color=P.TEXT)
    fig.text(0.075, 0.875,
             f"{inp.currency} · {method}{', mid-year' if result.mid_year else ''} · "
             f"WACC {pct(result.wacc, 2)} · g {pct(result.terminal_growth, 1)}",
             fontsize=8.5, color=P.MUTED)

    tv_idx = int(np.flatnonzero(bridge["label"].to_numpy() == "PV terminal")[0])
    if progress[tv_idx] >= 1:
        ax.text(0.02, 0.97, f"terminal value = {pct(result.terminal_value_share, 0)} of EV",
                transform=ax.transAxes, color=P.PURPLE, fontsize=8.5, va="top", fontweight="bold")

    # Per-share panel
    side = fig.add_axes([0.765, 0.17, 0.205, 0.62])
    P.style_axes(side)
    top = max(result.value_per_share, result.share_price) * 1.25
    side.set_ylim(0, top)
    side.set_xlim(-0.6, 1.6)
    side.set_xticks([0, 1])
    side.set_xticklabels(["DCF value", "Price"], fontsize=7.5)
    side.yaxis.set_major_formatter(FuncFormatter(lambda v, _: rupees(v)))
    side.set_title("₹ per share", fontsize=9, pad=6)
    if share_p > 0:
        up = result.upside
        side.bar(0, result.value_per_share * share_p, width=0.6, color=P.SAFFRON, linewidth=0, zorder=3)
        side.bar(1, result.share_price * share_p, width=0.6, color=P.MUTED, linewidth=0, zorder=3)
        if share_p >= 1:
            side.text(0, result.value_per_share + top * 0.02, rupees(result.value_per_share), ha="center",
                      va="bottom", fontsize=8, color=P.TEXT)
            side.text(1, result.share_price + top * 0.02, rupees(result.share_price), ha="center",
                      va="bottom", fontsize=8, color=P.MUTED)
            side.text(0.5, top * 0.93, f"{pct(up, 1, signed=True)}", ha="center", va="top", fontsize=13,
                      fontweight="bold", color=P.GREEN if up >= 0 else P.RED)
    P.footnote(fig, y=0.02)


def make_bridge_gif(
    result: DCFResult,
    path: str | Path,
    frames_per_step: int = 4,
    share_frames: int = 6,
    width_px: int = 860,
    height_px: int = 480,
    step_ms: int = 70,
    hold_ms: int = 2800,
) -> Path:
    """Write a looping GIF of the value bridge building bar by bar.

    With 10 bridge steps, 4 frames per step and 6 frames for the per-share
    panel this makes 46 frames.
    """
    from matplotlib import pyplot as plt

    P.apply_theme()
    bridge = value_bridge(result)
    n = len(bridge)
    dpi = 100
    fig = plt.figure(figsize=(width_px / dpi, height_px / dpi), dpi=dpi)

    schedule: list[tuple[np.ndarray, float, int]] = []
    prog = np.zeros(n)
    for i in range(n):
        for k in range(1, frames_per_step + 1):
            prog = prog.copy()
            prog[i] = k / frames_per_step
            ms = step_ms * 2 if k == frames_per_step else step_ms
            schedule.append((prog, 0.0, ms))
    for k in range(1, share_frames + 1):
        schedule.append((prog, k / share_frames, step_ms))
    p_last, s_last, _ = schedule[-1]
    schedule[-1] = (p_last, s_last, hold_ms)

    images = []
    for prog_i, share_i, _ in schedule:
        _draw_frame(fig, result, bridge, prog_i, share_i)
        images.append(_render(fig))
    plt.close(fig)

    # One shared palette (taken from the busiest, final frame) keeps colours steady.
    palette_src = images[-1].quantize(colors=96, method=Image.Quantize.MEDIANCUT)
    frames = [im.quantize(palette=palette_src, dither=Image.Dither.NONE) for im in images]
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out,
        save_all=True,
        append_images=frames[1:],
        duration=[ms for _, _, ms in schedule],
        loop=0,
        optimize=True,
        disposal=1,
    )
    return out
