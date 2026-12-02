#!/usr/bin/env python3
"""
Recreate the three-panel "Different Cluster Topologies" figure for OUR
networks, using geopandas + a Natural Earth countries GeoJSON. One stacked figure, three panels:
EU / US / GLOBAL, each with its gateway cities as red dots and blue labels.

Cities match the evaluation networks:
  EU     : London, Amsterdam, Frankfurt          (Clients A, B, C gateways)
  US     : Chicago, Dallas, Los Angeles          (Clients A, B, C gateways)
  GLOBAL : New York, Frankfurt, Tokyo (+Singapore, the SBS RE_ROUTE target)

Run: /home/opp_env/.venv/bin/python plot_topologies_map.py
"""
import os
from math import cos, radians
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import geopandas as gpd

HERE = os.path.dirname(os.path.abspath(__file__))
FINAL = os.path.join(HERE, "../../src/configs/experiments/final")
GEOJSON = os.path.join(FINAL, "mapdata/ne_110m_admin_0_countries.geojson")
OUT = os.path.join(FINAL, "results/plots/topologies_map.png")

LAND = "#e9e9e9"
BORDER = "#9a9a9a"
OCEAN = "#dbeafc"
DOT = "#e8140c"
LABEL = "#1f3fd4"

# (name, lat, lon, dx, dy, ha)  -- dx/dy are label offsets in degrees
PANELS = [
    ("Europe Topology", (-12, 20, 40, 58), [
        ("London",    51.5074,  -0.1278, -1.0,  0.7, "right"),
        ("Amsterdam", 52.3676,   4.9041,  0.7,  0.8, "left"),
        ("Frankfurt", 50.1109,   8.6821,  0.7, -1.1, "left"),
    ]),
    ("USA Topology", (-128, -66, 23, 50), [
        ("Chicago",     41.8781,  -87.6298,  1.4,  0.6, "left"),
        ("Dallas",      32.7767,  -96.7970,  1.4,  0.4, "left"),
        ("Los Angeles", 34.0522, -118.2437, -1.6,  0.4, "right"),
    ]),
    ("Global Topology", (-170, 180, -56, 83), [
        ("New York",  40.7128,  -74.0060, -4,  3, "right"),
        ("Frankfurt", 50.1109,    8.6821, -4,  4, "right"),
        ("Tokyo",     35.6762,  139.6503,  4,  3, "left"),
        ("Singapore",  1.3521,  103.8198,  4, -2, "left"),
    ]),
]


FILESTEM = {"Europe Topology": "topology_eu", "USA Topology": "topology_us",
            "Global Topology": "topology_global"}


def draw(ax, world, title, bounds, cities, show_title=True):
    x0, x1, y0, y1 = bounds
    ax.set_facecolor(OCEAN)
    world.plot(ax=ax, color=LAND, edgecolor=BORDER, linewidth=0.5)
    for name, lat, lon, dx, dy, ha in cities:
        ax.plot(lon, lat, "o", color=DOT, ms=6, mec="white", mew=0.6, zorder=5)
        ax.annotate(name, (lon + dx, lat + dy), color=LABEL, fontsize=10,
                    ha=ha, va="center", zorder=6)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
    ax.set_aspect(1.0 / cos(radians((y0 + y1) / 2)))
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_xlabel(""); ax.set_ylabel("")
    for s in ax.spines.values():
        s.set_edgecolor("#444"); s.set_linewidth(0.8)
    if show_title:
        ax.set_title(title, fontsize=13, pad=6, y=-0.11)


def main():
    world = gpd.read_file(GEOJSON)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)

    # combined three-panel figure
    fig, axes = plt.subplots(3, 1, figsize=(6.4, 9.6))
    for ax, (title, bounds, cities) in zip(axes, PANELS):
        draw(ax, world, title, bounds, cities)
    fig.tight_layout(h_pad=2.4)
    fig.savefig(OUT, dpi=160, bbox_inches="tight"); plt.close(fig)
    print("wrote", OUT)

    # one standalone figure per map
    for title, bounds, cities in PANELS:
        x0, x1, y0, y1 = bounds
        w = 6.4
        h = w * (y1 - y0) / (x1 - x0) / cos(radians((y0 + y1) / 2)) + 0.5
        fig, ax = plt.subplots(figsize=(w, h))
        draw(ax, world, title, bounds, cities, show_title=False)
        fig.tight_layout()
        out = os.path.join(os.path.dirname(OUT), FILESTEM[title] + ".png")
        fig.savefig(out, dpi=160, bbox_inches="tight"); plt.close(fig)
        print("wrote", out)


if __name__ == "__main__":
    main()
