"""Close only completed, recorded test terminals. Never operate on cmux."""
from skycom.terminal_engine import applescript,quote

def cleanup(result):
    binding=result.get('binding',{});process=result.get('process_evidence',{})
    if not binding.get('new_destination') or process.get('state')!='exited':return
    app=binding.get('app')
    if app not in ('terminal','ghostty'):return
    try:
        if app=='ghostty':
            applescript('tell application "Ghostty"\nif exists terminal id '+quote(binding['target_id'])+' then close terminal id '+quote(binding['target_id'])+'\nend tell')
        else:
            # Read by explicit tab index: AppleScript repeat-reference "contents"
            # dereferences the object instead of reading its terminal text.
            script='''set ownedPosition to missing value
tell application "Terminal"
repeat with w in windows
set wid to id of w
if visible of w then
if (count of tabs of w) is 1 then
if (tty of tab 1 of window id wid) is TARGET_TTY then
set screenText to get history of tab 1 of window id wid
if screenText contains JOB_ID and not (busy of tab 1 of window id wid) then
set ownedPosition to position of window id wid
close window id wid saving no
exit repeat
end if
end if
end if
end if
end repeat
end tell
if ownedPosition is not missing value then
tell application "System Events" to tell process "Terminal"
repeat with w in windows
if (position of w) is ownedPosition and (count of sheets of w) > 0 then
if exists button "Close" of sheet 1 of w then click button "Close" of sheet 1 of w
end if
end repeat
end tell
end if'''.replace('TARGET_TTY',quote(binding['tty'])).replace('JOB_ID',quote(result['job_id']))
            applescript(script)
        result['cleanup']='owned test terminal close requested'
    except Exception as exc:result['cleanup_error']=str(exc)
