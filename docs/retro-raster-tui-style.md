# Retro raster-bar TUI styling — the SKYCOM look

How to build the Atari-800 title/menu aesthetic we locked for `skycom --menu`: heavy full-width
horizontal bands, gradients that run **only vertically**, a block/scanline wordmark, and a menu made of
**solid color boxes** instead of loose text. Pure bash + `gum` + `figlet`, no deps beyond those.

Reference implementation: `docs/examples/skycom-title.sh` (the locked demo). This doc is the "why + how"
so we can reproduce it in any CLI's `--menu`.

---

## The one principle

**Horizontal is solid; vertical is the gradient.** On a 4/8-bit machine the hardware painted one
scanline color at a time, so a solid horizontal line across the whole screen was free, and you got
color by *changing it per row going down*. Recreate that exactly:

- Every visual row is a **full-width solid band** of one flat color (never a left→right gradient).
- Build the picture as a **stack of bands**, top to bottom.
- The gradient lives on the **vertical axis** — step color row by row.

## The six raster rules

1. **Solid horizontals, vertical gradient only.** No horizontal gradients, ever.
2. **Double the vertical resolution with half-blocks.** A row of `▀` with a *foreground* color (top half)
   over a *background* color (bottom half) = two color scanlines in one text row.
3. **Ramp luminance first, then shift hue.** Smooth within a hue, then hop to the neighbor — copper/raster
   sky behavior.
