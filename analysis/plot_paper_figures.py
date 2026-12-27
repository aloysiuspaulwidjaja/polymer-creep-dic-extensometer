"""Reproduce vector PDF figures for the IMEC-APCOMS 2026 paper.

Usage:
    python analysis/plot_paper_figures.py
    python analysis/plot_paper_figures.py --output-dir analysis/output
    python analysis/plot_paper_figures.py --show
"""

import argparse
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "analysis" / "output"


def configure_style(show: bool) -> "matplotlib.pyplot":
    """Configure matplotlib backend and IMEC-APCOMS typography settings."""
    if not show:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams["font.family"] = "serif"
    plt.rcParams["font.serif"] = ["Liberation Serif", "DejaVu Serif"]
    plt.rcParams["mathtext.fontset"] = "stix"
    plt.rcParams["font.size"] = 11
    return plt


def format_axes(ax) -> None:
    """Apply inward major/minor ticks on all spines without background grids."""
    import matplotlib.ticker as ticker

    ax.tick_params(direction="in", length=4, width=0.8, which="major", top=True, right=True)
    ax.tick_params(direction="in", length=2, width=0.5, which="minor", top=True, right=True)
    ax.xaxis.set_minor_locator(ticker.AutoMinorLocator())
    ax.yaxis.set_minor_locator(ticker.AutoMinorLocator())


