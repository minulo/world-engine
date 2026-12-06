#!/bin/sh
# Which WM_CLASS does the panel's window carry? The entry's StartupWMClass names it.
#
#   PYTHON=python3.12 xvfb-run -a handoff/linux_icon/wm_class.sh > handoff/linux_icon/wm_class.log 2>&1
#
# It needs python3-tk and x11-utils; PYTHON names a Python with tkinter. The window is made as panel/world_engine_panel.py makes it: tk.Tk(className="WorldEngine").
dpkg-query -W -f '${Package} ${Version}\n' python3-tk x11-utils
"${PYTHON:-python3}" - <<'PY' &
import tkinter as tk
root = tk.Tk(className="WorldEngine")
root.title("World Engine")
print("Python's Tk:", root.tk.call("info", "patchlevel"), flush=True)
root.after(4000, root.destroy)
root.mainloop()
PY
sleep 2
for id in $(xwininfo -root -tree | grep '"World Engine"' | awk '{print $1}'); do xprop -id "$id" WM_CLASS WM_NAME; done
wait
