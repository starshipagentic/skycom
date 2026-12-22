#!/bin/bash
# skycom-title-v5 — SKYCOM in sunset-gradient scanlines, stripes top & footer, boxed menu.
# No "normal text" — the mark + stripes carry it; the menu is solid color boxes, not loose text.
set -euo pipefail

W=$(tput cols 2>/dev/null || echo 80); [ "$W" -gt 100 ] && W=100
BLK="▀"

blue_deep=000071 blue_dark=13007d blue_mid=351c9d
amber=ead760 orange_hot=fdc170 orange=ca8e3d orange_dk=975b0a red_deep=420404
cream=e6d6b0 ink=1a0f00 black=000000

rgb(){ printf '%d;%d;%d' 0x${1:0:2} 0x${1:2:2} 0x${1:4:2}; }
interp(){ local a=$1 b=$2 t=$3 d=$4 r g bb
  r=$(( (0x${a:0:2}*(d-t)+0x${b:0:2}*t)/d )); g=$(( (0x${a:2:2}*(d-t)+0x${b:2:2}*t)/d )); bb=$(( (0x${a:4:2}*(d-t)+0x${b:4:2}*t)/d ))
  printf '%02x%02x%02x' "$r" "$g" "$bb"; }
blocks(){ local s; printf -v s '%*s' "$W" ''; printf '%s' "${s// /$BLK}"; }
bar(){ local n=${2:-1} i; for((i=0;i<n;i++)); do printf '\033[48;2;%sm%*s\033[0m\n' "$(rgb "$1")" "$W" ''; done; }
grad2(){ printf '\033[38;2;%sm\033[48;2;%sm%s\033[0m\n' "$(rgb "$1")" "$(rgb "$2")" "$(blocks)"; }
cline(){ local txt="$1" fg="$2" bg="$3" pad; pad=$(( (W-${#txt})/2 )); [ "$pad" -lt 0 ] && pad=0
  printf '\033[48;2;%sm\033[38;2;%sm%*s%s%*s\033[0m\n' "$(rgb "$bg")" "$(rgb "$fg")" "$pad" '' "$txt" "$((W-pad-${#txt}))" ''; }

glyph(){ case "$1$2" in
    S0) echo "#####";; S1) echo "#    ";; S2) echo "#    ";; S3) echo " ### ";; S4) echo "    #";; S5) echo "    #";; S6) echo "#####";;
    K0) echo "#   #";; K1) echo "#  # ";; K2) echo "# #  ";; K3) echo "##   ";; K4) echo "# #  ";; K5) echo "#  # ";; K6) echo "#   #";;
    Y0) echo "#   #";; Y1) echo "#   #";; Y2) echo " # # ";; Y3) echo "  #  ";; Y4) echo "  #  ";; Y5) echo "  #  ";; Y6) echo "  #  ";;
    C0) echo "#####";; C1) echo "#    ";; C2) echo "#    ";; C3) echo "#    ";; C4) echo "#    ";; C5) echo "#    ";; C6) echo "#####";;
    A0) echo " ### ";; A1) echo "#   #";; A2) echo "#   #";; A3) echo "#####";; A4) echo "#   #";; A5) echo "#   #";; A6) echo "#   #";;
    P0) echo "#### ";; P1) echo "#   #";; P2) echo "#   #";; P3) echo "#### ";; P4) echo "#    ";; P5) echo "#    ";; P6) echo "#    ";;
    O0) echo " ### ";; O1) echo "#   #";; O2) echo "#   #";; O3) echo "#   #";; O4) echo "#   #";; O5) echo "#   #";; O6) echo " ### ";;
    M0) echo "#   #";; M1) echo "## ##";; M2) echo "# # #";; M3) echo "# # #";; M4) echo "#   #";; M5) echo "#   #";; M6) echo "#   #";;
  esac; }
ON="▀▀"; OFF="  "; GAP="  "
lineword(){ local topc=$1 botc=$2 r line seg ch c pad vis
  for r in 0 1 2 3 4 5 6; do
    line=""
    for L in S K Y C O M; do seg="$(glyph "$L" "$r")"
      for ((i=0;i<${#seg};i++)); do ch="${seg:$i:1}"; [ "$ch" = "#" ] && line+="$ON" || line+="$OFF"; done
      line+="$GAP"; done
    c=$(interp "$topc" "$botc" "$r" 6); vis=$(( 6*10 + 6*2 )); pad=$(( (W-vis)/2 )); [ "$pad" -lt 0 ] && pad=0
    printf '\033[48;2;%sm\033[38;2;%sm%*s%s%*s\033[0m\n' "$(rgb "$black")" "$(rgb "$c")" "$pad" '' "$line" "$((W-pad-vis))" ''
  done; }

clear
# --- top stripes: deep-space sky ---
grad2 "$black" "$blue_deep"; grad2 "$blue_deep" "$blue_dark"; grad2 "$blue_dark" "$blue_mid"
bar "$black" 1
# --- SKYCOM in the SUNSET gradient (the "bottom colors") ---
lineword "$orange_hot" "$orange_dk"
bar "$black" 1
# --- footer stripe stack with ONE helpful line woven in ---
grad2 "$orange_hot" "$orange"; grad2 "$orange" "$orange_dk"
cline "skycom · a tiny local model that runs your Mac — sees · clicks · types · verifies" "$cream" "$orange_dk"
grad2 "$orange_dk" "$red_deep"; grad2 "$red_deep" "$black"
echo

# --- boxed menu: solid color cards, not loose text ---
pad_item(){ printf '%-54s' "$1"; }
if [ -t 0 ] && command -v gum >/dev/null; then
  CHOICE=$(gum choose --height 10 --padding "1 2" \
    --header "  READY ·  SELECT CARTRIDGE ▸" \
    --header.foreground "#$orange_hot" \
    --cursor "  ▶ " \
    --item.foreground "#$cream"   --item.background "#$blue_dark" \
    --cursor.foreground "#$ink"   --cursor.background "#$orange" \
    --selected.foreground "#$ink" --selected.background "#$amber" \
    "$(pad_item 'COMMS LINK     decider: Laya(local) / local-box / cloud / off')" \
    "$(pad_item 'LOCAL COMPUTE  box: bertha (offline)  ·  + add box…')" \
    "$(pad_item 'CLOUD MODEL    ollama-cloud / deepseek-v4.1-flash')" \
    "$(pad_item 'TINY MODEL     signed on-device model for skycom')" \
    "$(pad_item 'SAFETY GUARDS  confirm-gate on catastrophic: ON')" \
    "$(pad_item 'TOOLS          ax · dlaya · realbrowse · pdf · websecret')" \
    "$(pad_item 'DIAGNOSTICS    doctor · live dashboard')" \
    "$(pad_item 'ABORT')" ) || true
  echo
  # closing stripe to bookend the look
  grad2 "$red_deep" "$orange_dk"; grad2 "$orange_dk" "$black"
fi