def plot_fdm_vs_dogan(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 1: Short-term FDM PLA creep vs. literature baseline (Dogan, 2022)."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_fdm = pd.read_csv(DATA_DIR / "3H_EngineeringStress_Final.csv")
    df_dogan = pd.read_csv(DATA_DIR / "DoganData.csv")

    ax.scatter(
        df_fdm["Time (s)"],
        df_fdm["Strain (mm/mm)"],
        color="#3a86ff",
        s=1,
        alpha=0.8,
        edgecolors="none",
        label="As-Printed FDM PLA (Experimental)",
        zorder=2,
    )
    ax.scatter(
        df_dogan["Time"],
        df_dogan["Strain"],
        color="#ef233c",
        s=20,
        alpha=1.0,
        edgecolors="none",
        label="Post-Processed FDM PLA (Dogan, 2022)",
        zorder=3,
    )

    # Highlight steady-state secondary creep region (t >= 1750 s)
    ax.axvline(x=1750, color="#6c757d", linestyle="--", linewidth=1.2, zorder=1)
    max_x = max(df_fdm["Time (s)"].max(), df_dogan["Time"].max())
    padded_max_x = max_x + 70
    ax.axvspan(1750, padded_max_x, color="#868e96", alpha=0.15, zorder=0)
    ax.text(
        6275,
        0.003,
        "Steady-State Secondary Creep",
        fontsize=10,
        color="#495057",
        fontstyle="italic",
        va="center",
        ha="center",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Strain (mm/mm)")
    ax.text(0.07, 0.96, "(a)", transform=ax.transAxes, fontsize=14, va="top", ha="right", zorder=5)
    format_axes(ax)

    leg = ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.15, 0.98), fontsize=9)
    for handle in leg.legend_handles:
        handle.set_sizes([40.0])

    ax.set_ylim(0, 0.020)
    ax.set_xlim(left=0, right=padded_max_x)

    plt.tight_layout()
    plt.savefig(output_dir / "Fig1_FDM_vs_Dogan.pdf", format="pdf", bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    plt.close(fig)


def plot_long_term(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 2: 64-hour long-term longitudinal strain stability."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_long = pd.read_csv(DATA_DIR / "64hourtest.csv")
    ax.scatter(
        df_long["Time_s"],
        df_long["Long_Strain"],
        color="#3a86ff",
        s=1,
        alpha=0.8,
        edgecolors="none",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Strain (mm/mm)")
    format_axes(ax)

    ax.set_ylim(0, 0.018)
    ax.set_xlim(left=0)

    plt.tight_layout()
    plt.savefig(output_dir / "Fig2_64Hour_Stability.pdf", format="pdf", bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    plt.close(fig)


def plot_fracture(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 3: Constant true-stress creep fracture curve showing tertiary regime."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_frac = pd.read_csv(DATA_DIR / "truestressfracture.csv")
    ax.scatter(
        df_frac["Time (s)"],
        df_frac["Strain (mm/mm)"],
        color="#3a86ff",
        s=1,
        alpha=0.8,
        edgecolors="none",
        zorder=2,
    )

    # Highlight steady-state secondary creep window (4000 s to 28750 s)
    ax.axvline(x=4000, color="#6c757d", linestyle="--", linewidth=1.2, zorder=1)
    ax.axvline(x=28750, color="#6c757d", linestyle="--", linewidth=1.2, zorder=1)
    ax.axvspan(4000, 28750, color="#868e96", alpha=0.15, zorder=0)
    ax.text(
        16375,
        0.005,
        "Steady-State Secondary Creep",
        fontsize=10,
        color="#495057",
        fontstyle="italic",
        va="center",
        ha="center",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Strain (mm/mm)")
    ax.text(0.065, 0.96, "(b)", transform=ax.transAxes, fontsize=14, va="top", ha="right", zorder=5)
    format_axes(ax)

    padded_max_x = df_frac["Time (s)"].max() + 100
    ax.set_ylim(0, 0.035)
    ax.set_xlim(left=0, right=padded_max_x)

    plt.tight_layout()
    plt.savefig(output_dir / "Fig3_Fracture_Curve.pdf", format="pdf", bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    plt.close(fig)


def plot_eng_vs_true(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 4: Engineering strain vs. constant true-stress strain comparison."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_eng = pd.read_csv(DATA_DIR / "3H_EngineeringStressforTrueStressComparison_Final.csv")
    df_true = pd.read_csv(DATA_DIR / "3H_TrueStress.csv")

    ax.scatter(
        df_eng["Time (s)"],
        df_eng["Engineering Strain (mm/mm)"],
        color="#3a86ff",
        s=1,
        alpha=0.5,
        edgecolors="none",
        label="Engineering Strain",
        zorder=2,
    )
    ax.scatter(
        df_true["Time"],
        df_true["Strain"],
        color="#ef233c",
        s=1,
        alpha=0.5,
        edgecolors="none",
        label="True Strain",
        zorder=2,
    )

    # Highlight engineering stress secondary creep region (t >= 1750 s)
    ax.axvline(x=1750, color="#6c757d", linestyle="--", linewidth=1.2, zorder=1)
    max_x = max(df_eng["Time (s)"].max(), df_true["Time"].max())
    ax.axvspan(1750, max_x, color="#868e96", alpha=0.15, zorder=0)
    ax.text(
        6275,
        0.004,
        "Engineering Stress Steady-State Secondary Creep",
        fontsize=10,
        color="#495057",
        fontstyle="italic",
        va="center",
        ha="center",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Strain (mm/mm)")
    ax.text(0.07, 0.96, "(c)", transform=ax.transAxes, fontsize=14, va="top", ha="right", zorder=5)
    format_axes(ax)

    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0.15, 0.98), fontsize=9, markerscale=8)
    ax.set_ylim(0, 0.0125)
    ax.set_xlim(left=0, right=max_x)

    plt.tight_layout()
    plt.savefig(output_dir / "Fig4_Eng_vs_True.pdf", format="pdf", bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    plt.close(fig)


def plot_force_validation(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 5: Closed-loop force tracking vs. ASTM +/-1% band (64-hour run)."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_force = pd.read_csv(DATA_DIR / "64hourtest.csv")
    upper_bound = df_force["Target_Force_N"] * 1.01
    lower_bound = df_force["Target_Force_N"] * 0.99

    ax.fill_between(
        df_force["Time_s"],
        lower_bound,
        upper_bound,
        color="gray",
        alpha=0.3,
        label="ASTM ±1% Tolerance Window",
        edgecolor="none",
    )
    ax.plot(df_force["Time_s"], df_force["Target_Force_N"], color="#3a86ff", linewidth=1.5, label="Target Force")
    ax.plot(
        df_force["Time_s"],
        df_force["Actual_Force_N"],
        color="#ef233c",
        linewidth=0.8,
        alpha=0.8,
        label="Actual Sensor Force",
    )

    # Linear regression trend of the compensated target force
    trend_coeffs = np.polyfit(df_force["Time_s"], df_force["Target_Force_N"], 1)
    trend_poly = np.poly1d(trend_coeffs)
    ax.plot(
        df_force["Time_s"],
        trend_poly(df_force["Time_s"]),
        color="black",
        linestyle="--",
        linewidth=1.5,
        label="Target Force Trend",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Force (N)")
    ax.text(0.07, 0.96, "(c)", transform=ax.transAxes, fontsize=14, va="top", ha="right", zorder=5)
    format_axes(ax)

    ax.set_ylim(lower_bound.min() - 0.5, upper_bound.max() + 0.5)
    ax.set_xlim(left=0)
    ax.legend(frameon=False, loc="upper right", fontsize=9)

    plt.tight_layout()
    plt.savefig(output_dir / "Fig5_Force_Validation.pdf", format="pdf", bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    plt.close(fig)


def plot_force_validation_eng_stress(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 6: Closed-loop force tracking vs. ASTM +/-1% band (engineering stress run)."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_force = pd.read_csv(DATA_DIR / "3H_EngineeringStress_Final.csv")
    upper_bound = df_force["Force Target (N)"] * 1.01
    lower_bound = df_force["Force Target (N)"] * 0.99

    ax.fill_between(
        df_force["Time (s)"],
        lower_bound,
        upper_bound,
        color="gray",
        alpha=0.3,
        label="ASTM ±1% Tolerance Window",
        edgecolor="none",
    )
    ax.plot(df_force["Time (s)"], df_force["Force Target (N)"], color="#3a86ff", linewidth=1.5, label="Target Force")
    ax.plot(
        df_force["Time (s)"],
        df_force["Actual Force (N)"],
        color="#ef233c",
        linewidth=0.8,
        alpha=0.8,
        label="Actual Sensor Force",
    )

    trend_coeffs = np.polyfit(df_force["Time (s)"], df_force["Force Target (N)"], 1)
    trend_poly = np.poly1d(trend_coeffs)
    ax.plot(
        df_force["Time (s)"],
        trend_poly(df_force["Time (s)"]),
        color="black",
        linestyle="--",
        linewidth=1.5,
        label="Target Force Trend",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Force (N)")
    format_axes(ax)

    ax.set_ylim(lower_bound.min() - 0.5, upper_bound.max() + 0.5)
    ax.set_xlim(left=0)
    ax.legend(frameon=False, loc="upper right", fontsize=9)

    plt.tight_layout()
    plt.savefig(
        output_dir / "Fig6_Force_Validation_Eng_Stress.pdf",
        format="pdf",
        bbox_inches="tight",
        facecolor="white",
    )
    if show:
        plt.show()
    plt.close(fig)


def plot_force_validation_fracture(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 7: Closed-loop force tracking vs. ASTM +/-1% band (fracture run)."""
    fig, ax = plt.subplots(figsize=(6.0, 4.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_force = pd.read_csv(DATA_DIR / "truestressfracture.csv")
    upper_bound = df_force["Force Target (N)"] * 1.01
    lower_bound = df_force["Force Target (N)"] * 0.99

    ax.fill_between(
        df_force["Time (s)"],
        lower_bound,
        upper_bound,
        color="gray",
        alpha=0.3,
        label="ASTM ±1% Tolerance Window",
        edgecolor="none",
    )
    ax.scatter(
        df_force["Time (s)"],
        df_force["Force Target (N)"],
        color="#3a86ff",
        s=1,
        alpha=0.8,
        edgecolors="none",
        label="Target Force",
    )
    ax.scatter(
        df_force["Time (s)"],
        df_force["Actual Force (N)"],
        color="#ef233c",
        s=1,
        alpha=0.8,
        edgecolors="none",
        label="Actual Sensor Force",
    )

    trend_coeffs = np.polyfit(df_force["Time (s)"], df_force["Force Target (N)"], 1)
    trend_poly = np.poly1d(trend_coeffs)
    ax.plot(
        df_force["Time (s)"],
        trend_poly(df_force["Time (s)"]),
        color="black",
        linestyle="--",
        linewidth=1.5,
        label="Target Force Trend",
    )

    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Force (N)")
    format_axes(ax)

    ax.set_ylim(lower_bound.min() - 0.5, upper_bound.max() + 0.5)
    ax.set_xlim(left=0)
    ax.legend(frameon=False, loc="upper right", fontsize=9)

    plt.tight_layout()
    plt.savefig(output_dir / "Fig7_Force_Validation.pdf", format="pdf", bbox_inches="tight", facecolor="white")
    if show:
        plt.show()
    plt.close(fig)


def plot_creep_rate_projection(plt, output_dir: Path, show: bool = False) -> None:
    """Figure 8: Comparison of true-stress creep and projected engineering-stress creep."""
    fig, ax = plt.subplots(figsize=(10.0, 6.0), dpi=300)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    df_eng = pd.read_csv(DATA_DIR / "3H_EngineeringStressforTrueStressComparison_Final.csv")
    df_true = pd.read_csv(DATA_DIR / "truestressfracture.csv")

    cutoff_time = 28750
    df_true = df_true[df_true["Time (s)"] <= cutoff_time]

    ax.scatter(
        df_true["Time (s)"],
        df_true["Strain (mm/mm)"],
        color="#3a86ff",
        s=8,
        alpha=0.5,
        edgecolors="none",
        label="True Strain",
        zorder=2,
    )
    ax.scatter(
        df_eng["Time (s)"],
        df_eng["Engineering Strain (mm/mm)"],
        color="#ef233c",
        s=8,
        alpha=0.25,
        edgecolors="none",
        label="Engineering Strain",
        zorder=3,
    )

    # Linear extrapolation of engineering secondary creep rate (3.61e-7 1/s)
    t_anchor = df_eng["Time (s)"].max()
    strain_anchor = df_eng["Engineering Strain (mm/mm)"].iloc[-1]
    eng_creep_rate = 3.61e-7
    extrap_time = np.linspace(t_anchor, cutoff_time, 200)
    extrap_strain = strain_anchor + eng_creep_rate * (extrap_time - t_anchor)
    ax.plot(
        extrap_time,
        extrap_strain,
        color="#ef233c",
        linestyle="--",
        linewidth=4,
        label="Engineering Strain Projection",
        zorder=4,
    )

    max_x = df_true["Time (s)"].max()

    # Engineering stress steady-state secondary creep region (t >= 1750 s)
    ax.axvline(x=1750, color="#ef233c", linestyle="--", linewidth=1.2, zorder=1)
    ax.axvspan(1750, max_x, color="#ef233c", alpha=0.10, zorder=0)
    ax.text(
        2000,
        0.011,
        "Engineering Stress Steady-State Secondary Creep",
        fontsize=10,
        color="#ef233c",
        fontstyle="italic",
        va="center",
        ha="left",
    )

    # True stress steady-state secondary creep region (t >= 4000 s)
    ax.axvline(x=4000, color="#3a86ff", linestyle="--", linewidth=1.2, zorder=1)
    ax.axvspan(4000, max_x, color="#3a86ff", alpha=0.10, zorder=0)
    ax.text(
        4250,
        0.012,
        "True Stress Steady-State Secondary Creep",
        fontsize=10,
        color="#3a86ff",
        fontstyle="italic",
        va="center",
        ha="left",
    )

    ax.text(
        16375,
        0.004,
        "Steady-State Creep Rate: 24.1% Disparity",
        fontsize=18,
        color="black",
        fontweight="bold",
        va="bottom",
        ha="center",
        zorder=6,
    )

    ax.set_xlabel("Time (s)", fontsize=16, fontweight="bold")
    ax.set_ylabel("Strain (mm/mm)", fontsize=16, fontweight="bold")
    ax.tick_params(axis="both", which="major", labelsize=14, length=6, width=1.5)

    leg = ax.legend(frameon=True, framealpha=0.9, loc="upper left", fontsize=14)
    for handle in leg.legend_handles:
        if hasattr(handle, "set_sizes"):
            handle.set_sizes([80.0])
        else:
            handle.set_linewidth(4.0)

    ax.set_ylim(0, max(df_true["Strain (mm/mm)"].max() + 0.002, 0.018))
    ax.set_xlim(left=0, right=cutoff_time)

    plt.tight_layout()
    plt.savefig(
        output_dir / "Fig8_Creep_Rate_Projection.pdf",
        format="pdf",
        bbox_inches="tight",
        facecolor="white",
    )
    if show:
        plt.show()
    plt.close(fig)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate IMEC-APCOMS 2026 vector PDF figures.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Directory where PDF figures will be written (default: analysis/output).",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Display figures interactively while generating.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    plt = configure_style(show=args.show)

    print(f"Generating vector PDF figures into {output_dir}...")
    plot_fdm_vs_dogan(plt, output_dir, show=args.show)
    plot_long_term(plt, output_dir, show=args.show)
    plot_fracture(plt, output_dir, show=args.show)
    plot_eng_vs_true(plt, output_dir, show=args.show)
    plot_force_validation(plt, output_dir, show=args.show)
    plot_force_validation_eng_stress(plt, output_dir, show=args.show)
    plot_force_validation_fracture(plt, output_dir, show=args.show)
    plot_creep_rate_projection(plt, output_dir, show=args.show)
    print("Export complete.")


if __name__ == "__main__":
    main()
