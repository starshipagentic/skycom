# Open the Outlook calendar

Ordinary task:

```sh
skycom "Open my Travis Person 2 (syra) Chrome profile and bring up my Outlook calendar. Leave it visible and verify it."
```

Verified procedure, using the exact observed Profiles menu label:

```sh
skycom procedure run chrome-outlook-calendar-v1 --profile-label "Travis (Person 2)" --durable
```

The procedure needs an existing signed-in Outlook session and Chrome automation
permissions. It keeps the selected calendar open; it does not create or edit
events. Calendar controls, active tab, foreground application and selected
browser profile are checked. Browser profile identity is not a separate audit
of the mailbox's account identity.

The ordinary controller recalls verified profile/procedure bindings for an
identical request. It still makes a model decision and verifies the procedure
again. Changed requests do not automatically inherit an old binding.

Ordinary tasks automatically extend beyond 12 decisions when recent successful
observations show progress, up to 60. `--steps N` supplies an explicit fixed
limit. Unfinished unscoped tasks print a private continuation ID; resume with
`skycom do --resume ID`. A resumed task must inspect current state again.
