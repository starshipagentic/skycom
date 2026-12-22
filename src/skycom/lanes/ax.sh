#!/bin/bash
# ax — deterministic macOS UI control via AppleScript.
#     Doctrine: if a control is ADDRESSABLE BY NAME, use this, not a vision model.
#     Model-driven GUI control (pi-computer-use) is for pixel-only surfaces.
#
#   ax menus   <app>                      list menu bar items
#   ax menu    <app> "<menu>"             list items in one menu
#   ax click   <app> "<menu>" "<item>"    click a menu item (toggles checkboxes)
#   ax mark    <app> "<menu>" "<item>"    show the checkmark state of an item
#   ax keys    <app> <text>               activate app, type text
#   ax key     <app> <keycode> [mods]     raw key code, e.g. ax key Calculator 53
#   ax copy    <app>                      send Cmd+C and print the clipboard
#   ax windows <app>                      list window names
#   ax front   <app>                      bring app forward (activate)
#   ax run     [file|-] [args…]           run ARBITRARY AppleScript (file, or stdin with '-')
#                                         the generic door — no new verb needed per task
#
# design rule: subcommands are GENERAL PRIMITIVES only — discovery (menus/menu/mark/windows),
#   action (click/keys/key), read-back (copy), context (front), and the generic escape (run).
#   A task-specific verb ("theme", "mute", "open-settings") does NOT belong here; write it as
#   AppleScript through `ax run`. Only promote a verb if it is: used constantly, zero-guessing,
#   and shorter/safer than the generic form — and say so in the comment when you do.
#
# Examples:
#   ax click Calculator View "Show Thousands Separator"
#   ax keys  Calculator "1234+5678+9012="   ; ax copy Calculator
#   ax menu  Calculator View
#   printf 'tell app "System Events" to tell appearance preferences to set dark mode to true\n' | ax run -
#   echo 'tell app "Finder" to get name of home' | ax run -
set -uo pipefail
case "${1:-}" in -h|--help|help|"") sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 0;; esac
CMD="$1"; shift

case "$CMD" in
  menus)
    osascript - "$1" <<'EOF'
on run argv
  tell application "System Events" to tell process (item 1 of argv)
    return name of every menu bar item of menu bar 1
  end tell
end run
EOF
    ;;
  menu)
    osascript - "$1" "$2" <<'EOF'
on run argv
  set appName to item 1 of argv
  set menuName to item 2 of argv
  tell application "System Events" to tell process appName
    set theItems to name of every menu item of menu 1 of menu bar item menuName of menu bar 1
  end tell
  set out to ""
  repeat with i in theItems
    set out to out & (i as text) & linefeed
  end repeat
  return out
end run
EOF
    ;;
  click)
    osascript - "$1" "$2" "$3" <<'EOF'
on run argv
  set appName to item 1 of argv
  set menuName to item 2 of argv
  set itemName to item 3 of argv
  tell application "System Events" to tell process appName
    click menu item itemName of menu 1 of menu bar item menuName of menu bar 1
  end tell
  return "clicked: " & itemName
end run
EOF
    ;;
  mark)
    osascript - "$1" "$2" "$3" <<'EOF'
on run argv
  set appName to item 1 of argv
  set menuName to item 2 of argv
  set itemName to item 3 of argv
  tell application "System Events" to tell process appName
    set mi to menu item itemName of menu 1 of menu bar item menuName of menu bar 1
    try
      set m to (value of attribute "AXMenuItemMarkChar" of mi)
    on error
      set m to ""
    end try
    return "mark=[" & m & "]  enabled=" & (enabled of mi)
  end tell
end run
EOF
    ;;
  keys)
    osascript - "$1" "$2" <<'EOF'
on run argv
  set appName to item 1 of argv
  set theText to item 2 of argv
  tell application appName to activate
  delay 0.3
  tell application "System Events"
    if (name of first application process whose frontmost is true) is not appName then error "Target app did not obtain focus"
    keystroke theText
  end tell
  return "typed " & (count of theText) & " chars"
end run
EOF
    ;;
  key)
    osascript - "$1" "$2" "${3:-}" <<'EOF'
on run argv
  set appName to item 1 of argv
  set code to (item 2 of argv) as integer
  set mods to item 3 of argv
  tell application appName to activate
  delay 0.2
  tell application "System Events"
    if (name of first application process whose frontmost is true) is not appName then error "Target app did not obtain focus"
    if mods contains "cmd" then
      key code code using command down
    else if mods contains "shift" then
      key code code using shift down
    else
      key code code
    end if
  end tell
  return "keycode " & code
end run
EOF
    ;;
  copy)
    osascript - "$1" <<'EOF'
on run argv
  set appName to item 1 of argv
  tell application appName to activate
  delay 0.2
  tell application "System Events" to keystroke "c" using command down
  delay 0.2
  return the clipboard as text
end run
EOF
    ;;
  windows)
    osascript - "$1" <<'EOF'
on run argv
  tell application "System Events" to tell process (item 1 of argv)
    return name of every window
  end tell
end run
EOF
    ;;
  front)
    osascript - "$1" <<'EOF'
on run argv
  tell application (item 1 of argv) to activate
  return "activated"
end run
EOF
    ;;
  run)
    # generic door: arbitrary AppleScript from a file, or stdin when the arg is '-'
    src="${1:--}"; shift 2>/dev/null || true
    if [ "$src" = "-" ]; then
      osascript - "$@"
    else
      osascript "$src" "$@"
    fi
    ;;
  *)
    echo "unknown command: $CMD (try: ax --help)" >&2; exit 2;;
esac
