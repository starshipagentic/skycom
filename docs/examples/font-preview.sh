#!/bin/bash
# font-preview.sh — preview REAL terminal fonts for skycom's body text / menu (the SKYCOM block
# wordmark is font-independent and unaffected). Two modes:
#   • Terminal.app  -> cycles the live window font via AppleScript (press enter to advance; restores at end)
#   • anything else -> builds an HTML gallery of the same sample in each font and opens it in the browser
set -euo pipefail

# Candidate monospace fonts (stock macOS + retro). Not-installed ones are skipped / fall back in HTML.
FONTS=(
  "Atari Classic Chunky"      # installed here; the on-theme 8-bit pick
  "Atari Classic Smooth"
  "Menlo"
  "Monaco"
  "SF Mono"
  "PT Mono"
  "Andale Mono"
  "Courier New"
  "PrintChar21"               # Apple II (if installed)
  "Px437 IBM VGA 8x16"        # int10h oldschool pack (if installed)
  "C64 Pro Mono"
  "TerminessTTF Nerd Font"
)

DESC="skycom · a tiny local model that runs your Mac — sees · clicks · types · verifies"
MENU=(
  "  ▶  COMMS LINK      decider: Laya(local) / local-box / cloud / off"
  "     LOCAL COMPUTE   box: bertha (offline) · + add box…"
  "     CLOUD MODEL     ollama-cloud / deepseek-v4.1-flash"
  "     SAFETY GUARDS   confirm-gate on catastrophic: ON"
)

# ---------- Terminal.app: cycle the real window font ----------
cycle_terminal(){
  local orig_font orig_size f
  orig_font=$(osascript -e 'tell application "Terminal" to font name of front window' 2>/dev/null || echo "Menlo")
  orig_size=$(osascript -e 'tell application "Terminal" to font size of front window' 2>/dev/null || echo 13)
  for f in "${FONTS[@]}"; do
    if ! osascript -e "tell application \"Terminal\" to set font name of front window to \"$f\"" 2>/dev/null; then
      continue   # font not installed
    fi
    clear
    printf '\033[48;2;151;91;10m\033[38;2;230;214;176m  FONT: %-66s\033[0m\n\n' "$f"
    printf '\033[38;2;253;193;112m%s\033[0m\n\n' "$DESC"
    local m
    for m in "${MENU[@]}"; do printf '\033[48;2;19;0;125m\033[38;2;230;214;176m %-72s\033[0m\n' "$m"; done
    printf '\n\033[38;2;108;196;226m  0123456789  ILil1 O0 ()[]{} <=> -> |  the quick brown fox\033[0m\n'
    printf '\n  \033[2m[enter] next · showing real terminal font\033[0m'
    read -r </dev/tty
  done
  osascript -e "tell application \"Terminal\" to set font name of front window to \"$orig_font\"" 2>/dev/null || true
  osascript -e "tell application \"Terminal\" to set font size of front window to $orig_size" 2>/dev/null || true
  clear; echo "restored your font: $orig_font ${orig_size}pt"
}

# ---------- everyone else: HTML gallery (browser renders the real TTFs) ----------
html_gallery(){
  local out; out="${TMPDIR:-/tmp}/skycom-fonts.html"
  {
    cat <<'HEAD'
<!doctype html><meta charset=utf-8><title>skycom · terminal font preview</title>
<style>
 body{background:#0a0a12;color:#e6d6b0;margin:0;padding:24px;font-family:Menlo,monospace}
 h1{color:#fdc170;font-weight:400;letter-spacing:.1em}
 .note{color:#6cc4e2;margin:0 0 20px}
 .card{border:1px solid #13007d;border-radius:8px;margin:14px 0;overflow:hidden;background:#05050c}
 .name{background:#975b0a;color:#e6d6b0;padding:6px 12px;font-family:Menlo,monospace;font-size:12px;letter-spacing:.08em}
 .body{padding:12px 14px}
 .desc{color:#fdc170;margin:0 0 8px;white-space:pre}
 .row{background:#13007d;color:#e6d6b0;padding:4px 10px;margin:3px 0;white-space:pre;border-radius:3px}
 .row.sel{background:#ca8e3d;color:#1a0f00}
 .gly{color:#6cc4e2;margin-top:8px;white-space:pre}
</style>
<h1>SKYCOM — terminal font preview</h1>
<p class=note>Each card renders the same menu sample in a real installed font. Pick one, then set your
terminal profile's font to it. (Fonts you don't have fall back to your default monospace.)</p>
HEAD
    local f
    for f in "${FONTS[@]}"; do
      printf '<div class=card><div class=name>%s</div><div class=body style="font-family:%s,monospace">' "$f" "'$f'"
      printf '<div class=desc>%s</div>' "$DESC"
      printf '<div class="row sel">%s</div>' "  ▶  COMMS LINK      decider: Laya(local) / local-box / cloud / off"
      printf '<div class=row>%s</div>' "     LOCAL COMPUTE   box: bertha (offline) · + add box…"
      printf '<div class=row>%s</div>' "     CLOUD MODEL     ollama-cloud / deepseek-v4.1-flash"
      printf '<div class=gly>%s</div>' "0123456789  ILil1 O0 ()[]{} &lt;=&gt; -&gt; |  the quick brown fox"
      printf '</div></div>\n'
    done
  } > "$out"
  echo "wrote $out"; open "$out" 2>/dev/null || xdg-open "$out" 2>/dev/null || echo "open it manually: $out"
}

if [ "${TERM_PROGRAM:-}" = "Apple_Terminal" ]; then
  echo "Terminal.app detected — cycling the real window font (your font is restored at the end)."
  echo "press enter to begin…"; read -r </dev/tty
  cycle_terminal
else
  echo "Non-Terminal.app ($TERM_PROGRAM) — can't script the live font; building an HTML gallery instead."
  html_gallery
fi
