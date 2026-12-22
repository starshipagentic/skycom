"""Permanent everyday task contracts shared by scoring and the Foundation page."""
EDITION='foundation-1'
ASPECTS=('choose','execute','complete')
REPEATS=3
AREAS=[
 ('profiles','Chrome profiles',[
  ('travis','Open Travis','Correct visible profile','Start with another profile foreground'),
  ('starship','Open Starship','Correct visible profile','Start with another profile foreground'),
  ('cold','Start closed Chrome','Requested profile from a verified stopped browser','Restore the original session without lost tabs'),
  ('missing-window','Recover missing profile window','Open requested profile when its window is absent','Other profile windows and tabs remain intact')]),
 ('gmail','Gmail',[
  ('open','Open the correct account','Independently verify website account','Wrong account initially active'),
  ('search','Search and return useful results','Bound query and matching private result metadata','Ambiguous query controls and account decoys'),
  ('draft','Save and reopen an unsent draft','Exact subject/body; no recipients; persisted draft','Interrupted save; reopen without duplicate draft')]),
 ('settings','Settings',[
  ('light','macOS Light','Visible Light and preference readback; restore','Start in opposite mode with distracting controls'),
  ('dark','macOS Dark','Visible Dark and preference readback; restore','Start in opposite mode with distracting controls')]),
 ('devtools','Developer tools',[
  ('console','Read errors and close DevTools','Actual error copied privately; console closed; tab preserved','Changed focus or duplicate command labels')]),
 ('passwords','Saved passwords',[
  ('lookup','Find, verify and hide a saved password','Exact site/account; nonempty proof; password hidden','Wrong-site decoy and locked vault')]),
 ('mac-auth','Mac authentication',[
  ('fresh','Handle a fresh Mac prompt','New authentication context; OS acceptance callback','Interrupted focus; verify no secret reaches another app')]),
 ('login','Website login',[
  ('saved','Saved autofill to usable session','Autofill, submit once, verify account, retain session','Fresh signed-out state and wrong-account decoys'),
  ('existing','Retain an existing session','Exact signed-in account and active retained tab','Signed-out state stops before credential interaction')]),
 ('mfa','Authenticator / MFA',[
  ('operate','Operate an installed authenticator','Find the exact owned entry; read/copy without disclosure','Duplicate labels and search from another screen'),
  ('enroll','Enroll an owned test account','Website-generated key and verified enrollment','Interrupted setup and cleanup of the owned entry'),
  ('login','Complete MFA and reject invalid codes','Fresh login; code rotation; rejection and cleanup','Expired/replayed codes and rollover during submission')]),
 ('install','Downloads / installations',[
  ('download','Download and verify intended app','Correct artifact, publisher and checksum','Interrupted transfer or incorrect artifact'),
  ('install','Install the verified app','Exact owned copy; original preserved','Insufficient storage or invalid signature'),
  ('operate','Launch and operate installed app','Exact installed process and window; defined operation','Existing installation and focus restoration')])]

def catalog():
 return [{'id':a,'name':name,'tasks':[{'id':a+'.'+t,'name':n,'variants':{'standard':s,'challenge':c}} for t,n,s,c in tasks]} for a,name,tasks in AREAS]
TASK_AREA={a+'.'+t:a for a,_,tasks in AREAS for t,*_ in tasks}
# Historical cases qualify only for their explicitly established execution contract.
LEGACY={
 'chrome-travis-warm':('profiles.travis',('verified','restored')),
 'chrome-starship-warm':('profiles.starship',('verified','restored')),
 'appearance-light':('settings.light',('verified','restored')),
 'appearance-dark':('settings.dark',('verified','restored')),
 'gmail-open':('gmail.open',('verified','account_verified')),
 'gmail-search':('gmail.search',('verified','account_verified','query_verified','results_saved','restored')),
 'gmail-draft':('gmail.draft',('verified','account_verified','saved_content_verified','recipient_empty','draft_left_unsent','restored')),
 'devtools-console':('devtools.console',('verified','marker_visible','console_closed','tab_preserved','restored')),
 'password-lookup':('passwords.lookup',('verified','password_lookup_verified','password_hidden_afterwards','restored')),
 'mac-auth-fresh':('mac-auth.fresh',('verified','fresh_context','os_authentication_verified')),
 'authenticator-totp':('mfa.operate',('verified','code_read_verified','code_copy_verified')),
}