4. **Limited palette per screen.** One gradient hue-run + 2–3 accents (a hot color, a cream for text). No
   rainbow, and never rainbow-*order* (Atari didn't).
5. **Heavy bands near focal points.** A thick solid bar right under the logo (the "raster-bar-under-logo"
   trick) anchors the wordmark.
6. **Bookend + optionally mirror.** Stripes at top *and* footer frame it; a dark→bright→dark ramp reads as
   a glowing bar.

---

## The palette (authentic Atari GTIA, truecolor hex)

```
black        #000000
blue_deep    #000071     blue_dark  #13007d    blue_mid   #351c9d
cyan_lt      #6cc4e2     sky        #8ee6ff
gold_dk      #816f00     gold       #c7b43d     amber      #ead760    yellow  #fffa84
orange       #ca8e3d     orange_dk  #975b0a     orange_hot #fdc170    red_deep #420404
cream        #e6d6b0     ink        #1a0f00
```

Locked SKYCOM scheme: **deep-space blue** stripes on top, **sunset** gradient (`#fdc170 → #975b0a`)
through the wordmark, **sunset** footer stripes (`#fdc170 → #ca8e3d → #975b0a → #420404 → black`), one
cream helper line, amber/orange accents on the menu.

---

## The copy-paste kit (bash)

Works in macOS `/bin/bash` 3.2. **Gotchas baked in:** use **literal UTF-8** glyphs (`▀ ▸ ▶ · …`), never
`\u` escapes (3.2's `printf` can't do them); truecolor is `\033[38;2;R;G;Bm` (fg) / `\033[48;2;R;G;Bm`
(bg); always reset with `\033[0m`.

```bash
W=$(tput cols 2>/dev/null || echo 80); [ "$W" -gt 100 ] && W=100   # full-width bands
BLK="▀"                                                            # upper half block (literal)

rgb(){ printf '%d;%d;%d' 0x${1:0:2} 0x${1:2:2} 0x${1:4:2}; }       # "rrggbb" -> "R;G;B"

# linear interpolate hexA->hexB at t/den -> 6-hex  (the vertical gradient engine)
interp(){ local a=$1 b=$2 t=$3 d=$4 r g bb
  r=$(( (0x${a:0:2}*(d-t)+0x${b:0:2}*t)/d )); g=$(( (0x${a:2:2}*(d-t)+0x${b:2:2}*t)/d ))
  bb=$(( (0x${a:4:2}*(d-t)+0x${b:4:2}*t)/d )); printf '%02x%02x%02x' "$r" "$g" "$bb"; }

blocks(){ local s; printf -v s '%*s' "$W" ''; printf '%s' "${s// /$BLK}"; }        # W upper-half-blocks
bar(){   local n=${2:-1} i; for((i=0;i<n;i++)); do printf '\033[48;2;%sm%*s\033[0m\n' "$(rgb "$1")" "$W" ''; done; }  # solid band
grad2(){ printf '\033[38;2;%sm\033[48;2;%sm%s\033[0m\n' "$(rgb "$1")" "$(rgb "$2")" "$(blocks)"; }                    # 2 scanlines: upper=$1 lower=$2
cline(){ local t="$1" fg="$2" bg="$3" p; p=$(( (W-${#t})/2 )); [ "$p" -lt 0 ] && p=0                                  # centered text on a band
  printf '\033[48;2;%sm\033[38;2;%sm%*s%s%*s\033[0m\n' "$(rgb "$bg")" "$(rgb "$fg")" "$p" '' "$t" "$((W-p-${#t}))" ''; }
```

### The wordmark — a hand-built block font (font-independent!)

We draw the letters ourselves from `█`/`▀`, so the title looks **identical in any terminal font** — the
one piece of the UI that doesn't depend on the user's font choice. `█` = solid touching blocks (bold,
poster); `▀` = thin scanlines with a gap under each line (CRT). Color each row from `interp()` for the
vertical gradient.

```bash
glyph(){ case "$1$2" in   # 5x7 mask, '#'=on. Only the letters C A P O M.
  C0) echo "#####";; C1) echo "#    ";; C2) echo "#    ";; C3) echo "#    ";; C4) echo "#    ";; C5) echo "#    ";; C6) echo "#####";;
  A0) echo " ### ";; A1) echo "#   #";; A2) echo "#   #";; A3) echo "#####";; A4) echo "#   #";; A5) echo "#   #";; A6) echo "#   #";;
  P0) echo "#### ";; P1) echo "#   #";; P2) echo "#   #";; P3) echo "#### ";; P4) echo "#    ";; P5) echo "#    ";; P6) echo "#    ";;
  O0) echo " ### ";; O1) echo "#   #";; O2) echo "#   #";; O3) echo "#   #";; O4) echo "#   #";; O5) echo "#   #";; O6) echo " ### ";;
  M0) echo "#   #";; M1) echo "## ##";; M2) echo "# # #";; M3) echo "# # #";; M4) echo "#   #";; M5) echo "#   #";; M6) echo "#   #";;
esac; }
ON="▀▀"; OFF="  "; GAP="  "          # ON="██" for solid blocks instead of scanlines
lineword(){ local top=$1 bot=$2 r line seg ch c pad vis; for r in 0 1 2 3 4 5 6; do line=""
    for L in C A P C O M; do seg="$(glyph "$L" "$r")"
      for ((i=0;i<${#seg};i++)); do [ "${seg:$i:1}" = "#" ] && line+="$ON" || line+="$OFF"; done; line+="$GAP"; done
    c=$(interp "$top" "$bot" "$r" 6); vis=$(( 6*10 + 6*2 )); pad=$(( (W-vis)/2 )); [ "$pad" -lt 0 ] && pad=0
    printf '\033[48;2;%sm\033[38;2;%sm%*s%s%*s\033[0m\n' "$(rgb 000000)" "$(rgb "$c")" "$pad" '' "$line" "$((W-pad-vis))" ''
  done; }
```

### Assembling a title

```bash
clear
grad2 000000 000071; grad2 000071 13007d; grad2 13007d 351c9d   # top sky stripes
bar 000000 1
lineword fdc170 975b0a                                          # SKYCOM in the sunset gradient
bar 000000 1
grad2 fdc170 ca8e3d; grad2 ca8e3d 975b0a                        # footer stripes
cline "↑↓ move   ⏎ configure   esc quit   ·   cfg: ~/.config/skycom" e6d6b0 975b0a   # one helper line
grad2 975b0a 420404; grad2 420404 000000
```

---

## The menu as solid boxes (not loose text)

`gum choose` can paint every row a background, so pad each label to a fixed width and the rows become
uniform solid cards; the hovered card glows. Keybinds: `↑/↓` move, `enter` pick.

```bash
pad(){ printf '%-54s' "$1"; }     # fixed width => uniform box
gum choose --height 10 --padding "1 2" \
  --header "  READY ·  SELECT CARTRIDGE ▸" --header.foreground "#fdc170" \
  --cursor "  ▶ " \
  --item.foreground   "#e6d6b0" --item.background   "#13007d" \
  --cursor.foreground "#1a0f00" --cursor.background "#ca8e3d" \
  --selected.foreground "#1a0f00" --selected.background "#ead760" \
  "$(pad 'COMMS LINK     decider: Laya(local) / local-box / cloud / off')" \
  "$(pad 'LOCAL COMPUTE  box: bertha (offline) · + add box…')" \
  ...
```

Key flags (gum 0.17): `--item.background`, `--cursor.background`, `--selected.background`, `--padding`.
Uniform width comes from padding the strings, not from gum.

---

## Controlling the font

Two different "fonts" are in play — keep them straight:

**1. The terminal font (body text + menu).** A shell script *cannot* set the terminal's font; that's a
setting in the terminal app (Terminal.app, iTerm2, Ghostty, Kitty, WezTerm). For the old-school fixed-width
look, set your terminal profile to a retro **monospace bitmap** font. Good ones:

- **Atari Classic** — *already installed on this Mac* (`Atari Classic Chunky / Smooth / Extrasmooth`). The
  most on-theme for SKYCOM. Set your terminal font to "Atari Classic Chunky."
- **PxPlus / Mx437 IBM VGA** and the Atari ST/8-bit faces from the Oldschool PC Font pack
  (https://int10h.org/oldschool-pc-fonts/) — pixel-perfect DOS/Atari bitmaps as TTFs.
- **C64 Pro Mono**, **PetMe** (Commodore), **Berkelium**, **Cozette**, **Terminus** — other crisp retro
  monospaces.
- Any of these must be **monospaced** or the bands/boxes won't align. (Modern fallbacks that still look
  clean: Menlo, Monaco, JetBrains Mono, IBM Plex Mono.)

**2. The wordmark "font" (the big SKYCOM art).** This we control fully, three ways:

- **Hand block font (default, recommended).** The `glyph()` table above — renders identically in *any*
  terminal font because it's made of block glyphs, not letters. Swap `ON="██"` (solid) vs `ON="▀▀"`
  (scanline) for two looks. Extend the table to draw any letters you need.
- **figlet fonts (163 installed).** `figlet -f <font> SKYCOM`. Interesting ones: `big` (what we started
  with), `slant`, `smslant`, `shadow`, `standard`, `small`. Caveat: most figlet fonts are *hollow
  outlines*, so they fight the "solid horizontal" principle — they look best only if the font is filled.
  List them with `showfigfonts` or `ls "$(figlet -I2)"`.
- **toilet** (if installed, `brew install toilet`) gives filled/figlet letters with color filters, but adds
  a dependency we don't currently need.

Rule of thumb: **block font for the wordmark** (font-independent, matches the raster aesthetic),
**a retro bitmap terminal font** for everything else (set by the user's terminal profile; we just
recommend it and document it).

---

## Dependencies & notes

- `gum` (Charm) ≥ 0.17 for the menu; `figlet` only if you use figlet wordmarks (the block font needs
  neither). Truecolor terminal required for the gradients.
- Written for `/bin/bash` 3.2 (literal UTF-8, no `\u`, no associative-array dependence).
- Keep it reversible and themeable: the whole look is ~10 helper functions + a palette block; a different
  product just swaps the palette ramp and the wordmark glyphs.

---

## skycom font config (decided 2026-10-01)

Terminal/body font (the block wordmark stays font-independent):

- **Ship default: `Atari Classic Smooth`** — **bundled** in the package (no download needed). License:
  Mark Simonson's *copyrighted freeware* — redistribution allowed for free/OSS collections, under two
  conditions we MUST meet: (1) ship the `.ttf` **unmodified** (no subset/rename), and (2) **include his
  original Read Me/license** file next to it. Do NOT sell the package or a paid tier that bundles it, or
  written permission is required. Official source: https://members.bitstream.net/marksim/atarimac/acttf.zip
  (ship Smooth + Chunky + Extrasmooth variants).
- **Fallback default: `Monaco`** — Apple-bundled on every Mac, so always present; used when Atari Classic
  isn't installed yet.
- **User-pickable list** (config key `font` in `~/.config/skycom/config.toml`), all "nice fonts":
  `Atari Classic Smooth`, `Atari Classic Chunky`, `Monaco`, `Menlo`, `SF Mono`, `PT Mono`,
  `Andale Mono`, `Courier New`, plus any installed retro extras (int10h IBM VGA / Atari ST, C64 Pro Mono…).
- **Applying it:** a shell can't set a terminal's font universally, so skycom sets it where the terminal
  is scriptable and documents the rest: **Terminal.app** via AppleScript (and can restore after), **iTerm2**
  via a dynamic profile, **Ghostty** by setting `font-family` in `~/.config/ghostty/config` (with consent).
  Everywhere else: print the one-line "set your terminal font to Atari Classic Smooth" instruction.
- `skycom install-font` = drop the `.ttf` into `~/Library/Fonts` (macOS) / `~/.local/share/fonts` (Linux);
  a first-run check nudges "run `skycom install-font` for the full 8-bit look" when it's missing.
- Preview tool: `docs/examples/font-preview.sh` (Terminal.app live-cycle, else HTML gallery).
