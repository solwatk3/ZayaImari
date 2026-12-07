-- Zaya launcher (zaya-launcher.applescript)
-- Starts the Zaya dashboard (dashboard/server.py) and opens it in your
-- browser. If it is already running, it just opens it again.
--
-- After any change to this file, rebuild the app (run in Terminal):
--   osacompile -o ~/Applications/Zaya.app ~/Claude_Projects/ZayaImari/zaya-launcher.applescript
-- Then open it from Spotlight: Cmd+Space, type Zaya.

property projectDir : "/Users/solwat/Claude_Projects/ZayaImari"
property logFile : "/tmp/zaya-dashboard.log"

-- Apps opened from Spotlight get a bare PATH, so add Homebrew's folders
-- (git lives there).
property shellPath : "export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin; "

on run
	-- Start the server in the background with the project's own Python
	-- (the .venv that uv made, which already has pandas). It opens the browser itself.
	do shell script shellPath & "cd " & quoted form of projectDir & " && (nohup .venv/bin/python dashboard/server.py > " & quoted form of logFile & " 2>&1 &)"

	-- Wait up to 8 seconds for it to say READY. ("ALREADY RUNNING" also
	-- contains the letters READY, so that counts as started too.)
	repeat 16 times
		delay 0.5
		set logText to do shell script "cat " & quoted form of logFile & " 2>/dev/null || true"
		if logText contains "READY" then return
	end repeat

	-- It did not start: show what it said.
	display dialog "The Zaya dashboard did not start." & return & return & logText with title "Zaya" buttons {"OK"} default button 1 with icon caution
end run
