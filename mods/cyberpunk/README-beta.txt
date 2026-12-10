FollowTheCyber 1.0
==================

FollowTheCyber shows the lyrics of the song you are playing right inside
Cyberpunk 2077: 3D letters around V, tags on the walls, or a message written
in smoke in the sky. It works with music playing on your PC (Spotify, YouTube,
etc.). In-game radio lyrics are not in this version yet.

Thanks for using it! FollowTheCyber is free. It is still in development,
so some things may change or not work perfectly yet.


What you need
-------------
- Windows 10 or 11
- Cyberpunk 2077 on PC (Steam, GOG or Epic)
- Cyber Engine Tweaks: https://www.nexusmods.com/cyberpunk2077/mods/107
- RED4ext: https://www.nexusmods.com/cyberpunk2077/mods/2380
- Codeware: https://www.nexusmods.com/cyberpunk2077/mods/7780
Without Codeware, nothing shows up in the game.


Install
-------
1. Install Cyber Engine Tweaks, RED4ext and Codeware, and launch the game
   once with them.
2. Unzip this folder anywhere (Desktop, Documents...).
3. Run FollowTheCyber-1.0.exe.
   If Windows shows "Windows protected your PC", click "More info"
   then "Run anyway".
4. Launch Cyberpunk 2077. As soon as the game window is in front, the app
   installs the mod by itself. If it can't find the game, open the Cyber tab
   and click "Choose the game folder" (the folder that has bin, archive and r6).
5. If the game was already running when the mod got installed, close it
   completely and launch it again. "Reload all mods" in Cyber Engine Tweaks
   is not enough: the letters only load when the game starts.
6. If the Cyber tab says something is missing or asks you to restart the
   game, do what it says.

FollowTheCyber is separate from FollowTheLyrics: it does not replace it, and
you don't need FollowTheLyrics installed.


How to use it
-------------
- Keep FollowTheCyber open while you play and play some music.
- The Cyber tab in the app has all the settings, and they change live in the
  game. "Show" picks how the lyrics appear: 3D letters (raised letters in an
  arc around your view), Walls (lyrics tagged on the walls and the ground
  around you), or Both (on a wall when there's one, 3D letters otherwise).
  You can also pick kinetic or karaoke style, colors, size, distance,
  glow and font.
- "Lyrics on the ground" lets the lyrics be written on the floor too.
- "On ads and graffiti" also writes on billboards, neon signs and over
  graffiti.
- "Follow your gaze to the sky": when you look up, the 3D text rises into
  the sky where you look.
- "Custom font": paste the path of a game font or a font mod
  (.inkfontfamily file, shown in WolvenKit), then pick Custom in Font.
  Add |Bold at the end for a specific style. Only the 3D text can change
  font, the wall letters are images.
- Japanese and Chinese lyrics always show as 3D letters, even in Walls mode
  (the wall letters only exist for the Latin alphabet for now).
- "Check that it works" shows a test line in front of you, no music needed.
- The same settings are also in the Cyber Engine Tweaks overlay, in the
  "FollowTheLyrics" window. It follows the app's language; change it with
  the "Language" menu at the top of that window.
- Local players like foobar2000 work too: if your music files already have
  synced lyrics (a .lrc file next to the song, lyrics saved in the file's
  tags, or the foobar2000 "lyrics" folder), those are used first.


Found a bug or something looks weird?
-------------------------------------
1. In the Cyber tab, click "Export a report". It saves a small zip file.
2. Post it in the Bugs tab of the Nexus Mods page, or send it on our Discord,
   with a few words (and a screenshot or a clip if you can): what you were
   doing, on foot or in a car, what went wrong.

The report holds the mod state, your settings, the versions and the logs.
Nothing is sent anywhere by itself.


Updates
-------
When a new version is out on Nexus Mods, delete the old exe (starting the old one again would
put the old mod back), then run the new one. It updates the mod in the game by
itself and keeps your settings. Close Cyberpunk completely and launch it again.


Uninstall
---------
Delete these from your Cyberpunk 2077 folder:
- bin\x64\plugins\cyber_engine_tweaks\mods\FollowTheLyrics
- archive\pc\mod\FollowTheCyber.archive
Then delete FollowTheCyber-1.0.exe.
