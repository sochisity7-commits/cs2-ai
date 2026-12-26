# cs2-ai
NOT for use on Valve-protected servers. Exclusively for private, closed servers.
CS2 OFFLINE HEAD ASSIST — INSTRUCTIONS
=====================================

PURPOSE
-------
An experimental, local computer vision demonstration for CS2.
It utilizes the open-source model `fvossel/csgo-player-detection`, which identifies:
  ct_head — CT head
  ct_body — CT body
  t_head  — T head
  t_body  — T body

The default mode is HEAD PRIORITY: the system selects the nearest detected head;
if no heads are found within the specified area, it defaults to the nearest body.
LAUNCH
------
1. Extract the entire archive into a separate folder, for example: C:\CS2_Offline_Head_Assist.
2. In Steam, go to CS2 -> Properties -> General -> Launch Options.
3. Add the `-insecure` parameter for local practice sessions with bots.
4. Launch CS2 and start a local game with bots.
5. Double-click `START.bat`.
6. Upon the first launch, the program will create a `.venv` environment, install PyTorch (with CUDA) and other required libraries, download the model, and then start up. An internet connection is only required for this initial setup.
7. Switch back to the CS2 window. Holding down the left mouse button (LMB) will activate the targeting feature.
Hold Left Mouse Button (LMB) — activate the selected target.
F5 — head priority (default), with the body as a fallback.
F6 — body only.
F7 — CT targets.
F8 — T targets.
F9 — both teams.
Q / Esc — close the tracker window (when the tracker window is active).
CONFIGURATION
---------
settings.json:
  sensitivity — sensitivity value in CS2;
  m_yaw / m_pitch — in-game values ​​(typically 0.022);
  horizontal_fov_degrees — horizontal FOV, default is 106;
  aim_gain — adjustment speed (default is 0.30);
  max_step_counts — movement limit per frame;
  max_fov_pixels — target selection radius within the central 640x640 crop;
  confidence — model confidence threshold.
  IMPORTANT
-----
The model is designed for a 640x640-pixel square central crop, taken from the original resolution. To ensure proper screen capture, please run CS2 in "windowed borderless" mode. If the game is set to "exclusive fullscreen," the captured output may appear black—please switch to borderless mode.

The model is automatically downloaded from a public repository:
https://huggingface.co/fvossel/csgo-player-detection

Model limitations: The head is the smallest detectable area; at long ranges or when smoke/flashbang effects are present, the model may miss targets or produce false positives. The program uses "SendInput"—a standard Windows system input method—which is not masked from applications. If the game does not accept synthetic input, the program makes no attempt to bypass this restriction.
