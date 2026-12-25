-- Zaya launcher (zaya-launcher.applescript)
-- Starts the Zaya dashboard (dashboard/server.py) and opens it in your
-- browser. If an older copy is already running, it stops that copy first,
-- so you always get the newest code. If a job is running, it asks you first.
--
-- After any change to this file, rebuild the app (run in Terminal):
--   osacompile -o ~/Applications/Zaya.app ~/Claude_Projects/ZayaImari/zaya-launcher.applescript
-- Then open it from Spotlight: Cmd+Space, type Zaya.

property projectDir : "/Users/solwat/Claude_Projects/ZayaImari"
property logFile : "/tmp/zaya-dashboard.log"

-- Apps opened from Spotlight get a bare PATH, so add Homebrew's folders
-- (git lives there).
property shellPath : "export PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin; "

-- Sends one request to the running server and gives back its reply.
-- The reply is empty if the server does not answer within 5 seconds.
on askServer(actionName)
	return do shell script shellPath & "cd " & quoted form of projectDir & " && curl -s -m 5 -H \"X-Token: $(cat dashboard/.token)\" -d '{}' http://127.0.0.1:4848/api/" & actionName & " || true"
end askServer

-- Says what the server is doing: "none" (not open), "idle", "running" (a
-- backtest, batch, checks or GitHub save) or "unknown" (it did not answer).
on jobState()
	set serverId to do shell script shellPath & "lsof -ti tcp:4848 -sTCP:LISTEN || true"
	if serverId is "" then return "none"
	set replyText to askServer("jobStatus")
	if replyText contains "\"status\": \"running\"" then return "running"
	if replyText starts with "{\"job\"" then return "idle"
	return "unknown"
end jobState

on run
	-- If a job is running, or we cannot tell, ask before stopping anything.
	set okToStop to true
	set jobNow to jobState()
	if jobNow is "running" or jobNow is "unknown" then
		set questionText to "A job is still running in Zaya (like a backtest). Stop it and restart?"
		if jobNow is "unknown" then set questionText to "Zaya did not answer, so a job might still be running. Restart anyway?"
		set choice to button returned of (display dialog questionText with title "Zaya" buttons {"Stop and restart", "Keep it running"} default button "Keep it running" with icon caution)
		if choice is "Keep it running" then
			set okToStop to false
		else if jobNow is "running" then
			-- Use Zaya's own Stop first, so a batch puts your settings back.
			askServer("stopJob")
			repeat 30 times
				if jobState() is not "running" then exit repeat
				delay 0.5
			end repeat
			-- Still going (like a GitHub save): leave it alone.
			if jobState() is "running" then
				set okToStop to false
				display dialog "That job cannot be stopped safely right now. Zaya was left running. Try again when it is done." with title "Zaya" buttons {"OK"} default button 1 with icon caution
			end if
		end if
	end if

	-- Stop the old server. -sTCP:LISTEN matches only the server itself,
	-- never the browser tabs connected to it.
	if okToStop then do shell script shellPath & "lsof -ti tcp:4848 -sTCP:LISTEN | xargs kill 2>/dev/null; sleep 0.5; true"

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
